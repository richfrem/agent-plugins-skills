#!/usr/bin/env python3
"""
test_run_agent.py — unit tests for the multi-LLM task router

Purpose:
    Tests cover:
      - Prompt assembly (build_prompt)
      - Command builders for each CLI backend (including isolated= security contract)
      - Default model table completeness
      - llama HTTP payload structure and max_tokens default
      - LLAMA_SERVER_URL constant

Key Input Dependencies:
    - run_agent.py module (in the same directory)
    - references/cheapest_models.json (optional, for the model-parity test)
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, mock_open, patch

sys.path.insert(0, os.path.dirname(__file__))
from run_agent import (
    _DEFAULT_MODELS,
    _LLAMA_MAX_TOKENS_DEFAULT,
    _LLAMA_SERVER_URL,
    _build_cmd_agy,
    _build_cmd_claude,
    _build_cmd_codex,
    _build_cmd_copilot,
    _build_cmd_cursor,
    _build_cmd_gemini,
    _call_llama_direct,
    _is_rate_limit_or_capacity_error,
    _load_default_models,
    _resolve_catalog_model,
    _resolve_cli_and_model,
    BackendExecutionError,
    build_prompt,
    run_agent,
)


# ── Prompt assembly ───────────────────────────────────────────────────────────

class TestBuildPrompt(unittest.TestCase):

    def test_instruction_only(self):
        """Verify an instruction-only prompt omits SOURCE/INSTRUCTION section markers."""
        result = build_prompt("", "", "Do this.", False)
        self.assertIn("Do this.", result)
        self.assertNotIn("---SOURCE---", result)
        self.assertNotIn("---INSTRUCTION---", result)

    def test_source_plus_instruction_is_always_delimited(self):
        """A source is visibly delimited even without a persona."""
        result = build_prompt("", "Source content", "Do this.", False)
        self.assertIn("Source content", result)
        self.assertIn("---SOURCE---", result)
        self.assertIn("---END SOURCE---", result)
        self.assertIn("---INSTRUCTION---", result)

    def test_require_input_rejects_missing_source_before_dispatch(self):
        """Required review input fails closed instead of sending an empty prompt."""
        missing = os.path.join(tempfile.gettempdir(), "run-agent-missing-review-input.md")
        with patch("run_agent._execute_cli_command") as execute:
            with self.assertRaisesRegex(ValueError, "Required input"):
                run_agent(
                    "/dev/null", missing, os.path.join(tempfile.gettempdir(), "unused-review.md"),
                    "Review the supplied source.", cli="claude", require_input=True,
                )
            execute.assert_not_called()

    def test_require_input_rejects_existing_empty_source_before_dispatch(self):
        """Required review input rejects an existing zero-byte source before dispatch."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as source_file:
            source_path = source_file.name
        try:
            with patch("run_agent._execute_cli_command") as execute:
                with self.assertRaisesRegex(ValueError, "Required input"):
                    run_agent(
                        "/dev/null", source_path, os.path.join(tempfile.gettempdir(), "unused-review.md"),
                        "Review the supplied source.", cli="claude", model="haiku-4.5", require_input=True,
                    )
                execute.assert_not_called()
        finally:
            os.unlink(source_path)

    def test_optional_dev_null_input_remains_supported(self):
        """Non-review dispatches may intentionally omit source with /dev/null."""
        output_path = os.path.join(tempfile.gettempdir(), "run-agent-optional-input.md")
        with patch("run_agent._execute_cli_command") as execute:
            run_agent(
                "/dev/null", "/dev/null", output_path, "Do this.",
                cli="claude", model="haiku-4.5", require_input=False,
            )
        execute.assert_called_once()

    def test_source_is_delimited_without_persona(self):
        """Every supplied source is bounded even when the persona is omitted."""
        result = build_prompt("", "Review source", "Review it.", False)
        self.assertLess(result.index("---SOURCE---"), result.index("Review source"))
        self.assertLess(result.index("Review source"), result.index("---END SOURCE---"))

    def test_persona_plus_instruction(self):
        """Verify persona + instruction includes the persona text and INSTRUCTION marker."""
        result = build_prompt("You are a reviewer.", "", "Do this.", False)
        self.assertIn("You are a reviewer.", result)
        self.assertIn("---INSTRUCTION---", result)

    def test_all_parts(self):
        """Verify persona + source + instruction includes all section markers and content."""
        result = build_prompt("Persona", "Source", "Instruction", False)
        self.assertIn("Persona", result)
        self.assertIn("---SOURCE---", result)
        self.assertIn("Source", result)
        self.assertIn("---INSTRUCTION---", result)
        self.assertIn("Instruction", result)

    def test_isolated_footer_appended(self):
        """Verify the isolated sub-agent footer is appended when isolated=True."""
        result = build_prompt("", "", "Do this.", True)
        self.assertIn("isolated sub-agent", result)

    def test_no_isolated_footer_when_false(self):
        """Verify the isolated sub-agent footer is absent when isolated=False."""
        result = build_prompt("", "", "Do this.", False)
        self.assertNotIn("isolated sub-agent", result)


