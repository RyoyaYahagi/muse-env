#!/usr/bin/env python3
"""usage_pace.py — エージェント使用量のペース計算。

使用量 CLI が返す生の使用率（％）とリセット時刻から、運用ルールの
モデル割り当てで使う物差し「残り％をリセットまでの日数で割った
1日あたりのペース」を機械的に計算する。窓口が毎回手計算していた
工程を機械化したもの。

使い方:
  usage_pace.py [--large]   Claude の週間ペースを計算し、実装の既定側
                            （Claude／セカンダリプロバイダ）を示す。Antigravity の
                            使用率は参考表示のみで判定には使わない。
                            --large は大タスク用で、5h 枠ゲートの閾値を
                            下げる（後述）。

判定の仕様:
- Claude のペースは Opus 予約バッファを引いた実装用有効残量 eff_remain で
  計算する（設計・最終確認・判断は Claude 固定でセカンダリ側に逃がせないため）。
  reserve = min(remain, max(20.0, 4.0 * days))、eff_remain = remain - reserve。
  eff_remain <= 0 なら実装はセカンダリプロバイダを推奨する。
- 5h 枠ハードゲート: Claude 5h 使用率が 75% 以上（--large 時は 60% 以上）
  かつ 5h リセットまで 30 分超なら、週間ペースに関わらずセカンダリプロバイダ
  を推奨。
- ペースの分母 days には 0.5 日の下限を置く（リセット直前の発散防止）。
- Antigravity は利用者から指示がある場合のみ使う（枠がすぐなくなる
  ため）。ペース超過時の自動受け皿はセカンダリプロバイダに一本化し、
  Antigravity は判定に使わない（使用率の表示のみ）。
- 使用量データの fetched_at_ms が 30 分超古いプロバイダの行には
  WARN: cached usage stale を併記する。

注意:
- Antigravity の一部プロバイダ枠は「指示があるまで消費しない」ため
  対象外（表示もしない）。
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

# 使用量を取得する CLI の実行パス（環境変数で差し替え可能）。
USAGE_CLI = os.environ.get("USAGE_PACE_CLI", "usage-cli")

DAYS_FLOOR = 0.5            # ペース分母の下限（日）。リセット直前の発散防止
STALE_MS = 30 * 60 * 1000   # 鮮度警告の閾値（30分）
FIVE_GATE_NORMAL = 75.0     # 5h 枠ハードゲートの閾値（通常タスク）
FIVE_GATE_LARGE = 60.0      # 5h 枠ハードゲートの閾値（--large 時）
FIVE_GATE_MIN_MINUTES = 30  # ゲートは 5h リセットまで30分超のときだけ発動

GEMINI_NAME = "Antigravity (Gemini系)"
SECONDARY_NAME = "セカンダリプロバイダ"


def parse_ts(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def is_stale(block, now):
    fetched = (block or {}).get("fetched_at_ms")
    if not fetched:
        return False
    return now.timestamp() * 1000 - float(fetched) > STALE_MS


def pace_line(name, block, now, reserve=None):
    """(表示行, 週間ペース%/日 or None, 情報 dict)。

    reserve が渡された場合（Claude のみ）、ペースは残量から reserve を
    引いた実装用有効残量で計算し、その旨を表示行に含める。
    """
    if not block:
        return f"{name}: 取得できず", None, {}
    weekly = block.get("weekly") or {}
    used = weekly.get("used_percent")
    reset = parse_ts(weekly.get("resets_at"))
    if used is None or reset is None:
        return f"{name}: 週間データ不完全（used={used}, resets_at={weekly.get('resets_at')}）", None, {}
    remain = 100.0 - float(used)
    days = max((reset - now).total_seconds() / 86400.0, DAYS_FLOOR)
    eff_remain = remain if reserve is None else remain - reserve
    pace = eff_remain / days
    five = block.get("5h") or {}
    five_txt = ""
    if five.get("used_percent") is not None:
        five_txt = f"、5h枠は使用{five['used_percent']}%"
    reserve_txt = ""
    if reserve is not None:
        reserve_txt = f"（Opus予約{reserve:.1f}%を引いた実装用残り{eff_remain:.1f}%で計算）"
    stale_txt = " WARN: cached usage stale" if is_stale(block, now) else ""
    line = (f"{name}: 週間 使用{used}%・残り{remain:.1f}%、リセットまで{days:.1f}日"
            f" → ペース {pace:.1f}%/日{reserve_txt}{five_txt}{stale_txt}")
    info = {
        "used": float(used),
        "remain": remain,
        "days": days,
        "eff_remain": eff_remain,
        "pace": pace,
        "five_used": five.get("used_percent"),
        "five_reset": parse_ts(five.get("resets_at")),
    }
    return line, pace, info


def five_gate_reason(claude_info, now, large):
    """5h 枠ハードゲートが発動すれば理由文字列、しなければ None。"""
    five_used = claude_info.get("five_used")
    five_reset = claude_info.get("five_reset")
    if five_used is None or five_reset is None:
        return None
    threshold = FIVE_GATE_LARGE if large else FIVE_GATE_NORMAL
    minutes = (five_reset - now).total_seconds() / 60.0
    if float(five_used) >= threshold and minutes > FIVE_GATE_MIN_MINUTES:
        return (f"Claude 5h枠ゲート発動（使用{five_used}%・リセットまで{minutes:.0f}分、"
                f"閾値{threshold:.0f}%）")
    return None


def evaluate(d, now, large=False):
    """使用量 dict から表示行のリストを作る（テスト可能な純粋関数）。

    Antigravity は利用者から指示がある場合のみ使うため判定には
    使わず、使用率の表示行だけを出す。判定がセカンダリプロバイダに
    倒れる条件は、Claude の実装用残量が Opus 予約で尽きた場合と
    5h 枠ゲート発動の場合だけ。
    """
    # Claude の Opus 予約は days（下限適用後）に依存するため先に残量・日数を出す
    claude_block = d.get("claude_code")
    reserve = None
    if claude_block:
        weekly = claude_block.get("weekly") or {}
        c_used = weekly.get("used_percent")
        c_reset = parse_ts(weekly.get("resets_at"))
        if c_used is not None and c_reset is not None:
            c_remain = 100.0 - float(c_used)
            c_days = max((c_reset - now).total_seconds() / 86400.0, DAYS_FLOOR)
            reserve = min(c_remain, max(20.0, 4.0 * c_days))

    lines = []
    infos = {}
    for key, name, res in (("claude_code", "Claude", reserve),
                           ("antigravity", GEMINI_NAME, None)):
        line, pace, info = pace_line(name, d.get(key), now, reserve=res)
        lines.append(line)
        infos[name] = info

    claude = infos["Claude"]
    if not claude:
        lines.append("判定: Claude のペースが取れなかったため判定できず")
        return lines

    side = None
    reason = None
    if claude["eff_remain"] <= 0:
        side = SECONDARY_NAME
        reason = "Claude の実装用残量が Opus 予約で尽きているため"
    else:
        gate = five_gate_reason(claude, now, large)
        if gate:
            side = SECONDARY_NAME
            reason = gate
    if side is None:
        lines.append(f"判定: 実装の既定側は Claude（ペース {claude['pace']:.1f}%/日）")
    else:
        lines.append(f"判定: 実装の既定側は {side}（{reason}）")
        lines.append("注記: Antigravity は利用者から指示がある場合のみ使うため、"
                     "自動の受け皿にはしない")
    return lines


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    large = "--large" in argv
    try:
        out = subprocess.run([USAGE_CLI, "usage"],
                             capture_output=True, text=True, timeout=120).stdout
        d = json.loads(out[out.find("{"):])
    except Exception as e:
        print(f"使用量の取得に失敗: {e}")
        return 1
    now = datetime.now(timezone.utc)
    for line in evaluate(d, now, large=large):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
