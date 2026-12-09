#!/usr/bin/env python3
"""watch_ack.py — 委譲タスク監視の ack 台帳。

使い方:
  watch_ack.py register <thread_id> <label> [--cohort <cid>] [--expected-n <N>]
               [--origin <chat_id|main>] [--delivery-mode <mode>]
               [--run-key <key>]
                                              監視対象を台帳に登録する。--run-key は
                                              派遣1回ごとの冪等鍵で、同じ鍵での
                                              再登録は何も触れずに正常終了する
                                              （自動登録と手動登録の重なりや再実行で
                                              ack 状態を巻き戻さないため）。cohort は
                                              並走させる便の束（合流の可視化用）、
                                              origin／delivery-mode は回収の届き先
                                              （発生元チャットと通知の種別）の記録で、
                                              省略時は origin=main、
                                              delivery-mode=user_waiting
  watch_ack.py ack <thread_id> [--ordinal N --run-count M]
               [--trigger <hook_wake|user_ask|proactive_check>] [--force]
                                              完了報告を処理済みにし、再 wake を止める。
                                              検証ゲート:
                                              最新 run が終端でなければ ack を拒否する
                                              （状態を確認できない場合も拒否）。
                                              --force で従来どおり無条件に通せる。
                                              ordinal／run-count が渡されても状態
                                              確認の照会は行い、渡された値は記録値
                                              として優先する。ack の契機は
                                              ack_trigger として台帳に記録する
                                              （省略時は proactive_check）
  watch_ack.py is-acked <thread_id>           ack 済みなら終了コード 0、未 ack なら 1（監視スクリプト用）
  watch_ack.py list                           台帳の状態を表示する
  watch_ack.py check <thread_id>              再登録後の検証を一括で行う：
                                              台帳が未 ack で登録済みか、ack ファイルが残って
                                              いないか（retiring 事故の直接原因）、フック定義が
                                              enabled か、を機械的に確認し、問題があれば
                                              終了コード 1 で理由を出す。enable 操作自体は
                                              ランタイム側の有効化操作が正で、本コマンドは
                                              定義ファイルの enabled を読んで検証する
  watch_ack.py due [--dry-run] [--wait N]     未 ack エントリと ack 済みエントリの継続 run を
                                              一括ポーリングし、終端状態になった run の
                                              wake 対象を JSON で出す
                                              （常駐の単一ディスパッチャフック
                                              用の単一ディスパッチャ。従来の個別監視フック
                                              方式と並走でき、ack が来るまで10分間隔で再
                                              wake、完了検知から6時間で final を出して
                                              引退する。state の更新は dry-run ではしない）
                                              wake 対象には最終報告の原文を同梱する
                                              （last_report、長い場合は report-*.md へ
                                              保存し last_report_path を付ける）。run が
                                              存在しないまま30分以上経ったエントリは
                                              ゴーストとして印を付け、照会対象から外して
                                              ghost_detected で1回だけ通知する
                                              状態照会はタスク CLI の runs-batch の
                                              一括取得（50件ごと）が既定で、失敗した
                                              チャンクは従来の個別照会へ倒し、その旨を
                                              query_fallback で出す。UUID 形式でない
                                              thread_id はバッチ／ポールに送ると
                                              サーバー側が全体を 400 で返すため照会
                                              対象から外し、skipped_non_uuid で出す。
                                              --wait N はロングポールモード: バッチで
                                              未終端だったもののうち、現 ordinal に
                                              ついてまだ wake していないものだけを
                                              タスク CLI の poll で最大 N 秒待ち、
                                              終端したら即 wake 対象にする
                                              ack 済みでも acked_ordinal より新しい
                                              終端 run（継続 run）は due に入れる
                                              ack 済みで
                                              acked_ordinal が無い旧形式エントリと、
                                              continued_excluded 付きエントリは
                                              安全側に従来どおり対象外とする
                                              台帳に cohort 登録がある場合は、出力に
                                              cohorts（束ごとの total／acked／
                                              remaining／expected_n）を含める

台帳: 状態ディレクトリ（環境変数 WATCH_ACK_STATE_DIR で指定し、既定は
      ./state）内の台帳ファイル（名前は WATCH_ACK_LEDGER_NAME で指定し、
      既定は ledger.json）
ack フラグ: 状態ディレクトリ内の <接頭辞><thread_id> という名前のファイル
      （接頭辞は WATCH_ACK_ACK_FLAG_PREFIX で指定し、既定は flag-。
      監視スクリプトがこれを見て止まる）

排他: 台帳の読み→変更→保存は fcntl.flock の排他ロック
（台帳ファイルのロックファイル）の中で行い、保存用 tmp はプロセス固有名にする。
従来は共有 tmp の置き換え競合で並行 ack が FileNotFoundError になり、
ordinal 更新が last-writer-wins で失われていた。読み取り専用コマンド
（list / is-acked / check）は os.replace の原子性で足りるためロックしない。
ネットワーク呼び出し（latest_run）はロックの外で行う。
"""
import concurrent.futures
import contextlib
import fcntl
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

