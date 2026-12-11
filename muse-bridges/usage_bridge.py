#!/usr/bin/env python3
"""Usage bridge: read-only agent usage (Claude Code / Antigravity, with
disabled Codex / opencode-go placeholders).

Listens on 127.0.0.1:8792; exposed to the tailnet only via
`tailscale serve --https=9450`. Sources are the user's existing tools:
  - Claude Code: relay file (CLAUDE_USAGE_CACHE_FILE, default
    /srv/t3/inputs/claude-usage-cache.json), falling back to ~/.claude.json
    cachedUsageUtilization (cached by Claude Code itself; this bridge only
    reads it, never calls the API)
  - Codex / opencode-go: cancelled, so their former helper scripts
    (~/tools/codex-usage.py / ~/tools/go-usage.py) are no longer run.
    The JSON keys remain as {"disabled": true} for shape compatibility.
  - Antigravity: `agy -p /usage --output-format json` (the official CLI's own
    /usage command, same Google account as T3's antigravity instance; the
    CLI keeps its login, so no token passes through this bridge)
Antigravity results are cached for 120s to avoid hammering the API.

GET /t3-metrics[?date=YYYY-MM-DD] (JST day, default today): daily
aggregates only (runs / tokens / duration by instance+model) read
read-only from T3's ~/.t3/userdata/statev2.sqlite. No log bodies,
titles, thread/run ids or personal data are returned. On any DB or
parse failure it returns partial_error instead of failing, so /usage
is unaffected. input_tokens appears to include cached/cache-creation
tokens, so token fields are reported separately, never summed.

Error counts and per-status tokens (additive fields only):
  errors                   error-type turn items whose run-independent
                           startedAt falls in the day, classified from
                           payload.failure: rate_limit (code
                           api_error_429 / provider.quota, or a 429 in
                           the message) and usage_limit (class
                           usage_limit and friends), plus raw by_class /
                           by_code counts. statev2 stores no error kind
                           on runs/attempts, so turn items are the only
                           source; the classification lives here so
                           consumers never re-derive it.
  tokens_by_status         on totals / by_model / split entries: turn
                           tokens grouped by the owning run's status, so
                           failed-run consumption is a token ratio, not
                           only a run-count ratio.

Subagent split (additive fields only; existing keys never change):
  split.{parent,subagent}  parent+subagent == totals / by_model. A "subagent"
                           run is one whose thread is the child_thread_id of a
                           projection_subagents row (delegate_task children).
  subagents                projection_subagents rows started that day, incl.
                           provider_native children that have NO run/turn rows
                           (their tokens are not recorded in statev2).
  subagents.native_token_usage / subagents.by_kind[].native_usage
                           provider_native children's tokens, summed from
                           Claude Code's own subagent logs (read-only). Not
                           part of totals/split, which stay statev2-only.
"""
import glob, hmac, json, os, re, shutil, sqlite3, subprocess, threading, time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

# Bearer token auth (2026-11-08): enforced only when the token env var
# is set (via ~/muse-bridges/tokens.env, loaded by the systemd unit).
# The real token lives in Muse's Secure Vault as custom.inspiron-usage.
TOKEN = os.environ.get("USAGE_BRIDGE_TOKEN", "")

PORT = 8792
CACHE_TTL = 120
_cache = {"at": 0, "data": None}

# The host ~/.claude.json goes stale (the live one belongs to the container's
# Claude Code and is unreadable here), so a relay file holding just
# cachedUsageUtilization is preferred. Read per call so the env can be swapped.
def _claude_relay_path():
    return os.environ.get("CLAUDE_USAGE_CACHE_FILE") or "/srv/t3/inputs/claude-usage-cache.json"

def _claude_shape(c, source):
    u = c.get("utilization") or {}
    out = {"fetched_at_ms": c.get("fetchedAtMs"), "source": source}
    for key, label in (("five_hour", "5h"), ("seven_day", "weekly")):
        w = u.get(key)
        if w:
            out[label] = {"used_percent": w.get("utilization"),
                          "resets_at": w.get("resets_at")}
    return out

