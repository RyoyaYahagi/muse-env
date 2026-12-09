#!/usr/bin/env python3
"""Optimization-state guard (deterministic, warn-only).

Keeps an agent environment (always-loaded instruction files,
automations, memory files) from silently rebounding after a
cleanup pass. No hard blocks, no auto-deletion: detection and
candidate listing only.

Everything site-specific is supplied through a JSON config file
(pointed to by the OPT_GUARD_CONFIG environment variable); this
script carries no site values of its own. Without a config it
reports that fact as a problem instead of guessing defaults.

Config schema (all sizes in bytes):
{
  "home": "<base dir for relative paths>",
  "size_targets": [
    {"label": "<name>", "path": "<relative path>",
     "warn": <bytes>, "action": <bytes>,
     "growth_warn": <bytes or null>,
     "ratchet": <true for the memory-style target, else false>}
  ],
  "ratchet_start": <bytes, initial ceiling for the ratchet target>,
  "ratchet_action_margin": <bytes>,
  "count_warn": <int>, "count_action": <int>,
  "automations": {
    "definitions_dir": "<relative dir>",
    "definition_suffix": "<e.g. .json>",
    "scripts_dir": "<relative dir>",
    "script_suffix": "<e.g. .sh>",
    "logs_dir": "<relative dir>",
    "log_suffix": "<e.g. .log>"
  },
  "ledger_path": "<relative path of the TTL ledger JSON>",
  "state_path": "<relative path of this guard's state JSON>",
  "log_format": {
    "timestamp_field": "<field holding epoch ms>",
    "outcome_field": "<field holding the outcome value>",
    "wake_value": "<outcome value meaning 'fired'>",
    "skip_field": "<boolean field marking test runs>",
    "enabled_field": "<boolean field in a definition>"
  },
  "marker": {"target_label": "<label in size_targets>",
             "word": "<marker word counted in that file>"},
  "item_limit": {"target_label": "<label in size_targets>",
                 "bytes": <max bytes per bullet item>},
  "deprecated_words": [
    {"label": "<display name>", "pattern": "<regex>",
     "mask": ["<regex>", ...]}
  ]
}
"marker" is optional; when present, the weekly/monthly reports
include the ratio of bullet lines containing the marker word
(a proxy for how much of the file is free-form reminders rather
than mechanical rules).

"item_limit" is optional; when present, check/weekly also scan
the named target file for bullet items over the per-item byte
limit (a proxy for entries that accrete history instead of
holding current state plus a pointer to the canonical record).

"deprecated_words" is optional and applies to the item_limit
target; when present, check/weekly scan that file for residue
of terms whose premise is gone (retired providers, routes,
practices). A mention that still reads as a current rule is a
stale-premise candidate; a one-line tombstone fact is
legitimate, so hits are warn-only. Each entry's "mask" regexes
run before its own pattern, so a short token is not
double-counted inside a longer listed token.

TTL ledger (separate JSON file):
  entries: {id, kind: hook|cron|rule, permanent: true}
        or {id, kind, expires: "YYYY-MM-DD", created: "YYYY-MM-DD"}
  plus llm_gate: "script-first" | "llm-essential: <reason>"
  Every automation is registered at creation time: standing ones
  as permanent, one-shot / provisional ones with an expiry.
  New entries must also record llm_gate: judge by a deterministic
  script first and wake the LLM only on diff/anomaly
  ("script-first"), or record why the LLM itself is the work
  ("llm-essential: <reason>"). Enforced for entries created
  on/after the date in OPT_GUARD_GATE_FROM (all entries when
  unset).

State file: daily size snapshots (for weekly pure growth) and
the ratchet ceiling for the ratchet target (starts at
ratchet_start and only ever moves down, following reductions).

Threshold guidance lives in the companion design note; as a rule
of thumb, warn/action lines are derived from the post-cleanup
baseline of each site, and the ratchet target gets no headroom.

Modes:
  check   -> {"problems": [...]} for a periodic health check.
             Threshold breaches (2-stage), TTL expiry, ledger
             coverage, weekly pure-growth breaches, and (when
             configured) oversized items and deprecated-word
             residue on the item_limit target.
  weekly  -> markdown summary for a weekly audit. Silence is
             normal: report only when something breaches.
  monthly -> markdown candidate list for a monthly shelf-check:
             automations with no wake in 30 days, disabled ones,
             TTL expired/expiring, largest sections of the marker
             target. Reduction is proposed as diff candidates;
             archiving is the default, never auto-deletion.

Test overrides: OPT_GUARD_CONFIG / OPT_GUARD_TODAY (YYYY-MM-DD) /
OPT_GUARD_GATE_FROM (YYYY-MM-DD).
"""