# 状態ディレクトリ（台帳・ack フラグ・lease・報告ファイルの置き場所）。
# 配置は環境ごとに違うため環境変数で受け取り、既定は中立な相対パスにする。
STATE_DIR = os.environ.get("WATCH_ACK_STATE_DIR", "./state")
# 台帳ファイル名と、ack フラグ／スレッド状態ファイルの接頭辞も、実配置の
# 名前を避けて環境変数で受け取り、既定は中立な名前にする。
LEDGER_NAME = os.environ.get("WATCH_ACK_LEDGER_NAME", "ledger.json")
ACK_FLAG_PREFIX = os.environ.get("WATCH_ACK_ACK_FLAG_PREFIX", "flag-")
THREAD_FILE_PREFIX = os.environ.get("WATCH_ACK_THREAD_FILE_PREFIX",
                                    "thread-")
LEDGER = os.path.join(STATE_DIR, LEDGER_NAME)
LOCK_PATH = LEDGER + ".lock"
# 配送記録ファイル名も同じ理由で環境変数で受け取り、既定は中立な名前にする。
DELIVERIES_NAME = os.environ.get("WATCH_ACK_DELIVERIES_NAME",
                                 "deliveries.jsonl")
DELIVERIES = os.path.join(STATE_DIR, DELIVERIES_NAME)
# 冪等鍵（run_keys）の保持数。派遣のたびに1つ増えるため、
# 古いものから落として台帳の肥大を防ぐ。
RUN_KEYS_KEEP = 20
# 状態照会に使うタスク CLI（委譲基盤への問い合わせコマンド）。
# 環境変数 WATCH_ACK_TASK_CLI で差し替える。呼び出し形は
# <cli> runs <tid> / runs-batch <tid...> /
# poll <tid>:<ordinal> ... / messages <tid> で、いずれも
# JSON を stdout へ返す前提。
TASK_CLI = os.environ.get("WATCH_ACK_TASK_CLI", "task-cli")
# フック定義の置き場所と、単一ディスパッチャ定義ファイルの名前（check 用）。
# 配置と名前はランタイム側の流儀で決まるため、環境変数で受け取る。
HOOK_DEFS_DIR = os.environ.get("WATCH_ACK_HOOK_DEFS_DIR",
                               "./hook-definitions")
DISPATCHER_DEF_NAME = os.environ.get("WATCH_ACK_DISPATCHER_DEF_NAME",
                                     "dispatcher.json")
# Fast Path 連携の設定。lease ファイル名の接頭辞と、生存確認でプロセスの
# コマンドラインに含まれるか照合する文字列は、相方（watch_wait.py）の
# 実装に合わせて環境変数で渡す。
FASTPATH_LEASE_PREFIX = os.environ.get("WATCH_ACK_FASTPATH_LEASE_PREFIX",
                                       "lease-")
FASTPATH_CMDLINE_MARKER = os.environ.get(
    "WATCH_ACK_FASTPATH_CMDLINE_MARKER", "watch_wait")
# 終端ステータスの集合は実行基盤側の終端ステータス定義と
# 一致させる。interrupted／rolled_back を欠くと、
# その状態で終わった run が due で永遠に未終端扱いになり、ack ゲートでも
# 正当な ack を拒否してしまう。"canceled" は表記揺れの受け皿として残す。
TERMINAL = ("completed", "failed", "cancelled", "canceled",
            "interrupted", "rolled_back")
TRIGGERS = ("hook_wake", "user_ask", "proactive_check")
DELIVERY_MODES = ("user_waiting", "pipeline_internal", "milestone_only")
REWAKE_SECS = 600
GIVE_UP_SECS = 6 * 3600
GHOST_SECS = 30 * 60
# wake ペイロードの肥大でフック出力が切り詰められると報告ごと失われるため、
# 同梱はこのバイト数まで。超過分はファイルへ逃がし先頭だけを同梱する。
REPORT_INLINE_LIMIT = 12 * 1024
REPORT_HEAD_BYTES = 1024
# バッチ取得の上限はサーバー側の仕様（1〜50件）。UUID 形式でない ID を
# 1件でも混ぜるとバッチ全体が 400 になるため、照会前に形式で振り分ける。
BATCH_SIZE = 50
UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}"
    r"-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def latest_run(tid):
    """(ordinal, run_count, status) of the thread's latest run, or Nones."""
    try:
        out = subprocess.run([TASK_CLI, "runs", tid],
                             capture_output=True, text=True, timeout=60).stdout
        d = json.loads(out[out.find("{"):])
        latest = d.get("latest") or {}
        return latest.get("ordinal"), d.get("run_count"), latest.get("status")
    except Exception:
        return None, None, None


def _cli_json(args, timeout):
    """タスク CLI の JSON 出力を dict で返す。失敗時は None。"""
    try:
        out = subprocess.run([TASK_CLI] + args,
                             capture_output=True, text=True,
                             timeout=timeout).stdout
        return json.loads(out[out.find("{"):])
    except Exception:
        return None


