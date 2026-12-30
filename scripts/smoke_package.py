"""Smoke-test a built .difypkg through the official Dify plugin CLI.

The package is loaded with ``dify plugin run <pkg> -m stdio -r json`` and
``smart_trim`` is invoked over the CLI's stdio JSON protocol. Each invocation
must satisfy the output contract and match the pinned expectations in
``CASES``. The CLI's local runtime requires Linux (it bootstraps the plugin
virtual environment as ``.venv/bin/python``), so the script runs in the
``package-smoke`` CI job on ubuntu-latest rather than on Windows.

Usage:
    python scripts/smoke_package.py dist/text_fitter-0.0.5.difypkg
"""

import argparse
import contextlib
import json
import math
import os
import queue
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Self, TextIO

PROVIDER = "text_fitter"
TOOL = "smart_trim"
EXPECTED_VARIABLES = frozenset(
    {
        "original_char_count",
        "processed_char_count",
        "compression_ratio",
        "was_trimmed",
        "algorithm",
    }
)
EXPECTED_JSON_FIELDS = EXPECTED_VARIABLES | {"text"}
ALLOWED_ALGORITHMS = frozenset(
    {
        "passthrough",
        "greedy",
        "mmr",
        "mmr_prefilter",
        "boundary_truncation",
    }
)
DEFAULT_TIMEOUT = 300.0
STDERR_TAIL_LINES = 40


class SmokeError(Exception):
    """The package smoke test failed."""


@dataclass(frozen=True)
class SmokeCase:
    """One invocation with its pinned expected result."""

    name: str
    text: str
    max_chars: int
    method: str
    mmr_lambda: float
    expected_output: str
    expected_trimmed: bool
    expected_algorithm: str


CASES: tuple[SmokeCase, ...] = (
    SmokeCase(
        name="passthrough",
        text="Short text fits without trimming.",
        max_chars=100,
        method="greedy",
        mmr_lambda=0.7,
        expected_output="Short text fits without trimming.",
        expected_trimmed=False,
        expected_algorithm="passthrough",
    ),
    SmokeCase(
        name="trimmed-english-greedy",
        text=(
            "The first sentence describes apples in the orchard. "
            "The second sentence describes oranges on the tree. "
            "The third sentence explains how bananas grow in the tropics. "
            "The fourth sentence reviews grapes and their harvest. "
            "The fifth sentence mentions strawberries in the garden."
        ),
        max_chars=110,
        method="greedy",
        mmr_lambda=0.7,
        expected_output=(
            "The first sentence describes apples in the orchard. "
            "The fifth sentence mentions strawberries in the garden."
        ),
        expected_trimmed=True,
        expected_algorithm="greedy",
    ),
    SmokeCase(
        name="trimmed-cjk-mmr",
        text=(
            "第一句话讲的是苹果和梨。第二句话讲的是橙子和香蕉。"
            "第三句话讲的是葡萄和西瓜。第四句话讲的是桃子和草莓。"
        ),
        max_chars=30,
        method="mmr",
        mmr_lambda=0.7,
        expected_output="第一句话讲的是苹果和梨。第四句话讲的是桃子和草莓。",
        expected_trimmed=True,
        expected_algorithm="mmr",
    ),
)


def _ratio(original: int, processed: int) -> float:
    return 1.0 if original == 0 else round(original / max(processed, 1), 4)


def _is_whole_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value) and float(value).is_integer()


def _is_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _message_parts(response: object, index: int) -> tuple[str, dict[str, Any]]:
    if not isinstance(response, dict):
        raise SmokeError(f"response {index} is not an object")
    kind = response.get("type")
    message = response.get("message")
    if not isinstance(kind, str) or not kind:
        raise SmokeError(f"response {index} has no message type")
    if not isinstance(message, dict):
        raise SmokeError(f"response {index} ({kind}) has no message object")
    return kind, message


