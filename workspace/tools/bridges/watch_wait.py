#!/usr/bin/env python3
"""watch_wait.py — 委譲タスク完了の Fast Path waiter (2026-12-07).

派遣元がタスク派遣直後に背景プロセスで起動する非 LLM の待ち受け。
タスク CLI の poll (watch_ack.fetch_poll) で対象スレッドの新 run が
終端するのを待ち、最終報告を保存して ack せずに終了する。終了時の
stdout が背景 exec の完了 handoff として派遣元チャットへ届く。

lease ファイル（状態ディレクトリ内、接頭辞は watch_ack 側の設定に従う）を周期的に更新し、
watch_ack.py due は lease が生きている間そのスレッドを wake 対象から
外す (協調の正本は watch_ack.fastpath_lease)。lease が壊れた・失効
した場合は due が通常どおり wake する (fail-closed)。

使い方:
  watch_wait.py --thread <tid> --after-ordinal <N> [--label <label>]
                [--origin <id>] [--max-wait 3600] [--grace 90] [--cap 10]

終了コード: 0 = ハンドオフ/タイムアウト/上限スキップ (いずれも stdout に
種別行を出す), 1 = poll 連続失敗で Fast Path を諦めた
(常駐ディスパッチャが引き継ぐ)。
"""
import argparse, json, os, sys, time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import watch_ack as wa

POLL_WAIT = 50
MAX_POLL_FAILURES = 5


def now_dt():
    return datetime.now(timezone.utc)


def lease_path(tid):
    return os.path.join(wa.STATE_DIR, f"{wa.FASTPATH_LEASE_PREFIX}{tid}.json")


def write_lease(tid, data):
    os.makedirs(wa.STATE_DIR, exist_ok=True)
    path = lease_path(tid)
    tmp = f"{path}.tmp-{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    os.replace(tmp, path)


def log_delivery(rec):
    path = wa.DELIVERIES
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--thread", required=True)
    ap.add_argument("--after-ordinal", type=int, default=0)
    ap.add_argument("--label", default="")
    ap.add_argument("--origin", default="")
    ap.add_argument("--max-wait", type=int, default=3600)
    ap.add_argument("--grace", type=int, default=90)
    ap.add_argument("--cap", type=int, default=10)
    args = ap.parse_args()
    tid = args.thread
    started = now_dt()

    # 同時起動上限: 生きている他 lease が cap 以上なら第2層へ委ねる。
    live = 0
    if os.path.isdir(wa.STATE_DIR):
        for name in os.listdir(wa.STATE_DIR):
            if name.startswith(wa.FASTPATH_LEASE_PREFIX) and name.endswith(".json"):
                other = name[len(wa.FASTPATH_LEASE_PREFIX):-len(".json")]
                if other != tid and wa.fastpath_lease(other):
                    live += 1
    if live >= args.cap:
        print(f"FASTPATH_SKIPPED cap thread={tid} live={live}")
        log_delivery({"ts": started.isoformat(), "thread_id": tid,
                      "label": args.label, "origin": args.origin,
                      "result": "skipped_cap", "live": live})
        return 0

    lease = {"pid": os.getpid(), "thread_id": tid, "label": args.label,
             "origin": args.origin, "state": "waiting",
             "started_at": started.isoformat(),
             "heartbeat_at": started.isoformat()}
    write_lease(tid, lease)

    known = args.after_ordinal
    deadline = time.monotonic() + args.max_wait
    failures = 0
    while time.monotonic() < deadline:
        resp = wa.fetch_poll([(tid, known)], POLL_WAIT)
        lease["heartbeat_at"] = now_dt().isoformat()
        write_lease(tid, lease)
        if resp is None:
            failures += 1
            if failures >= MAX_POLL_FAILURES:
                lease["state"] = "failed"
                lease["failed_at"] = now_dt().isoformat()
                write_lease(tid, lease)
                print(f"FASTPATH_FAILED thread={tid} poll_failures={failures}")
                log_delivery({"ts": now_dt().isoformat(), "thread_id": tid,
                              "label": args.label, "origin": args.origin,
                              "result": "failed"})
                return 1
            time.sleep(5)
            continue
        failures = 0
        for row in resp.get("changed") or []:
            if row.get("thread_id") != tid:
                continue
            latest = row.get("latest") or {}
            ordinal = latest.get("ordinal")
            status = latest.get("status")
            if ordinal is not None and ordinal > known \
                    and status not in wa.TERMINAL:
                known = ordinal
            if ordinal is None or ordinal <= args.after_ordinal \
                    or status not in wa.TERMINAL:
                continue
            # 終端検知: 報告を取り、lease を handed_off にして終了する。
            fr = row.get("final_report")
            text = None
            if fr and fr.get("assistant_count") == 1 and fr.get("text"):
                text = fr["text"]
            if text is None:
                text = wa.fetch_last_report(tid)
            item = {"thread_id": tid, "ordinal": ordinal}
            wa.attach_report(item, text, dry=False)
            detected = now_dt()
            lease["state"] = "handed_off"
            lease["ordinal"] = ordinal
            lease["status"] = status
            lease["handed_off_at"] = detected.isoformat()
            lease["grace_until"] = (
                detected + timedelta(seconds=args.grace)).isoformat()
            write_lease(tid, lease)
            waited = (detected - started).total_seconds()
            log_delivery({"ts": detected.isoformat(), "thread_id": tid,
                          "label": args.label, "origin": args.origin,
                          "result": "handed_off", "ordinal": ordinal,
                          "status": status, "waited_secs": waited})
            print(f"FASTPATH_HANDOFF thread={tid} ordinal={ordinal} "
                  f"status={status} waited_secs={waited:.1f}")
            print(f"ack command: python3 "
                  f"{os.path.join(os.path.dirname(os.path.abspath(__file__)), 'watch_ack.py')} "
                  f"ack {tid}")
            if item.get("last_report_path"):
                print(f"report_path: {item['last_report_path']}")
                print("--- report (first bytes are inline in the file) ---")
            if item.get("last_report"):
                print("--- final report ---")
                print(item["last_report"])
            # 手渡しの成功＝出力を書き切れたこと。日次チェックが late_ack を
            # 「届いて消化待ち」と「届いた証拠なし」に分けるための記録だけで、
            # state・grace_until は変えない（常駐側の判定は不変）。
            try:
                sys.stdout.flush()
            except Exception:
                return 0
            try:
                lease["delivered_at"] = now_dt().isoformat()
                write_lease(tid, lease)
            except Exception:
                pass
            return 0
    lease["state"] = "expired"
    lease["expired_at"] = now_dt().isoformat()
    write_lease(tid, lease)
    print(f"FASTPATH_TIMEOUT thread={tid} max_wait={args.max_wait}")
    log_delivery({"ts": now_dt().isoformat(), "thread_id": tid,
                  "label": args.label, "origin": args.origin,
                  "result": "timeout"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