def fetch_all_runs(tids):
    """tid -> (ordinal, run_count, status) と、個別照会へ倒したか否か。

    バッチが失敗したチャンクだけ個別照会へ倒す。バッチ応答に現れ
    なかった ID は判定不能として None 埋めにし、終端ともゴースト
    とも扱わない。
    """
    results = {}
    fallback = False
    for i in range(0, len(tids), BATCH_SIZE):
        chunk = tids[i:i + BATCH_SIZE]
        d = _cli_json(["runs-batch"] + chunk, timeout=120)
        rows = d.get("threads") if isinstance(d, dict) else None
        if not isinstance(rows, list):
            fallback = True
            for tid in chunk:
                results[tid] = latest_run(tid)
            continue
        seen = set()
        for row in rows:
            latest = row.get("latest") or {}
            results[row["thread_id"]] = (latest.get("ordinal"),
                                         row.get("run_count"),
                                         latest.get("status"))
            seen.add(row["thread_id"])
        for tid in chunk:
            if tid not in seen:
                results[tid] = (None, None, None)
    return results, fallback


def fetch_poll(pairs, wait_secs):
    """タスク CLI の poll の応答 dict。失敗時は None。

    pairs は (thread_id, known_ordinal) の列。--last-report を付け、
    終端したスレッドには最終報告が付いて返る。
    """
    args = ["poll"] + [f"{tid}:{ordinal}" for tid, ordinal in pairs]
    args += ["--wait", str(wait_secs), "--last-report"]
    return _cli_json(args, timeout=wait_secs + 120)


def extract_last_report(messages):
    """最新 run に属する末尾の assistant 発言群を1つの文字列にする。

    run は user 発言から始まるため、末尾から遡って最初に user 発言へ
    ぶつかるまでの assistant 発言群が最新 run の発言群になる。
    """
    tail = []
    for m in reversed(messages):
        if m.get("role") != "assistant":
            if tail:
                break
            continue
        tail.append(m.get("text") or "")
    tail.reverse()
    return "\n\n".join(t for t in tail if t)


def fetch_last_report(tid):
    """スレッドの最終報告原文。取得できなければ None（同梱なしで wake する）。"""
    try:
        out = subprocess.run([TASK_CLI, "messages", tid],
                             capture_output=True, text=True, timeout=60).stdout
        d = json.loads(out[out.find("{"):])
        return extract_last_report(d.get("messages") or []) or None
    except Exception:
        return None


def attach_report(item, text, dry):
    """wake ペイロードへ最終報告を同梱する。dry ではファイルへ書き出さない。"""
    if text is None:
        return
    data = text.encode("utf-8")
    if len(data) <= REPORT_INLINE_LIMIT:
        item["last_report"] = text
        return
    item["last_report"] = data[:REPORT_HEAD_BYTES].decode("utf-8", "ignore")
    path = os.path.join(
        STATE_DIR, f"report-{item['thread_id']}-{item['ordinal']}.md")
    item["last_report_path"] = path
    if not dry:
        with open(path, "w") as fh:
            fh.write(text)


def attach_reports(out, dry):
    """wake 対象へ最終報告を同梱する。

    poll 経由の対象は _report_text に本文が入っている場合がある
    （final_report が単一発言で完結したもの）。それ以外は従来どおり
    messages から末尾群を抽出する。
    """
    need = [item for item in out if "_report_text" not in item]
    fetched = {}
    if need:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            texts = list(pool.map(
                lambda item: fetch_last_report(item["thread_id"]), need))
        fetched = {item["thread_id"]: text
                   for item, text in zip(need, texts)}
    for item in out:
        text = item.pop("_report_text", None)
        if text is None:
            text = fetched.get(item["thread_id"])
        attach_report(item, text, dry)


def fastpath_lease(tid):
    """Fast Path (watch_wait.py) の lease が生きていればその dict。

    生存条件 (Fast Path との協調ルール):
    - state == "waiting": /proc/<pid>/cmdline に watch_wait と tid が
      実在し、heartbeat_at が 90 秒以内
    - state == "handed_off": now < grace_until (窓口の ack 待ち猶予窓)
    lease の欠損・破損・失効はいずれも None を返し、due は通常どおり
    wake する (fail-closed)。lease は使い捨てヒントで、正本は台帳。
    """
    path = os.path.join(STATE_DIR, f"{FASTPATH_LEASE_PREFIX}{tid}.json")
    try:
        with open(path, encoding="utf-8") as fh:
            lease = json.load(fh)
    except Exception:
        return None
    if not isinstance(lease, dict):
        return None
    now = datetime.now(timezone.utc)
    state = lease.get("state")
    if state == "waiting":
        pid = lease.get("pid")
        hb = parse_iso(lease.get("heartbeat_at") or "")
        if not isinstance(pid, int) or hb is None:
            return None
        if (now - hb).total_seconds() > 90:
            return None
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as fh:
                cmd = fh.read().decode("utf-8", "ignore")
        except Exception:
            return None
        if FASTPATH_CMDLINE_MARKER not in cmd or tid not in cmd:
            return None
        return lease
    if state == "handed_off":
        gu = parse_iso(lease.get("grace_until") or "")
        if gu is not None and now < gu:
            return lease
    return None