def validate_responses(
    responses: list[dict[str, Any]],
    *,
    text: str,
    max_chars: int,
    expected_output: str,
    expected_trimmed: bool,
    expected_algorithm: str,
) -> dict[str, Any]:
    """Validate one invocation's messages and return its key output fields."""
    if not isinstance(responses, list) or len(responses) != 7:
        count = (
            len(responses) if isinstance(responses, list) else type(responses).__name__
        )
        raise SmokeError(f"expected 7 response messages, got {count}")

    texts: list[str] = []
    variables: dict[str, Any] = {}
    json_objects: list[dict[str, Any]] = []

    for index, response in enumerate(responses):
        kind, message = _message_parts(response, index)
        if kind == "text":
            value = message.get("text")
            if not isinstance(value, str):
                raise SmokeError(f"response {index} text message has no string text")
            texts.append(value)
        elif kind == "variable":
            name = message.get("variable_name")
            if not isinstance(name, str) or not name:
                raise SmokeError(f"response {index} variable message has no name")
            if name in variables:
                raise SmokeError(f"duplicate variable message: {name}")
            if "variable_value" not in message:
                raise SmokeError(f"variable message {name} has no value")
            variables[name] = message["variable_value"]
        elif kind == "json":
            json_object = message.get("json_object")
            if not isinstance(json_object, dict):
                raise SmokeError(f"response {index} json message has no object")
            json_objects.append(json_object)
        else:
            raise SmokeError(f"unexpected response message type: {kind}")

    if len(texts) != 1:
        raise SmokeError(f"expected exactly 1 text message, got {len(texts)}")
    if len(json_objects) != 1:
        raise SmokeError(f"expected exactly 1 json message, got {len(json_objects)}")
    if set(variables) != EXPECTED_VARIABLES:
        missing = sorted(EXPECTED_VARIABLES - set(variables))
        extra = sorted(set(variables) - EXPECTED_VARIABLES)
        details = []
        if missing:
            details.append(f"missing {', '.join(missing)}")
        if extra:
            details.append(f"unexpected {', '.join(extra)}")
        raise SmokeError(
            f"variable messages do not match the output contract ({'; '.join(details)})"
        )

    output = texts[0]
    original = len(text)
    processed = len(output)
    if processed > max_chars:
        raise SmokeError(
            f"output has {processed} characters, exceeding max_chars={max_chars}"
        )
    if output != expected_output:
        raise SmokeError(f"output does not match the expected text: {output!r}")

    original_count = variables["original_char_count"]
    if not _is_whole_number(original_count) or int(original_count) != original:
        raise SmokeError(
            f"original_char_count is {original_count!r}, expected {original}"
        )

    processed_count = variables["processed_char_count"]
    if not _is_whole_number(processed_count) or int(processed_count) != processed:
        raise SmokeError(
            f"processed_char_count is {processed_count!r}, expected {processed}"
        )

    expected_ratio = _ratio(original, processed)
    ratio = variables["compression_ratio"]
    if not _is_number(ratio) or not math.isclose(
        ratio, expected_ratio, rel_tol=0.0, abs_tol=1e-4
    ):
        raise SmokeError(f"compression_ratio is {ratio!r}, expected {expected_ratio!r}")

    was_trimmed = variables["was_trimmed"]
    if not isinstance(was_trimmed, bool) or was_trimmed != expected_trimmed:
        raise SmokeError(
            f"was_trimmed is {was_trimmed!r}, expected {expected_trimmed!r}"
        )

    algorithm = variables["algorithm"]
    if not isinstance(algorithm, str) or algorithm not in ALLOWED_ALGORITHMS:
        raise SmokeError(f"algorithm is {algorithm!r}, not an allowed result")
    if algorithm != expected_algorithm:
        raise SmokeError(f"algorithm is {algorithm!r}, expected {expected_algorithm!r}")

    json_object = json_objects[0]
    if set(json_object) != EXPECTED_JSON_FIELDS:
        raise SmokeError("json message fields do not match the output contract")
    if json_object.get("text") != output:
        raise SmokeError("json message text does not match the text message")
    for field, value in variables.items():
        if json_object.get(field) != value:
            raise SmokeError(
                f"json message {field} does not match the variable message"
            )

    return {
        "output": output,
        "algorithm": algorithm,
        "was_trimmed": was_trimmed,
    }


