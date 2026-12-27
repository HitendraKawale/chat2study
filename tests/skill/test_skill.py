"""Tests for skills/chat2study/scripts. Run: python3 -m unittest discover tests/skill"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "skills/chat2study/scripts"


def user(text, **extra):
    return {"type": "user", "timestamp": "2026-03-01T10:00:00Z", "message": {"content": text}, **extra}


def assistant(*blocks):
    return {"type": "assistant", "timestamp": "2026-03-01T10:01:00Z", "message": {"content": list(blocks)}}


def text(value):
    return {"type": "text", "text": value}


def codex(kind, **payload):
    return {"type": kind, "timestamp": "2026-03-01T10:00:00Z", "payload": payload}


class SkillCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)

    def run_script(self, name, *args, **env):
        base = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "CODEX"))}
        return subprocess.run([sys.executable, SCRIPTS / name, *map(str, args)], capture_output=True, text=True,
                              env={**base, "HOME": str(self.home), **env})

    def save(self, path, records):
        path = self.home / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")
        return path

    def export(self, records, name="s.jsonl"):
        out = self.home / "pack"
        result = self.run_script("transcript.py", "export", self.save(name, records), "--out", out)
        self.assertEqual(result.returncode, 0, result.stderr)
        info = json.loads(result.stdout)
        return info, "\n".join(Path(p).read_text(encoding="utf-8") for p in info["parts"])


class Transcript(SkillCase):
    def test_claude_keeps_everything_the_person_said(self):
        _, body = self.export([
            user("first question"),
            assistant({"type": "thinking", "thinking": "hidden"}, text("first answer")),
            assistant({"type": "tool_use", "id": "a", "name": "AskUserQuestion", "input": {}}),
            user([{"type": "tool_result", "tool_use_id": "a", "content": "x"}],
                 toolUseResult={"answers": {"Lock the table?": "No"}}),
            assistant(text("ok"), {"type": "tool_use", "id": "b", "name": "Bash", "input": {}}),
            user([{"type": "tool_result", "tool_use_id": "b", "content": "tool output"}]),
            {"type": "attachment", "attachment": {
                "type": "queued_command", "commandMode": "prompt", "prompt": "typed mid-turn"}},
        ])
        for kept in ("## T1 user\n\nfirst question", "Asked: Lock the table?\nAnswered: No", "typed mid-turn", "Bash x1"):
            self.assertIn(kept, body)
        for dropped in ("hidden", "tool output"):
            self.assertNotIn(dropped, body)

    def test_claude_drops_what_the_app_wrote(self):
        info, body = self.export([
            user("real <system-reminder>app note</system-reminder>words"),
            user("compacted", isCompactSummary=True),
            user("meta", isMeta=True),
            user("subagent", isSidechain=True),
            user("<task-notification>done</task-notification>"),
        ])
        self.assertEqual(info["turns"], 1)
        self.assertEqual(body, "## T1 user\n\nreal words\n")

    def test_codex_session(self):
        info, body = self.export([
            codex("session_meta", id="x"),
            codex("response_item", type="message", role="developer", content=[{"text": "rules"}]),
            codex("response_item", type="message", role="user", content=[{"text": "<environment_context>x"}]),
            codex("response_item", type="message", role="user", content=[{"text": "what is dmo"}]),
            codex("response_item", type="function_call", name="exec"),
            codex("response_item", type="message", role="assistant", content=[{"text": "a migration option"}]),
        ])
        self.assertEqual(info["turns"], 2)
        self.assertEqual(body, "## T1 user\n\nwhat is dmo\n\n## T2 assistant\n\na migration option\n\n(tools: exec x1)\n")

    def test_secrets_go_and_ordinary_code_stays(self):
        info, body = self.export([user(
            "key sk-abcdefghijklmnopqrstuvwx1234 and postgres://app:hunter2pass@db/x and API_KEY=abc123def456ghi789\n"
            "token = os.getenv('MY_TOKEN_1') and max_tokens: 4096"
        )])
        self.assertEqual(info["redacted"], 3)
        for secret in ("sk-abc", "hunter2pass", "abc123def"):
            self.assertNotIn(secret, body)
        self.assertIn("os.getenv('MY_TOKEN_1') and max_tokens: 4096", body)

    def test_long_turn_is_split_without_losing_text(self):
        info, body = self.export([user("start " + "x" * 130_000 + " end"), assistant(text("short"))])
        self.assertEqual(info["turns"], 2)
        self.assertGreaterEqual(len(info["parts"]), 3)
        self.assertEqual(body.count("x"), 130_000)
        self.assertLess(max(Path(p).stat().st_size for p in info["parts"]), 61_000)

    def test_export_will_not_overwrite(self):
        self.export([user("hello")])
        again = self.run_script("transcript.py", "export", self.home / "s.jsonl", "--out", self.home / "pack")
        self.assertNotEqual(again.returncode, 0)
        self.assertIn("already has files", again.stderr)

    def test_list_match_current_and_subagents(self):
        self.save(".claude/projects/p/aaaa-1.jsonl", [user("slow postgres query")])
        self.save(".claude_work/projects/p/bbbb-2.jsonl", [user("css grid")])
        self.save(".codex/sessions/2026/rollout-c.jsonl", [
            codex("session_meta", id="c", parent_thread_id="p"),
            codex("response_item", type="message", role="user", content=[{"text": "postgres subagent"}])])
        listed = self.run_script("transcript.py", "list", "--match", "POSTGRES").stdout
        self.assertIn("aaaa-1", listed)
        self.assertNotIn("bbbb-2", listed)
        self.assertNotIn("subagent", listed)
        current = self.run_script("transcript.py", "export", "current", "--out", self.home / "c",
                                  CLAUDE_CODE_SESSION_ID="bbbb-2")
        self.assertIn("css grid", current.stdout)


class Check(SkillCase):
    NOTES = "# Title\n\n## Ideas\n\n- A point\n  on two lines. [T1, T2]\n\n## Check this\n\n- Outside knowledge.\n"
    MAP = '```mermaid\nflowchart TD\n  a["One (T1)"]\n  b["Two (T2)"]\n  a -->|causes| b\n```\n'
    QUIZ = "### 1. Why?\n\n<details><summary>Answer</summary>\n\nBecause. [T2]\n</details>\n\nResult: not asked yet\n"

    def check(self, notes=NOTES, chart=MAP, quiz=QUIZ):
        for name, body in (("transcript/part-01.md", "## T1 user\n\nq\n\n## T2 assistant\n\na\n"),
                           ("notes.md", notes), ("map.md", chart), ("quiz.md", quiz)):
            path = self.home / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(body, encoding="utf-8")
        return self.run_script("check.py", self.home)

    def test_good_pack_passes(self):
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_each_fault_is_named(self):
        faults = {
            "T9 is not in the transcript": {"notes": self.NOTES.replace("T1, T2", "T9")},
            "no citation on": {"notes": self.NOTES.replace(" [T1, T2]", "")},
            "undefined box ghost": {"chart": self.MAP.replace("| b", "| ghost")},
            "names no turn": {"chart": self.MAP.replace(" (T1)", "")},
            "no answer for": {"quiz": "### 1. Why?\n"},
            "no citation in the answer": {"quiz": self.QUIZ.replace(" [T2]", "")},
        }
        for message, change in faults.items():
            with self.subTest(message):
                result = self.check(**change)
                self.assertEqual(result.returncode, 1)
                self.assertIn(message, result.stdout)


if __name__ == "__main__":
    unittest.main()
