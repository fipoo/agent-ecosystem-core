"""Isolated CLI acceptance tests for user-selected AEC worker models."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
AEC = ROOT / "scripts" / "aec"
sys.path.insert(0, str(ROOT / "scripts"))


def load_aec_cli():
    name = "aec_cli_model_test"
    loader = importlib.machinery.SourceFileLoader(name, str(AEC))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    with patch.object(sys, "argv", ["aec"]):
        loader.exec_module(module)
    return module


class SubagentModelCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="aec-model-cli-")
        self.home = Path(self.temp.name)
        self.codex = self.home / ".codex"
        self.claude = self.home / ".claude"
        self.state = self.home / ".aec-state"
        self.state.mkdir()
        self.cli = load_aec_cli()
        self.cli.ROOT = ROOT
        self.cli.H = self.home
        self.cli.CODEX_HOME = self.codex
        self.cli.CLAUDE_HOME = self.claude
        self.cli.STATE_ROOT = self.state
        self.cli.AGENTS_SKILLS_HOME = self.home / ".agents/skills"
        self.cli.REG = self.state / "installation/registry.json"
        self.cli.PROJ = self.state / "registry/projects.json"

    def tearDown(self):
        self.temp.cleanup()

    def _inventory(self, models, status="OK"):
        return {
            "status": "OK" if status == "OK" else "PARTIAL",
            "scope": "temporary Codex config and mocked native catalog",
            "account_availability": "NOT_VERIFIED",
            "clients": [{
                "client": "codex",
                "label": "Codex",
                "surfaces": ["Codex CLI", "Codex for VS Code"],
                "runtime_status": "INSTALLED",
                "surface_status": {"cli": "INSTALLED", "vscode": "NOT_INSPECTED"},
                "configuration_root": str(self.codex),
                "catalog_status": "NATIVE_MODEL_LIST",
                "live_catalog": {
                    "status": status,
                    "source": "test fixture",
                    "models": [{"id": model} for model in models],
                    "note": "synthetic catalog; no account entitlement claim",
                },
                "account_availability": "NOT_VERIFIED",
                "default_behavior": "client native inheritance",
                "local_llm": {"status": "NOT_PROBED", "providers": [], "runtime_status": "NOT_PROBED",
                              "note": "external probes excluded from this test"},
                "model_entries": [],
                "note": "fixture",
                "issues": [],
            }],
            "local_runtime": [],
            "issues": [],
        }

    def _invoke(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["aec", *args]), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = self.cli.main()
        return code, stdout.getvalue(), stderr.getvalue()

    def test_model_pin_and_clear_use_selected_codex_id_without_touching_parent_settings(self):
        self.codex.mkdir(parents=True)
        config = self.codex / "config.toml"
        config.write_text('model = "coordinator-choice"\n[agents]\ndefault_subagent_model = "native-worker-default"\n')
        original_config = config.read_bytes()
        inventory = self._inventory(["user-selected-worker"])

        with patch("subagent_models.list_subagent_models", return_value=inventory):
            code, stdout, stderr = self._invoke(
                "subagent", "model", "set", "--client", "codex", "--model", "user-selected-worker", "--json",
            )
        self.assertEqual(code, 0, stderr)
        report = json.loads(stdout)
        self.assertEqual(report["selected_model"], "user-selected-worker")
        self.assertEqual(report["catalog_check"], "MATCHED_NATIVE_CATALOG")
        self.assertEqual(report["account_availability"], "NOT_VERIFIED")
        profile = self.codex / "agents/aec-worker.toml"
        self.assertEqual(tomllib.loads(profile.read_text())["model"], "user-selected-worker")
        self.assertEqual(config.read_bytes(), original_config)

        code, stdout, stderr = self._invoke("subagent", "model", "clear", "--client", "codex", "--json")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(json.loads(stdout)["selection"], "cleared from AEC-managed worker profile")
        self.assertNotIn("model", tomllib.loads(profile.read_text()))
        self.assertIn("native model inheritance", profile.read_text())
        self.assertEqual(config.read_bytes(), original_config)

    def test_unlisted_codex_model_is_refused_without_user_override(self):
        inventory = self._inventory(["catalog-model"])

        with patch("subagent_models.list_subagent_models", return_value=inventory):
            code, stdout, stderr = self._invoke(
                "subagent", "model", "set", "--client", "codex", "--model", "unlisted-model", "--json",
            )

        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("model is not in the active Codex model catalog", stderr)
        self.assertFalse((self.codex / "agents/aec-worker.toml").exists())

    def test_catalog_unavailable_requires_explicit_override_and_keeps_choice_visible(self):
        inventory = self._inventory([], status="UNAVAILABLE")

        with patch("subagent_models.list_subagent_models", return_value=inventory):
            refused = self._invoke(
                "subagent", "model", "set", "--client", "codex", "--model", "user-choice", "--json",
            )
        self.assertEqual(refused[0], 2)
        self.assertFalse((self.codex / "agents/aec-worker.toml").exists())

        with patch("subagent_models.list_subagent_models", return_value=inventory):
            code, stdout, stderr = self._invoke(
                "subagent", "model", "set", "--client", "codex", "--model", "user-choice",
                "--allow-unverified", "--json",
            )
        self.assertEqual(code, 0, stderr)
        report = json.loads(stdout)
        self.assertEqual(report["selected_model"], "user-choice")
        self.assertEqual(report["catalog_check"], "CATALOG_UNAVAILABLE_OVERRIDE")
        self.assertEqual(report["account_availability"], "NOT_VERIFIED")
        profile = self.codex / "agents/aec-worker.toml"
        self.assertEqual(tomllib.loads(profile.read_text())["model"], "user-choice")


if __name__ == "__main__":
    unittest.main()