def load():
    if os.path.exists(LEDGER):
        return json.load(open(LEDGER))
    return {"entries": []}


def save(d):
    os.makedirs(STATE_DIR, exist_ok=True)
    # プロセス固有 tmp: 共有 tmp だと並行実行時に置き換え競合で
    # FileNotFoundError になる（flock 化とセット）。
    tmp = f"{LEDGER}.tmp.{os.getpid()}"
    try:
        with open(tmp, "w") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, LEDGER)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


@contextlib.contextmanager
def ledger_lock():
    """台帳の read-modify-write を直列化する排他ロック。"""
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(LOCK_PATH, "a+") as lock_fh:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)


def now():
    return datetime.now(timezone.utc).isoformat()


def parse_iso(s):
    if s is None:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def cmd_register(tid, label, cohort=None, expected_n=None,
                 origin="main", delivery_mode="user_waiting", run_key=None):
    with ledger_lock():
        d = load()
        entry = next((e for e in d["entries"] if e["thread_id"] == tid), None)
        # 冪等: 同じ派遣の再登録（自動登録と手動登録の重なり、再実行）が
        # ack 済み・wake 済みの状態を巻き戻すと、同じ完了がもう一度
        # wake される。掃除より前に判定し、何も触れずに返す。
        if (run_key is not None and entry is not None
                and run_key in (entry.get("run_keys") or [])):
            print(f"already registered {tid} (run-key {run_key})")
            return 0
        # 事故対策: 再登録時に前 run の ack ファイルと状態ファイルが
        # 残っていると、監視スクリプトが冒頭の ack チェックで「引退」と誤判定し、
        # 新しい run の完了が永久に届かなくなる（実害）。従来は
        # 手順として手で消していたが、register 自身が機械的に掃除する形に変えた。
        removed = []
        for stale in (os.path.join(STATE_DIR, f"{ACK_FLAG_PREFIX}{tid}"),
                      os.path.join(STATE_DIR,
                                    f"{THREAD_FILE_PREFIX}{tid}.json")):
            if os.path.exists(stale):
                os.remove(stale)
                removed.append(os.path.basename(stale))
        if entry is None:
            entry = {"thread_id": tid, "label": label,
                     "registered_at": now(), "acked_at": None,
                     "origin": origin, "delivery_mode": delivery_mode}
            if cohort is not None:
                entry["cohort_id"] = cohort
                if expected_n is not None:
                    entry["expected_n"] = expected_n
            d["entries"].append(entry)
        else:
            # 前 run で ack 済みの台帳が残っていると is-acked が誤判定するため、
            # 再登録では ack 状態もリセットする。ディスパッチャの再 wake 状態も
            # 前 run のものなので合わせて消す。
            entry["label"] = label
            entry["registered_at"] = now()
            entry["acked_at"] = None
            entry["origin"] = origin
            entry["delivery_mode"] = delivery_mode
            # cohort は明示されたときだけ差し替える。再登録のたびに消すと、
            # 束の途中で1本だけ登録し直したときに合流の残件数が壊れる。
            if cohort is not None:
                entry["cohort_id"] = cohort
                if expected_n is not None:
                    entry["expected_n"] = expected_n
            for key in ("acked_ordinal", "acked_run_count", "ack_trigger",
                        "dispatcher_ordinal", "dispatcher_first_complete_at",
                        "dispatcher_last_wake_at", "dispatcher_given_up",
                        "continued_excluded_at", "continued_excluded_reason",
                        "ghost", "ghost_detected_at"):
                entry.pop(key, None)
        if run_key is not None:
            keys = [k for k in (entry.get("run_keys") or []) if k != run_key]
            entry["run_keys"] = (keys + [run_key])[-RUN_KEYS_KEEP:]
        save(d)
    note = f" (removed stale: {', '.join(removed)})" if removed else ""
    print(f"registered {tid}{note}")
    return 0


