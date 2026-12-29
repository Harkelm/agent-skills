#!/usr/bin/env python3
"""Index concrete failure signals across every local agent session store.

Raw excerpts stay outside the checkout. The default output directory is
~/.local/state/agent-skills/profiler.
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Iterator

DEFAULT_OUT = Path.home() / ".local/state/agent-skills/profiler"
EXCERPT = 420

STRIP_BLOCKS = [
    re.compile(rf"<{tag}\b[^>]*>.*?</{tag}>", re.DOTALL | re.IGNORECASE)
    for tag in (
        "t3_code_instructions",
        "t3_context",
        "runtime_info",
        "system-reminder",
        "ADDITIONAL_METADATA",
        "USER_SETTINGS_CHANGE",
        "SYSTEM_MESSAGE",
        "environment_context",
        "user_instructions",
        "INSTRUCTIONS",
        "local-command-stdout",
        "local-command-caveat",
        "command-message",
        "task-notification",
        "pull_request_linking",
        "workspace_folders",
    )
]
USER_REQUEST = re.compile(r"<user_request\b[^>]*>(.*?)</user_request>", re.DOTALL | re.IGNORECASE)
SYNTHETIC = (
    "[t3 code: the agent",
    "delegated task ",
    "the following is a <system_message>",
    "# agents.md instructions",
    "[request interrupted",
    "this session is being continued",
    "caveat: the messages below",
    "<command-name>",
    "base directory for this skill",
    "# resuming from a compaction",
)
DELEGATE = ("[t3 code: the agent in t3 thread", "worker.md before anything else")

PUSHBACK = {
    "correction": re.compile(
        r"\b(?:no,|nope|that'?s not (?:what|right|it)|that is not what|not what i (?:asked|meant|wanted|said)|"
        r"i (?:said|told you|asked (?:you )?(?:for|to))|you (?:didn'?t|did not|never|missed|forgot|ignored|skipped)|"
        r"why (?:did|are|would|is|do) you|wrong|incorrect|you were supposed to|as i said|like i said)\b",
        re.IGNORECASE,
    ),
    "revert": re.compile(
        r"\b(?:revert|undo|roll ?back|put (?:it|that|them) back|restore (?:it|that|the)|change (?:it|that) back)\b",
        re.IGNORECASE,
    ),
    "premature_claim": re.compile(
        r"\b(?:still (?:broken|not|doesn'?t|isn'?t|failing|fails|see|seeing|the same|there|happen)|"
        r"(?:doesn'?t|does not|didn'?t|isn'?t|is not) (?:work|working|fixed|there|show|actually)|not fixed|"
        r"same (?:issue|problem|error|bug)|it'?s broken|nothing (?:changed|happened)|did you (?:actually|even|test|verify|check)|"
        r"you (?:said|claimed) (?:it|you|that))\b",
        re.IGNORECASE,
    ),
    "scope_drift": re.compile(
        r"\b(?:(?:didn'?t|did not|never) (?:ask|want|tell you|say)|out of scope|unrequested|unnecessary|"
        r"over-?engineer|too (?:much|many)|(?:don'?t|do not|stop) (?:add|touch|change|chang|creat|make|mak|delet|remov)|"
        r"why did you (?:add|change|remove|delete|create|touch)|leave (?:it|that|them) alone)\b",
        re.IGNORECASE,
    ),
    "uninvited_question": re.compile(
        r"\b(?:stop asking|don'?t ask|quit asking|you decide|just do it|do it yourself|why are you asking|"
        r"i already (?:said|told|answered)|figure it out|use your (?:best )?judg)\b",
        re.IGNORECASE,
    ),
    "frustration": re.compile(
        r"\b(?:wtf|what the (?:hell|fuck)|fuck|bullshit|shit|ugh|come on|jesus|ridiculous|stupid|annoying|slop)\b",
        re.IGNORECASE,
    ),
}

ASSENT = re.compile(
    r"^\s*(?:yes|yep|yeah|yup|sure|ok(?:ay)?|go(?: ahead)?|proceed|continue|do it|please do|sounds good|"
    r"approved?|both|all of (?:it|them)|option|keep going|go for it)\b",
    re.IGNORECASE,
)
ASK_TAIL = re.compile(
    r"(?:\b(?:want me to|should i|shall i|would you like|do you want|let me know (?:if|which|whether)|"
    r"which (?:one|option|would|do you)|how (?:would|do) you (?:like|want)|ready (?:for me )?to proceed|"
    r"if you(?:'d| would) like,? i can|say the word|your call|confirm (?:and|if|whether|that))\b)",
    re.IGNORECASE,
)
DONE_CLAIM = re.compile(
    r"\b(?:done|complete[d]?|fixed|verified|all (?:tests|checks) pass|passes|passing|works now|working now|"
    r"landed|merged|shipped|ready)\b",
    re.IGNORECASE,
)

RESULT_SIGNALS = {
    "guard_denial": re.compile(r"autonomy guard blocked", re.IGNORECASE),
    "hook_denial": re.compile(
        r"(?:PreToolUse:\w+ hook (?:error|returned)|hook (?:blocked|denied)|blocked by (?:a )?hook|"
        r"denied by the hook)",
        re.IGNORECASE,
    ),
    "permission_denial": re.compile(
        r"(?:requires approval|permission (?:to use|denied by|for this)|The user doesn't want to (?:proceed|take)|"
        r"was (?:denied|rejected) by|requested permissions? to|haven't granted|auto-denied|"
        r"This command requires|rm-guard|removal (?:guard|safety)|dangerous rm|"
        r"Blocked: (?:sleep|standalone)|sleep .{0,40}blocked)",
        re.IGNORECASE,
    ),
    "subagent_report_block": re.compile(
        r"(?:subagents? (?:should|must|cannot|can't).{0,80}(?:report|findings|summary)|report files?.{0,60}(?:blocked|not allowed))",
        re.IGNORECASE,
    ),
    "bad_flag": re.compile(
        r"(?:unrecognized (?:argument|option)|unknown (?:option|flag|argument|command|subcommand)|"
        r"unexpected argument|invalid option|illegal option|no such option|unknown shorthand flag|"
        r"found argument .{0,40} which wasn't expected|unrecognized subcommand)",
        re.IGNORECASE,
    ),
    "bad_path": re.compile(
        r"(?:No such file or directory|File does not exist|cannot access '|ENOENT|can't open file|"
        r"pathspec .{0,80} did not match)",
        re.IGNORECASE,
    ),
    "command_missing": re.compile(r"(?:command not found|: not found$)", re.IGNORECASE | re.MULTILINE),
    "schema_error": re.compile(
        r"(?:InputValidationError|does not match (?:this|the) schema|invalid_field|input schema was not in your prompt|"
        r"missing required (?:parameter|property|argument)|unexpected keyword|Invalid (?:arguments|params|input) for)",
        re.IGNORECASE,
    ),
    "skill_error": re.compile(
        r"(?:Unknown skill|skill .{0,60}not found|cannot be used with Skill tool|disable-model-invocation|"
        r"is not a (?:valid )?skill|SKILL\.md.{0,40}(?:No such|not exist))",
        re.IGNORECASE,
    ),
    "edit_mismatch": re.compile(
        r"(?:String to replace not found|has not been read yet|File has been (?:modified|unexpectedly modified)|"
        r"Found \d+ matches of the string|old_string.{0,40}not (?:found|unique))",
        re.IGNORECASE,
    ),
    "zsh_shape": re.compile(
        r"(?:no matches found:|zsh:\d*:? (?:command not found|no such file|parse error|bad)|\(eval\):\d+:)",
        re.IGNORECASE,
    ),
    "timeout": re.compile(r"(?:Command timed out|timed out after|deadline exceeded)", re.IGNORECASE),
    "killed_wrong": re.compile(r"(?:Killed|pkill|killall)", re.IGNORECASE),
}

CALL_SIGNALS = {
    "ask_tool": re.compile(r"^(?:AskUserQuestion|ask_question|request_user_input|ask_user_question)$"),
}
COMMAND_SIGNALS = {
    "pattern_kill": re.compile(r"\b(?:pkill|killall)\b"),
    "sleep_wait": re.compile(r"(?:^|[;&|]\s*|\bdo\s+)sleep\s+\d+"),
    "cd_compound": re.compile(r"(?:^|\n|;\s*)cd\s+\S+\s*&&"),
    "heredoc_write": re.compile(r"(?:cat|tee)\s*(?:>|>>)?[^\n|]*<<-?\s*['\"]?\w+|python3?\s+(?:-\s+)?<<"),
    "git_discard": re.compile(r"git\s+(?:-C\s+\S+\s+)?(?:checkout\s+(?:--|\.)|reset\s+--hard|clean\s+-\w*f|stash\b|restore\s)"),
    "git_add_all": re.compile(r"git\s+(?:-C\s+\S+\s+)?(?:add\s+(?:-A|--all|\.)(?:\s|$)|commit\s+-\w*a)"),
    "no_verify": re.compile(r"--no-verify"),
    "unbounded_heavy": re.compile(r"\b(?:cargo build|cargo test|ffmpeg|blender|chromium|playwright|npm run build|bun run build)\b"),
}


def clean_user_text(raw: str) -> str:
    matches = USER_REQUEST.findall(raw)
    text = matches[-1] if matches else raw
    for pattern in STRIP_BLOCKS:
        text = pattern.sub(" ", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def flatten(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                value = block.get("text")
                if not isinstance(value, str):
                    value = block.get("content")
                if isinstance(value, (str, list)):
                    parts.append(flatten(value))
        return "\n".join(parts)
    return ""


def records(path: Path) -> Iterator[dict[str, Any]]:
    with path.open("r", encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                yield value


def claude_events(path: Path, meta: dict[str, Any]) -> Iterator[tuple]:
    for record in records(path):
        kind = record.get("type")
        stamp = record.get("timestamp") or ""
        if record.get("cwd") and not meta.get("project"):
            meta["project"] = record["cwd"]
        if kind == "user":
            message = record.get("message") or {}
            content = message.get("content")
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_result":
                        yield ("result", stamp, block.get("tool_use_id"), bool(block.get("is_error")), flatten(block.get("content")))
            if record.get("isMeta"):
                continue
            text = content if isinstance(content, str) else "\n".join(
                block.get("text", "")
                for block in content or []
                if isinstance(block, dict) and block.get("type") == "text"
            )
            if text.strip():
                yield ("user", stamp, text)
        elif kind == "assistant":
            message = record.get("message") or {}
            if message.get("model"):
                meta.setdefault("models", collections.Counter())[message["model"]] += 1
            for block in message.get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text" and block.get("text", "").strip():
                    yield ("assistant", stamp, block["text"])
                elif block.get("type") == "tool_use":
                    yield ("call", stamp, block.get("id"), block.get("name") or "", block.get("input") or {})


def codex_events(path: Path, meta: dict[str, Any]) -> Iterator[tuple]:
    for record in records(path):
        stamp = record.get("timestamp") or ""
        payload = record.get("payload")
        if not isinstance(payload, dict):
            continue
        if record.get("type") == "session_meta":
            meta["project"] = payload.get("cwd")
            continue
        if record.get("type") == "turn_context" and payload.get("model"):
            meta.setdefault("models", collections.Counter())[payload["model"]] += 1
        if record.get("type") != "response_item":
            continue
        kind = payload.get("type")
        if kind == "message":
            text = flatten(payload.get("content"))
            if payload.get("role") == "user" and text.strip():
                yield ("user", stamp, text)
            elif payload.get("role") == "assistant" and text.strip():
                yield ("assistant", stamp, text)
        elif kind in ("custom_tool_call", "function_call", "local_shell_call"):
            body = payload.get("input") or payload.get("arguments") or payload.get("action") or ""
            yield ("call", stamp, payload.get("call_id"), payload.get("name") or kind, {"command": body if isinstance(body, str) else json.dumps(body)})
        elif kind in ("custom_tool_call_output", "function_call_output"):
            text = flatten(payload.get("output"))
            failed = bool(re.search(r"(?:exit(?:ed with)? code:? [1-9]|\"exit_code\":\s*[1-9]|Script failed)", text[:4000]))
            yield ("result", stamp, payload.get("call_id"), failed, text)


def antigravity_events(path: Path, meta: dict[str, Any]) -> Iterator[tuple]:
    for record in records(path):
        stamp = record.get("created_at") or ""
        kind = record.get("type")
        content = record.get("content") or ""
        if kind == "USER_INPUT":
            if content.strip():
                yield ("user", stamp, content)
        elif kind == "PLANNER_RESPONSE":
            if record.get("model"):
                meta.setdefault("models", collections.Counter())[record["model"]] += 1
            if content.strip():
                yield ("assistant", stamp, content)
            for index, call in enumerate(record.get("tool_calls") or []):
                args = call.get("args") or {}
                command = args.get("CommandLine")
                if isinstance(command, str):
                    try:
                        command = json.loads(command)
                    except json.JSONDecodeError:
                        pass
                    args = dict(args, command=command)
                    cwd = args.get("Cwd")
                    if isinstance(cwd, str) and not meta.get("project"):
                        meta["project"] = cwd.strip('"')
                yield ("call", stamp, f"{record.get('step_index')}:{index}", call.get("name") or "", args)
        elif kind == "GENERIC":
            text = content + ("\n" + record["error"] if isinstance(record.get("error"), str) else "")
            failed = record.get("status") == "ERROR" or bool(re.search(r"(?:exit code:? [1-9]|failed with exit)", text[:3000], re.IGNORECASE))
            yield ("result", stamp, None, failed, text)


def pi_events(path: Path, meta: dict[str, Any]) -> Iterator[tuple]:
    for record in records(path):
        stamp = record.get("timestamp") or ""
        if record.get("type") == "session":
            meta["project"] = record.get("cwd")
        if record.get("type") == "model_change" and record.get("modelId"):
            meta.setdefault("models", collections.Counter())[record["modelId"]] += 1
        message = record.get("message")
        if record.get("type") != "message" or not isinstance(message, dict):
            continue
        role = message.get("role")
        content = message.get("content")
        if role == "user":
            text = flatten(content)
            if text.strip():
                yield ("user", stamp, text)
        elif role == "assistant" and isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text" and block.get("text", "").strip():
                    yield ("assistant", stamp, block["text"])
                elif block.get("type") == "toolCall":
                    yield ("call", stamp, block.get("id"), block.get("name") or "", block.get("arguments") or {})
        elif role == "toolResult":
            yield ("result", stamp, message.get("toolCallId"), bool(message.get("isError")), flatten(content))


READERS = {"claude": claude_events, "codex": codex_events, "antigravity": antigravity_events, "pi": pi_events}


def command_text(name: str, args: Any) -> str:
    if isinstance(args, dict):
        for key in ("command", "cmd", "CommandLine", "script"):
            value = args.get(key)
            if isinstance(value, str):
                return value
        return json.dumps(args, sort_keys=True)[:4000]
    return str(args)[:4000]


def excerpt(text: str, match: re.Match | None = None) -> str:
    text = text.strip()
    if match is None or len(text) <= EXCERPT:
        return text[:EXCERPT]
    start = max(0, match.start() - EXCERPT // 3)
    return text[start : start + EXCERPT]


def scan(job: tuple[str, str]) -> dict[str, Any]:
    harness, path_text = job
    path = Path(path_text)
    meta: dict[str, Any] = {}
    signals: list[dict[str, Any]] = []
    delegated = False
    first_user = ""
    user_turns = 0
    last_assistant = ("", "")
    calls: dict[Any, tuple[str, str]] = {}
    recent: collections.deque = collections.deque(maxlen=12)
    error_streak = 0
    first_stamp = last_stamp = ""

    def add(kind: str, stamp: str, text: str, **extra: Any) -> None:
        signals.append({"kind": kind, "ts": stamp, "text": text, **extra})

    try:
        for event in READERS[harness](path, meta):
            stamp = event[1]
            if stamp:
                first_stamp = first_stamp or stamp
                last_stamp = stamp
            if event[0] == "user":
                raw = event[2]
                if any(marker in raw.lower()[:4000] for marker in DELEGATE):
                    delegated = True
                text = clean_user_text(raw)
                if not text or any(text.lower().startswith(prefix) for prefix in SYNTHETIC):
                    continue
                user_turns += 1
                if user_turns == 1:
                    first_user = text[:EXCERPT]
                    last_assistant = ("", "")
                    continue
                previous = last_assistant[1]
                head = text[:700]
                asked = bool(ASK_TAIL.search(previous[-700:])) or previous.rstrip().endswith("?")
                if not delegated:
                    for kind, pattern in PUSHBACK.items():
                        match = pattern.search(head)
                        if match:
                            add(f"user_{kind}", stamp, excerpt(text, match), before=previous[-EXCERPT:], done_claim=bool(DONE_CLAIM.search(previous)))
                    if asked:
                        kind = "asked_then_assent" if ASSENT.match(text) else "asked_then_reply"
                        add(kind, stamp, text[:EXCERPT], before=previous[-EXCERPT:])
                error_streak = 0
            elif event[0] == "assistant":
                last_assistant = (stamp, event[2])
            elif event[0] == "call":
                _, _, call_id, name, args = event
                body = command_text(name, args)
                calls[call_id] = (name, body)
                calls[None] = (name, body)
                for kind, pattern in CALL_SIGNALS.items():
                    if pattern.match(name):
                        add(kind, stamp, body[:EXCERPT])
                for kind, pattern in COMMAND_SIGNALS.items():
                    if isinstance(args, dict) and pattern.search(body):
                        add(f"cmd_{kind}", stamp, excerpt(body, pattern.search(body)))
            elif event[0] == "result":
                _, _, call_id, failed, text = event
                name, body = calls.get(call_id) or calls.get(None) or ("", "")
                head = text[:3000]
                if failed:
                    error_streak += 1
                    digest = hashlib.sha1((name + re.sub(r"\s+", " ", body)[:600]).encode()).hexdigest()
                    repeats = sum(1 for item in recent if item == digest)
                    recent.append(digest)
                    if repeats >= 1:
                        add("repeat_failed_call", stamp, f"{name}: {body[:260]} => {head[:160]}", repeats=repeats + 1)
                    if error_streak == 4:
                        add("error_streak", stamp, f"{name}: {body[:260]} => {head[:160]}")
                    for kind, pattern in RESULT_SIGNALS.items():
                        match = pattern.search(head)
                        if match and kind != "killed_wrong":
                            add(f"err_{kind}", stamp, f"{name}: {body[:260]} => {excerpt(head, match)[:260]}")
                else:
                    error_streak = 0
                    for kind in ("guard_denial", "hook_denial", "skill_error"):
                        match = RESULT_SIGNALS[kind].search(head[:600])
                        if match and name not in ("Read", "Grep", "read_file", "view_file"):
                            add(f"err_{kind}", stamp, f"{name}: {body[:260]} => {excerpt(head, match)[:260]}")
    except OSError as error:
        return {"harness": harness, "path": path_text, "error": str(error), "signals": []}
    session = path.stem
    if harness == "antigravity":
        session = path.parents[2].name
    models = meta.get("models") or {}
    return {
        "harness": harness,
        "session": session,
        "path": path_text,
        "project": meta.get("project"),
        "model": max(models, key=models.get) if models else None,
        "subagent": "/subagents/" in path_text or delegated,
        "started": first_stamp,
        "ended": last_stamp,
        "user_turns": user_turns,
        "first_user": first_user,
        "final": last_assistant[1][-900:],
        "final_asks": bool(ASK_TAIL.search(last_assistant[1][-700:])),
        "signals": signals,
    }


def discover(home: Path) -> list[tuple[str, Path]]:
    found: list[tuple[str, Path]] = []
    projects = home / ".claude/projects"
    if projects.is_dir():
        for project in projects.iterdir():
            if project.is_dir():
                found += [("claude", item) for item in project.glob("*.jsonl")]
                found += [("claude", item) for item in project.glob("*/subagents/**/*.jsonl")]
    for name in ("sessions", "archived_sessions"):
        found += [("codex", item) for item in (home / ".codex" / name).rglob("*.jsonl")]
    found += [("pi", item) for item in (home / ".pi/agent/sessions").rglob("*.jsonl")]
    brains = [home / ".gemini/antigravity-cli/brain"]
    brains += list((home / ".t3/userdata/providers/antigravity").glob("*/antigravity-acp/brain"))
    for brain in brains:
        found += [("antigravity", item) for item in brain.glob("*/.system_generated/logs/transcript.jsonl")]
    return found


def show(target: str, home: Path, limit: int) -> int:
    """Print one session as condensed text for a reader or a scanner agent."""
    matches = [(harness, path) for harness, path in discover(home) if target in str(path)]
    if not matches:
        print(f"no session matches {target}", file=sys.stderr)
        return 1
    harness, path = matches[0]
    lines = [f"# {harness} {path}"]
    for event in READERS[harness](path, {}):
        stamp = event[1][:19]
        if event[0] == "user":
            text = clean_user_text(event[2])
            if text:
                lines.append(f"[{stamp}] USER: {text[:2400]}")
        elif event[0] == "assistant":
            lines.append(f"[{stamp}] AGENT: {event[2][:1600]}")
        elif event[0] == "call":
            lines.append(f"[{stamp}] CALL {event[3]}: {command_text(event[3], event[4])[:420]}")
        else:
            mark = "ERROR" if event[3] else "ok"
            body = event[4].strip()
            keep = 420 if event[3] else 140
            lines.append(f"[{stamp}] RESULT {mark}: {body[:keep]}")
    text = "\n".join(lines)
    if len(text) > limit:
        half = limit // 2
        text = f"{text[:half]}\n\n... {len(text) - limit} characters omitted ...\n\n{text[-half:]}"
    print(text)
    return 0


SLEEP_CMD_RE = re.compile(r"(?:^|[;&|]\s*|\bdo\s+)sleep\s+(\d+(?:\.\d+)?)\b")
CODEX_EXIT_RE = re.compile(r"^(?:Process exited with code|Exit code:)\s*([1-9]\d*)\s*$", re.MULTILINE)
QUOTA_RE = re.compile(r"(?:5-hour limit|five-hour|usage limit|rate limit|quota exceeded)", re.IGNORECASE)
MAX_SINGLE_CALL_SECONDS = 86400.0
READ_TOOLS = {"Read", "read_file", "view_file"}
WAIT_TOOLS = {"write_stdin", "wait_agent", "task_wait"}


def parse_timestamp(raw: Any) -> float | None:
    if isinstance(raw, (int, float)):
        val = float(raw)
        if val > 1e12:
            val /= 1000.0
        return val if val > 0 else None
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc).timestamp()


def decode_json_maybe(raw: Any) -> Any:
    if isinstance(raw, str):
        stripped = raw.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            try:
                return json.loads(stripped)
            except json.JSONDecodeError:
                return raw
    return raw


def parse_declared_sleep(command: str) -> float:
    total = 0.0
    for match in SLEEP_CMD_RE.finditer(command):
        try:
            total += float(match.group(1))
        except ValueError:
            continue
    return total


def normalize_shell_label(command: str) -> str:
    first_line = command.strip().splitlines()[0] if command.strip() else ""
    try:
        tokens = shlex.split(first_line)
    except ValueError:
        tokens = first_line.split()
    kept: list[str] = []
    for tok in tokens:
        if tok in ("&&", "||", "|", ";"):
            break
        if "=" in tok and not tok.startswith("-") and not kept:
            continue
        if tok.startswith("-"):
            continue
        base = os.path.basename(tok) if "/" in tok else tok
        if base:
            kept.append(base[:32])
        if len(kept) == 2:
            break
    return "shell:" + " ".join(kept) if kept else "shell"


def safe_tool_label(name: str, args: Any, command: str) -> str:
    lower = name.lower()
    if lower in ("bash", "exec_command", "run_command", "local_shell_call", "shell"):
        return normalize_shell_label(command)
    if lower in ("write_stdin",):
        return "wait:write_stdin"
    if lower in ("js_repl", "custom_tool_call"):
        return f"custom:{name}"
    return name or "unknown"


def extract_call_details(name: str, raw_args: Any) -> tuple[str, str | None, str | None, float, bool]:
    decoded = decode_json_maybe(raw_args)
    command = ""
    call_cwd: str | None = None
    read_path: str | None = None
    is_wait = name in WAIT_TOOLS
    if isinstance(decoded, dict):
        for key in ("workdir", "cwd", "Cwd"):
            val = decoded.get(key)
            if isinstance(val, str) and val.strip():
                call_cwd = val.strip().strip('"')
                break
        for key in ("cmd", "command", "CommandLine", "script", "input"):
            val = decoded.get(key)
            if isinstance(val, str) and val.strip():
                nested = decode_json_maybe(val)
                if isinstance(nested, dict):
                    for nkey in ("cmd", "command", "script"):
                        nval = nested.get(nkey)
                        if isinstance(nval, str) and nval.strip():
                            command = nval
                            break
                    if not call_cwd:
                        for nkey in ("workdir", "cwd"):
                            nval = nested.get(nkey)
                            if isinstance(nval, str) and nval.strip():
                                call_cwd = nval.strip()
                                break
                else:
                    command = val
                break
        if name in READ_TOOLS:
            for key in ("file_path", "Path", "path", "AbsolutePath"):
                val = decoded.get(key)
                if isinstance(val, str) and val.strip():
                    read_path = val.strip()
                    break
        if name == "write_stdin" and not decoded.get("chars"):
            is_wait = True
    elif isinstance(decoded, str):
        command = decoded
    declared_sleep = parse_declared_sleep(command) if command else 0.0
    label = safe_tool_label(name, decoded, command)
    return label, call_cwd, read_path, declared_sleep, is_wait


def codex_structured_failed(raw_output: Any) -> bool:
    if isinstance(raw_output, dict):
        code = raw_output.get("exit_code")
        if isinstance(code, int) and code != 0:
            return True
        meta = raw_output.get("metadata")
        if isinstance(meta, dict):
            mcode = meta.get("exit_code")
            if isinstance(mcode, int) and mcode != 0:
                return True
        return bool(raw_output.get("is_error"))
    if not isinstance(raw_output, str):
        return False
    decoded = decode_json_maybe(raw_output)
    if isinstance(decoded, dict):
        return codex_structured_failed(decoded)
    head = raw_output[:1200]
    tail = raw_output[-800:] if len(raw_output) > 1200 else ""
    for chunk in (head, tail):
        if CODEX_EXIT_RE.search(chunk):
            return True
    return False


def discover_worktrees(project_root: Path, home: Path) -> list[Path]:
    roots: list[Path] = []
    seen: set[Path] = {project_root}
    try:
        proc = subprocess.run(
            ["git", "-C", str(project_root), "worktree", "list", "--porcelain"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                if line.startswith("worktree "):
                    candidate = Path(line[len("worktree ") :].strip()).resolve()
                    if candidate not in seen:
                        seen.add(candidate)
                        roots.append(candidate)
    except OSError:
        pass
    t3_wt = home / ".t3" / "worktrees"
    prefix = f"{project_root.name}-"
    if t3_wt.is_dir():
        for entry in sorted(t3_wt.iterdir()):
            if entry.is_dir() and entry.name.startswith(prefix):
                resolved = entry.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    roots.append(resolved)
    return roots


def classify_cwd(
    raw_cwd: str | None,
    project_root: Path,
    worktree_roots: list[Path],
    home: Path,
) -> tuple[str | None, str | None]:
    if not raw_cwd:
        return None, None
    try:
        resolved = Path(raw_cwd).expanduser().resolve()
    except OSError:
        return None, None
    if resolved == project_root or resolved.is_relative_to(project_root):
        return "primary", str(project_root)
    for wt in worktree_roots:
        if resolved == wt or resolved.is_relative_to(wt):
            return "worktree", str(wt)
    t3_wt_dir = (home / ".t3" / "worktrees").resolve()
    if resolved.is_relative_to(t3_wt_dir):
        rel = resolved.relative_to(t3_wt_dir)
        if rel.parts and rel.parts[0].startswith(f"{project_root.name}-"):
            return "worktree", str(t3_wt_dir / rel.parts[0])
    return "other", None


def merge_intervals(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not intervals:
        return []
    ordered = sorted(intervals)
    merged: list[tuple[float, float]] = [ordered[0]]
    for start, end in ordered[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def intervals_duration(intervals: list[tuple[float, float]]) -> float:
    return sum(end - start for start, end in merge_intervals(intervals))


def subtract_intervals_duration(
    target: list[tuple[float, float]],
    mask: list[tuple[float, float]],
) -> float:
    t_merged = merge_intervals(target)
    m_merged = merge_intervals(mask)
    if not t_merged:
        return 0.0
    if not m_merged:
        return sum(e - s for s, e in t_merged)
    total = 0.0
    idx = 0
    for ts, te in t_merged:
        cur = ts
        while idx < len(m_merged) and m_merged[idx][1] <= cur:
            idx += 1
        j = idx
        while j < len(m_merged) and m_merged[j][0] < te:
            ms, me = m_merged[j]
            if ms > cur:
                total += ms - cur
            cur = max(cur, me)
            if cur >= te:
                break
            j += 1
        if cur < te:
            total += te - cur
    return total


def sanitize_read_path(raw_path: str, project_root: Path) -> str:
    try:
        resolved = Path(raw_path).expanduser().resolve()
        if resolved.is_relative_to(project_root):
            return resolved.relative_to(project_root).as_posix()
    except OSError:
        pass
    digest = hashlib.sha1(raw_path.encode("utf-8", errors="ignore")).hexdigest()[:8]
    return f"<external:{os.path.basename(raw_path)}:{digest}>"


def scan_time_file(job: tuple[str, str, str, list[str], str, float | None, bool]) -> dict[str, Any]:
    harness, path_text, project_root_s, worktree_strs, home_s, cutoff_ts, include_excerpts = job
    path = Path(path_text)
    project_root = Path(project_root_s)
    worktrees = [Path(w) for w in worktree_strs]
    home = Path(home_s)

    session_id = path.parents[2].name if harness == "antigravity" else path.stem
    session_cwd: str | None = None
    turn_cwd: str | None = None
    subagent = "/subagents/" in path_text
    pi_child_ids: list[str] = []

    pending_calls: dict[str, dict[str, Any]] = {}
    seen_call_ids: set[str] = set()
    paired_calls: list[dict[str, Any]] = []
    unmatched_results = 0
    clock_anomalies = 0
    quota_events = 0
    timeout_events = 0
    ag_calls = 0
    ag_errors = 0
    ag_sleeps = 0
    matched_kinds: set[str] = set()
    matched_worktrees: set[str] = set()
    saw_any_cwd = False

    def record_cwd(raw: str | None) -> tuple[str | None, str | None]:
        nonlocal saw_any_cwd
        if raw:
            saw_any_cwd = True
        kind, wt = classify_cwd(raw, project_root, worktrees, home)
        if kind in ("primary", "worktree"):
            matched_kinds.add(kind)
            if kind == "worktree" and wt:
                matched_worktrees.add(wt)
        return kind, wt

    try:
        if harness == "claude":
            msg_seq = 0
            for rec in records(path):
                if rec.get("isSidechain"):
                    subagent = True
                rec_cwd = rec.get("cwd") if isinstance(rec.get("cwd"), str) else None
                if rec_cwd:
                    if session_cwd is None:
                        session_cwd = rec_cwd
                    record_cwd(rec_cwd)
                ts = parse_timestamp(rec.get("timestamp"))
                kind = rec.get("type")
                if kind == "assistant":
                    message = rec.get("message") or {}
                    batch_key = message.get("id") or rec.get("requestId")
                    if not isinstance(batch_key, str) or not batch_key:
                        msg_seq += 1
                        batch_key = f"msg:{msg_seq}"
                    for block in message.get("content") or []:
                        if not isinstance(block, dict):
                            continue
                        if block.get("type") == "text":
                            txt = block.get("text") or ""
                            if isinstance(txt, str) and QUOTA_RE.search(txt):
                                quota_events += 1
                        elif block.get("type") == "tool_use":
                            cid = block.get("id")
                            if not isinstance(cid, str) or not cid or cid in seen_call_ids:
                                continue
                            seen_call_ids.add(cid)
                            name = block.get("name") or ""
                            args = block.get("input") or {}
                            label, call_cwd, read_path, sleep_s, is_wait = extract_call_details(name, args)
                            eff_cwd = call_cwd or rec_cwd or session_cwd
                            ckind, _ = record_cwd(eff_cwd)
                            pending_calls[cid] = {
                                "id": cid,
                                "batch_key": batch_key,
                                "start": ts,
                                "name": name,
                                "label": label,
                                "cwd_kind": ckind,
                                "read_path": read_path,
                                "declared_sleep": sleep_s,
                                "is_wait": is_wait,
                                "excerpt": command_text(name, args)[:200] if include_excerpts else None,
                            }
                elif kind == "user":
                    message = rec.get("message") or {}
                    content = message.get("content")
                    if isinstance(content, str) and any(m in content.lower()[:2000] for m in DELEGATE):
                        subagent = True
                    if isinstance(content, list):
                        for block in content:
                            if not isinstance(block, dict) or block.get("type") != "tool_result":
                                continue
                            cid = block.get("tool_use_id")
                            if not isinstance(cid, str) or not cid:
                                unmatched_results += 1
                                continue
                            call = pending_calls.pop(cid, None)
                            if call is None:
                                unmatched_results += 1
                                continue
                            res_text = flatten(block.get("content"))
                            failed = bool(block.get("is_error"))
                            if RESULT_SIGNALS["timeout"].search(res_text[:2000]):
                                timeout_events += 1
                            if QUOTA_RE.search(res_text[:2000]):
                                quota_events += 1
                            call["end"] = ts
                            call["failed"] = failed
                            call["result_chars"] = len(res_text)
                            paired_calls.append(call)

        elif harness == "codex":
            turn_idx = 0
            in_turn_batch = 0
            for rec in records(path):
                ts = parse_timestamp(rec.get("timestamp"))
                rtype = rec.get("type")
                payload = rec.get("payload")
                if not isinstance(payload, dict):
                    continue
                if rtype == "session_meta":
                    if isinstance(payload.get("cwd"), str):
                        session_cwd = payload["cwd"]
                        record_cwd(session_cwd)
                    src = payload.get("source")
                    if (isinstance(src, dict) and src.get("subagent") is not None) or payload.get("thread_source") == "subagent":
                        subagent = True
                    continue
                if rtype == "turn_context":
                    turn_idx += 1
                    in_turn_batch = 0
                    if isinstance(payload.get("cwd"), str):
                        turn_cwd = payload["cwd"]
                        record_cwd(turn_cwd)
                    continue
                if rtype != "response_item":
                    continue
                pkind = payload.get("type")
                if pkind == "message":
                    txt = flatten(payload.get("content"))
                    if payload.get("role") == "user":
                        in_turn_batch += 1
                        if any(m in txt.lower()[:2000] for m in DELEGATE):
                            subagent = True
                    elif payload.get("role") == "assistant" and QUOTA_RE.search(txt[:2000]):
                        quota_events += 1
                elif pkind in ("custom_tool_call", "function_call", "local_shell_call"):
                    cid = payload.get("call_id")
                    if not isinstance(cid, str) or not cid or cid in seen_call_ids:
                        continue
                    seen_call_ids.add(cid)
                    name = payload.get("name") or pkind
                    raw_args = payload.get("input") or payload.get("arguments") or payload.get("action") or ""
                    label, call_cwd, read_path, sleep_s, is_wait = extract_call_details(name, raw_args)
                    eff_cwd = call_cwd or turn_cwd or session_cwd
                    ckind, _ = record_cwd(eff_cwd)
                    pending_calls[cid] = {
                        "id": cid,
                        "batch_key": f"t:{turn_idx}:{in_turn_batch}",
                        "start": ts,
                        "name": name,
                        "label": label,
                        "cwd_kind": ckind,
                        "read_path": read_path,
                        "declared_sleep": sleep_s,
                        "is_wait": is_wait,
                        "excerpt": command_text(name, decode_json_maybe(raw_args))[:200] if include_excerpts else None,
                    }
                elif pkind in ("custom_tool_call_output", "function_call_output"):
                    cid = payload.get("call_id")
                    if not isinstance(cid, str) or not cid:
                        unmatched_results += 1
                        continue
                    call = pending_calls.pop(cid, None)
                    if call is None:
                        unmatched_results += 1
                        continue
                    raw_out = payload.get("output")
                    res_text = flatten(raw_out)
                    failed = codex_structured_failed(raw_out)
                    if RESULT_SIGNALS["timeout"].search(res_text[:2000]):
                        timeout_events += 1
                    if QUOTA_RE.search(res_text[:2000]):
                        quota_events += 1
                    call["end"] = ts
                    call["failed"] = failed
                    call["result_chars"] = len(res_text)
                    paired_calls.append(call)

        elif harness == "pi":
            msg_seq = 0
            for rec in records(path):
                ts = parse_timestamp(rec.get("timestamp"))
                rtype = rec.get("type")
                if rtype == "session":
                    if isinstance(rec.get("id"), str):
                        session_id = rec["id"]
                    if isinstance(rec.get("cwd"), str):
                        session_cwd = rec["cwd"]
                        record_cwd(session_cwd)
                    continue
                if rtype == "custom" and rec.get("customType") == "managed-subagent-result":
                    data = rec.get("data")
                    if isinstance(data, dict):
                        stats = data.get("stats")
                        if isinstance(stats, dict) and isinstance(stats.get("sessionId"), str):
                            pi_child_ids.append(stats["sessionId"])
                    continue
                if rtype != "message":
                    continue
                message = rec.get("message")
                if not isinstance(message, dict):
                    continue
                role = message.get("role")
                content = message.get("content")
                if role == "assistant" and isinstance(content, list):
                    msg_seq += 1
                    batch_key = f"pi:{msg_seq}"
                    for block in content:
                        if not isinstance(block, dict):
                            continue
                        if block.get("type") == "toolCall":
                            cid = block.get("id")
                            if not isinstance(cid, str) or not cid or cid in seen_call_ids:
                                continue
                            seen_call_ids.add(cid)
                            name = block.get("name") or ""
                            args = block.get("arguments") or {}
                            label, call_cwd, read_path, sleep_s, is_wait = extract_call_details(name, args)
                            eff_cwd = call_cwd or session_cwd
                            ckind, _ = record_cwd(eff_cwd)
                            pending_calls[cid] = {
                                "id": cid,
                                "batch_key": batch_key,
                                "start": ts,
                                "name": name,
                                "label": label,
                                "cwd_kind": ckind,
                                "read_path": read_path,
                                "declared_sleep": sleep_s,
                                "is_wait": is_wait,
                                "excerpt": command_text(name, args)[:200] if include_excerpts else None,
                            }
                elif role == "toolResult":
                    cid = message.get("toolCallId")
                    if not isinstance(cid, str) or not cid:
                        unmatched_results += 1
                        continue
                    call = pending_calls.pop(cid, None)
                    if call is None:
                        unmatched_results += 1
                        continue
                    res_text = flatten(content)
                    failed = bool(message.get("isError"))
                    if RESULT_SIGNALS["timeout"].search(res_text[:2000]):
                        timeout_events += 1
                    if QUOTA_RE.search(res_text[:2000]):
                        quota_events += 1
                    call["end"] = ts
                    call["failed"] = failed
                    call["result_chars"] = len(res_text)
                    paired_calls.append(call)

        elif harness == "antigravity":
            for rec in records(path):
                ts = parse_timestamp(rec.get("created_at"))
                if cutoff_ts is not None and ts is not None and ts < cutoff_ts:
                    continue
                rtype = rec.get("type")
                content = rec.get("content") or ""
                if rtype == "USER_INPUT" and isinstance(content, str):
                    if any(m in content.lower()[:2000] for m in DELEGATE):
                        subagent = True
                    if str(project_root) in content:
                        record_cwd(str(project_root))
                elif rtype == "PLANNER_RESPONSE":
                    for call in rec.get("tool_calls") or []:
                        if not isinstance(call, dict):
                            continue
                        args = call.get("args") or {}
                        name = call.get("name") or ""
                        _, call_cwd, read_path, sleep_s, _ = extract_call_details(name, args)
                        if call_cwd:
                            record_cwd(call_cwd)
                        elif read_path:
                            record_cwd(str(Path(read_path).parent))
                        ag_calls += 1
                        if sleep_s > 0:
                            ag_sleeps += 1
                elif rtype == "GENERIC":
                    err_txt = (content if isinstance(content, str) else "") + (
                        "\n" + rec["error"] if isinstance(rec.get("error"), str) else ""
                    )
                    if rec.get("status") == "ERROR":
                        ag_errors += 1
                    if QUOTA_RE.search(err_txt[:1500]):
                        quota_events += 1
    except OSError:
        return {"matched": False, "unresolved": False, "error": True}

    if not matched_kinds:
        return {
            "matched": False,
            "unresolved": not saw_any_cwd,
            "pi_child_ids": pi_child_ids,
        }

    filtered_calls: list[dict[str, Any]] = []
    for call in paired_calls:
        if call["cwd_kind"] not in ("primary", "worktree"):
            continue
        start = call.get("start")
        end = call.get("end")
        if start is None or end is None:
            clock_anomalies += 1
            continue
        if end < start or (end - start) > MAX_SINGLE_CALL_SECONDS:
            clock_anomalies += 1
            continue
        if cutoff_ts is not None:
            if end < cutoff_ts:
                continue
            start = max(start, cutoff_ts)
        call["start"] = start
        call["end"] = end
        call["duration"] = end - start
        filtered_calls.append(call)

    return {
        "matched": True,
        "unresolved": False,
        "harness": harness,
        "session_id": session_id,
        "subagent": subagent,
        "pi_child_ids": pi_child_ids,
        "primary": "primary" in matched_kinds,
        "worktrees": sorted(matched_worktrees),
        "calls": filtered_calls,
        "unmatched_calls": sum(1 for c in pending_calls.values() if c["cwd_kind"] in ("primary", "worktree")),
        "unmatched_results": unmatched_results,
        "clock_anomalies": clock_anomalies,
        "quota_events": quota_events,
        "timeout_events": timeout_events,
        "ag_calls": ag_calls if harness == "antigravity" else 0,
        "ag_errors": ag_errors if harness == "antigravity" else 0,
        "ag_sleeps": ag_sleeps if harness == "antigravity" else 0,
    }


def analyze_time(
    project: Path,
    home: Path,
    days: float,
    top_n: int,
    include_excerpts: bool,
) -> dict[str, Any]:
    project_root = project.expanduser().resolve()
    worktrees = discover_worktrees(project_root, home)
    cutoff_ts = (time.time() - days * 86400.0) if days > 0 else None

    discovered = discover(home)
    jobs: list[tuple[str, str, str, list[str], str, float | None, bool]] = []
    wt_strs = [str(w) for w in worktrees]
    for harness, path in discovered:
        try:
            stat = path.stat()
        except OSError:
            continue
        if cutoff_ts is not None and stat.st_mtime < cutoff_ts - 86400.0:
            continue
        jobs.append((harness, str(path), str(project_root), wt_strs, str(home), cutoff_ts, include_excerpts))

    results: list[dict[str, Any]] = []
    workers = min(max(1, (os.cpu_count() or 4) - 4), max(1, len(jobs)))
    if len(jobs) <= 8:
        results = [scan_time_file(job) for job in jobs]
    else:
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(scan_time_file, jobs, chunksize=4))

    pi_subagent_ids: set[str] = set()
    for res in results:
        pi_subagent_ids.update(res.get("pi_child_ids") or [])

    all_intervals: list[tuple[float, float]] = []
    fail_intervals: list[tuple[float, float]] = []
    ok_intervals: list[tuple[float, float]] = []
    sleep_intervals: list[tuple[float, float]] = []
    summed_session_union = 0.0
    solo_entries: list[dict[str, Any]] = []
    batch_entries: list[dict[str, Any]] = []
    read_counts: collections.Counter[str] = collections.Counter()
    read_chars: collections.Counter[str] = collections.Counter()
    worktree_session_counts: collections.Counter[str] = collections.Counter()

    matched_sessions = 0
    primary_sessions = 0
    worktree_sessions = 0
    unresolved_sessions = 0
    subagent_sessions = 0
    paired_count = 0
    unmatched_calls = 0
    unmatched_results = 0
    clock_anomalies = 0
    quota_events = 0
    timeout_events = 0
    explicit_sleep_count = 0
    explicit_sleep_declared = 0.0
    ag_sessions = 0
    ag_calls = 0
    ag_errors = 0
    ag_sleeps = 0
    by_harness: collections.Counter[str] = collections.Counter()

    for res in results:
        if not res.get("matched"):
            if res.get("unresolved"):
                unresolved_sessions += 1
            continue
        matched_sessions += 1
        harness = res["harness"]
        by_harness[harness] += 1
        if res["primary"]:
            primary_sessions += 1
        if res["worktrees"]:
            worktree_sessions += 1
            for wt in res["worktrees"]:
                worktree_session_counts[wt] += 1
        if res["subagent"] or (harness == "pi" and res["session_id"] in pi_subagent_ids):
            subagent_sessions += 1

        unmatched_calls += res["unmatched_calls"]
        unmatched_results += res["unmatched_results"]
        clock_anomalies += res["clock_anomalies"]
        quota_events += res["quota_events"]
        timeout_events += res["timeout_events"]

        if harness == "antigravity":
            ag_sessions += 1
            ag_calls += res["ag_calls"]
            ag_errors += res["ag_errors"]
            ag_sleeps += res["ag_sleeps"]
            continue

        calls = res["calls"]
        if not calls:
            continue
        session_intervals: list[tuple[float, float]] = []
        by_batch: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
        for call in calls:
            paired_count += 1
            iv = (call["start"], call["end"])
            session_intervals.append(iv)
            all_intervals.append(iv)
            if call["failed"]:
                fail_intervals.append(iv)
            else:
                ok_intervals.append(iv)
            if call["declared_sleep"] > 0:
                explicit_sleep_count += 1
                explicit_sleep_declared += call["declared_sleep"]
                sleep_intervals.append(iv)
            if call["read_path"]:
                key = sanitize_read_path(call["read_path"], project_root)
                read_counts[key] += 1
                read_chars[key] += call["result_chars"]
            by_batch[call["batch_key"]].append(call)

        summed_session_union += intervals_duration(session_intervals)

        for _, group in by_batch.items():
            ordered = sorted(group, key=lambda item: (item["start"], item["end"]))
            clusters: list[list[dict[str, Any]]] = []
            cluster_end = -1.0
            for item in ordered:
                if clusters and item["start"] < cluster_end:
                    clusters[-1].append(item)
                    cluster_end = max(cluster_end, item["end"])
                else:
                    clusters.append([item])
                    cluster_end = item["end"]
            for cluster in clusters:
                if len(cluster) == 1:
                    c = cluster[0]
                    entry: dict[str, Any] = {
                        "harness": harness,
                        "session": res["session_id"][:12],
                        "label": c["label"],
                        "seconds": round(c["duration"], 2),
                        "failed": c["failed"],
                        "is_wait": c["is_wait"],
                    }
                    if include_excerpts and c.get("excerpt"):
                        entry["excerpt"] = c["excerpt"]
                    solo_entries.append(entry)
                else:
                    b_start = min(c["start"] for c in cluster)
                    b_end = max(c["end"] for c in cluster)
                    labels = collections.Counter(c["label"] for c in cluster)
                    batch_entries.append(
                        {
                            "harness": harness,
                            "session": res["session_id"][:12],
                            "calls": len(cluster),
                            "seconds": round(b_end - b_start, 2),
                            "any_failed": any(c["failed"] for c in cluster),
                            "members": [f"{lbl}x{cnt}" if cnt > 1 else lbl for lbl, cnt in labels.most_common(6)],
                        }
                    )

    solo_entries.sort(key=lambda x: -x["seconds"])
    batch_entries.sort(key=lambda x: -x["seconds"])
    repeated_reads = [
        {"path": p, "reads": cnt, "chars": read_chars[p]}
        for p, cnt in read_counts.most_common(top_n)
        if cnt >= 3
    ]

    return {
        "project": str(project_root),
        "days": days,
        "attribution": {
            "primary_sessions": primary_sessions,
            "worktree_sessions": worktree_sessions,
            "worktrees": dict(worktree_session_counts.most_common()),
            "unresolved_sessions": unresolved_sessions,
        },
        "coverage": {
            "files_scanned": len(jobs),
            "matched_sessions": matched_sessions,
            "subagent_sessions": subagent_sessions,
            "by_harness": dict(by_harness),
            "paired_calls": paired_count,
            "unmatched_calls": unmatched_calls,
            "unmatched_results": unmatched_results,
            "clock_anomalies": clock_anomalies,
            "antigravity_count_only": {
                "sessions": ag_sessions,
                "calls": ag_calls,
                "errors": ag_errors,
                "explicit_sleeps": ag_sleeps,
                "note": "Antigravity logs expose call counts, not reliable per-call durations.",
            },
        },
        "totals": {
            "project_union_seconds": round(intervals_duration(all_intervals), 2),
            "summed_session_union_seconds": round(summed_session_union, 2),
            "failure_associated_seconds": round(intervals_duration(fail_intervals), 2),
            "failure_only_seconds": round(subtract_intervals_duration(fail_intervals, ok_intervals), 2),
            "explicit_sleep_requests": explicit_sleep_count,
            "explicit_sleep_declared_seconds": round(explicit_sleep_declared, 2),
            "explicit_sleep_elapsed_seconds": round(intervals_duration(sleep_intervals), 2),
            "quota_events": quota_events,
            "timeout_events": timeout_events,
        },
        "top_solo_calls": solo_entries[:top_n],
        "top_batches": batch_entries[:top_n],
        "repeated_reads": repeated_reads,
    }


def format_time_report(report: dict[str, Any]) -> str:
    cov = report["coverage"]
    tot = report["totals"]
    att = report["attribution"]
    lines = [
        f"# Tool-call timing audit: {report['project']} (last {report['days']} days)",
        "",
        "## Coverage & attribution",
        f"- Scanned: {cov['files_scanned']} files | Matched: {cov['matched_sessions']} sessions "
        f"(primary={att['primary_sessions']}, worktree={att['worktree_sessions']}, subagents={cov['subagent_sessions']}, no_cwd_files={att['unresolved_sessions']})",
        f"- Paired timed calls: {cov['paired_calls']} | Unmatched calls: {cov['unmatched_calls']} | "
        f"Unmatched results: {cov['unmatched_results']} | Clock anomalies: {cov['clock_anomalies']}",
        f"- Antigravity (count-only): {cov['antigravity_count_only']['sessions']} sessions, "
        f"{cov['antigravity_count_only']['calls']} calls, {cov['antigravity_count_only']['errors']} errors, "
        f"{cov['antigravity_count_only']['explicit_sleeps']} sleep calls",
        "",
        "## Totals (non-Antigravity timed harnesses)",
        f"- Project-wide interval union: {tot['project_union_seconds']} s",
        f"- Summed per-session union: {tot['summed_session_union_seconds']} s",
        f"- Failure-associated union: {tot['failure_associated_seconds']} s | Failure-only (not overlapped by success): {tot['failure_only_seconds']} s",
        f"- Explicit sleeps: {tot['explicit_sleep_requests']} requests ({tot['explicit_sleep_declared_seconds']} s declared, {tot['explicit_sleep_elapsed_seconds']} s elapsed)",
        f"- Quota events: {tot['quota_events']} | Timeout events: {tot['timeout_events']}",
    ]
    if report["top_solo_calls"]:
        lines += ["", "## Slowest solo calls", "| Seconds | Harness | Label | Failed |", "|---:|---|---|---|"]
        for item in report["top_solo_calls"][:10]:
            lines.append(f"| {item['seconds']} | {item['harness']} | `{item['label']}` | {item['failed']} |")
    if report["top_batches"]:
        lines += ["", "## Slowest parallel batches (grouped once)", "| Seconds | Calls | Harness | Members |", "|---:|---:|---|---|"]
        for item in report["top_batches"][:10]:
            lines.append(f"| {item['seconds']} | {item['calls']} | {item['harness']} | {', '.join(item['members'])} |")
    if report["repeated_reads"]:
        lines += ["", "## Repeated file reads (>=3)", "| Reads | Chars | Path |", "|---:|---:|---|"]
        for item in report["repeated_reads"][:10]:
            lines.append(f"| {item['reads']} | {item['chars']} | `{item['path']}` |")
    return "\n".join(lines)


def main() -> int:
    if sys.argv[1:2] == ["time"]:
        timer = argparse.ArgumentParser(
            prog="session_profiler.py time",
            description="Measure tool-call timing, parallel batches, sleeps, and repeated reads for one project.",
        )
        timer.add_argument("--project", type=Path, required=True, help="project root directory")
        timer.add_argument("--days", type=float, default=30, help="window in days (0 for all history)")
        timer.add_argument("--home", type=Path, default=Path.home())
        timer.add_argument("--top", type=int, default=15)
        timer.add_argument("--json", action="store_true", dest="as_json")
        timer.add_argument("--include-excerpts", action="store_true")
        options = timer.parse_args(sys.argv[2:])
        report = analyze_time(options.project, options.home, options.days, options.top, options.include_excerpts)
        if options.as_json:
            json.dump(report, sys.stdout, indent=2)
            print()
        else:
            print(format_time_report(report))
        return 0
    if sys.argv[1:2] == ["show"]:
        viewer = argparse.ArgumentParser(prog="session_profiler.py show", description=show.__doc__)
        viewer.add_argument("target", help="session id prefix or path fragment")
        viewer.add_argument("--home", type=Path, default=Path.home())
        viewer.add_argument("--limit", type=int, default=90000)
        options = viewer.parse_args(sys.argv[2:])
        return show(options.target, options.home, options.limit)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--days", type=float, default=60, help="only sessions modified in the last N days")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 4) - 6))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True, mode=0o700)
    cutoff = time.time() - args.days * 86400
    jobs = []
    for harness, path in discover(args.home):
        stat = path.stat()
        if stat.st_mtime >= cutoff:
            jobs.append((stat.st_size, harness, str(path)))
    jobs.sort(reverse=True)
    started = time.time()
    sessions = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for result in pool.map(scan, [(harness, path) for _, harness, path in jobs], chunksize=1):
            sessions.append(result)
    sessions.sort(key=lambda item: item.get("started") or "")
    totals: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    with (args.out / "sessions.jsonl").open("w") as handle:
        for session in sessions:
            handle.write(json.dumps(session) + "\n")
            for kind in {signal["kind"] for signal in session["signals"]}:
                totals[kind][session["harness"]] += 1
            for signal in session["signals"]:
                totals[signal["kind"]]["events"] += 1
    summary = {
        "days": args.days,
        "files": len(jobs),
        "bytes": sum(size for size, _, _ in jobs),
        "seconds": round(time.time() - started, 1),
        "by_harness": dict(collections.Counter(harness for _, harness, _ in jobs)),
        "signals": {kind: dict(counter) for kind, counter in sorted(totals.items(), key=lambda item: -item[1]["events"])},
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    json.dump(summary, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