def claude_usage():
    # Any relay problem (missing / unreadable / broken / no fetchedAtMs) falls
    # through to ~/.claude.json; "source" lets consumers notice staleness.
    try:
        with open(_claude_relay_path(), encoding="utf-8") as fh:
            c = json.load(fh)
        if isinstance(c, dict) and c.get("fetchedAtMs") is not None:
            return _claude_shape(c, "relay")
    except Exception:
        pass
    try:
        with open(os.path.expanduser("~/.claude.json"), encoding="utf-8") as fh:
            d = json.load(fh)
        return _claude_shape(d.get("cachedUsageUtilization") or {}, "claude_json")
    except Exception as e:
        return {"error": str(e)}

def disk_usage():
    out = {}
    for label, path in (("home", os.path.expanduser("~")), ("root", "/")):
        try:
            u = shutil.disk_usage(path)
            out[label] = {
                "total_bytes": u.total,
                "used_bytes": u.used,
                "free_bytes": u.free,
                "free_percent": round(u.free / u.total * 100, 1) if u.total else None,
            }
        except Exception as e:
            out[label] = {"error": str(e)}
    return out

def _agy_window(bucket):
    rem = bucket.get("remaining_fraction")
    reset = bucket.get("reset_time")
    return {"used_percent": None if rem is None else round((1 - rem) * 100, 1),
            "resets_at": reset.replace("Z", "+00:00") if reset else None}

def antigravity_usage():
    # Top level = Gemini group (what T3's antigravity instance uses), same
    # shape as claude_code. The other quota group is under "claude_gpt".
    # While a group is unused (used_percent 0) the CLI reports a rolling
    # resets_at (now + window), so it moves on every call.
    try:
        out = subprocess.run(
            [os.path.expanduser("~/.local/bin/agy"), "-p", "/usage",
             "--output-format", "json"],
            capture_output=True, text=True, timeout=30,
            stdin=subprocess.DEVNULL)
        if out.returncode != 0:
            return {"error": (out.stdout or out.stderr or "failed").strip()[:300]}
        groups = json.loads(out.stdout)["command"]["data"]["groups"]
        res = {"fetched_at_ms": int(time.time() * 1000)}
        for g in groups:
            name = g.get("name") or ""
            if name.startswith("Gemini"):
                dst = res
            elif name.startswith("Claude"):
                dst = res.setdefault("claude_gpt", {})
            else:
                continue
            for b in g.get("buckets") or []:
                if b.get("window") in ("5h", "weekly"):
                    dst[b["window"]] = _agy_window(b)
        if "5h" not in res and "weekly" not in res:
            return {"error": "no Gemini group in /usage output"}
        return res
    except Exception as e:
        return {"error": str(e)[:300]}

def all_usage():
    now = time.time()
    if _cache["data"] and now - _cache["at"] < CACHE_TTL:
        data = dict(_cache["data"])
        data["cached"] = True
        return data
    data = {
        "claude_code": claude_usage(),
        "codex": {"disabled": True},
        "opencode_go": {"disabled": True},
        "antigravity": antigravity_usage(),
        "disk": disk_usage(),
        "cached": False,
    }
    _cache.update(at=now, data=data)
    return data


JST = timezone(timedelta(hours=9))
T3_DB = os.environ.get(
    "T3_STATE_DB", os.path.expanduser("~/.t3/userdata/statev2.sqlite"))
_t3_cache = OrderedDict()
_t3_cache_lock = threading.Lock()
_T3_CACHE_MAX = 30  # bound growth: one entry per queried date
_TOKEN_FIELDS = ("input_tokens", "cached_input_tokens",
                 "cache_creation_tokens", "output_tokens",
                 "reasoning_tokens")
_MODEL_ALIASES = {"haiku": "claude-haiku-5-5",
                  "orchestrator-neon": "gemini-pro-orchestrator-neon"}


# statev2 keeps no usage for provider_native children, but Claude Code writes
# each one to <project>/<session>/subagents/agent-<nativeId>.jsonl with the
# per-API-call usage. The id in the filename is the statev2 nativeTaskRef.
_CLAUDE_PROJECTS = os.path.expanduser("~/.claude/projects")
_NATIVE_ID_RE = re.compile(r"^[0-9a-f]{8,64}$")
_NATIVE_FIELDS = ("input_tokens", "cache_read_input_tokens",
                  "cache_creation_input_tokens", "output_tokens",
                  "thinking_tokens")