def cmd_ack(tid, ordinal=None, run_count=None, trigger="proactive_check",
            force=False):
    # 検証ゲート: ack は「既読フラグ」でなく、
    # 最新 run が終端であることの確認を通って初めて記録する。稼働中の run を
    # 誤って ack すると完了報告が永久に届かなくなるため、状態を確認できない
    # 場合も安全側に倒して拒否する（--force が非常口）。
    # latest_run はネットワーク呼び出しなのでロックの外で先に取る。
    # ordinal／run-count が渡されていても状態確認の照会は行う
    # （照会を省く最適化より誤 ack 防止を優先）。渡された値は記録値として
    # 優先し、照会値はゲート判定と記録値の補完に使う。
    q_ordinal, q_run_count, status = latest_run(tid)
    if not force and status not in TERMINAL:
        if status is None:
            reason = "最新 run の状態を確認できない"
        else:
            reason = f"最新 run の状態が {status} で終端ではない"
        print(f"ack refused {tid}: {reason}（強制する場合は --force）",
              file=sys.stderr)
        return 1
    if ordinal is None:
        ordinal = q_ordinal
    if run_count is None:
        run_count = q_run_count
    with ledger_lock():
        d = load()
        for e in d["entries"]:
            if e["thread_id"] == tid:
                e["acked_at"] = now()
                e["ack_trigger"] = trigger
                # 新しい ack は sweep の continued 照合対象に戻す。
                e.pop("continued_excluded_at", None)
                e.pop("continued_excluded_reason", None)
                if ordinal is not None:
                    # 再 ack で前進するのが本来の使い方（継続 run の処理）。
                    # 古いペイロードの ack が遅れて届いても後退させないよう
                    # 単調に保つ。
                    prev = e.get("acked_ordinal")
                    if prev is None or ordinal >= prev:
                        e["acked_ordinal"] = ordinal
                        if run_count is not None:
                            e["acked_run_count"] = run_count
        save(d)
        open(os.path.join(STATE_DIR, f"{ACK_FLAG_PREFIX}{tid}"), "w").write(now())
    print(f"acked {tid} (ordinal {ordinal})")
    return 0


def delivery_fields(e):
    """due アイテムへ同梱する届き先情報。

    台帳に値が無い旧エントリは register の既定（origin=main、
    delivery_mode=user_waiting）として出す。wake された側はこの2値で
    配送先と通知の要否を判断する。
    """
    return {"origin": e.get("origin") or "main",
            "delivery_mode": e.get("delivery_mode") or "user_waiting"}


def classify(snapshot, fetched, now_dt, dry):
    """取得済みの状態から wake 対象を組み立てる。

    (out, updates, ghost_detected) を返す。out の要素には最終報告は
    まだ同梱しない（呼び出し側が attach_reports で付ける）。updates は
    thread_id -> (snapshot の registered_at, {field: value}) で、ロック外の
    計算中に再登録されたエントリへ旧 run 向けの状態を書き戻さないための
    照合キー付き。
    """
    out = []
    ghost_detected = []
    updates = {}
    for e in snapshot:
        tid = e["thread_id"]
        ordinal, run_count, status = fetched.get(tid, (None, None, None))
        if e.get("acked_at") or e.get("_ack_file"):
            # ack 済みは、acked_ordinal より新しい終端 run（継続 run）だけが
            # due の対象。acked_ordinal の無い旧形式 ack は、どの run まで
            # 処理済みか読み取り側では判別できないため安全側で対象外の
            # ままにする。
            acked_ord = e.get("acked_ordinal")
            if (acked_ord is None or ordinal is None or run_count == 0
                    or ordinal <= acked_ord or status not in TERMINAL):
                continue
        if run_count == 0:
            # run が実在しないスレッドは終端判定のしようがなく、放置すると
            # 毎分の照会が空回りし続ける。登録から30分経っても run が無い
            # ものはゴーストとして照会対象から外し、1回だけ通知する。
            reg = parse_iso(e.get("registered_at"))
            if (reg is not None
                    and (now_dt - reg).total_seconds() >= GHOST_SECS
                    and not dry):
                updates[tid] = (e.get("registered_at"),
                                {"ghost": True,
                                 "ghost_detected_at": now_dt.isoformat()})
                ghost_detected.append(
                    {"thread_id": tid, "label": e["label"],
                     "registered_at": e.get("registered_at")})
            continue
        if status not in TERMINAL:
            continue  # 稼働中、または取得失敗（判定不能は wake しない）
        upd = {}
        if e.get("dispatcher_ordinal") != ordinal:
            # 新しい run の完了。検知状態をリセットする。
            upd = {"dispatcher_ordinal": ordinal,
                   "dispatcher_first_complete_at": now_dt.isoformat(),
                   "dispatcher_last_wake_at": None,
                   "dispatcher_given_up": False}
            first = now_dt
            last = None
            given_up = False
        else:
            first = parse_iso(e.get("dispatcher_first_complete_at")) or now_dt
            if e.get("dispatcher_first_complete_at") is None:
                upd["dispatcher_first_complete_at"] = first.isoformat()
            last = parse_iso(e.get("dispatcher_last_wake_at"))
            given_up = bool(e.get("dispatcher_given_up"))
        if given_up:
            if upd:
                updates[tid] = (e.get("registered_at"), upd)
            continue
        overdue_secs = (now_dt - first).total_seconds()
        if overdue_secs > GIVE_UP_SECS:
            upd["dispatcher_given_up"] = True
            updates[tid] = (e.get("registered_at"), upd)
            out.append({"thread_id": tid, "label": e["label"],
                        "status": status, "ordinal": ordinal, "final": True,
                        **delivery_fields(e)})
            continue
        if last is None or (now_dt - last).total_seconds() >= REWAKE_SECS:
            if not dry:
                upd["dispatcher_last_wake_at"] = now_dt.isoformat()
            out.append({"thread_id": tid, "label": e["label"],
                        "status": status, "ordinal": ordinal,
                        **delivery_fields(e)})
        if upd:
            updates[tid] = (e.get("registered_at"), upd)
    return out, updates, ghost_detected


