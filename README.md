# PromptX

A console app that **interviews you** about what you want to build, then writes a
well-structured, **XML-tagged prompt for Claude** and **copies it to your clipboard**.

```
$ promptx "a weather app in Python using Django"

╭─ What I understand so far ───────────────────────────────╮
│ A Django web app that shows weather data…                │
╰──────────────────────────────────────────────────────────╯
Q1. Where should the weather data come from?
   Needed to design the integration layer and API key handling.
   1) Open-Meteo (free, no key)
   2) OpenWeatherMap
   3) WeatherAPI.com
› 1
Q2. …
```

When the interview is done you get something like:

```xml
<prompt>
  <role>You are a senior Python/Django engineer…</role>
  <context>…</context>
  <task>…</task>
  <requirements><requirement>…</requirement></requirements>
  <tech_stack>…</tech_stack>
  <assumptions>…</assumptions>
  <acceptance_criteria>…</acceptance_criteria>
  <output_format>…</output_format>
</prompt>
```

…already in your clipboard, ready to paste into Claude Code, claude.ai, or an API call.
The structure follows Anthropic's prompt-engineering guidance (be clear and direct,
give context and reasons, use XML tags to separate the parts).

## Install

Requires Python 3.10+.

```bash
pip install -e .            # or: pipx install .
pip install -e '.[api]'     # if you also want the API backend
```

On Linux the clipboard needs `xclip`, `xsel` or `wl-clipboard`
(otherwise PromptX falls back to the OSC 52 terminal escape, which most modern terminals support).

## Using your Claude subscription (default)

PromptX does not handle your Claude login itself. By default it runs the official
**Claude Code CLI** in headless mode (`claude -p`), so it uses whatever account you are
logged into Claude Code with: a Pro or Max subscription works, no API key needed.

1. Install Claude Code: <https://claude.com/claude-code>
2. Run `claude` once and log in with your Claude account.
3. Run `promptx`.

Each interview round is one `claude -p` call with tools disabled, so it counts against
your subscription's usage like any other Claude Code message.

### Using an API key instead

```bash
ant auth login                 # or: export ANTHROPIC_API_KEY=...
promptx --backend api
```

The API backend uses `claude-opus-5-5` by default (change with `--model`), with
server-side refusal fallbacks enabled.

## Usage

```
promptx [idea ...] [options]

  -b, --backend {claude-code,api}   how to reach Claude (default: claude-code)
  -m, --model MODEL                 e.g. opus / sonnet (claude-code) or a full model id
      --effort LEVEL                low|medium|high|xhigh|max (api backend)
  -q, --questions N                 max questions per round (default 3)
  -r, --rounds N                    max interview rounds (default 5)
  -o, --output FILE                 also save the prompt to FILE
      --no-copy                     don't touch the clipboard
```

While answering:

| Input            | Meaning                                         |
|------------------|-------------------------------------------------|
| `2`              | pick option 2                                   |
| `1,3`            | pick options 1 and 3                            |
| any text         | your own answer                                 |
| *Enter*          | "you decide": Claude picks and records it under `<assumptions>` |
| `/done`          | stop the interview and write the prompt now     |
| `/quit`          | exit                                            |

After the prompt is written: **c**opy again, **r**evise ("use FastAPI instead",
"add a Docker setup"…), **s**ave to a file, **v**iew, **q**uit.

Non-interactive use skips the interview and prints the prompt to stdout:

```bash
echo "CLI todo app in Go with SQLite" | promptx > prompt.xml
```

## Development

```bash
pip install -e '.[api,dev]'
pytest
```

Layout: `src/promptx/cli.py` (UI), `session.py` (interview logic), `backends.py`
(Claude Code CLI and API backends), `prompts.py` (system prompts and JSON schema),
`clipboard.py`.