def _request_payload(invoke_id: str, case: SmokeCase) -> dict[str, Any]:
    return {
        "invoke_id": invoke_id,
        "type": "tool",
        "action": "invoke_tool",
        "request": {
            "provider": PROVIDER,
            "tool": TOOL,
            "credentials": {},
            "tool_parameters": {
                "text": case.text,
                "max_chars": case.max_chars,
                "method": case.method,
                "mmr_lambda": case.mmr_lambda,
            },
        },
    }


class _PluginRun:
    """A ``dify plugin run`` process driven over the stdio JSON protocol."""

    def __init__(self, cli: str, package: Path, *, timeout: float) -> None:
        self._timeout = timeout
        self._deadline = time.monotonic() + timeout
        popen_kwargs: dict[str, object] = {}
        if os.name == "posix":
            popen_kwargs["start_new_session"] = True
        try:
            # Popen argv is a fixed flag list led by the verified CLI path.
            self._proc = subprocess.Popen(  # noqa: S603
                [cli, "plugin", "run", str(package), "-m", "stdio", "-r", "json"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                **popen_kwargs,
            )
        except OSError as exc:
            raise SmokeError(f"could not start the Dify plugin CLI: {exc}") from exc
        self._events: queue.Queue[tuple[str, str | None]] = queue.Queue()
        self._stderr_tail: deque[str] = deque(maxlen=STDERR_TAIL_LINES)
        self._stdout_tail: deque[str] = deque(maxlen=STDERR_TAIL_LINES)
        self._closed_streams = 0
        stdout = self._proc.stdout
        stderr = self._proc.stderr
        if stdout is None or stderr is None:
            raise self._error("the plugin CLI process has no stdio pipes")
        threading.Thread(
            target=self._pump, args=(stdout, "stdout"), daemon=True
        ).start()
        threading.Thread(
            target=self._pump, args=(stderr, "stderr"), daemon=True
        ).start()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def _pump(self, stream: TextIO, label: str) -> None:
        try:
            for line in stream:
                self._events.put((label, line.rstrip("\r\n")))
        finally:
            self._events.put((label, None))

    def _diagnostics(self) -> str:
        returncode = self._proc.poll()
        state = "running" if returncode is None else f"exited with code {returncode}"
        lines = list(self._stderr_tail)
        lines.extend(f"[stdout] {line}" for line in self._stdout_tail)
        if not lines:
            return f"CLI {state}; no output captured"
        return f"CLI {state}; output tail:\n" + "\n".join(lines)

    def _error(self, message: str) -> SmokeError:
        return SmokeError(f"{message}\n{self._diagnostics()}")

    @staticmethod
    def _error_text(event: dict[str, Any]) -> str:
        response = event.get("response")
        if isinstance(response, dict) and "error" in response:
            return str(response["error"])
        return repr(response)

    def _next_event(self) -> dict[str, Any]:
        exited_at: float | None = None
        while True:
            remaining = self._deadline - time.monotonic()
            if remaining <= 0:
                raise self._error(
                    f"timed out after {self._timeout:g}s waiting for the plugin CLI"
                )
            try:
                label, line = self._events.get(timeout=min(remaining, 0.2))
            except queue.Empty:
                if self._proc.poll() is not None:
                    if exited_at is None:
                        exited_at = time.monotonic()
                    elif time.monotonic() - exited_at >= 1.0:
                        raise self._error(
                            "the plugin CLI exited with code "
                            f"{self._proc.returncode} before responding"
                        ) from None
                continue
            if line is None:
                self._closed_streams += 1
                if self._closed_streams >= 2:
                    raise self._error(
                        "the plugin CLI closed its output before responding"
                    )
                continue
            if label == "stderr":
                self._stderr_tail.append(line)
                continue
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                self._stdout_tail.append(line)
                continue
            if not isinstance(event, dict):
                self._stdout_tail.append(line)
                continue
            return event

    def wait_ready(self) -> None:
        while True:
            event = self._next_event()
            kind = event.get("type")
            if kind == "plugin_ready":
                return
            if kind == "error":
                raise self._error(
                    f"the plugin CLI failed to start: {self._error_text(event)}"
                )
            if kind == "info":
                continue
            raise self._error(f"unexpected event before plugin_ready: {event!r}")

    def invoke(self, invoke_id: str, case: SmokeCase) -> list[dict[str, Any]]:
        payload = _request_payload(invoke_id, case)
        stdin = self._proc.stdin
        if stdin is None:
            raise self._error("the plugin CLI has no stdin pipe")
        try:
            stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            stdin.flush()
        except OSError as exc:
            raise self._error(f"could not send invocation {invoke_id}: {exc}") from exc

        responses: list[dict[str, Any]] = []
        while True:
            event = self._next_event()
            kind = event.get("type")
            if kind == "info":
                continue
            if kind == "error":
                raise self._error(
                    f"the plugin CLI reported an error: {self._error_text(event)}"
                )
            if kind not in ("plugin_response", "plugin_invoke_end"):
                raise self._error(f"unexpected plugin CLI event: {event!r}")
            event_id = event.get("invoke_id")
            if event_id != invoke_id:
                raise self._error(
                    f"received {kind} for unexpected invocation {event_id!r}"
                )
            if kind == "plugin_invoke_end":
                return responses
            response = event.get("response")
            if not isinstance(response, dict):
                raise self._error(
                    f"plugin_response has no object response: {response!r}"
                )
            responses.append(response)

    def _stop(self, *, force: bool = False) -> None:
        if os.name == "posix":
            signum = signal.SIGKILL if force else signal.SIGTERM
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self._proc.pid, signum)
            return
        if force:
            self._proc.kill()
        else:
            self._proc.terminate()

    def close(self) -> None:
        proc = self._proc
        if proc.stdin is not None:
            with contextlib.suppress(OSError):
                proc.stdin.close()
        if proc.poll() is not None:
            return
        self._stop()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self._stop(force=True)
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(timeout=10)