import json
import math
import os
import re
import sys
from datetime import date, datetime, timedelta

KB = 1000


def today():
    override = os.environ.get("OPT_GUARD_TODAY")
    return (date.fromisoformat(override) if override
            else datetime.now().astimezone().date())


def _gate_from():
    raw = os.environ.get("OPT_GUARD_GATE_FROM")
    if raw:
        try:
            return date.fromisoformat(raw)
        except ValueError:
            return None
    return None


LLM_GATE_REQUIRED_FROM = _gate_from()  # None = require for all entries


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def load_config():
    path = os.environ.get("OPT_GUARD_CONFIG", "")
    if not path:
        return None, "OPT_GUARD_CONFIG が指定されていない"
    cfg = load_json(path, None)
    if not isinstance(cfg, dict):
        return None, f"設定ファイルが読めない: {path}"
    required = ["home", "size_targets", "count_warn", "count_action",
                "automations", "ledger_path", "state_path", "log_format"]
    missing = [k for k in required if k not in cfg]
    if missing:
        return None, f"設定ファイルに必須キーがない: {', '.join(missing)}"
    return cfg, None


class Guard:
    def __init__(self, cfg):
        self.cfg = cfg
        self.home = cfg["home"]
        self.state_path = os.path.join(self.home, cfg["state_path"])
        self.ttl_path = os.path.join(self.home, cfg["ledger_path"])
        self.state = load_json(self.state_path, {})

    def abspath(self, rel):
        return os.path.join(self.home, rel)

    def save_state(self):
        os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
        tmp = f"{self.state_path}.tmp{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.state, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self.state_path)

    def sizes(self):
        out = {}
        for t in self.cfg["size_targets"]:
            path = self.abspath(t["path"])
            out[t["label"]] = os.path.getsize(path) if os.path.exists(path) else None
        return out

    def inventory(self):
        a = self.cfg["automations"]
        defs_dir = self.abspath(a["definitions_dir"])
        scripts_dir = self.abspath(a["scripts_dir"])
        defs = sorted(f[: -len(a["definition_suffix"])]
                      for f in os.listdir(defs_dir)
                      if f.endswith(a["definition_suffix"])) \
            if os.path.isdir(defs_dir) else []
        scripts = sorted(f for f in os.listdir(scripts_dir)
                         if f.endswith(a["script_suffix"])) \
            if os.path.isdir(scripts_dir) else []
        return defs, scripts

    def ttl_entries(self):
        data = load_json(self.ttl_path, None)
        if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
            return None
        return data["entries"]

    def ratchet_ceiling(self, memory_size):
        start = self.cfg.get("ratchet_start")
        if start is None:
            return None
        ceiling = self.state.get("ratchet_ceiling", start)
        if memory_size is not None:
            lowered = math.ceil(memory_size / (5 * KB)) * 5 * KB
            ceiling = min(ceiling, max(lowered, memory_size))
        self.state["ratchet_ceiling"] = ceiling
        return ceiling

    def record_snapshot(self, cur_sizes, day):
        snaps = self.state.setdefault("daily_sizes", {})
        snaps[day.isoformat()] = {k: v for k, v in cur_sizes.items()
                                  if v is not None}
        cutoff = (day - timedelta(days=60)).isoformat()
        for key in [k for k in snaps if k < cutoff]:
            del snaps[key]

    def weekly_growth(self, label, current, day):
        """Growth vs the snapshot closest to 7 days ago (>=5 days old)."""
        if current is None:
            return None
        best = None
        for key, snap in self.state.get("daily_sizes", {}).items():
            try:
                snap_day = date.fromisoformat(key)
            except ValueError:
                continue
            age = (day - snap_day).days
            if age >= 5 and label in snap:
                if best is None or abs(age - 7) < abs(best[0] - 7):
                    best = (age, snap[label])
        if best is None:
            return None
        return current - best[1]

    def marker_stats(self):
        """Marker-word ratio: bullet lines with the word / all bullets."""
        marker = self.cfg.get("marker")
        if not marker:
            return None
        target = next((t for t in self.cfg["size_targets"]
                       if t["label"] == marker["target_label"]), None)
        if target is None:
            return None
        try:
            with open(self.abspath(target["path"]), encoding="utf-8") as fh:
                lines = fh.read().splitlines()
        except OSError:
            return None
        bullets = [ln for ln in lines if ln.lstrip().startswith("- ")]
        hits = [ln.strip() for ln in bullets if marker["word"] in ln]
        return len(hits), len(bullets), hits

    def target_items(self, label):
        """Bullet items of the named target: (start_line, text),
        continuation lines included."""
        target = next((t for t in self.cfg["size_targets"]
                       if t["label"] == label), None)
        if target is None:
            return []
        try:
            with open(self.abspath(target["path"]), encoding="utf-8") as fh:
                lines = fh.read().splitlines()
        except OSError:
            return []
        items, cur = [], None
        for no, ln in enumerate(lines, 1):
            if ln.startswith("- "):
                if cur:
                    items.append(cur)
                cur = [no, [ln]]
            elif cur is not None:
                cur[1].append(ln)
        if cur:
            items.append(cur)
        return [(no, "\n".join(chunk)) for no, chunk in items]

    def oversized_items(self):
        """(line, size, first_line) over the per-item byte limit,
        largest first. Empty when item_limit is not configured."""
        cfg = self.cfg.get("item_limit")
        if not cfg:
            return []
        out = []
        for no, text in self.target_items(cfg["target_label"]):
            size = len(text.encode())
            if size > cfg["bytes"]:
                out.append((no, size, text.splitlines()[0]))
        return sorted(out, key=lambda x: -x[1])

    def deprecated_hits(self):
        """Deprecated-word hits in the item_limit target:
        (line_no, label), one per (line, word)."""
        cfg = self.cfg.get("item_limit")
        words = self.cfg.get("deprecated_words")
        if not cfg or not words:
            return []
        target = next((t for t in self.cfg["size_targets"]
                       if t["label"] == cfg["target_label"]), None)
        if target is None:
            return []
        try:
            with open(self.abspath(target["path"]), encoding="utf-8") as fh:
                lines = fh.read().splitlines()
        except OSError:
            return []
        hits = []
        for no, ln in enumerate(lines, 1):
            for w in words:
                masked = ln
                for m in w.get("mask", []):
                    masked = re.sub(m, "", masked)
                if re.search(w["pattern"], masked):
                    hits.append((no, w["label"]))
        return hits

    def check(self, record=True):
        problems = []
        day = today()
        cur = self.sizes()
        ratchet_target = next((t for t in self.cfg["size_targets"]
                               if t.get("ratchet")), None)
        ceiling = (self.ratchet_ceiling(cur.get(ratchet_target["label"]))
                   if ratchet_target else None)

        for t in self.cfg["size_targets"]:
            label = t["label"]
            size = cur.get(label)
            if size is None:
                problems.append(f"最適化ガード: {label} がない")
                continue
            if t.get("ratchet") and ceiling is not None:
                warn_at = ceiling
                action_at = min(t["action"],
                                ceiling + self.cfg.get("ratchet_action_margin", 0))
            else:
                warn_at, action_at = t["warn"], t["action"]
            if size > action_at:
                problems.append(
                    f"最適化ガード要削減: {label} {size:,}B が要削減線 {action_at:,}B 超過"
                    "（容量バジェット: 足すなら同等量を削るかオンデマンド参照へ逃がす）")
            elif size > warn_at:
                problems.append(
                    f"最適化ガード注意: {label} {size:,}B が注意線 {warn_at:,}B 超過")
            growth_warn = t.get("growth_warn")
            if growth_warn:
                growth = self.weekly_growth(label, size, day)
                if growth is not None and growth > growth_warn:
                    problems.append(
                        f"最適化ガード注意: {label} の週次純増 +{growth:,}B"
                        f"（通知線 +{growth_warn:,}B）")

        if self.cfg.get("item_limit"):
            il_label = self.cfg["item_limit"]["target_label"]
            il_bytes = self.cfg["item_limit"]["bytes"]
            over = self.oversized_items()
            if over:
                top = "、".join(f"L{no} {size:,}B"
                                for no, size, _t in over[:10])
                problems.append(
                    f"最適化ガード注意: {il_label} の肥大項目"
                    f"（{il_bytes:,}B超） {len(over)}件（上位: {top}）。"
                    "状態＋正本パス1行への圧縮と経緯のアーカイブ退避が"
                    "書き込みルール")
            hits = self.deprecated_hits()
            if hits:
                by_word = {}
                for no, word in hits:
                    by_word.setdefault(word, []).append(no)
                detail = "、".join(
                    f"{w} {len(ns)}件（L{ns[0]}〜）"
                    for w, ns in by_word.items())
                problems.append(
                    f"最適化ガード注意: {il_label} に廃止語の残存 "
                    f"{len(hits)}件（{detail}）。"
                    "現行ルールとして残っている言及は前提が消えている"
                    "候補（事実の一行墓標は残してよい）")

        defs, scripts = self.inventory()
        for label, count in (("自動化の定義", len(defs)),
                             ("自動化のスクリプト", len(scripts))):
            if count > self.cfg["count_action"]:
                problems.append(
                    f"最適化ガード要削減: {label} {count}件が要削減線 "
                    f"{self.cfg['count_action']}件超過")
            elif count > self.cfg["count_warn"]:
                problems.append(
                    f"最適化ガード注意: {label} {count}件が注意線 "
                    f"{self.cfg['count_warn']}件超過")

        entries = self.ttl_entries()
        if entries is None:
            problems.append(f"最適化ガード: TTL台帳が読めない: {self.ttl_path}")
            entries = []
        by_id = {}
        for entry in entries:
            if not isinstance(entry, dict) or "id" not in entry:
                problems.append("最適化ガード: TTL台帳に id のないエントリがある")
                continue
            by_id[entry["id"]] = entry
            expires = entry.get("expires")
            if entry.get("permanent") and expires:
                problems.append(
                    f"最適化ガード: TTL台帳 {entry['id']} が permanent と expires の両方を持つ")
            if not entry.get("permanent") and not expires:
                problems.append(
                    f"最適化ガード: TTL台帳 {entry['id']} に permanent も expires もない")
            if expires:
                try:
                    exp_day = date.fromisoformat(expires)
                except ValueError:
                    problems.append(
                        f"最適化ガード: TTL台帳 {entry['id']} の expires が日付でない: {expires}")
                    continue
                if exp_day < day:
                    problems.append(
                        f"最適化ガード: TTL期限切れ {entry['id']}（{expires}）。"
                        "延長理由が無ければ退避・無効化の候補")
                elif exp_day <= day + timedelta(days=7):
                    problems.append(
                        f"最適化ガード注意: TTL期限が近い {entry['id']}（{expires}）")
            created = entry.get("created")
            if created:
                try:
                    created_day = date.fromisoformat(created)
                except ValueError:
                    created_day = None
                if (created_day
                        and (LLM_GATE_REQUIRED_FROM is None
                             or created_day >= LLM_GATE_REQUIRED_FROM)
                        and entry.get("kind") in ("hook", "cron")
                        and not entry.get("llm_gate")):
                    problems.append(
                        f"最適化ガード: {entry['id']} に llm_gate がない"
                        "（前段スクリプト判定 script-first か、llm-essential: 理由 を記録）")

        # Every automation definition must be in the TTL ledger; an
        # unregistered one is exactly the proliferation source.
        for item_id in defs:
            if item_id not in by_id:
                problems.append(
                    f"最適化ガード: 自動化 {item_id} がTTL台帳にない"
                    "（恒久は permanent、一回限りは expires を登録）")

        if record:
            self.record_snapshot(cur, day)
            try:
                self.save_state()
            except OSError as exc:
                problems.append(f"最適化ガード: 状態ファイルが書けない: {exc}")
        return problems

    def weekly(self):
        day = today()
        cur = self.sizes()
        ratchet_target = next((t for t in self.cfg["size_targets"]
                               if t.get("ratchet")), None)
        ceiling = (self.ratchet_ceiling(cur.get(ratchet_target["label"]))
                   if ratchet_target else None)
        defs, scripts = self.inventory()
        lines = [f"## 最適化ガード週次（{day.isoformat()}）", ""]
        for t in self.cfg["size_targets"]:
            size = cur.get(t["label"])
            warn_at = ceiling if (t.get("ratchet") and ceiling is not None) \
                else t["warn"]
            growth = self.weekly_growth(t["label"], size, day)
            growth_txt = f"、週次純増 {growth:+,}B" if growth is not None else ""
            size_txt = f"{size:,}B" if size is not None else "なし"
            lines.append(f"- {t['label']}: {size_txt}（注意 {warn_at:,}B / "
                         f"要削減 {t['action']:,}B{growth_txt}）")
        lines.append(f"- 定義 {len(defs)}件 / スクリプト {len(scripts)}件"
                     f"（注意 {self.cfg['count_warn']}件 / "
                     f"要削減 {self.cfg['count_action']}件）")
        stats = self.marker_stats()
        if stats:
            k_count, bullet_count, _ = stats
            ratio = f"{100 * k_count / bullet_count:.1f}%" if bullet_count else "—"
            lines.append(f"- マーカー比率: {k_count}/{bullet_count}行（{ratio}）")
        if self.cfg.get("item_limit"):
            il_label = self.cfg["item_limit"]["target_label"]
            il_bytes = self.cfg["item_limit"]["bytes"]
            over = self.oversized_items()
            lines.append(
                f"- {il_label} 肥大項目（{il_bytes:,}B超）: {len(over)}件")
            for no, size, first in over[:10]:
                lines.append(f"  - L{no} {size:,}B: {first[:80]}")
            hits = self.deprecated_hits()
            lines.append(f"- {il_label} 廃止語ヒット: {len(hits)}件")
            for no, word in hits[:20]:
                lines.append(f"  - L{no}: {word}")
        entries = self.ttl_entries() or []
        soon = [e for e in entries if e.get("expires")
                and day.isoformat() <= e["expires"]
                <= (day + timedelta(days=14)).isoformat()]
        expired = [e for e in entries if e.get("expires")
                   and e["expires"] < day.isoformat()]
        lines.append(f"- TTL: 期限切れ {len(expired)}件、14日以内に期限 {len(soon)}件")
        for e in expired + soon:
            lines.append(f"  - {e['id']}（{e.get('kind')}、expires {e['expires']}）")
        problems = self.check(record=False)
        lines.append(f"- ガード警告: {len(problems)}件")
        for p in problems:
            lines.append(f"  - {p}")
        lines.append("")
        lines.append("警告ゼロの週は報告しない（沈黙は正常）。")
        return "\n".join(lines)

    def _last_wake(self, item_id):
        """Last wake time (epoch ms) from the automation's log tail."""
        a = self.cfg["automations"]
        fmt = self.cfg["log_format"]
        path = os.path.join(self.abspath(a["logs_dir"]),
                            f"{item_id}{a['log_suffix']}")
        try:
            size = os.path.getsize(path)
            with open(path, "rb") as fh:
                fh.seek(max(0, size - 16777216))
                tail = fh.read().decode("utf-8", "replace")
        except OSError:
            return None, None
        last_any = last_wake = None
        for line in tail.splitlines():
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if not isinstance(obj, dict) or obj.get(fmt["skip_field"]):
                continue
            started = obj.get(fmt["timestamp_field"])
            if isinstance(started, (int, float)):
                last_any = started
                if obj.get(fmt["outcome_field"]) == fmt["wake_value"]:
                    last_wake = started
        return last_any, last_wake

    def monthly(self):
        day = today()
        now_ms = int((day - date(1970, 1, 1)).total_seconds() * 1000)
        a = self.cfg["automations"]
        fmt = self.cfg["log_format"]
        defs, _scripts = self.inventory()
        lines = [f"## 最適化ガード月次棚卸し候補（{day.isoformat()}）", "",
                 "自動削除はしない。削減は差分案で提示し、退避を基本とする。", ""]
        lines.append("### 30日間 wake のない自動化（死蔵候補）")
        found = False
        for item_id in defs:
            def_path = os.path.join(self.abspath(a["definitions_dir"]),
                                    f"{item_id}{a['definition_suffix']}")
            definition = load_json(def_path, {})
            _any, last_wake = self._last_wake(item_id)
            wake_age_days = None if last_wake is None \
                else (now_ms - last_wake) // 86400000
            if not definition.get(fmt["enabled_field"]):
                lines.append(f"- {item_id}: 無効化済み（退避候補）")
                found = True
            elif last_wake is None or wake_age_days > 30:
                age = "記録なし" if last_wake is None else f"最終wake {wake_age_days}日前"
                lines.append(f"- {item_id}: {age}（イベント待ちが正常な常設運用かを確認）")
                found = True
        if not found:
            lines.append("- なし")
        lines.append("")
        lines.append("### TTL期限切れ・期限間近")
        entries = self.ttl_entries() or []
        ttl_lines = [f"- {e['id']}（{e.get('kind')}、expires {e['expires']}）"
                     for e in entries if e.get("expires")
                     and e["expires"] <= (day + timedelta(days=14)).isoformat()]
        lines.extend(ttl_lines or ["- なし"])
        lines.append("")
        stats = self.marker_stats()
        marker = self.cfg.get("marker")
        if marker and stats:
            target = next((t for t in self.cfg["size_targets"]
                           if t["label"] == marker["target_label"]), None)
            lines.append(f"### {marker['target_label']} 大きいセクション上位5（削減候補の材料）")
            try:
                with open(self.abspath(target["path"]), encoding="utf-8") as fh:
                    text = fh.read()
                sections = re.split(r"(?m)^(## .*)$", text)
                sized = []
                for i in range(1, len(sections) - 1, 2):
                    sized.append((len((sections[i] + sections[i + 1]).encode()),
                                  sections[i][3:]))
                for size, name in sorted(sized, reverse=True)[:5]:
                    lines.append(f"- {name}: {size:,}B")
            except OSError:
                lines.append("- 対象ファイルが読めない")
            lines.append("")
            k_count, bullet_count, hits = stats
            ratio = f"{100 * k_count / bullet_count:.1f}%" if bullet_count else "—"
            lines.append(f"### マーカー行の仕分け材料（{k_count}/{bullet_count}行、{ratio}）")
            lines.append("違反が起きたものは機械チェック／様式へ格上げ、"
                         "問題なかったものは削除候補。")
            for ln in hits[:20]:
                lines.append(f"- {ln[:120]}")
            lines.append("")
        lines.append("### 記憶ファイルの肥大要因")
        lines.append("- 見出し別サイズ集計で大きい見出し・長大行を確認し、"
                     "古い文脈は Cold 層（常時読み込みから外した保管領域）への"
                     "退避を差分案で提示する。")
        lines.append("- 自動化の未発火・llm_gate 未分類は一覧と TTL台帳を"
                     "照合して候補化する（このスクリプトはスケジューラ実体を読めない）。")
        return "\n".join(lines)


def main(argv):
    mode = argv[1] if len(argv) > 1 else "check"
    cfg, err = load_config()
    if cfg is None:
        if mode == "check":
            print(json.dumps({"problems": [f"最適化ガード: {err}"]},
                             ensure_ascii=False))
            return 0
        print(f"最適化ガード: {err}", file=sys.stderr)
        return 2
    guard = Guard(cfg)
    if mode == "check":
        print(json.dumps({"problems": guard.check()}, ensure_ascii=False))
    elif mode == "weekly":
        print(guard.weekly())
    elif mode == "monthly":
        print(guard.monthly())
    else:
        print(f"unknown mode: {mode}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