def apply_updates(updates, dry):
    if not updates or dry:
        return
    with ledger_lock():
        d = load()
        for e in d["entries"]:
            item = updates.get(e["thread_id"])
            if item is None:
                continue
            snap_registered_at, upd = item
            if not upd or e.get("registered_at") != snap_registered_at:
                continue
            if e.get("acked_at"):
                # ack 済みへ書き戻せるのは、ack 済み ordinal より新しい
                # run（継続 run）のディスパッチャ状態だけ。再 wake 時刻
                # だけの更新（dispatcher_ordinal を含まない）は、台帳側の
                # dispatcher_ordinal が対象 ordinal を示す場合に限る。
                # 照合の途中で窓口が同じ run を ack した場合も、対象
                # ordinal <= acked_ordinal になるため書き戻しは止まる。
                eff_ord = upd.get("dispatcher_ordinal",
                                  e.get("dispatcher_ordinal"))
                acked_ord = e.get("acked_ordinal")
                if (eff_ord is None or acked_ord is None
                        or eff_ord <= acked_ord):
                    continue
            e.update(upd)
        save(d)


def cmd_due(dry, wait_secs=0):
    """未 ack エントリと ack 済みの継続 run を一括確認し、wake 対象を出す。

    判定は従来の個別監視フックと同じ形:
    終端状態を検知したら wake、ack まで10分間隔で再 wake、検知から
    6時間を過ぎたら final を1回出して引退（台帳に given_up を記録。
    未 ack のまま残る分は別の棚卸しジョブが保険として拾う）。
    継続 run で ordinal が進んだら検知状態をリセットして改めて wake する。
    ack 済みエントリも、acked_ordinal より新しい終端 run（継続 run）は
    due に入れる（以前は棚卸し側が拾うまで遅れた）。
    ただし ack 済みで acked_ordinal が無い旧形式エントリと、
    continued_excluded 付きエントリ（sweep が継続見込みなしと印を
    付けたもの）は照会対象から外す。ack ファイルの存在はスナップ
    ショット写しへ _ack_file として注記し、acked_at と同じ ack 済み
    シグナルとして扱う。

    各アイテムには届き先情報（origin／delivery_mode、台帳に無い旧
    エントリは既定値）を同梱する。配送の判断は wake
    された側が行う。

    wait_secs > 0 のロングポールモードでは、バッチ時点で未終端だった
    もののうち、現 ordinal についてまだ wake していないものだけを
    poll で待つ。終端 run は known_ordinal が一致しても即時に changed
    として返る仕様のため、現 ordinal を wake 済みのものを poll に
    入れると即時応答の繰り返しで wake が連打される。wake 済みのもの
    は従来どおりバッチ照会＋再 wake 規則（600秒）の対象に留める。
    """
    with ledger_lock():
        raw_entries = load()["entries"]
        # コホート（並走の束）の合流状況。ゴースト等の照会除外分も束の
        # 員数には含めるため、フィルタ前の全エントリから数える。
        cohort_summary = {}
        for e in raw_entries:
            cid = e.get("cohort_id")
            if not cid:
                continue
            c = cohort_summary.setdefault(
                cid, {"total": 0, "acked": 0,
                      "expected_n": e.get("expected_n")})
            c["total"] += 1
            if e.get("acked_at"):
                c["acked"] += 1
        for c in cohort_summary.values():
            c["remaining"] = c["total"] - c["acked"]
        snapshot = []
        for e in raw_entries:
            if e.get("ghost"):
                continue
            if e.get("acked_at") and e.get("continued_excluded_at"):
                continue
            entry = dict(e)
            if os.path.exists(os.path.join(STATE_DIR,
                                           f"{ACK_FLAG_PREFIX}{e['thread_id']}")):
                entry["_ack_file"] = True
            snapshot.append(entry)
    now_dt = datetime.now(timezone.utc)
    # UUID 形式でない ID はバッチ／ポールに送れない（全体が 400 になる）
    # ため照会対象から外し、個別照会でも処理しない。出所不明の形式が
    # 台帳に混ざっている事実自体は skipped_non_uuid で見えるようにする。
    uuid_entries = [e for e in snapshot if UUID_RE.match(e["thread_id"])]
    skipped = [e["thread_id"] for e in snapshot
               if not UUID_RE.match(e["thread_id"])]
    # Fast Path の lease が生きているスレッドは due から外す
    # （Fast Path との協調）。バッチ照会と poll 送信リストの両方から外れるため、この
    # フィルタ一箇所で足りる。lease が失効すれば次回から通常 wake。
    fastpath_excluded = []
    kept_entries = []
    for e in uuid_entries:
        if fastpath_lease(e["thread_id"]):
            fastpath_excluded.append(e["thread_id"])
        else:
            kept_entries.append(e)
    uuid_entries = kept_entries
    fetched, fallback = fetch_all_runs([e["thread_id"] for e in uuid_entries])
    out, updates, ghost_detected = classify(uuid_entries, fetched, now_dt, dry)
    poll_fallback = False
    if wait_secs > 0 and uuid_entries:
        decided = {item["thread_id"] for item in out}
        ghosted = {g["thread_id"] for g in ghost_detected}
        pending = []
        for e in uuid_entries:
            tid = e["thread_id"]
            if tid in decided or tid in ghosted:
                continue
            _ordinal, _rc, status = fetched.get(tid, (None, None, None))
            if status in TERMINAL:
                continue  # バッチ時点で終端のものは classify が処理済み
            known = _ordinal if _ordinal is not None \
                else (e.get("dispatcher_ordinal") or 0)
            if e.get("acked_at") or e.get("_ack_file"):
                # ack 済みは、acked_ordinal より新しい run（継続 run）が
                # 稼働中のときだけ poll で待つ。処理済み ordinal の run は
                # 待つ意味がない。
                acked_ord = e.get("acked_ordinal")
                if acked_ord is None or known <= acked_ord:
                    continue
            if (e.get("dispatcher_ordinal") == known
                    and (e.get("dispatcher_last_wake_at")
                         or e.get("dispatcher_given_up"))):
                # 現 ordinal は wake 済み。poll に入れると終端 run の
                # 即時応答で wake が連打されるため、再 wake 規則（600秒、
                # バッチ側）に留める。wake 記録は ordinal 単位で見る:
                # 前 ordinal の wake 時刻は新しい run の未 wake 判定に
                # 使わない。
                continue
            pending.append((e, known))
        if pending:
            resp = fetch_poll([(e["thread_id"], k) for e, k in pending],
                              wait_secs)
            if resp is None:
                # poll が使えなくてもバッチ時点の状態で判定は済んでいる。
                # 監視を止めず、倒した事実だけを出力に残す。
                poll_fallback = True
            else:
                by_tid = {e["thread_id"]: e for e, _k in pending}
                for row in resp.get("changed") or []:
                    e = by_tid.get(row.get("thread_id"))
                    if e is None:
                        continue
                    latest = row.get("latest") or {}
                    if latest.get("status") not in TERMINAL:
                        continue  # ordinal が進んだだけの変化は wake しない
                    ordinal = latest.get("ordinal")
                    upd = {"dispatcher_ordinal": ordinal,
                           "dispatcher_first_complete_at": now_dt.isoformat(),
                           "dispatcher_given_up": False}
                    if not dry:
                        upd["dispatcher_last_wake_at"] = now_dt.isoformat()
                    updates[e["thread_id"]] = (e.get("registered_at"), upd)
                    item = {"thread_id": e["thread_id"], "label": e["label"],
                            "status": latest.get("status"),
                            "ordinal": ordinal,
                            **delivery_fields(e)}
                    fr = row.get("final_report")
                    if (fr and fr.get("assistant_count") == 1
                            and fr.get("text")):
                        # 単一発言で完結した報告は poll 応答の本文で足りる。
                        # 分割された報告（assistant_count > 1）は末尾だけに
                        # なるため、従来の messages 抽出で全文を取る。
                        item["_report_text"] = fr["text"]
                    out.append(item)
    apply_updates(updates, dry)
    if out:
        # wake された側が messages を取り直す往復と、最終報告の数倍の
        # 文脈読み込みを消すため、終端した報告原文をここで同梱する。
        attach_reports(out, dry)
    result = {"due": out}
    if cohort_summary:
        result["cohorts"] = cohort_summary
    if ghost_detected:
        result["ghost_detected"] = ghost_detected
    if skipped:
        result["skipped_non_uuid"] = skipped
    if fastpath_excluded:
        result["fastpath_excluded"] = fastpath_excluded
    if fallback:
        result["query_fallback"] = "individual"
    if poll_fallback:
        result["poll_fallback"] = "batch_snapshot"
    print(json.dumps(result, ensure_ascii=False))
    return 0