def run_smoke(
    cli: str,
    package: Path,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    cases: Sequence[SmokeCase] = CASES,
) -> list[tuple[SmokeCase, dict[str, Any]]]:
    """Load the package and validate every smoke case in one CLI session."""
    results: list[tuple[SmokeCase, dict[str, Any]]] = []
    with _PluginRun(cli, package, timeout=timeout) as run:
        run.wait_ready()
        for index, case in enumerate(cases, start=1):
            try:
                responses = run.invoke(f"smoke-{index}", case)
                result = validate_responses(
                    responses,
                    text=case.text,
                    max_chars=case.max_chars,
                    expected_output=case.expected_output,
                    expected_trimmed=case.expected_trimmed,
                    expected_algorithm=case.expected_algorithm,
                )
            except SmokeError as exc:
                raise SmokeError(f"{case.name}: {exc}") from exc
            results.append((case, result))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("package", type=Path, help="the built .difypkg to test")
    parser.add_argument(
        "--cli",
        help="path to the Dify plugin CLI (default: dify on PATH)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=f"total timeout in seconds (default: {DEFAULT_TIMEOUT:g})",
    )
    args = parser.parse_args(argv)

    if not args.package.is_file():
        print(f"package not found: {args.package}", file=sys.stderr)
        return 2
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        print("--timeout must be a positive number", file=sys.stderr)
        return 2

    cli = args.cli or shutil.which("dify")
    if not cli:
        print(
            "Dify plugin CLI not found on PATH; install it or pass --cli",
            file=sys.stderr,
        )
        return 2
    resolved_cli = shutil.which(cli) or cli
    if not Path(resolved_cli).is_file():
        print(f"Dify plugin CLI not found: {cli}", file=sys.stderr)
        return 2

    try:
        results = run_smoke(resolved_cli, args.package, timeout=args.timeout)
    except SmokeError as exc:
        print(f"package smoke test failed: {exc}", file=sys.stderr)
        return 1

    for case, result in results:
        print(
            f"  {case.name}: algorithm={result['algorithm']} "
            f"was_trimmed={result['was_trimmed']} "
            f"chars={len(result['output'])}"
        )
    print(f"package smoke test passed ({len(results)} invocations)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
