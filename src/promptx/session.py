"""Interview state and the logic that drives Claude, independent of the UI."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from .backends import Backend
from .prompts import GENERATE_SYSTEM, INTERVIEW_SCHEMA, INTERVIEW_SYSTEM, render_transcript

DELEGATE = "(you decide)"


@dataclass
class Question:
    question: str
    why: str = ""
    options: list[str] = field(default_factory=list)


@dataclass
class Round:
    done: bool
    understanding: str
    questions: list[Question]


@dataclass
class Session:
    idea: str
    backend: Backend
    max_questions: int = 3
    max_rounds: int = 5
    turns: list[tuple[str, str]] = field(default_factory=list)
    revisions: list[str] = field(default_factory=list)
    rounds_done: int = 0

    def next_round(self) -> Round:
        """Ask Claude for the next batch of questions."""
        if self.rounds_done >= self.max_rounds:
            return Round(done=True, understanding="", questions=[])
        system = INTERVIEW_SYSTEM.format(
            max_questions=self.max_questions,
            round_no=self.rounds_done + 1,
            max_rounds=self.max_rounds,
        )
        data = self.backend.ask_json(system, render_transcript(self.idea, self.turns), INTERVIEW_SCHEMA)
        self.rounds_done += 1
        asked = {q for q, _ in self.turns}
        questions = [
            Question(q["question"].strip(), q.get("why", "").strip(), [o for o in q.get("options", []) if o.strip()])
            for q in data.get("questions", [])
            if q.get("question", "").strip() and q["question"].strip() not in asked
        ][: self.max_questions]
        done = bool(data.get("done")) or not questions
        return Round(done=done, understanding=data.get("understanding", "").strip(), questions=questions)

    def answer(self, question: Question, answer: str) -> None:
        self.turns.append((question.question, answer.strip() or DELEGATE))

    def generate(self) -> str:
        """Write the final XML prompt."""
        transcript = render_transcript(self.idea, self.turns, self.revisions)
        return clean_xml(self.backend.ask_text(GENERATE_SYSTEM, transcript))

    def revise(self, current: str, feedback: str) -> str:
        self.revisions.append(feedback.strip())
        transcript = render_transcript(self.idea, self.turns, self.revisions)
        transcript += f"\n\n<previous_draft>\n{current}\n</previous_draft>\n" \
                      "Rewrite the prompt applying every revision request."
        return clean_xml(self.backend.ask_text(GENERATE_SYSTEM, transcript))


_FENCE = re.compile(r"^```[a-zA-Z]*\s*\n(.*?)\n```\s*$", re.S)


def clean_xml(text: str) -> str:
    """Strip markdown fences or chatter around the <prompt> element."""
    text = text.strip()
    m = _FENCE.match(text)
    if m:
        text = m.group(1).strip()
    start, end = text.find("<prompt"), text.rfind("</prompt>")
    if start != -1 and end != -1:
        text = text[start : end + len("</prompt>")]
    return text


def xml_problem(text: str) -> str | None:
    """Return None if ``text`` is well-formed XML, else the parser's message."""
    try:
        ET.fromstring(text)
        return None
    except ET.ParseError as exc:
        return str(exc)


def resolve_answer(raw: str, options: list[str]) -> str:
    """Turn '2' or '1,3' into the option text; anything else is free text."""
    raw = raw.strip()
    if not raw:
        return DELEGATE
    parts = [p.strip() for p in raw.split(",")]
    if options and all(p.isdigit() and 1 <= int(p) <= len(options) for p in parts):
        return "; ".join(options[int(p) - 1] for p in parts)
    return raw
