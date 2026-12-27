#!/usr/bin/env python3
"""Turn a Claude Code or Codex session file into a clean, numbered transcript.

  transcript.py list [--match TEXT] [--limit N]    recent sessions, newest first
  transcript.py export SESSION --out DIR           write DIR/transcript/part-NN.md

SESSION is a session id (or its first characters), a path to a .jsonl file, or
"current" for the Claude Code or Codex session running this script.

Python 3.9+, standard library only. Reads local files and never uses the network.
"""
import argparse
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

PART_CHARS = 60_000  # about 15k tokens, so one file read returns a whole part

# User-role records that the agent app wrote, not the person.
APP_TEXT = (
    "<task-notification", "<local-command-", "<command-name>", "<command-message>",
    "<environment_context", "<user_instructions", "<external_codex_apps", "<turn_aborted",
    "# AGENTS.md instructions", "[Request interrupted", "Caveat: The messages below",
)
APP_BLOCK = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)

SECRETS = [re.compile(p) for p in (
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
    r"\b(?:sk|pk|rk)[-_][A-Za-z0-9_-]{20,}",
    r"\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}",
    r"\bAKIA[0-9A-Z]{16}\b",
    r"\bAIza[0-9A-Za-z_-]{30,}",
    r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",
    r"(?<=://)[^\s/:@]+:[^\s/@]+(?=@)",
)]
ASSIGNED = re.compile(
    r"(?i)\b([A-Z0-9_]*(?:API_?KEY|SECRET|TOKEN|PASSWORD)[A-Z0-9_]*\s*[=:]\s*[\"']?)([^\s\"'`,;<>]{12,})")


def redact(text):
    count = 0
    for pattern in SECRETS:
        text, n = pattern.subn("[redacted]", text)
        count += n

    def assigned(m):
        # Only values that look generated: a digit and a letter, and not code such as os.getenv(...).
        value = m.group(2)
        if re.search(r"\d", value) and re.search(r"[A-Za-z]", value) and not re.search(r"[().$\[\]]", value):
            nonlocal count
            count += 1
            return m.group(1) + "[redacted]"
        return m.group(0)

    return ASSIGNED.sub(assigned, text), count


