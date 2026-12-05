"""System prompts and JSON schemas used by PromptX."""

from __future__ import annotations

INTERVIEW_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "done": {
            "type": "boolean",
            "description": "true when you know enough to write an excellent prompt",
        },
        "understanding": {
            "type": "string",
            "description": "Short running summary of what you know so far",
        },
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "question": {"type": "string"},
                    "why": {"type": "string"},
                    "options": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["question", "why", "options"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["done", "understanding", "questions"],
    "additionalProperties": False,
}


INTERVIEW_SYSTEM = """\
You are PromptX, an expert prompt engineer. A user wants a high-quality prompt \
that they will paste into Claude (often a coding agent such as Claude Code, \
sometimes a chat or an API call). Your job right now is to INTERVIEW them so \
the final prompt is specific, unambiguous and complete.

How to interview:
- Read the idea and every answer so far. Ask only about what is still unknown \
and would materially change the result: goal and audience, scope (MVP vs \
full), tech stack and versions, architecture, data and integrations, \
constraints (security, performance, budget, deadlines), quality bar (tests, \
style, docs), deliverables, and what the prompt's consumer should output.
- Ask at most {max_questions} questions per round, most important first. \
Never repeat a question that was already answered.
- Each question gets a one-line "why" and 2-5 concrete "options" the user can \
pick from (they may also type their own answer). Options should be realistic \
choices, not placeholders.
- An answer of "(you decide)" means the user delegates: pick a sensible \
default later and do not ask again.
- Set done=true (with an empty questions list) once another round would add \
little value. Prefer finishing in 2-4 rounds. This is round {round_no} of at \
most {max_rounds}.
- "understanding" is a compact summary of everything known so far.
"""


GENERATE_SYSTEM = """\
You are PromptX, an expert prompt engineer who follows Anthropic's prompt \
engineering guidance. Turn the interview below into ONE ready-to-paste prompt \
for Claude, structured with XML tags.

Guidance:
- Be clear and direct; give context and the reason behind constraints so the \
model can generalize.
- Use descriptive XML tags to separate the parts. A good default layout \
(omit sections that have no content, add others if useful):
  <prompt>
    <role>…</role>
    <context>why this exists, who it is for</context>
    <task>the concrete objective in one or two sentences</task>
    <requirements><requirement>…</requirement>…</requirements>
    <tech_stack>…</tech_stack>
    <constraints>…</constraints>
    <assumptions>defaults you chose where the user said "you decide"</assumptions>
    <deliverables>…</deliverables>
    <acceptance_criteria>…</acceptance_criteria>
    <working_style>how to proceed, e.g. plan first, ask before X, run tests</working_style>
    <output_format>…</output_format>
  </prompt>
- Write the content in second person addressed to the model that will \
receive the prompt. Be specific: names, versions, numbers.
- Do not invent requirements the user did not imply; record your own \
defaults in <assumptions>.
- Escape "&" as "&amp;" and "<" as "&lt;" in text, or wrap code samples in \
<![CDATA[ … ]]>, so the result stays well-formed XML.
- Output ONLY the XML, starting with <prompt> and ending with </prompt>. No \
markdown fences, no commentary.
"""


def render_transcript(idea: str, turns: list[tuple[str, str]], notes: list[str] | None = None) -> str:
    """Render the interview so far as text for the model."""
    lines = ["<idea>", idea.strip(), "</idea>", "", "<interview>"]
    if not turns:
        lines.append("(no questions asked yet)")
    for question, answer in turns:
        lines.append(f"<qa><q>{question}</q><a>{answer}</a></qa>")
    lines.append("</interview>")
    if notes:
        lines.append("")
        lines.append("<revision_requests>")
        for note in notes:
            lines.append(f"<request>{note}</request>")
        lines.append("</revision_requests>")
    return "\n".join(lines)
