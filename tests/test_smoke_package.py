"""Tests for the package smoke-test script.

The CLI itself needs Linux, so these tests cover the parts that can run
everywhere: the response validator, the pinned smoke cases against the local
tool, the stdio request payload and the single-session orchestration.
"""

import importlib.util
import io
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from typing import ClassVar
from unittest.mock import patch

from tools.smart_trim import SmartTrimTool

ROOT = Path(__file__).resolve().parent.parent


def _load_smoke_module():
    path = ROOT / "scripts" / "smoke_package.py"
    spec = importlib.util.spec_from_file_location("smoke_package", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


smoke = _load_smoke_module()

VARIABLE_NAMES = (
    "original_char_count",
    "processed_char_count",
    "compression_ratio",
    "was_trimmed",
    "algorithm",
)


def make_responses(
    text,
    output,
    *,
    was_trimmed,
    algorithm,
    variable_overrides=None,
    json_overrides=None,
):
    original = len(text)
    processed = len(output)
    ratio = 1.0 if original == 0 else round(original / max(processed, 1), 4)
    variables = {
        "original_char_count": original,
        "processed_char_count": processed,
        "compression_ratio": ratio,
        "was_trimmed": was_trimmed,
        "algorithm": algorithm,
    }
    if variable_overrides:
        variables.update(variable_overrides)
    json_object = {"text": output, **variables}
    if json_overrides:
        json_object.update(json_overrides)
    return [
        {"type": "text", "message": {"text": output}, "meta": None},
        *[
            {
                "type": "variable",
                "message": {
                    "variable_name": name,
                    "variable_value": variables[name],
                    "stream": False,
                },
                "meta": None,
            }
            for name in VARIABLE_NAMES
        ],
        {"type": "json", "message": {"json_object": json_object}, "meta": None},
    ]


def validate_case(case, responses):
    return smoke.validate_responses(
        responses,
        text=case.text,
        max_chars=case.max_chars,
        expected_output=case.expected_output,
        expected_trimmed=case.expected_trimmed,
        expected_algorithm=case.expected_algorithm,
    )


class ValidateResponsesTests(unittest.TestCase):
    def test_valid_responses_return_the_output_metadata(self):
        for case in smoke.CASES:
            with self.subTest(case=case.name):
                responses = make_responses(
                    case.text,
                    case.expected_output,
                    was_trimmed=case.expected_trimmed,
                    algorithm=case.expected_algorithm,
                )

                result = validate_case(case, responses)

                self.assertEqual(
                    result,
                    {
                        "output": case.expected_output,
                        "algorithm": case.expected_algorithm,
                        "was_trimmed": case.expected_trimmed,
                    },
                )

    def test_output_over_max_chars_is_rejected(self):
        case = smoke.SmokeCase(
            name="oversized",
            text="abcdef",
            max_chars=3,
            method="greedy",
            mmr_lambda=0.7,
            expected_output="abcdef",
            expected_trimmed=False,
            expected_algorithm="passthrough",
        )
        responses = make_responses(
            case.text,
            case.expected_output,
            was_trimmed=False,
            algorithm="passthrough",
        )

        with self.assertRaisesRegex(smoke.SmokeError, "max_chars=3"):
            validate_case(case, responses)

    def test_wrong_message_count_is_rejected(self):
        case = smoke.CASES[0]
        responses = make_responses(
            case.text,
            case.expected_output,
            was_trimmed=case.expected_trimmed,
            algorithm=case.expected_algorithm,
        )
        responses.pop()

        with self.assertRaisesRegex(smoke.SmokeError, "expected 7 response messages"):
            validate_case(case, responses)

    def test_missing_variable_is_rejected(self):
        case = smoke.CASES[0]
        responses = make_responses(
            case.text,
            case.expected_output,
            was_trimmed=case.expected_trimmed,
            algorithm=case.expected_algorithm,
        )
        for response in responses:
            message = response.get("message")
            if (
                response["type"] == "variable"
                and isinstance(message, dict)
                and message.get("variable_name") == "algorithm"
            ):
                message["variable_name"] = "unexpected"
                break

        with self.assertRaisesRegex(smoke.SmokeError, "missing algorithm"):
            validate_case(case, responses)

    def test_json_message_mismatch_is_rejected(self):
        case = smoke.CASES[0]
        responses = make_responses(
            case.text,
            case.expected_output,
            was_trimmed=case.expected_trimmed,
            algorithm=case.expected_algorithm,
            json_overrides={"processed_char_count": 999},
        )

        with self.assertRaisesRegex(
            smoke.SmokeError, "json message processed_char_count"
        ):
            validate_case(case, responses)

    def test_error_truncation_is_never_accepted(self):
        text = "x" * 20
        output = "x" * 10
        responses = make_responses(
            text,
            output,
            was_trimmed=True,
            algorithm="error_truncation",
        )

        with self.assertRaisesRegex(smoke.SmokeError, "not an allowed result"):
            smoke.validate_responses(
                responses,
                text=text,
                max_chars=10,
                expected_output=output,
                expected_trimmed=True,
                expected_algorithm="error_truncation",
            )

    def test_smoke_cases_match_the_installed_tool(self):
        from dify_plugin.entities.tool import ToolRuntime

        for case in smoke.CASES:
            with self.subTest(case=case.name):
                tool = SmartTrimTool(
                    runtime=ToolRuntime(credentials={}, user_id=None, session_id=None),
                    session=None,
                )
                messages = list(
                    tool._invoke(
                        {
                            "text": case.text,
                            "max_chars": case.max_chars,
                            "method": case.method,
                            "mmr_lambda": case.mmr_lambda,
                        }
                    )
                )
                responses = [message.model_dump(mode="json") for message in messages]

                result = validate_case(case, responses)

                self.assertEqual(result["output"], case.expected_output)
                self.assertEqual(result["algorithm"], case.expected_algorithm)
                self.assertEqual(result["was_trimmed"], case.expected_trimmed)


class FakePluginRun:
    created: ClassVar[list["FakePluginRun"]] = []

    def __init__(self, cli, package, *, timeout):
        self.cli = cli
        self.package = package
        self.timeout = timeout
        self.invocations = []
        self.ready = False
        self.closed = False
        FakePluginRun.created.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.closed = True

    def wait_ready(self):
        self.ready = True

    def invoke(self, invoke_id, case):
        self.invocations.append((invoke_id, case.name))
        return make_responses(
            case.text,
            case.expected_output,
            was_trimmed=case.expected_trimmed,
            algorithm=case.expected_algorithm,
        )


class RunSmokeTests(unittest.TestCase):
    def test_request_payload_uses_the_plugin_identity(self):
        case = smoke.CASES[0]

        payload = smoke._request_payload("smoke-1", case)

        self.assertEqual(payload["invoke_id"], "smoke-1")
        self.assertEqual(payload["type"], "tool")
        self.assertEqual(payload["action"], "invoke_tool")
        request = payload["request"]
        self.assertEqual(request["provider"], "text_fitter")
        self.assertEqual(request["tool"], "smart_trim")
        self.assertEqual(request["credentials"], {})
        self.assertEqual(
            request["tool_parameters"],
            {
                "text": case.text,
                "max_chars": case.max_chars,
                "method": case.method,
                "mmr_lambda": case.mmr_lambda,
            },
        )

    def test_run_smoke_reuses_one_cli_session(self):
        FakePluginRun.created.clear()

        with patch.object(smoke, "_PluginRun", FakePluginRun):
            results = smoke.run_smoke("dify", Path("pkg.difypkg"), timeout=12.5)

        self.assertEqual(len(FakePluginRun.created), 1)
        run = FakePluginRun.created[0]
        self.assertEqual(
            (run.cli, run.package, run.timeout),
            ("dify", Path("pkg.difypkg"), 12.5),
        )
        self.assertTrue(run.ready)
        self.assertTrue(run.closed)
        self.assertEqual(
            run.invocations,
            [
                ("smoke-1", "passthrough"),
                ("smoke-2", "trimmed-english-greedy"),
                ("smoke-3", "trimmed-cjk-mmr"),
            ],
        )
        self.assertEqual(len(results), len(smoke.CASES))
        self.assertEqual(
            [case.name for case, _ in results],
            [case.name for case in smoke.CASES],
        )


class MainTests(unittest.TestCase):
    def test_rejects_a_missing_package(self):
        stderr = io.StringIO()

        with redirect_stderr(stderr):
            code = smoke.main(["does-not-exist.difypkg"])

        self.assertEqual(code, 2)
        self.assertIn("package not found", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
