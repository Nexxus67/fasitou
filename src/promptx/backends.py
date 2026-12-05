"""Ways of talking to Claude.

* ``ClaudeCodeBackend`` (default) runs the official Claude Code CLI in headless
  mode (``claude -p``). It uses whatever account you logged into Claude Code
  with, so a Pro/Max subscription works without an API key.
* ``ApiBackend`` calls the Claude API with the Anthropic Python SDK
  (``ANTHROPIC_API_KEY`` or an ``ant auth login`` profile).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from typing import Protocol


class BackendError(RuntimeError):
    pass


class Backend(Protocol):
    name: str

    def ask_json(self, system: str, user: str, schema: dict) -> dict: ...

    def ask_text(self, system: str, user: str) -> str: ...


class ClaudeCodeBackend:
    name = "claude-code"

    def __init__(self, model: str | None = None, binary: str = "claude", timeout: float = 600):
        self.model = model
        self.binary = binary
        self.timeout = timeout

    def _base_cmd(self, system: str) -> list[str]:
        exe = shutil.which(self.binary)
        if not exe:
            raise BackendError(
                "Claude Code CLI not found. Install it (https://claude.com/claude-code), "
                "run `claude` once to log in with your Claude subscription, then retry. "
                "Or use --backend api with an API key."
            )
        cmd = [
            exe,
            "-p",
            "--output-format", "json",
            "--tools", "",                  # pure text generation, no tool use
            "--no-session-persistence",     # don't clutter `claude --resume`
            "--strict-mcp-config",          # skip loading MCP servers
            "--system-prompt", system,
        ]
        if self.model:
            cmd += ["--model", self.model]
        return cmd

    def _run(self, cmd: list[str], user: str) -> dict:
        try:
            proc = subprocess.run(
                cmd,
                input=user,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=self.timeout,
                # Run outside any project so its CLAUDE.md/settings don't leak in.
                cwd=tempfile.gettempdir(),
            )
        except subprocess.TimeoutExpired as exc:
            raise BackendError(f"claude timed out after {self.timeout:.0f}s") from exc

        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError:
            detail = (proc.stderr or proc.stdout).strip()[-2000:]
            raise BackendError(f"claude exited with code {proc.returncode}: {detail}") from None

        if data.get("is_error") or data.get("subtype") != "success":
            raise BackendError(f"claude returned an error: {data.get('result') or data.get('subtype')}")
        return data

    def ask_json(self, system: str, user: str, schema: dict) -> dict:
        cmd = self._base_cmd(system) + ["--json-schema", json.dumps(schema)]
        data = self._run(cmd, user)
        out = data.get("structured_output")
        if out is None:
            try:
                out = json.loads(data.get("result", ""))
            except json.JSONDecodeError as exc:
                raise BackendError("claude did not return structured output") from exc
        return out

    def ask_text(self, system: str, user: str) -> str:
        data = self._run(self._base_cmd(system), user)
        return data.get("result", "")


class ApiBackend:
    name = "api"

    DEFAULT_MODEL = "claude-opus-5-5"

    def __init__(self, model: str | None = None, effort: str | None = None):
        try:
            import anthropic
        except ImportError as exc:
            raise BackendError("The API backend needs the SDK: pip install 'promptx[api]'") from exc
        self._anthropic = anthropic
        self.client = anthropic.Anthropic()
        self.model = model or self.DEFAULT_MODEL
        self.effort = effort

    def _create(self, system: str, user: str, effort: str, fmt: dict | None = None):
        output_config: dict = {"effort": self.effort or effort}
        if fmt:
            output_config["format"] = fmt
        anthropic = self._anthropic
        try:
            with self.client.beta.messages.stream(
                model=self.model,
                max_tokens=32000,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config=output_config,
                # On a policy decline, let the API re-run the request on a recommended model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            ) as stream:
                msg = stream.get_final_message()
        except anthropic.AuthenticationError as exc:
            raise BackendError("Not authenticated: run `ant auth login` or set ANTHROPIC_API_KEY") from exc
        except anthropic.RateLimitError as exc:
            raise BackendError("Rate limited by the Claude API, try again shortly") from exc
        except anthropic.APIStatusError as exc:
            raise BackendError(f"Claude API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise BackendError(f"Could not reach the Claude API: {exc}") from exc

        if msg.stop_reason == "refusal":
            raise BackendError("Claude declined this request")
        if msg.stop_reason == "max_tokens":
            raise BackendError("Response was cut off (max_tokens)")
        return "".join(b.text for b in msg.content if b.type == "text")

    def ask_json(self, system: str, user: str, schema: dict) -> dict:
        text = self._create(system, user, "medium", {"type": "json_schema", "schema": schema})
        return json.loads(text)

    def ask_text(self, system: str, user: str) -> str:
        return self._create(system, user, "high")


def make_backend(kind: str, model: str | None = None, effort: str | None = None) -> Backend:
    if kind == "claude-code":
        return ClaudeCodeBackend(model=model)
    if kind == "api":
        return ApiBackend(model=model, effort=effort)
    raise BackendError(f"Unknown backend {kind!r}")