# ── Default model table ───────────────────────────────────────────────────────

class TestDefaultModels(unittest.TestCase):

    ALL_BACKENDS = ("copilot", "gemini", "claude", "agy", "codex", "cursor", "llama")

    def test_all_six_backends_present(self):
        """Verify _DEFAULT_MODELS has an entry for every supported backend."""
        for backend in self.ALL_BACKENDS:
            self.assertIn(backend, _DEFAULT_MODELS, f"Missing backend: {backend}")

    def test_defaults_match_cheapest_models_json(self):
        """Loaded defaults must equal what cheapest_models.json declares.

        When you update cheapest_models.json the test self-updates — no
        model name is hardcoded here.
        """
        script_dir = os.path.dirname(os.path.realpath(__file__))
        ref_path = os.path.join(script_dir, "..", "references", "cheapest_models.json")
        if not os.path.exists(ref_path):
            self.skipTest("cheapest_models.json not present")
        with open(ref_path) as f:
            json_models = json.load(f)
        for engine, info in json_models.items():
            if "model" in info and engine in _DEFAULT_MODELS:
                self.assertEqual(
                    _DEFAULT_MODELS[engine],
                    info["model"],
                    f"{engine} default should match cheapest_models.json",
                )


# ── Command builders ──────────────────────────────────────────────────────────

