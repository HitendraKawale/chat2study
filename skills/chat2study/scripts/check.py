#!/usr/bin/env python3
"""Check a study pack against its transcript.

  check.py DIR     DIR holds transcript/, notes.md, map.md and quiz.md

Fails when a citation points at a turn that does not exist, a note or answer has
no citation, or the map draws an arrow to a box it never defined. Also prints how
much of the chat the notes cite, so a pack made from only the opening is easy to spot.
It cannot tell whether a cited turn supports the sentence. That needs reading.

Python 3.9+, standard library only. Reads local files and never uses the network.
"""
import re
import sys
from pathlib import Path

CITE = re.compile(r"\[(T\d+(?:\s*,\s*T\d+)*)\]")
OWN_WORDS = {"check this", "next"}  # sections the agent adds from outside the chat


def cited(text):
    return [int(n) for group in CITE.findall(text) for n in re.findall(r"\d+", group)]


def without_code(text):
    return re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)


def check_notes(text):
    section, problems = "", []
    # A block is one bullet or one paragraph, joined with its wrapped lines.
    for block in re.split(r"\n\s*\n|\n(?=[-*] |#)", without_code(text)):
        block = block.strip()
        if block.startswith("#"):
            section = block.lstrip("# ").splitlines()[0].strip().lower()
        elif block.startswith(("- ", "* ")) and section not in OWN_WORDS and not cited(block):
            problems.append(f"notes.md: no citation on: {block[:70]}")
    return problems


def check_map(text):
    found = re.search(r"^```mermaid\n(.*?)^```", text, re.S | re.M)
    if not found:
        return ["map.md: no mermaid block"]
    body = found.group(1)
    boxes = dict(re.findall(r'\b(\w+)\["([^"]*)"\]', body))
    arrows = re.findall(r'(\w+)(?:\["[^"]*"\])?\s*-->\s*(?:\|[^|]*\|)?\s*(\w+)', body)
    problems = [f"map.md: arrow uses undefined box {n}" for n in sorted({x for a in arrows for x in a} - set(boxes))]
    problems += [f"map.md: box {n} has no arrow" for n in boxes if not any(n in a for a in arrows)]
    problems += [f"map.md: box {n} names no turn" for n, label in boxes.items() if not re.search(r"\bT\d+\b", label)]
    return problems


def check_quiz(text):
    problems, questions = [], re.split(r"^### ", text, flags=re.M)[1:]
    if not questions:
        problems.append("quiz.md: no questions")
    for q in questions:
        name = q.splitlines()[0][:60]
        answer = re.search(r"<details>(.*?)</details>", q, re.S)
        if not answer:
            problems.append(f"quiz.md: no answer for: {name}")
        elif not cited(answer.group(1)):
            problems.append(f"quiz.md: no citation in the answer to: {name}")
    return problems, len(questions)


def main():
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    root = Path(sys.argv[1]).expanduser()
    parts = sorted((root / "transcript").glob("part-*.md"))
    missing = [n for n in ("notes.md", "map.md", "quiz.md") if not (root / n).is_file()]
    if missing or not parts:
        sys.exit("Missing: " + ", ".join(missing + ([] if parts else ["transcript/"])))

    source = "\n".join(p.read_text(encoding="utf-8") for p in parts)
    turns = {int(n) for n in re.findall(r"^## T(\d+) (?:user|assistant)$", source, re.M)}
    notes, chart, quiz = ((root / n).read_text(encoding="utf-8") for n in ("notes.md", "map.md", "quiz.md"))

    quiz_problems, count = check_quiz(quiz)
    problems = check_notes(notes) + check_map(chart) + quiz_problems
    in_map = [int(n) for n in re.findall(r"\bT(\d+)\b", chart)]
    for name, numbers in (("notes.md", cited(notes)), ("map.md", in_map), ("quiz.md", cited(quiz))):
        problems += [f"{name}: T{n} is not in the transcript" for n in sorted(set(numbers) - turns)]

    used, last = set(cited(notes)) & turns, max(turns, default=0)
    print(f"{len(turns)} turns, {len(used)} cited in the notes, {count} quiz questions")
    edges = [0, *sorted(used), last + 1]
    gap = max(zip(edges, edges[1:]), key=lambda pair: pair[1] - pair[0])
    if gap[1] - gap[0] > max(6, last // 5):
        print(f"Longest stretch with no notes: T{gap[0] + 1} to T{gap[1] - 1}. Reread it, or confirm it holds nothing to learn.")
    if problems:
        print("\n".join(problems))
        sys.exit(1)
    print("All citations resolve.")


if __name__ == "__main__":
    main()