USAGE = ("usage: watch_ack.py register <thread_id> <label> "
         "[--cohort <cid>] [--expected-n <N>] [--origin <id>] "
         "[--delivery-mode <mode>] | "
         "ack <thread_id> [--ordinal N --run-count M] [--trigger <t>] "
         "[--force] | "
         "is-acked <thread_id> | list | check <thread_id> | "
         "due [--dry-run] [--wait N]")


def parse_opts(args, value_flags, bool_flags=()):
    """任意引数を {flag: value} にする。不明な引数や値不足は None。"""
    opts = {}
    i = 0
    while i < len(args):
        a = args[i]
        if a in bool_flags:
            opts[a] = True
            i += 1
        elif a in value_flags:
            if i + 1 >= len(args):
                return None
            opts[a] = args[i + 1]
            i += 2
        else:
            return None
    return opts


def _int_opt(opts, flag):
    """opts の値を int 化する。(value, ok) を返し、未指定は (None, True)。"""
    if flag not in opts:
        return None, True
    try:
        return int(opts[flag]), True
    except ValueError:
        return None, False


def main():
    if len(sys.argv) < 2:
        print(USAGE, file=sys.stderr)
        return 2
    cmd = sys.argv[1]
    if cmd == "register":
        if len(sys.argv) < 4:
            print(USAGE, file=sys.stderr)
            return 2
        opts = parse_opts(sys.argv[4:], ("--cohort", "--expected-n",
                                         "--origin", "--delivery-mode",
                                         "--run-key"))
        expected_n, ok = _int_opt(opts or {}, "--expected-n")
        if (opts is None or not ok
                or (expected_n is not None and expected_n < 1)
                or opts.get("--delivery-mode", "user_waiting")
                not in DELIVERY_MODES):
            print(USAGE, file=sys.stderr)
            return 2
        return cmd_register(sys.argv[2], sys.argv[3],
                            cohort=opts.get("--cohort"),
                            expected_n=expected_n,
                            origin=opts.get("--origin", "main"),
                            delivery_mode=opts.get("--delivery-mode",
                                                   "user_waiting"),
                            run_key=opts.get("--run-key"))
    if cmd == "ack":
        if len(sys.argv) < 3:
            print(USAGE, file=sys.stderr)
            return 2
        opts = parse_opts(sys.argv[3:], ("--ordinal", "--run-count",
                                         "--trigger"),
                          ("--force",))
        ordinal, ok1 = _int_opt(opts or {}, "--ordinal")
        run_count, ok2 = _int_opt(opts or {}, "--run-count")
        trigger = (opts or {}).get("--trigger", "proactive_check")
        if opts is None or not ok1 or not ok2 or trigger not in TRIGGERS:
            print(USAGE, file=sys.stderr)
            return 2
        return cmd_ack(sys.argv[2], ordinal, run_count, trigger,
                       "--force" in opts)
    if cmd == "due":
        args = sys.argv[2:]
        wait_secs = 0
        if "--wait" in args:
            i = args.index("--wait")
            if i + 1 >= len(args):
                print(USAGE, file=sys.stderr)
                return 2
            try:
                wait_secs = int(args[i + 1])
            except ValueError:
                print(USAGE, file=sys.stderr)
                return 2
        return cmd_due("--dry-run" in args, wait_secs)
    d = load()
    if cmd == "check":
        tid = sys.argv[2]
        problems = []
        entry = next((e for e in d["entries"] if e["thread_id"] == tid), None)
        if entry is None:
            problems.append("台帳に登録がない（register が必要）")
        elif entry["acked_at"]:
            problems.append("台帳が ack 済みのまま（再登録でリセットが必要）")
        else:
            print(f"台帳: 登録済み・未 ack（{entry['label']}）")
        ack_path = os.path.join(STATE_DIR, f"{ACK_FLAG_PREFIX}{tid}")
        if os.path.exists(ack_path):
            problems.append("ack ファイルが残っている（次回ポーリングで retiring になる）")
        else:
            print("ack ファイル: なし")
        defs_dir = HOOK_DEFS_DIR
        found = []
        if os.path.isdir(defs_dir):
            for name in sorted(os.listdir(defs_dir)):
                if not name.endswith(".json"):
                    continue
                try:
                    raw = open(os.path.join(defs_dir, name)).read()
                except Exception:
                    continue
                if tid in raw:
                    try:
                        dj = json.loads(raw)
                    except Exception:
                        dj = {}
                    found.append((name, dj.get("enabled")))
        # 単一ディスパッチャが台帳の未 ack
        # エントリを一括で見るため、個別フックが無い／disabled でも
        # ディスパッチャが enabled なら監視は有効。
        disp_path = os.path.join(defs_dir, DISPATCHER_DEF_NAME)
        disp_enabled = False
        if os.path.exists(disp_path):
            try:
                disp_enabled = bool(json.load(open(disp_path)).get("enabled"))
            except Exception:
                disp_enabled = False
        if any(en for _, en in found):
            names = ", ".join(n for n, en in found if en)
            print(f"フック定義: enabled（{names}）")
        elif disp_enabled:
            print("フック定義: 個別フックなし／disabled"
                  "（単一ディスパッチャが台帳を一括監視）")
        elif not found:
            problems.append("このスレッドを監視するフック定義が見つからず、"
                            "単一ディスパッチャも無いか disabled")
        else:
            problems.append("フック定義はあるが全て disabled で、"
                            "単一ディスパッチャも無いか disabled"
                            "（ランタイム側の有効化操作が必要）")
        ordinal, _rc, status = latest_run(tid)
        if ordinal is not None:
            print(f"最新 run: #{ordinal} {status}")
        for p in problems:
            print(f"NG: {p}")
        if problems:
            return 1
        print("check OK: 監視は有効（retiring の原因なし）")
    elif cmd == "is-acked":
        tid = sys.argv[2]
        acked = os.path.exists(os.path.join(STATE_DIR, f"{ACK_FLAG_PREFIX}{tid}")) or \
            any(e["thread_id"] == tid and e["acked_at"] for e in d["entries"])
        return 0 if acked else 1
    elif cmd == "list":
        for e in d["entries"]:
            print(("ACKED " if e["acked_at"] else "OPEN  "),
                  e["thread_id"], e["label"])
    else:
        print("unknown command", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