class TestCommandBuilders(unittest.TestCase):

    def test_copilot_includes_model_and_file_ref(self):
        """Verify the copilot command includes the binary name, model, and prompt file reference."""
        cmd = _build_cmd_copilot("gpt-5-mini", "/tmp/prompt.txt")
        if sys.platform == "win32":  # one PowerShell command string wraps the call
            self.assertRegex(cmd[-1], r"; copilot .*--model gpt-5-mini ")
        else:
            self.assertIn("copilot", cmd)
            self.assertIn("gpt-5-mini", cmd)
        self.assertTrue(any("prompt.txt" in arg for arg in cmd))

    def test_copilot_file_ref_has_at_prefix_on_posix(self):
        """Verify the copilot file reference uses the '@' prefix on POSIX platforms."""
        if sys.platform != "win32":
            cmd = _build_cmd_copilot("gpt-5-mini", "/tmp/prompt.txt")
            self.assertIn("@/tmp/prompt.txt", cmd)

    def test_copilot_includes_yolo_when_not_isolated(self):
        """Verify --yolo is included when isolated=False."""
        if sys.platform != "win32":
            cmd = _build_cmd_copilot("gpt-5-mini", "/tmp/prompt.txt", isolated=False)
            self.assertIn("--yolo", cmd)

    def test_copilot_excludes_yolo_when_isolated(self):
        """Verify --yolo is excluded when isolated=True."""
        if sys.platform != "win32":
            cmd = _build_cmd_copilot("gpt-5-mini", "/tmp/prompt.txt", isolated=True)
            self.assertNotIn("--yolo", cmd)

    def test_gemini_with_gemini_binary(self):
        """Verify the gemini command uses the installed binary when present."""
        with patch("shutil.which", return_value="/usr/bin/gemini"):
            cmd = _build_cmd_gemini("gemini-flash", "hello world")
        self.assertIn("gemini", cmd[0])
        self.assertIn("gemini-flash", cmd)
        self.assertIn("hello world", cmd)

    def test_gemini_falls_back_to_npx_when_no_binary(self):
        """Verify the gemini command falls back to npx when no binary is installed."""
        def _which(name: str) -> str | None:
            """Simulate shutil.which returning npx but not gemini."""
            return None if name == "gemini" else "/usr/bin/npx"
        with patch("shutil.which", side_effect=_which):
            cmd = _build_cmd_gemini("gemini-flash", "hello")
        self.assertIn("npx", cmd)
        self.assertIn("@google/gemini-cli@latest", " ".join(cmd))

    def test_gemini_excludes_yolo_when_isolated(self):
        """Verify --yolo is excluded from the gemini command when isolated=True."""
        with patch("shutil.which", return_value="/usr/bin/gemini"):
            cmd = _build_cmd_gemini("gemini-flash", "hello", isolated=True)
        self.assertNotIn("--yolo", cmd)

    def test_agy_includes_file_ref(self):
        """Verify the agy command includes the binary name and prompt file reference."""
        cmd = _build_cmd_agy("agy-3.5-sonnet", "/tmp/prompt.txt")
        self.assertIn("agy", cmd)
        self.assertTrue(any("prompt.txt" in arg for arg in cmd))

    def test_agy_includes_dangerous_flag_when_not_isolated(self):
        """Verify --dangerously-skip-permissions is included when isolated=False."""
        cmd = _build_cmd_agy("agy-3.5-sonnet", "/tmp/prompt.txt", isolated=False)
        self.assertIn("--dangerously-skip-permissions", cmd)

    def test_agy_excludes_dangerous_flag_when_isolated(self):
        """Verify --dangerously-skip-permissions is excluded when isolated=True."""
        cmd = _build_cmd_agy("agy-3.5-sonnet", "/tmp/prompt.txt", isolated=True)
        self.assertNotIn("--dangerously-skip-permissions", cmd)

    def test_agy_passes_explicit_print_timeout(self):
        """Verify bounded Agy dispatches pass the requested print timeout."""
        cmd = _build_cmd_agy(
            "gemini-3.8-flash",
            "/tmp/prompt.txt",
            print_timeout="15m0s",
        )
        self.assertIn("--print-timeout", cmd)
        self.assertIn("15m0s", cmd)

    def test_claude_includes_model_and_prompt(self):
        """Verify the claude command includes the binary name, model, and prompt text."""
        cmd = _build_cmd_claude("haiku-4.5", "Review this.")
        self.assertIn("claude", cmd)
        self.assertIn("haiku-4.5", cmd)
        self.assertIn("Review this.", cmd)

    def test_claude_includes_dangerous_flag_when_not_isolated(self):
        """Verify --dangerously-skip-permissions is included when isolated=False."""
        cmd = _build_cmd_claude("haiku-4.5", "Review this.", isolated=False)
        self.assertIn("--dangerously-skip-permissions", cmd)

    def test_claude_excludes_dangerous_flag_when_isolated(self):
        """Verify --dangerously-skip-permissions is excluded when isolated=True."""
        cmd = _build_cmd_claude("haiku-4.5", "Review this.", isolated=True)
        self.assertNotIn("--dangerously-skip-permissions", cmd)

    def test_codex_includes_model(self):
        """Verify the codex command includes the binary name and model."""
        cmd = _build_cmd_codex("gpt-5-codex")
        self.assertIn("codex", cmd)
        self.assertIn("gpt-5-codex", cmd)

    def test_codex_includes_exec_subcommand(self):
        """Verify the codex command uses the 'exec' subcommand, not --quiet."""
        cmd = _build_cmd_codex("gpt-5-codex")
        self.assertIn("exec", cmd)
        self.assertNotIn("--quiet", cmd)

    def test_codex_uses_stdin_dash(self):
        """Verify the codex command includes the '-' stdin marker."""
        cmd = _build_cmd_codex("gpt-5-codex")
        self.assertIn("-", cmd)

    def test_codex_prompt_not_in_command_args(self):
        """Verify the prompt is piped via stdin, not passed as a positional command arg."""
        # Prompt is piped via stdin, NOT passed as a positional arg
        cmd = _build_cmd_codex("gpt-5-codex")
        self.assertNotIn("Refactor this function.", cmd)