def _empty_native_usage():
    return {"children_counted": 0, "children_missing_source": 0,
            "api_calls": 0, **{f: 0 for f in _NATIVE_FIELDS}}


def _native_child_usage(native_id):
    """Per-field token sums of one native child, or None if no log exists."""
    # The id goes into a glob pattern, so anything but hex is rejected.
    if not isinstance(native_id, str) or not _NATIVE_ID_RE.match(native_id):
        return None
    paths = glob.glob(os.path.join(
        _CLAUDE_PROJECTS, "*", "*", "subagents", f"agent-{native_id}.jsonl"))
    if not paths:
        return None
    # Claude Code logs a message again while it streams, with output_tokens
    # still partial, so keep the per-field max for each message id.
    calls = {}
    with open(paths[0], encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if '"usage"' not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            msg = rec.get("message")
            if rec.get("type") != "assistant" or not isinstance(msg, dict):
                continue
            usage = msg.get("usage")
            if not isinstance(usage, dict):
                continue
            vals = {f: usage.get(f) for f in _NATIVE_FIELDS[:4]}
            vals["thinking_tokens"] = (
                usage.get("output_tokens_details") or {}).get("thinking_tokens")
            cur = calls.setdefault(msg.get("id") or rec.get("uuid"), {})
            for f, v in vals.items():
                if isinstance(v, (int, float)):
                    cur[f] = max(cur.get(f, 0), int(v))
    out = {f: sum(c.get(f, 0) for c in calls.values()) for f in _NATIVE_FIELDS}
    out["api_calls"] = len(calls)
    return out


def _parse_iso(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _empty_entry(instance_id, model):
    return {"instance_id": instance_id, "model": model, "runs": 0,
            "by_status": {}, "duration_total_seconds": 0.0,
            "duration_count": 0, "duration_max_seconds": 0.0,
            "turns": 0, "turns_with_token_usage": 0,
            "tokens": {f: 0 for f in _TOKEN_FIELDS},
            "tokens_by_status": {}}


def _accumulate(entry, first_row_of_run, status, requested_at,
                completed_at, started_at, turn_id, token_values):
    if first_row_of_run:
        entry["runs"] += 1
        entry["by_status"][status or "unknown"] = \
            entry["by_status"].get(status or "unknown", 0) + 1
        start = _parse_iso(started_at) or _parse_iso(requested_at)
        end = _parse_iso(completed_at)
        if start and end and end >= start:
            dur = (end - start).total_seconds()
            entry["duration_total_seconds"] += dur
            entry["duration_count"] += 1
            entry["duration_max_seconds"] = max(
                entry["duration_max_seconds"], dur)
    if turn_id:
        entry["turns"] += 1
        if any(v is not None for v in token_values):
            entry["turns_with_token_usage"] += 1
            # Per-status buckets exist so consumers can price failed and
            # interrupted runs in tokens; without them only run counts
            # are attributable to a status.
            bucket = entry["tokens_by_status"].setdefault(
                status or "unknown", {f: 0 for f in _TOKEN_FIELDS})
            for field, value in zip(_TOKEN_FIELDS, token_values):
                if isinstance(value, (int, float)):
                    entry["tokens"][field] += int(value)
                    bucket[field] += int(value)


def _finish_entries(entries):
    by_model = sorted(entries.values(),
                      key=lambda e: (-e["runs"], e["instance_id"],
                                     e["model"]))
    for e in by_model:
        e["duration_total_seconds"] = round(e["duration_total_seconds"], 1)
        e["duration_max_seconds"] = round(e["duration_max_seconds"], 1)
        e["duration_avg_seconds"] = round(
            e["duration_total_seconds"] / e["duration_count"], 1
        ) if e["duration_count"] else None
    return by_model


def _sum_totals(by_model, unknown_model_runs):
    totals = _empty_entry(None, None)
    del totals["instance_id"], totals["model"]
    for e in by_model:
        totals["runs"] += e["runs"]
        totals["turns"] += e["turns"]
        totals["turns_with_token_usage"] += e["turns_with_token_usage"]
        totals["duration_total_seconds"] += e["duration_total_seconds"]
        totals["duration_count"] += e["duration_count"]
        totals["duration_max_seconds"] = max(
            totals["duration_max_seconds"], e["duration_max_seconds"])
        for st, n in e["by_status"].items():
            totals["by_status"][st] = totals["by_status"].get(st, 0) + n
        for f in _TOKEN_FIELDS:
            totals["tokens"][f] += e["tokens"][f]
        for st, bucket in (e.get("tokens_by_status") or {}).items():
            dst = totals["tokens_by_status"].setdefault(
                st, {f: 0 for f in _TOKEN_FIELDS})
            for f in _TOKEN_FIELDS:
                dst[f] += bucket[f]
    totals["duration_total_seconds"] = round(
        totals["duration_total_seconds"], 1)
    totals["duration_avg_seconds"] = round(
        totals["duration_total_seconds"] / totals["duration_count"], 1
    ) if totals["duration_count"] else None
    totals["unknown_model_runs"] = unknown_model_runs
    return totals


def t3_metrics(date_str=None):
    if date_str is None:
        day = datetime.now(JST).date()
        date_str = day.isoformat()
    else:
        try:
            day = datetime.strptime(date_str, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            raise ValueError("date must be YYYY-MM-DD")
        if day.isoformat() != date_str:
            raise ValueError("date must be YYYY-MM-DD")
    with _t3_cache_lock:
        cached = _t3_cache.get(date_str)
        if cached and time.time() - cached[0] < 60:
            _t3_cache.move_to_end(date_str)
            data = dict(cached[1])
            data["cached"] = True
            return data
    base = {"date": date_str, "timezone": "Asia/Tokyo",
            "generated_at": datetime.now(JST).isoformat(timespec="seconds"),
            "source": "t3 statev2.sqlite (read-only aggregates)",
            "cached": False}
    try:
        start_jst = datetime(day.year, day.month, day.day, tzinfo=JST)
        fmt = "%Y-%m-%dT%H:%M:%S.000Z"
        start_utc = start_jst.astimezone(timezone.utc).strftime(fmt)
        end_utc = (start_jst + timedelta(days=1)).astimezone(
            timezone.utc).strftime(fmt)
        con = sqlite3.connect(f"file:{T3_DB}?mode=ro", uri=True, timeout=5)
        try:
            rows = con.execute(
                """
                SELECT r.run_id, r.provider_instance_id,
                       json_extract(r.payload_json,
                                    '$.modelSelection.model'),
                       r.status, r.requested_at, r.completed_at,
                       json_extract(r.payload_json, '$.startedAt'),
                       t.provider_turn_id,
                       json_extract(t.payload_json,
                                    '$.turnTokenUsage.inputTokens'),
                       json_extract(t.payload_json,
                                    '$.turnTokenUsage.cachedInputTokens'),
                       json_extract(t.payload_json,
                                    '$.turnTokenUsage.cacheCreationTokens'),
                       json_extract(t.payload_json,
                                    '$.turnTokenUsage.outputTokens'),
                       json_extract(t.payload_json,
                                    '$.turnTokenUsage.reasoningTokens'),
                       (SELECT s.origin
                          FROM orchestration_v2_projection_subagents s
                         WHERE s.child_thread_id = r.thread_id LIMIT 1),
                       json_extract(t.payload_json,
                                    '$.turnTokenUsage.hasSubagents')
                FROM orchestration_v2_projection_runs r
                LEFT JOIN orchestration_v2_projection_run_attempts a
                       ON a.run_id = r.run_id
                LEFT JOIN orchestration_v2_projection_provider_turns t
                       ON t.run_attempt_id = a.attempt_id
                WHERE r.requested_at >= ? AND r.requested_at < ?
                """, (start_utc, end_utc)).fetchall()
            sub_rows = con.execute(
                """
                SELECT s.origin, s.driver, s.status,
                       json_extract(s.payload_json, '$.model'),
                       s.started_at, s.completed_at,
                       EXISTS(SELECT 1 FROM orchestration_v2_projection_runs r
                               WHERE r.thread_id = s.child_thread_id),
                       json_extract(s.payload_json,
                                    '$.nativeTaskRef.nativeId')
                FROM orchestration_v2_projection_subagents s
                WHERE COALESCE(s.started_at, s.updated_at) >= ?
                  AND COALESCE(s.started_at, s.updated_at) < ?
                """, (start_utc, end_utc)).fetchall()
            # Error kinds live only on error-type turn items (runs and
            # attempts carry no error field), so they are counted here
            # from the item's own startedAt.
            try:
                error_rows = con.execute(
                    """
                    SELECT json_extract(payload_json, '$.failure.class'),
                           json_extract(payload_json, '$.failure.code'),
                           json_extract(payload_json, '$.failure.message')
                    FROM orchestration_v2_projection_turn_items
                    WHERE json_extract(payload_json, '$.type') = 'error'
                      AND json_extract(payload_json, '$.startedAt') >= ?
                      AND json_extract(payload_json, '$.startedAt') < ?
                    """, (start_utc, end_utc)).fetchall()
            except sqlite3.Error:
                error_rows = None
        finally:
            con.close()
        entries = {}
        split_entries = {"parent": {}, "subagent": {}}
        split_unknown = {"parent": 0, "subagent": 0}
        seen_runs = set()
        unknown_model_runs = 0
        parent_sub_turns = {"turns": 0, "tokens": {f: 0 for f in _TOKEN_FIELDS}}
        for row in rows:
            (run_id, instance_id, model, status, requested_at,
             completed_at, started_at, turn_id) = row[:8]
            token_values = row[8:8 + len(_TOKEN_FIELDS)]
            child_origin, has_subagents = row[8 + len(_TOKEN_FIELDS):]
            side = "subagent" if child_origin else "parent"
            key = (instance_id or "unknown",
                   _MODEL_ALIASES.get(model, model) or "unknown")
            first_row_of_run = run_id not in seen_runs
            if first_row_of_run:
                seen_runs.add(run_id)
                if not model:
                    unknown_model_runs += 1
                    split_unknown[side] += 1
            # Each row feeds both the unchanged overall aggregate and its
            # parent/subagent half, so parent + subagent == overall by design.
            for target in (entries, split_entries[side]):
                _accumulate(target.setdefault(key, _empty_entry(*key)),
                            first_row_of_run, status, requested_at,
                            completed_at, started_at, turn_id, token_values)
            # Native-subagent tokens never reach the parent turn
            # (usageScope=main_agent), so this only flags undercounted turns.
            if turn_id and has_subagents == 1:
                parent_sub_turns["turns"] += 1
                for field, value in zip(_TOKEN_FIELDS, token_values):
                    if isinstance(value, (int, float)):
                        parent_sub_turns["tokens"][field] += int(value)
        by_model = _finish_entries(entries)
        totals = _sum_totals(by_model, unknown_model_runs)
        split = {}
        for side, flag in (("parent", False), ("subagent", True)):
            side_models = _finish_entries(split_entries[side])
            for e in side_models:
                e["is_subagent"] = flag
            split[side] = {"totals": _sum_totals(side_models,
                                                 split_unknown[side]),
                           "by_model": side_models}
        kinds = {}
        by_origin = {}
        native_total = _empty_native_usage()
        for (origin, driver, st, declared, s_start, s_end,
             has_run, native_id) in sub_rows:
            by_origin[origin] = by_origin.get(origin, 0) + 1
            declared = _MODEL_ALIASES.get(declared, declared) or "unknown"
            k = kinds.setdefault((origin, driver, declared, bool(has_run)), {
                "origin": origin, "driver": driver,
                "declared_model": declared,
                "token_usage_recorded": bool(has_run),
                # Only Claude Code writes the subagent logs read below, so
                # other drivers (antigravity) stay None, not "missing".
                "native_usage": _empty_native_usage() if (
                    not has_run and origin == "provider_native"
                    and driver == "claudeAgent") else None,
                "count": 0, "by_status": {}, "duration_total_seconds": 0.0})
            k["count"] += 1
            k["by_status"][st or "unknown"] = \
                k["by_status"].get(st or "unknown", 0) + 1
            a_, b_ = _parse_iso(s_start), _parse_iso(s_end)
            if a_ and b_ and b_ >= a_:
                k["duration_total_seconds"] += (b_ - a_).total_seconds()
            if k["native_usage"] is not None:
                # One unreadable log must not blank the whole day's metrics.
                try:
                    child = _native_child_usage(native_id)
                except OSError:
                    child = None
                for bucket in (k["native_usage"], native_total):
                    if child is None:
                        bucket["children_missing_source"] += 1
                        continue
                    bucket["children_counted"] += 1
                    bucket["api_calls"] += child["api_calls"]
                    for f in _NATIVE_FIELDS:
                        bucket[f] += child[f]
        kind_list = sorted(kinds.values(), key=lambda k: (
            -k["count"], k["origin"], k["driver"] or "", k["declared_model"]))
        for k in kind_list:
            k["duration_total_seconds"] = round(k["duration_total_seconds"], 1)
        subagents = {
            "total": len(sub_rows), "by_origin": by_origin,
            "by_kind": kind_list,
            "children_without_token_record": sum(
                1 for r_ in sub_rows if not r_[6]),
            "native_token_usage": native_total,
            "parent_turns_with_subagents": parent_sub_turns}
        errors = None
        if error_rows is not None:
            by_class, by_code = {}, {}
            rate_limit = usage_limit = 0
            for fclass, fcode, fmsg in error_rows:
                fclass = fclass or "(none)"
                fcode = fcode or "(none)"
                by_class[fclass] = by_class.get(fclass, 0) + 1
                by_code[fcode] = by_code.get(fcode, 0) + 1
                msg = fmsg or ""
                # provider.quota's message is literally "Rate limit
                # exceeded", and some providers bury the 429 inside a
                # generic code's message, so both are checked.
                if fcode in ("api_error_429", "provider.quota") \
                        or "429" in msg:
                    rate_limit += 1
                if fclass == "usage_limit" or fcode in (
                        "usageLimitExceeded", "RESOURCE_EXHAUSTED",
                        "provider.free-limit") \
                        or "usage limit" in msg.lower():
                    usage_limit += 1
            errors = {"total": len(error_rows),
                      "rate_limit": rate_limit,
                      "usage_limit": usage_limit,
                      "by_class": by_class, "by_code": by_code}
        data = {**base, "totals": totals, "by_model": by_model,
                "errors": errors,
                "notes": ["input_tokens includes cached/cache-creation "
                          "tokens (observed); fields are not summed"],
                "split": split, "subagents": subagents,
                "subagent_notes": [
                    "split.subagent = runs on a projection_subagents "
                    "child_thread_id (delegate_task children); already "
                    "included in totals/by_model, split.parent + "
                    "split.subagent == totals",
                    "subagents counts rows by started_at (JST day); "
                    "token_usage_recorded=false (provider_native children) "
                    "means no run/turn rows exist for the child, so its "
                    "tokens are in neither totals nor split",
                    "parent_turns_with_subagents: parent turns flagged "
                    "hasSubagents=1; their tokens are main_agent scope only "
                    "and exclude the native children's consumption",
                    "native_token_usage / by_kind[].native_usage: provider_"
                    "native children's tokens from Claude Code subagent logs "
                    "(each API call counted once), NOT included in totals/"
                    "split. input_tokens here is uncached only (API "
                    "semantics, unlike totals); thinking_tokens is a subset "
                    "of output_tokens; children_missing_source = no log file "
                    "found. Only driver=claudeAgent children are counted; "
                    "other drivers have native_usage=null (no source)"]}
    except Exception as e:
        data = {**base,
                "partial_error": f"{type(e).__name__}: {str(e)[:200]}",
                "totals": None, "by_model": []}
    with _t3_cache_lock:
        _t3_cache[date_str] = (time.time(), data)
        _t3_cache.move_to_end(date_str)
        while len(_t3_cache) > _T3_CACHE_MAX:
            _t3_cache.popitem(last=False)
    return data


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def send_json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def authorized(self):
        if not TOKEN:
            return True
        h = self.headers.get("Authorization") or ""
        return h.startswith("Bearer ") and hmac.compare_digest(h[7:], TOKEN)
    def do_GET(self):
        parsed = urlparse(self.path)
        p = parsed.path
        # /health は deploy-lane の検証用。localhost 限定で ok だけ返す
        if p != "/health" and not self.authorized():
            return self.send_json({"error": "unauthorized"}, 401)
        if p == "/health":
            return self.send_json({"ok": True})
        if p == "/usage":
            return self.send_json(all_usage())
        if p == "/t3-metrics":
            date = (parse_qs(parsed.query).get("date") or [None])[0]
            try:
                return self.send_json(t3_metrics(date))
            except ValueError as e:
                return self.send_json({"error": str(e)}, 400)
        return self.send_json({"error": "not found"}, 404)

if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