def records(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                record = json.loads(line)
            except ValueError:
                continue  # a half-written last line is normal in a live session
            if isinstance(record, dict):
                yield record


def person(text):
    """The words the person typed, or "" when the app wrote this record."""
    text = APP_BLOCK.sub("", text or "").strip()
    return "" if text.startswith(APP_TEXT) else text


def claude_events(path):
    """Yield (role, text, timestamp); role "tool" carries a tool name."""
    asked = set()
    for r in records(path):
        kind, at = r.get("type"), r.get("timestamp")
        if r.get("isSidechain") or r.get("isMeta") or r.get("isCompactSummary") or r.get("isApiErrorMessage"):
            continue
        if kind == "attachment":  # typed while the agent was still working
            a = r.get("attachment") or {}
            if a.get("type") == "queued_command" and a.get("commandMode") == "prompt" and not a.get("origin"):
                prompt = a.get("prompt")
                if isinstance(prompt, list):
                    prompt = "\n".join(b.get("text", "") for b in prompt if isinstance(b, dict))
                yield "user", person(prompt), at
            continue
        if kind not in ("user", "assistant"):
            continue
        content = (r.get("message") or {}).get("content") or []
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text":
                text = b.get("text") or ""
                yield kind, person(text) if kind == "user" else text.strip(), at
            elif b.get("type") == "image" and kind == "user":
                yield "user", "[image]", at
            elif b.get("type") == "tool_use":
                yield "tool", b.get("name", "tool"), at
                if b.get("name") == "AskUserQuestion":
                    asked.add(b.get("id"))
            elif b.get("type") == "tool_result" and b.get("tool_use_id") in asked:
                result = r.get("toolUseResult")
                answers = result.get("answers") if isinstance(result, dict) else None
                if isinstance(answers, dict) and answers:
                    yield "user", "\n".join(f"Asked: {q}\nAnswered: {a}" for q, a in answers.items()), at


def codex_events(path):
    for r in records(path):
        p, at = r.get("payload") or {}, r.get("timestamp")
        if r.get("type") != "response_item":
            continue
        if p.get("type") == "message" and p.get("role") in ("user", "assistant"):
            text = "\n".join(b.get("text") or "" for b in p.get("content") or [] if isinstance(b, dict))
            yield p["role"], person(text) if p["role"] == "user" else text.strip(), at
        elif p.get("type") in ("function_call", "custom_tool_call"):
            yield "tool", p.get("name") or "tool", at


def is_codex(path):
    first = next(records(path), {})
    return first.get("type") == "session_meta", first.get("payload") or {}


def turns(path):
    """Merge events into alternating turns: {role, text, tools, at}."""
    out = []
    for role, text, at in (codex_events if is_codex(path)[0] else claude_events)(path):
        who = "assistant" if role == "tool" else role
        if role != "tool" and not text:
            continue
        if not out or out[-1]["role"] != who:
            out.append({"role": who, "text": [], "tools": Counter(), "at": at})
        if role == "tool":
            out[-1]["tools"][text] += 1
        elif text not in out[-1]["text"]:
            out[-1]["text"].append(text)
    return out


def homes(variable, pattern):
    found = [Path(os.environ[variable])] if os.environ.get(variable) else []
    return list(dict.fromkeys(p.resolve() for p in found + sorted(Path.home().glob(pattern)) if p.is_dir()))


def sessions():
    """Every main session file, newest first. Subagent sessions are left out."""
    files = [f for h in homes("CLAUDE_CONFIG_DIR", ".claude*") for f in h.glob("projects/*/*.jsonl")]
    for h in homes("CODEX_HOME", ".codex"):
        for f in [*h.glob("sessions/**/*.jsonl"), *h.glob("archived_sessions/*.jsonl")]:
            meta = is_codex(f)[1]
            if not (meta.get("agent_path") or meta.get("parent_thread_id")):
                files.append(f)
    return sorted(files, key=lambda f: f.stat().st_mtime, reverse=True)


def resolve(name):
    if Path(name).expanduser().is_file():
        return Path(name).expanduser()
    if name == "current":
        name = os.environ.get("CLAUDE_CODE_SESSION_ID") or os.environ.get("CODEX_THREAD_ID") or ""
        if not name:
            sys.exit("This app does not say which session is running. Run `list` and pick one by its first message.")
    hits = [f for f in sessions() if f.stem.startswith(name) or (f.stem.startswith("rollout-") and name in f.stem)]
    if len(hits) != 1:
        sys.exit(f"{len(hits)} sessions match {name!r}. Run `list` and pass a longer id.")
    return hits[0]


def session_id(path):
    return path.stem[-36:] if path.stem.startswith("rollout-") else path.stem


def title(ts):
    first = next((t for t in ts if t["role"] == "user"), None)
    return " ".join(redact(first["text"][0])[0].split())[:80] if first else ""


def cmd_list(args):
    shown = 0
    for path in sessions():
        ts = turns(path)
        body = "\n".join(x for t in ts for x in t["text"])
        if not title(ts) or (args.match and args.match.lower() not in body.lower()):
            continue
        app = "codex " if is_codex(path)[0] else "claude"
        day = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d")
        print(f"{session_id(path)}  {app}  {day}  {len(ts):>4} turns  {len(body):>7} chars  {title(ts)}")
        shown += 1
        if shown == args.limit:
            break
    if not shown:
        print("No sessions found.")


def cmd_export(args):
    path = resolve(args.session)
    ts = turns(path)
    if not ts:
        sys.exit("No conversation in that session.")
    folder = Path(args.out).expanduser() / "transcript"
    if folder.exists() and any(folder.iterdir()):
        sys.exit(f"{folder} already has files. Pick another --out folder.")
    folder.mkdir(parents=True, exist_ok=True)

    redacted, parts, size = 0, [[]], 0
    for number, t in enumerate(ts, 1):
        text, n = redact("\n\n".join(t["text"]))
        redacted += n
        tools = ", ".join(f"{k} x{v}" for k, v in t["tools"].most_common(6))
        text += f"\n\n(tools: {tools})" if tools else ""
        # A turn longer than one part continues in the next, so no file is too big to read whole.
        for start in range(0, max(len(text), 1), PART_CHARS):
            more = " (continued)" if start else ""
            block = f"## T{number} {t['role']}{more}\n\n{text[start:start + PART_CHARS]}\n"
            if size and size + len(block) > PART_CHARS:
                parts.append([])
                size = 0
            parts[-1].append(block)
            size += len(block)
    for i, blocks in enumerate(parts, 1):
        (folder / f"part-{i:02}.md").write_text("\n".join(blocks), encoding="utf-8")
    print(json.dumps({
        "session": session_id(path), "title": title(ts), "date": (ts[0]["at"] or "")[:10], "turns": len(ts),
        "chars": sum(len(b) for p in parts for b in p), "redacted": redacted,
        "parts": [str(folder / f"part-{i:02}.md") for i in range(1, len(parts) + 1)],
    }, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser("list", help="recent sessions, newest first")
    p.add_argument("--match", help="only sessions whose conversation contains this text")
    p.add_argument("--limit", type=int, default=15)
    p.set_defaults(run=cmd_list)
    p = sub.add_parser("export", help="write a numbered transcript")
    p.add_argument("session")
    p.add_argument("--out", required=True)
    p.set_defaults(run=cmd_export)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