# ── llama HTTP payload ────────────────────────────────────────────────────────

class TestLlamaHTTPPayload(unittest.TestCase):

    def _make_mock_response(self, content: str) -> MagicMock:
        """Build a mock HTTP response object mimicking a llama-server chat completion."""
        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps({
            "choices": [{"message": {"content": content}}]
        }).encode()
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        return mock_resp

    def _capture_payload(self, prompt: str, model: str = "gemma-4-12b",
                         max_tokens: int = _LLAMA_MAX_TOKENS_DEFAULT) -> dict:
        """Call _call_llama_direct with a mocked urlopen and capture the request body/URL."""
        captured: dict = {}

        def fake_urlopen(req, timeout):
            """Capture the outgoing request body and URL, then return a mock response."""
            captured["body"] = json.loads(req.data.decode())
            captured["url"] = req.full_url
            return self._make_mock_response("Paris")

        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            out_path = f.name
        try:
            with patch("urllib.request.urlopen", fake_urlopen):
                _call_llama_direct(prompt, model, out_path, max_tokens=max_tokens)
        finally:
            if os.path.exists(out_path):
                os.unlink(out_path)
        return captured

    def test_url_is_llama_server(self):
        """Verify the request URL matches the configured llama-server endpoint."""
        captured = self._capture_payload("Capital of France?")
        self.assertEqual(captured["url"], _LLAMA_SERVER_URL)

    def test_payload_model_field(self):
        """Verify the request payload's model field matches the passed model."""
        captured = self._capture_payload("Capital of France?", model="gemma-4-12b")
        self.assertEqual(captured["body"]["model"], "gemma-4-12b")

    def test_payload_stream_is_false(self):
        """Verify the request payload disables streaming."""
        captured = self._capture_payload("Capital of France?")
        self.assertIs(captured["body"]["stream"], False)

    def test_payload_default_max_tokens(self):
        """Verify the request payload uses the default max_tokens when not overridden."""
        captured = self._capture_payload("Capital of France?")
        self.assertEqual(captured["body"]["max_tokens"], _LLAMA_MAX_TOKENS_DEFAULT)

    def test_payload_custom_max_tokens(self):
        """Verify the request payload uses a custom max_tokens value when provided."""
        captured = self._capture_payload("Capital of France?", max_tokens=50)
        self.assertEqual(captured["body"]["max_tokens"], 50)

    def test_payload_user_message_role(self):
        """Verify the request payload has exactly one message with role 'user'."""
        captured = self._capture_payload("Capital of France?")
        messages = captured["body"]["messages"]
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["role"], "user")

    def test_payload_user_message_content(self):
        """Verify the request payload's user message contains the prompt text."""
        captured = self._capture_payload("Capital of France?")
        self.assertIn("France", captured["body"]["messages"][0]["content"])

    def test_output_written_to_file(self):
        """Verify the response content is written to the output file."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            out_path = f.name
        try:
            with patch("urllib.request.urlopen", lambda req, timeout: self._make_mock_response("Paris")):
                _call_llama_direct("Capital of France?", "gemma-4-12b", out_path)
            with open(out_path) as f:
                self.assertEqual(f.read(), "Paris")
        finally:
            if os.path.exists(out_path):
                os.unlink(out_path)


# ── Constants ─────────────────────────────────────────────────────────────────

class TestConstants(unittest.TestCase):

    def test_llama_server_url(self):
        """Verify the configured llama-server URL constant."""
        self.assertEqual(_LLAMA_SERVER_URL, "http://localhost:8089/v1/chat/completions")

    def test_llama_max_tokens_default(self):
        """Verify the default max_tokens constant for llama calls."""
        self.assertEqual(_LLAMA_MAX_TOKENS_DEFAULT, 120)


# ── _load_default_models JSON override behavior ───────────────────────────────

class TestLoadDefaultModels(unittest.TestCase):

    def test_returns_all_six_backends_when_json_absent(self):
        """Verify all backend keys are present in the fallback defaults."""
        with patch("os.path.exists", return_value=False):
            result = _load_default_models()
        self.assertEqual(set(result.keys()), {"copilot", "gemini", "claude", "agy", "codex", "cursor", "llama"})

    def test_returns_hardcoded_llama_model_when_json_absent(self):
        """Verify the hardcoded llama default model is used when the JSON file is absent."""
        with patch("os.path.exists", return_value=False):
            result = _load_default_models()
        self.assertEqual(result["llama"], "gemma-4-12b")

    def test_overrides_default_from_valid_json(self):
        """Verify a valid JSON override replaces the hardcoded default model."""
        json_data = json.dumps({"llama": {"model": "custom-model-1b"}})
        with patch("os.path.exists", return_value=True), \
             patch("builtins.open", mock_open(read_data=json_data)):
            result = _load_default_models()
        self.assertEqual(result["llama"], "custom-model-1b")

    def test_ignores_entry_without_model_key(self):
        """Verify an entry missing the 'model' key falls back to the hardcoded default."""
        json_data = json.dumps({"llama": {"description": "no model key"}})
        with patch("os.path.exists", return_value=True), \
             patch("builtins.open", mock_open(read_data=json_data)):
            result = _load_default_models()
        self.assertEqual(result["llama"], "gemma-4-12b")

    def test_returns_hardcoded_defaults_on_malformed_json(self):
        """Verify malformed JSON falls back to hardcoded defaults for all backends."""
        with patch("os.path.exists", return_value=True), \
             patch("builtins.open", mock_open(read_data="not valid json{{{")):
            result = _load_default_models()
        self.assertEqual(result["llama"], "gemma-4-12b")
        self.assertEqual(set(result.keys()), {"copilot", "gemini", "claude", "agy", "codex", "cursor", "llama"})


class TestCapabilityTierResolution(unittest.TestCase):

    def test_catalog_selects_model_for_requested_tier(self):
        cli, model = _resolve_cli_and_model("copilot", None, "medium")
        self.assertEqual(cli, "copilot")
        self.assertTrue(model)

    def test_explicit_model_remains_an_override(self):
        self.assertEqual(_resolve_cli_and_model("copilot", "caller-model", "high"), ("copilot", "caller-model"))

    def test_ready_profile_preference_is_used_when_no_explicit_model_exists(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory) / "profile.json"
            profile.write_text(json.dumps({
                "schema_version": 1,
                "providers": {
                    "copilot": {
                        "available": True,
                        "model_tiers": {"low": "profile-low", "medium": "gpt-5.3-codex", "high": "profile-high"},
                    }
                },
                "constraints": {"workplace_restrictions": [], "network_restricted": False},
                "fallback_order": ["copilot"],
                "source": "user-confirmed",
                "updated_at": "2026-09-10T00:00:00+00:00",
            }), encoding="utf-8")

            self.assertEqual(
                _resolve_cli_and_model("copilot", None, "medium", profile_path=str(profile)),
                ("copilot", "gpt-5.3-codex"),
            )

    def test_invalid_profile_model_falls_back_to_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory) / "profile.json"
            profile.write_text(json.dumps({
                "schema_version": 1,
                "providers": {"copilot": {"available": True, "model_tiers": {"medium": "withdrawn-model"}}},
                "constraints": {"workplace_restrictions": [], "network_restricted": False},
                "fallback_order": ["copilot"],
                "source": "user-confirmed",
                "updated_at": "2026-09-10T00:00:00+00:00",
            }), encoding="utf-8")

            cli, model = _resolve_cli_and_model("copilot", None, "medium", profile_path=str(profile))

            self.assertEqual(cli, "copilot")
            self.assertEqual(model, _resolve_catalog_model("copilot", "medium"))

    def test_profile_catalog_rejection_falls_back_without_raising(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory) / "profile.json"
            profile.write_text(json.dumps({
                "schema_version": 1,
                "providers": {"copilot": {
                    "available": True,
                    "model_tiers": {"medium": "withdrawn-model"},
                }},
                "constraints": {},
                "fallback_order": ["copilot"],
                "source": "user-confirmed",
                "updated_at": "2026-09-09T00:00:00+00:00",
            }), encoding="utf-8")

            with patch("run_agent._resolve_catalog_model", side_effect=[
                RuntimeError("preferred model rejected"),
                "catalog-fallback",
            ]):
                assert _resolve_cli_and_model(
                    "copilot", None, "medium", profile_path=str(profile)
                ) == ("copilot", "catalog-fallback")

    def test_explicit_model_overrides_profile_preference(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory) / "profile.json"
            profile.write_text(json.dumps({
                "schema_version": 1,
                "providers": {"copilot": {
                    "available": True,
                    "model_tiers": {"medium": "profile-model"},
                }},
                "constraints": {},
                "fallback_order": ["copilot"],
                "source": "user-confirmed",
                "updated_at": "2026-09-09T00:00:00+00:00",
            }), encoding="utf-8")

            assert _resolve_cli_and_model(
                "copilot", "explicit-model", "medium", profile_path=str(profile)
            ) == ("copilot", "explicit-model")

    def test_missing_provider_profile_uses_catalog_default(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory) / "profile.json"
            profile.write_text(json.dumps({
                "schema_version": 1,
                "providers": {"codex": {"available": True}},
                "constraints": {},
                "fallback_order": ["codex"],
                "source": "user-confirmed",
                "updated_at": "2026-09-09T00:00:00+00:00",
            }), encoding="utf-8")

            cli, model = _resolve_cli_and_model(
                "copilot", None, "low", profile_path=str(profile)
            )

            assert cli == "copilot"
            assert model

    def test_unavailable_profile_provider_uses_explicit_cli_catalog_default(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory) / "profile.json"
            profile.write_text(json.dumps({
                "schema_version": 1,
                "providers": {"copilot": {
                    "available": False,
                    "model_tiers": {"medium": "profile-model"},
                }},
                "constraints": {},
                "fallback_order": ["codex", "copilot"],
                "source": "user-confirmed",
                "updated_at": "2026-09-09T00:00:00+00:00",
            }), encoding="utf-8")

            cli, model = _resolve_cli_and_model(
                "copilot", None, "medium", profile_path=str(profile)
            )

            assert cli == "copilot"
            assert model == _resolve_catalog_model("copilot", "medium")

    def test_snapshot_bearing_profile_is_not_used_without_current_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory) / "profile.json"
            profile.write_text(json.dumps({
                "schema_version": 1,
                "providers": {"copilot": {
                    "available": True,
                    "model_tiers": {"medium": "stale-profile-model"},
                }},
                "constraints": {},
                "fallback_order": ["copilot"],
                "source": "user-confirmed",
                "updated_at": "2026-09-09T00:00:00+00:00",
                "plugin_snapshot": "unknown-current-plugin",
            }), encoding="utf-8")

            cli, model = _resolve_cli_and_model(
                "copilot", None, "medium", profile_path=str(profile)
            )

            assert cli == "copilot"
            assert model == _resolve_catalog_model("copilot", "medium")


# ── Cursor & Fallback Chain Tests ─────────────────────────────────────────────

class TestCursorCommandBuilder(unittest.TestCase):

    def test_cursor_basic_print_mode(self):
        cmd = _build_cmd_cursor("grok-2", "Analyze code", isolated=False)
        self.assertEqual(cmd[0], "agent")
        self.assertIn("-p", cmd)
        self.assertIn("Analyze code", cmd)
        self.assertIn("--trust", cmd)
        self.assertIn("grok-2", cmd)

    def test_cursor_isolated_uses_plan_mode(self):
        cmd = _build_cmd_cursor(None, "Plan migration", isolated=True)
        self.assertEqual(cmd[0], "agent")
        self.assertIn("--mode", cmd)
        self.assertIn("plan", cmd)
        self.assertNotIn("--trust", cmd)


class TestRateLimitDetection(unittest.TestCase):

    def test_detects_various_rate_limit_patterns(self):
        self.assertTrue(_is_rate_limit_or_capacity_error("HTTP 429 Too Many Requests"))
        self.assertTrue(_is_rate_limit_or_capacity_error("ResourceExhausted: Quota exceeded"))
        self.assertTrue(_is_rate_limit_or_capacity_error("ERROR: Selected model is at capacity. Please try a different model."))
        self.assertTrue(_is_rate_limit_or_capacity_error("You've reached your usage limit. Resets at 3:00 PM"))
        self.assertTrue(_is_rate_limit_or_capacity_error("Your credit balance is too low"))
        self.assertTrue(_is_rate_limit_or_capacity_error("Not logged in"))

    def test_ignores_syntax_and_normal_errors(self):
        self.assertFalse(_is_rate_limit_or_capacity_error("TypeError: int object is not callable"))
        self.assertFalse(_is_rate_limit_or_capacity_error("SyntaxError: unexpected EOF while parsing"))


class TestFallbackChainExecution(unittest.TestCase):

    @patch("run_agent._execute_cli_command")
    def test_fallback_chain_triggers_on_rate_limit(self, mock_exec):
        # First call (claude) fails with capacity limit; second call (agy) succeeds
        mock_exec.side_effect = [
            BackendExecutionError("claude", 1, "ERROR: Selected model is at capacity."),
            None,
        ]
        output_path = os.path.join(tempfile.gettempdir(), "test-fallback-out.md")
        run_agent(
            "/dev/null", "/dev/null", output_path, "Analyze code",
            cli="claude", fallback_chain="agy",
        )
        self.assertEqual(mock_exec.call_count, 2)

    @patch("run_agent._execute_cli_command")
    def test_fallback_chain_aborts_on_non_rate_limit_error(self, mock_exec):
        # First call fails with normal task error; fallback should NOT be triggered
        mock_exec.side_effect = BackendExecutionError("claude", 2, "AssertionError: Expected 42 but got 10")
        output_path = os.path.join(tempfile.gettempdir(), "test-abort-out.md")
        with self.assertRaises(SystemExit) as cm:
            run_agent(
                "/dev/null", "/dev/null", output_path, "Analyze code",
                cli="claude", fallback_chain="agy,codex",
            )
        self.assertEqual(cm.exception.code, 2)
        self.assertEqual(mock_exec.call_count, 1)


class TestCopilotGovernanceGuard(unittest.TestCase):

    def test_copilot_blocked_by_default_without_allow_copilot(self):
        output_path = os.path.join(tempfile.gettempdir(), "test-copilot-blocked.md")
        with self.assertRaisesRegex(ValueError, "Governance Guard"):
            run_agent(
                "/dev/null", "/dev/null", output_path, "Review code",
                cli="copilot", allow_copilot=False,
            )

    def test_copilot_blocked_in_fallback_chain_without_allow_copilot(self):
        output_path = os.path.join(tempfile.gettempdir(), "test-copilot-chain-blocked.md")
        with self.assertRaisesRegex(ValueError, "Governance Guard"):
            run_agent(
                "/dev/null", "/dev/null", output_path, "Review code",
                cli="claude", fallback_chain="agy,copilot", allow_copilot=False,
            )

    @patch("run_agent._execute_cli_command")
    def test_copilot_allowed_when_explicitly_authorized(self, mock_exec):
        output_path = os.path.join(tempfile.gettempdir(), "test-copilot-allowed.md")
        run_agent(
            "/dev/null", "/dev/null", output_path, "Review enterprise code",
            cli="copilot", allow_copilot=True,
        )
        mock_exec.assert_called_once()


if __name__ == "__main__":
    unittest.main()
