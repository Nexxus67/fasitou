"""PromptX console UI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.syntax import Syntax

from . import __version__, clipboard
from .backends import BackendError, make_backend
from .session import Session, resolve_answer, xml_problem

# UI goes to stderr when stdout is piped, so `promptx > prompt.xml` captures only the prompt.
console = Console(stderr=not sys.stdout.isatty())

HELP = (
    "[dim]Answer with an option number (e.g. [bold]2[/] or [bold]1,3[/]), type your own answer, "
    "or press Enter to let Claude decide.  [bold]/done[/] = write the prompt now, "
    "[bold]/quit[/] = exit.[/]"
)


MENU = "\n[bold]\\[c][/]opy  [bold]\\[r][/]evise  [bold]\\[s][/]ave  [bold]\\[v][/]iew  [bold]\\[q][/]uit"


class Quit(Exception):
    pass


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="promptx",
        description="Interview-driven builder for XML-structured Claude prompts.",
    )
    p.add_argument("idea", nargs="*", help='what you want to build, e.g. "a weather app in Python with Django"')
    p.add_argument(
        "-b", "--backend", choices=["claude-code", "api"], default="claude-code",
        help="claude-code: use your Claude subscription through the Claude Code CLI (default); "
             "api: Claude API via ANTHROPIC_API_KEY or `ant auth login`",
    )
    p.add_argument("-m", "--model", help="model to use (claude-code accepts aliases like opus/sonnet)")
    p.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"], help="effort level (api backend)")
    p.add_argument("-q", "--questions", type=int, default=3, help="max questions per round (default 3)")
    p.add_argument("-r", "--rounds", type=int, default=5, help="max interview rounds (default 5)")
    p.add_argument("-o", "--output", type=Path, help="also save the prompt to this file")
    p.add_argument("--no-copy", action="store_true", help="don't copy the result to the clipboard")
    p.add_argument("-V", "--version", action="version", version=f"promptx {__version__}")
    return p.parse_args(argv)


def ask(label: str) -> str:
    text = Prompt.ask(label, console=console, default="", show_default=False)
    if text.strip().lower() in {"/quit", "/exit", "/q"}:
        raise Quit
    return text


def read_idea(args: argparse.Namespace) -> str:
    if args.idea:
        return " ".join(args.idea)
    if not sys.stdin.isatty():
        return sys.stdin.read()
    console.print("[bold]What do you want to build?[/] [dim](finish with an empty line)[/]")
    lines: list[str] = []
    while True:
        line = ask("[cyan]›[/]")
        if not line.strip():
            if lines:
                break
            continue
        lines.append(line)
    return "\n".join(lines)


def thinking(msg: str = "Claude is thinking…"):
    return console.status(f"[magenta]{msg}[/]", spinner="dots")


def interview(session: Session) -> None:
    console.print(HELP)
    while True:
        with thinking():
            rnd = session.next_round()
        if rnd.understanding:
            console.print(Panel(rnd.understanding, title="What I understand so far", border_style="blue"))
        if rnd.done:
            return
        for i, q in enumerate(rnd.questions, 1):
            console.print(f"\n[bold yellow]Q{len(session.turns) + 1}.[/] [bold]{q.question}[/]")
            if q.why:
                console.print(f"   [dim]{q.why}[/]")
            for n, opt in enumerate(q.options, 1):
                console.print(f"   [cyan]{n}[/]) {opt}")
            raw = ask("[green]›[/]")
            if raw.strip().lower() == "/done":
                return
            session.answer(q, resolve_answer(raw, q.options))


def show(prompt: str) -> None:
    console.print(Panel(Syntax(prompt, "xml", word_wrap=True, theme="ansi_dark"), title="Your prompt", border_style="green"))
    problem = xml_problem(prompt)
    if problem:
        console.print(f"[yellow]Note: not strictly well-formed XML ({problem}). Claude reads it fine anyway.[/]")


def do_copy(prompt: str) -> None:
    try:
        how = clipboard.copy(prompt)
        console.print(f"[green]✓ Copied to {how}.[/]")
    except RuntimeError as exc:
        console.print(f"[red]{exc}[/] Use [bold]s[/] to save it to a file instead.")


def save(prompt: str, path: Path) -> None:
    path.write_text(prompt + "\n", encoding="utf-8")
    console.print(f"[green]✓ Saved to {path}[/]")


def finish(session: Session, prompt: str, args: argparse.Namespace) -> None:
    if not sys.stdin.isatty():  # piped/non-interactive: plain output, no menu
        print(prompt)
        if args.output:
            save(prompt, args.output)
        return
    show(prompt)
    if not args.no_copy:
        do_copy(prompt)
    if args.output:
        save(prompt, args.output)
    while True:
        choice = ask(MENU).strip().lower()
        if choice in {"", "q", "quit"}:
            return
        if choice == "c":
            do_copy(prompt)
        elif choice == "v":
            show(prompt)
        elif choice == "s":
            name = ask("File name [dim](prompt.xml)[/]").strip() or "prompt.xml"
            save(prompt, Path(name))
        elif choice == "r":
            feedback = ask("What should change?").strip()
            if not feedback:
                continue
            with thinking("Revising…"):
                prompt = session.revise(prompt, feedback)
            show(prompt)
            if not args.no_copy:
                do_copy(prompt)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    console.print(Panel.fit("[bold]PromptX[/] · build XML prompts for Claude by interview", border_style="magenta"))
    try:
        backend = make_backend(args.backend, model=args.model, effort=args.effort)
        idea = read_idea(args).strip()
        if not idea:
            console.print("[red]Nothing to build. Describe your idea and try again.[/]")
            return 1
        session = Session(idea=idea, backend=backend, max_questions=args.questions, max_rounds=args.rounds)
        if sys.stdin.isatty():
            interview(session)
        with thinking("Writing your prompt…"):
            prompt = session.generate()
        finish(session, prompt, args)
        return 0
    except (Quit, KeyboardInterrupt, EOFError):
        console.print("\n[dim]Bye.[/]")
        return 130
    except BackendError as exc:
        console.print(f"[red]Error:[/] {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
