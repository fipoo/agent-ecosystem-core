"""Task-driven, client-owned capability negotiation contract tests."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import capability_adapters as adapters

AEC = ROOT / "scripts" / "aec"


class CapabilityAdapterTests(unittest.TestCase):
    def now(self):
        return datetime.now(timezone.utc)

    def report(self, *, client="codex", provider_scope="remote", capabilities=None, permissions=None,
               account_status="authenticated", observed_at=None, provider="client-selected-provider",
               model="client-selected-model", effort="high"):
        return {
            "schema_version": 1,
            "session": {
                "client": client,
                "surface": "cli",
                "observed_at": (observed_at or self.now()).isoformat(),
                "provider_scope": provider_scope,
                "provider": provider,
                "model": model,
                "effort": effort,
                "account_status": account_status,
            },
            "capabilities": capabilities or {},
            "permissions": permissions or {},
        }

    def test_catalog_names_owners_permissions_data_flow_and_safe_fallbacks(self):
        catalog = adapters.capability_catalog()
        by_id = {item["id"]: item for item in catalog}
        self.assertTrue({"ai.session", "ai.delegate", "browser.read", "browser.interact",
                         "native.discover", "native.capture", "native.input"}.issubset(by_id))
        self.assertEqual(by_id["ai.session"]["owner"], "active_client")
        self.assertIn("AEC makes no provider API call", by_id["ai.session"]["data_flow"])
        self.assertIn("never simulate a worker", by_id["ai.delegate"]["fallback"])
        self.assertIn("silently switch provider/model", by_id["ai.delegate"]["fallback"])
        self.assertIn("ask the user to operate", by_id["native.input"]["fallback"].lower())
        self.assertTrue(all(item["permission_prerequisites"] for item in catalog))

    def test_missing_session_report_stays_unverified_and_uses_coordinator_fallback(self):
        result = adapters.resolve_capabilities(["ai.delegate", "browser.read"], None)
        self.assertEqual(result["status"], "NOT_VERIFIED")
        self.assertEqual(result["execution"], "NEGOTIATION_ONLY")
        self.assertEqual(result["report_evidence"], "NOT_PROVIDED")
        self.assertTrue(all(item["status"] == "NOT_VERIFIED" for item in result["results"]))
        self.assertTrue(all(item["fallback"] for item in result["results"]))

    def test_remote_ai_reports_exact_client_selection_without_provider_substitution(self):
        report = self.report(
            capabilities={"ai.session": "available"},
            permissions={"network": "granted", "client_policy": "granted"},
        )
        result = adapters.resolve_capabilities(["ai.session"], report)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["session"]["provider"], "client-selected-provider")
        self.assertEqual(result["session"]["model"], "client-selected-model")
        self.assertEqual(result["session"]["effort"], "high")
        self.assertEqual(result["report_evidence"], "CALLER_REPORTED_NOT_INDEPENDENTLY_VERIFIED")
        self.assertFalse(result["provider_api_called"])

    def test_session_report_can_report_bounded_native_worker_capacity(self):
        report = self.report(capabilities={"ai.delegate": "available"},
                             permissions={"network": "granted", "client_policy": "granted"})
        report["session"]["max_concurrent_workers"] = 2
        result = adapters.resolve_capabilities(["ai.delegate"], report)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["session"]["max_concurrent_workers"], 2)
        contract = adapters.session_report_contract()
        self.assertIn("max_concurrent_workers", contract["optional_session_fields"])
        self.assertEqual(contract["maximum_concurrent_workers"], 3)

    def test_session_report_rejects_invalid_worker_capacity(self):
        for capacity in (0, 4, True, "2"):
            report = self.report(capabilities={"ai.delegate": "available"},
                                 permissions={"network": "granted", "client_policy": "granted"})
            report["session"]["max_concurrent_workers"] = capacity
            with self.subTest(capacity=capacity), self.assertRaisesRegex(
                adapters.CapabilityAdapterError, "max_concurrent_workers"
            ):
                adapters.resolve_capabilities(["ai.delegate"], report)

    def test_local_ai_does_not_require_network_permission_or_select_a_provider(self):
        report = self.report(
            provider_scope="local",
            capabilities={"ai.session": "available"},
            permissions={"client_policy": "granted"},
            provider="local-provider",
        )
        result = adapters.resolve_capabilities(["ai.session"], report)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["session"]["provider"], "local-provider")
        self.assertNotIn("network", result["results"][0]["permissions_required"])

    def test_remote_ai_blocks_when_network_permission_is_revoked(self):
        report = self.report(
            capabilities={"ai.session": "available"},
            permissions={"network": "denied", "client_policy": "granted"},
        )
        result = adapters.resolve_capabilities(["ai.session"], report)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["results"][0]["status"], "BLOCKED")
        self.assertIn("network", result["results"][0]["blocked_permissions"])

    def test_remote_ai_blocks_missing_account_and_unknown_provider_state(self):
        no_account = self.report(
            capabilities={"ai.session": "available"},
            permissions={"network": "granted", "client_policy": "granted"},
            account_status="unavailable",
        )
        result = adapters.resolve_capabilities(["ai.session"], no_account)
        self.assertEqual(result["results"][0]["status"], "BLOCKED")
        unknown = self.report(
            provider_scope="unknown", capabilities={"ai.session": "available"},
            permissions={"client_policy": "granted"},
        )
        self.assertEqual(adapters.resolve_capabilities(["ai.session"], unknown)["results"][0]["status"], "NOT_VERIFIED")

    def test_browser_read_requires_a_live_reported_session(self):
        report = self.report(
            capabilities={"browser.read": "available"},
            permissions={"browser_session": "granted"},
        )
        self.assertEqual(adapters.resolve_capabilities(["browser.read"], report)["status"], "READY")
        report["permissions"]["browser_session"] = "denied"
        result = adapters.resolve_capabilities(["browser.read"], report)
        self.assertEqual(result["results"][0]["status"], "BLOCKED")
        self.assertIn("browser_session", result["results"][0]["blocked_permissions"])

    def test_browser_interaction_requires_task_scope_and_confirmation_for_consequential_action(self):
        report = self.report(
            capabilities={"browser.interact": "available"},
            permissions={"browser_session": "granted", "site_write": "granted", "task_scope_authorized": "granted",
                         "immediate_confirmation": "not_checked"},
        )
        result = adapters.resolve_capabilities(["browser.interact"], report, consequential=True)
        self.assertEqual(result["results"][0]["status"], "NOT_VERIFIED")
        report["permissions"]["immediate_confirmation"] = "granted"
        self.assertEqual(adapters.resolve_capabilities(["browser.interact"], report, consequential=True)["status"], "READY")

    def test_native_capture_requires_window_scoped_capture_and_os_permission(self):
        report = self.report(
            capabilities={"native.capture": "available"},
            permissions={"screen_capture": "granted", "window_scoped_capture": "denied"},
        )
        result = adapters.resolve_capabilities(["native.capture"], report)
        self.assertEqual(result["results"][0]["status"], "BLOCKED")
        self.assertIn("window_scoped_capture", result["results"][0]["blocked_permissions"])

    def test_native_input_requires_accessibility_control_and_consequential_confirmation(self):
        report = self.report(
            capabilities={"native.input": "available"},
            permissions={"accessibility": "granted", "input_control": "granted", "task_scope_authorized": "granted",
                         "immediate_confirmation": "granted"},
        )
        result = adapters.resolve_capabilities(["native.input"], report, consequential=True)
        self.assertEqual(result["status"], "READY")
        report["permissions"]["accessibility"] = "denied"
        blocked = adapters.resolve_capabilities(["native.input"], report, consequential=True)
        self.assertEqual(blocked["results"][0]["status"], "BLOCKED")
        self.assertIn("accessibility", blocked["results"][0]["blocked_permissions"])

    def test_stale_report_is_refused_and_not_reused(self):
        old = self.now() - timedelta(minutes=6)
        report = self.report(observed_at=old, capabilities={"ai.session": "available"})
        result = adapters.resolve_capabilities(["ai.session"], report, now=self.now())
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["report_evidence"], "REJECTED_STALE")

    def test_unavailable_client_capability_returns_explicit_fallback(self):
        report = self.report(capabilities={"ai.delegate": "unavailable"})
        result = adapters.resolve_capabilities(["ai.delegate"], report)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["results"][0]["status"], "UNAVAILABLE")
        self.assertIn("coordinator-only", result["results"][0]["fallback"])

    def test_report_reader_rejects_oversized_and_symlinked_files(self):
        with tempfile.TemporaryDirectory(prefix="aec-capability-report-") as temp:
            root = Path(temp)
            oversized = root / "oversized.json"
            oversized.write_text(" " * (adapters.MAX_REPORT_BYTES + 1), encoding="utf-8")
            with self.assertRaisesRegex(adapters.CapabilityAdapterError, "64 KiB"):
                adapters.read_session_report(oversized)
            target = root / "target.json"
            target.write_text("{}", encoding="utf-8")
            link = root / "report.json"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks are unavailable on this host")
            with self.assertRaisesRegex(adapters.CapabilityAdapterError, "non-symlink"):
                adapters.read_session_report(link)

    def test_unknown_capabilities_duplicate_needs_and_credential_fields_are_rejected(self):
        with self.assertRaisesRegex(adapters.CapabilityAdapterError, "unsupported capability"):
            adapters.resolve_capabilities(["provider.switch"], None)
        with self.assertRaisesRegex(adapters.CapabilityAdapterError, "at least one"):
            adapters.resolve_capabilities([], None)
        with self.assertRaisesRegex(adapters.CapabilityAdapterError, "credential-like"):
            adapters.resolve_capabilities(["ai.session"], {"api_key": "must-not-be-accepted"})
        leaked_value = self.report(provider="sk-1234567890abcdef1234567890abcdef")
        with self.assertRaisesRegex(adapters.CapabilityAdapterError, "credential-shaped"):
            adapters.resolve_capabilities(["ai.session"], leaked_value)
        result = adapters.resolve_capabilities(["ai.session", "ai.session"], None)
        self.assertEqual(result["requested"], ["ai.session"])

    def test_malformed_capability_and_permission_states_return_contract_errors(self):
        report = self.report(capabilities={"ai.session": []})
        with self.assertRaisesRegex(adapters.CapabilityAdapterError, "unsupported capability or state"):
            adapters.resolve_capabilities(["ai.session"], report)
        report = self.report(permissions={"network": []})
        with self.assertRaisesRegex(adapters.CapabilityAdapterError, "unsupported permission or state"):
            adapters.resolve_capabilities(["ai.session"], report)


class CapabilityAdapterCliTests(unittest.TestCase):
    def test_list_and_missing_live_report_are_explicit_in_json(self):
        listed = subprocess.run([sys.executable, str(AEC), "capability", "list"], capture_output=True,
                                text=True, timeout=10)
        self.assertEqual(listed.returncode, 0, listed.stderr)
        payload = json.loads(listed.stdout)
        self.assertIn("browser.read", {row["id"] for row in payload["capabilities"]})
        self.assertIn("capability_ids", payload["session_report_contract"])
        self.assertFalse(payload["session_report_contract"]["credential_fields_allowed"])
        self.assertFalse(payload["provider_api_called"])

        resolved = subprocess.run([sys.executable, str(AEC), "capability", "resolve", "--need", "native.input"],
                                  capture_output=True, text=True, timeout=10)
        self.assertEqual(resolved.returncode, 3)
        result = json.loads(resolved.stdout)
        self.assertEqual(result["status"], "NOT_VERIFIED")
        self.assertEqual(result["results"][0]["status"], "NOT_VERIFIED")

    def test_resolve_accepts_ephemeral_stdin_report_without_echoing_report_content(self):
        report = {
            "schema_version": 1,
            "session": {
                "client": "codex", "surface": "cli", "observed_at": datetime.now(timezone.utc).isoformat(),
                "provider_scope": "local", "provider": "local-provider", "model": "local-model",
                "effort": "high", "account_status": "authenticated",
            },
            "capabilities": {"ai.session": "available"},
            "permissions": {"client_policy": "granted"},
        }
        resolved = subprocess.run(
            [sys.executable, str(AEC), "capability", "resolve", "--need", "ai.session", "--session-report", "-"],
            input=json.dumps(report), capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(resolved.returncode, 0, resolved.stderr)
        payload = json.loads(resolved.stdout)
        self.assertEqual(payload["status"], "READY")
        self.assertNotIn("session_id", payload["session"])
        self.assertNotIn("api_key", resolved.stdout)

    def test_cli_has_no_provider_or_model_override_option(self):
        resolved = subprocess.run(
            [sys.executable, str(AEC), "capability", "resolve", "--need", "ai.session", "--provider", "another-provider"],
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(resolved.returncode, 2)
        self.assertIn("unrecognized arguments", resolved.stderr)


if __name__ == "__main__":
    unittest.main()
