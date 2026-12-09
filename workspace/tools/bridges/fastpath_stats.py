#!/usr/bin/env python3
"""fastpath_stats.py — Fast Path (委譲タスク完了の即時配送) の
配送集計と異常検出。

配送記録と台帳と lease ファイル（置き場所と名前は watch_ack の
設定から取る）を突き合わせ、次を JSON で出す:
- result 別の件数と handed_off の waited_secs 中央値
- handed_off → ack の遅延中央値
- 異常: ack 遅延 600 秒超 (重複 wake の疑い)、handed_off から1時間
  未 ack、poll 失敗で諦めた便、PID が死んだ waiting lease の残骸

使い方: fastpath_stats.py [--days 2]
"""
import argparse, glob, json, os, statistics, sys
from datetime import datetime, timedelta, timezone

import watch_ack as wa

STATE_DIR = wa.STATE_DIR


def parse_iso(s):
    if not isinstance(s, str) or not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def delivered_evidence(tid, rec):
    """この配送記録の run について、手渡しが成功した証拠があるか。

    lease は同じスレッドの次の run で上書きされるため、ordinal が一致
    する delivered_at だけを証拠にする。読めない・食い違う場合は証拠なし
    （異常側に倒す）。
    """
    try:
        with open(os.path.join(
                STATE_DIR, f"{wa.FASTPATH_LEASE_PREFIX}{tid}.json"),
                encoding="utf-8") as fh:
            lease = json.load(fh)
    except Exception:
        return False
    if not isinstance(lease, dict):
        return False
    if parse_iso(lease.get("delivered_at") or "") is None:
        return False
    return rec.get("ordinal") is None or lease.get("ordinal") == rec["ordinal"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=2.0)
    args = ap.parse_args()
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=args.days)

    deliveries = []
    dpath = wa.DELIVERIES
    if os.path.exists(dpath):
        with open(dpath, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                ts = parse_iso(rec.get("ts") or "")
                if ts is not None and ts >= since:
                    rec["_ts"] = ts
                    deliveries.append(rec)

    ledger = {}
    lpath = wa.LEDGER
    if os.path.exists(lpath):
        try:
            with open(lpath, encoding="utf-8") as fh:
                for e in json.load(fh).get("entries", []):
                    ledger[e.get("thread_id")] = e
        except Exception:
            pass

    counts = {}
    waited = []
    ack_delays = []
    anomalies = []
    info = []
    for rec in deliveries:
        result = rec.get("result") or "unknown"
        counts[result] = counts.get(result, 0) + 1
        tid = rec.get("thread_id")
        if result == "handed_off":
            if isinstance(rec.get("waited_secs"), (int, float)):
                waited.append(rec["waited_secs"])
            entry = ledger.get(tid) or {}
            acked = parse_iso(entry.get("acked_at") or "")
            if acked is not None:
                delay = (acked - rec["_ts"]).total_seconds()
                if delay < 0:
                    continue  # テスト等で ack 済み run を再ハンドオフした分
                ack_delays.append(delay)
                if delay > 600:
                    item = {"thread_id": tid, "label": rec.get("label"),
                            "ack_delay_secs": round(delay)}
                    if delivered_evidence(tid, rec):
                        info.append({"kind": "late_ack_pending_consumption",
                                     **item})
                    else:
                        anomalies.append({"kind": "late_ack", **item})
            elif (now - rec["_ts"]).total_seconds() > 3600:
                anomalies.append({
                    "kind": "unacked_handoff", "thread_id": tid,
                    "label": rec.get("label"),
                    "age_secs": round((now - rec["_ts"]).total_seconds())})
        if result == "failed":
            anomalies.append({"kind": "fastpath_failed", "thread_id": tid,
                              "label": rec.get("label")})

    for path in glob.glob(os.path.join(
            STATE_DIR, wa.FASTPATH_LEASE_PREFIX + "*.json")):
        try:
            with open(path, encoding="utf-8") as fh:
                lease = json.load(fh)
        except Exception:
            continue
        if lease.get("state") != "waiting":
            continue
        hb = parse_iso(lease.get("heartbeat_at") or "")
        pid = lease.get("pid")
        pid_alive = False
        if isinstance(pid, int):
            try:
                with open(f"/proc/{pid}/cmdline", "rb") as fh:
                    pid_alive = wa.FASTPATH_CMDLINE_MARKER.encode() \
                        in fh.read()
            except Exception:
                pid_alive = False
        if not pid_alive and hb is not None \
                and (now - hb).total_seconds() > 600:
            anomalies.append({
                "kind": "stale_waiting_lease",
                "thread_id": lease.get("thread_id"),
                "label": lease.get("label"),
                "heartbeat_age_secs": round((now - hb).total_seconds())})

    out = {
        "window_days": args.days,
        "counts": counts,
        "median_waited_secs": (round(statistics.median(waited), 1)
                               if waited else None),
        "median_ack_delay_secs": (round(statistics.median(ack_delays), 1)
                                  if ack_delays else None),
        "anomalies": anomalies,
        "info": info,
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
