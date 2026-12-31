import hashlib
import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
AEC = ROOT / "scripts" / "aec"
sys.path.insert(0, str(ROOT / "scripts"))
import skill_route_hook
from skill_route_hook import render_route_context
import graphify_registry


class SkillRouteHookTests(unittest.TestCase):
    @staticmethod
    def _make_git_checkout(project):
        git_dir = project / ".git"
        git_dir.mkdir()
        (git_dir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        (git_dir / "objects").mkdir()

    def _environment(self, home):
        env = os.environ.copy()
        env.update({
            "HOME": str(home),
            "USERPROFILE": str(home),
            "LOCALAPPDATA": str(home / "local"),
            "XDG_DATA_HOME": str(home / "data"),
            "AEC_GRAPH_HOME": str(home / "external Graphify store"),
            "CODEX_HOME": str(home / ".codex"),
            "CLAUDE_CONFIG_DIR": str(home / ".claude"),
        })
        return env

    def _run(self, home, *args, payload=None):
        env = self._environment(home)
        if args[:2] == ("skill", "route-hook"):
            self._prepare_graphify_fixture(home, env)
        return subprocess.run(
            [sys.executable, str(AEC), *args],
            cwd=ROOT,
            env=env,
            input="" if payload is None else json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=10,
        )

    def _prepare_graphify_fixture(self, home, env):
        graph_root = home / "external Graphify store"
        graph_root.mkdir(parents=True, exist_ok=True)
        project_id = graphify_registry.project_id_for_root(ROOT)
        graph_out = graph_root / project_id / "graphify-out"
        graph_out.mkdir(parents=True, exist_ok=True)
        (graph_out / "graph.json").write_text(json.dumps({
            "graph": {"graphify_version": "fixture"},
            "nodes": [{"id": "entry", "label": "entry", "source_file": "README.md"}],
            "links": [], "hyperedges": [],
        }), encoding="utf-8")
        readme = ROOT / "README.md"
        readme_hash = hashlib.md5(readme.read_bytes(), usedforsecurity=False).hexdigest()
        (graph_out / "manifest.json").write_text(json.dumps({
            "README.md": {"semantic_hash": readme_hash},
        }), encoding="utf-8")
        (graph_out / ".graphify_detect.json").write_text(
            json.dumps({"total_files": 1, "total_words": 1}), encoding="utf-8",
        )
        graphify_registry.register_root(
            ROOT, graph_root=graph_root, source_observed_at="2026-12-18T16:18:07Z",
        )
        fake_bin = home / "bin"
        fake_bin.mkdir(parents=True, exist_ok=True)
        fake_graphify = fake_bin / ("graphify.py" if os.name == "nt" else "graphify")
        fake_graphify.write_text(
            f"#!{sys.executable}\nprint('NODE entry [src=README.md loc=L1 community=Fixture]')\n",
            encoding="utf-8",
        )
        fake_graphify.chmod(0o700)
        if os.name == "nt":
            fake_graphify.with_suffix(".cmd").write_text(
                '@echo off\n"' + sys.executable + '" "%~dp0graphify.py" %*\n', encoding="utf-8"
            )
        env["AEC_GRAPH_HOME"] = str(graph_root)
        env["PATH"] = str(fake_bin) + os.pathsep + env.get("PATH", "")

    def test_coordinator_preflight_is_bounded_and_keeps_core_invariants(self):
        preflight = skill_route_hook._COORDINATOR_PREFLIGHT
        self.assertLessEqual(len(preflight.split()), 160)
        self.assertLessEqual(len(preflight.split()), 45)
        self.assertTrue(preflight.startswith("AEC: Query selected-root Graphify"))
        for phrase in (
            "before planning",
            "Missing/stale/incomplete/PARTIAL blocks grounding",
            "verify sources",
            "Routes are scoped advice",
            "client controls loading/model/permissions",
            "never substitute",
            "Preserve intent/scope",
            "track owner/dependencies/output",
            "Test/fix each task before next",
            "refresh/query Graphify",
            "record status",
            "Parallelize independent work within client capacity (max 3)",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, preflight)

    def test_ready_and_blocked_route_contexts_are_explicit_and_bounded(self):
        ready = render_route_context({"recommendations": []}, {
            "root": str(ROOT), "status": "READY", "grounded_status": "READY",
            "freshness": "CURRENT", "coverage": {"observed_at": "now"},
            "grounded_reasons": [],
        })
        blocked = render_route_context({"recommendations": []}, {
            "root": str(ROOT), "status": "PARTIAL", "grounded_status": "BLOCKED",
            "freshness": "UNKNOWN", "coverage": {},
            "grounded_reasons": ["coverage incomplete"],
        })

        self.assertIn("grounding=READY", ready)
        self.assertIn("grounding=NOT_READY", blocked)
        self.assertIn("no graph-grounded claim is supported", blocked)
        self.assertNotIn("BLOCKED:", blocked)
        self.assertNotIn("do not claim", blocked)
        self.assertIn("coverage incomplete", blocked)
        self.assertLessEqual(len(ready), skill_route_hook._MAX_CONTEXT)
        self.assertLessEqual(len(blocked), skill_route_hook._MAX_CONTEXT)

    def test_diagnostic_queries_use_focused_english_terms(self):
        for prompt, expected in (("Pop!_OS lemot", ("linux", "process")),
                                 ("Versi Python beda di terminal dan VS Code", ("python", "version")),
                                 ("perbaikan berulang gagal", ("test", "runner"))):
            packet = skill_route_hook.build_intent_packet(prompt)
            self.assertEqual(packet["graphify_terms"][:2], expected)

    def test_skill_gap_queries_use_a_focused_catalog_topic(self):
        for prompt in ("skill yang kurang", "missing skill", "skill gap"):
            packet = skill_route_hook.build_intent_packet(prompt)
            self.assertEqual(list(packet["graphify_terms"][:2]), ["skill", "catalog"])

    def test_hook_embeds_action_and_gap_only_after_grounding(self):
        result = {"recommendations": [{"name": "aec-implementation", "role": "primary",
                   "path": "skills/aec-implementation/SKILL.md", "component_scope": "aec_local_only",
                   "rights_review_status": "generated_output_no_license_grant"}],
                  "missing_capabilities": ["aec-quality-assurance"]}
        context = render_route_context(result, {"grounded_status": "READY", "status": "READY"})
        self.assertIn("implement change", context)
        self.assertIn("review before adding", context)
        self.assertLessEqual(len(context.split()), 120)
        blocked = render_route_context({}, {"grounded_status": "BLOCKED", "status": "PARTIAL"})
        self.assertNotIn("Apply relevant steps", blocked)

    def test_one_and_multiple_skill_routes_keep_rights_metadata_without_bodies(self):
        prompt = "PRIVATE USER PROMPT"
        one = {
            "name": "aec-context-efficiency", "path": "/tmp/skill/SKILL.md",
            "role": "primary", "component_scope": "aec_bundle",
            "rights_review_status": "pending",
        }
        two = {
            "name": "aec-quality-assurance", "path": "/tmp/qa/SKILL.md",
            "role": "supporting", "component_scope": "aec_local_only",
            "rights_review_status": "generated_output_no_license_grant",
        }
        one_context = render_route_context({"recommendations": [one]})
        many_context = render_route_context({"recommendations": [one, two]})

        self.assertIn("aec-context-efficiency", one_context)
        self.assertIn("component_scope=aec_bundle", one_context)
        self.assertIn("rights_review_status=pending", one_context)
        self.assertIn("aec-quality-assurance", many_context)
        self.assertIn("rights_review_status=generated_output_no_license_grant", many_context)
        for context in (one_context, many_context):
            self.assertNotIn(prompt, context)
            self.assertNotIn("# Skill instructions", context)
            self.assertLessEqual(len(context), skill_route_hook._MAX_CONTEXT)

    def test_route_context_keeps_task_close_qa_visible_in_the_three_skill_context(self):
        recommendations = []
        for name in (
            "mattpocock-diagnosing-bugs", "ponytail", "aec-implementation",
            "aec-quality-assurance", "graphify",
        ):
            recommendations.append({
                "name": name,
                "path": f"/tmp/skills/{name}/SKILL.md",
                "role": "primary" if not recommendations else "supporting",
                "component_scope": "aec_local_only",
                "rights_scope": "generated_output",
                "rights_review_status": "generated_output_no_license_grant",
            })

        context = render_route_context({"recommendations": recommendations})

        self.assertIn("/tmp/skills/aec-quality-assurance/SKILL.md", context)
        self.assertIn("verify behavior", context)
        self.assertLessEqual(len(context.split()), skill_route_hook._MAX_CONTEXT_WORDS)
        self.assertLessEqual(len(context), skill_route_hook._MAX_CONTEXT)

    def test_task_close_qa_is_visible_but_deferred_from_initial_skill_context(self):
        result = {"recommendations": [
            {"name": "aec-implementation", "path": "/tmp/implementation/SKILL.md",
             "role": "primary", "load_when": "now", "component_scope": "aec_local_only",
             "rights_review_status": "generated_output_no_license_grant"},
            {"name": "aec-quality-assurance", "path": "/tmp/qa/SKILL.md",
             "role": "supporting", "load_when": "task_close", "component_scope": "aec_local_only",
             "rights_review_status": "generated_output_no_license_grant"},
        ]}
        context = render_route_context(result)
        self.assertIn("primary: aec-implementation", context)
        self.assertIn("task close: aec-quality-assurance", context)
        self.assertNotIn("supporting: aec-quality-assurance", context)

    def test_closeout_metadata_orders_tests_graphify_status_and_acceptance(self):
        context = skill_route_hook._COORDINATOR_PREFLIGHT.lower()
        ordered_steps = [
            "test/fix each task before next",
            "refresh/query graphify",
            "record status",
        ]
        positions = [context.index(step) for step in ordered_steps]
        self.assertEqual(positions, sorted(positions), context)

    def test_hook_graphify_gate_precedes_skill_recommendations(self):
        context = render_route_context({"recommendations": [{
            "name": "aec-architecture",
            "path": "/tmp/skills/aec-architecture/SKILL.md",
            "role": "primary",
            "component_scope": "aec_local_only",
            "rights_review_status": "pending",
        }]})

        self.assertLess(context.index("Query selected-root Graphify"),
                        context.index("aec-architecture"))
        self.assertIn("Routes are scoped advice", context)

    def test_prompt_hook_executes_graphify_preflight_before_skill_routing(self):
        events = []
        preflight = {
            "root": str(ROOT), "status": "READY", "grounded_status": "READY",
            "freshness": "CURRENT", "coverage": {"observed_at": "2026-12-18T16:18:07Z"},
            "grounded_reasons": [],
            "graph_evidence": [{"label": "skill route hook", "source_file": "scripts/skill_route_hook.py"}],
        }

        def query_first(project, prompt):
            events.append(("graphify", Path(project), prompt))
            return preflight

        def route_after(project, prompt, **kwargs):
            events.append(("route", Path(project), prompt, kwargs))
            return {"recommendations": []}

        with patch.object(skill_route_hook, "_query_graphify_before_routing", side_effect=query_first), \
             patch.object(skill_route_hook, "route_task", side_effect=route_after):
            context = skill_route_hook.handle_route_hook("codex", {
                "event_name": "UserPromptSubmit", "prompt": "Troubleshoot the selected project.",
                "cwd": str(ROOT),
            })

        self.assertEqual([item[0] for item in events], ["graphify", "route"])
        self.assertEqual(events[0][1], ROOT)
        self.assertEqual(events[1][1], ROOT)
        self.assertIn("grounding=READY", context)
        self.assertIn("freshness=CURRENT", context)
        self.assertEqual(events[1][3]["graph_evidence"], preflight["graph_evidence"])

    def test_prompt_hook_captures_task_list_after_graphify_and_before_routing(self):
        events = []
        preflight = {
            "root": str(ROOT), "status": "READY", "grounded_status": "READY",
            "freshness": "CURRENT", "coverage": {"observed_at": "2026-12-27T00:00:00Z"},
            "parent_index": {"status": "CURRENT"}, "pending_indexed_sources": [],
            "pending_semantic_documents": [], "graph_evidence": [], "grounded_reasons": [],
        }

        def query_first(project, prompt):
            events.append("graphify")
            return preflight

        def capture(client, payload, received_preflight, **kwargs):
            events.append("capture")
            self.assertEqual(received_preflight, preflight)
            self.assertEqual(payload["session_id"], "session-42")
            return {"status": "CAPTURED", "task_count": 2, "created_count": 2,
                    "superseded_count": 0}

        def route_after(project, prompt, **kwargs):
            events.append("route")
            return {"recommendations": []}

        with patch.object(skill_route_hook, "_query_graphify_before_routing", side_effect=query_first), \
             patch.object(skill_route_hook, "capture_prompt_tasks", side_effect=capture), \
             patch.object(skill_route_hook, "render_capture_note", return_value="AEC task list stored."), \
             patch.object(skill_route_hook, "route_task", side_effect=route_after):
            context = skill_route_hook.handle_route_hook("codex", {
                "event_name": "UserPromptSubmit",
                "prompt": "Task list:\n1. Implement task CLI\n2. Test capture",
                "session_id": "session-42", "cwd": str(ROOT),
            })

        self.assertEqual(events, ["graphify", "capture", "route"])
        self.assertIn("AEC task list stored.", context)
        self.assertLessEqual(len(context.split()), skill_route_hook._MAX_CONTEXT_WORDS)
        self.assertLessEqual(len(context), skill_route_hook._MAX_CONTEXT)

    def test_graphify_preflight_precedes_routing_for_each_prompt_shape(self):
        prompts = (
            ("simple", "Change this label.", {}),
            ("existing project", "Add a CLI option to this project.", {}),
            ("troubleshooting", "Troubleshoot the failing project test.", {}),
            ("multi-project", "Compare the AEC and demo bot project flows.", {
                "aec_project_root": str(ROOT),
            }),
        )
        preflight = {
            "root": str(ROOT), "status": "READY", "grounded_status": "READY",
            "freshness": "CURRENT", "coverage": {"observed_at": "2026-12-18T16:18:07Z"},
            "grounded_reasons": [],
        }

        for shape, prompt, extra in prompts:
            events = []

            def query_first(project, received_prompt):
                events.append(("graphify", Path(project), received_prompt))
                return preflight

            def route_after(project, received_prompt, **kwargs):
                events.append(("route", Path(project), received_prompt, kwargs))
                return {"recommendations": []}

            with self.subTest(shape=shape), \
                 patch.object(skill_route_hook, "_query_graphify_before_routing", side_effect=query_first), \
                 patch.object(skill_route_hook, "route_task", side_effect=route_after):
                context = skill_route_hook.handle_route_hook("codex", {
                    "event_name": "UserPromptSubmit", "prompt": prompt,
                    "cwd": str(ROOT), **extra,
                })

            self.assertEqual([event[0] for event in events], ["graphify", "route"])
            self.assertEqual(events[0][1], ROOT)
            self.assertEqual(events[1][1], ROOT)
            self.assertEqual(events[0][2], prompt)
            self.assertEqual(events[1][2], prompt)
            self.assertIn("Query selected-root Graphify", context)

    def test_prompt_hook_keeps_advisory_skill_routing_when_graphify_is_stale(self):
        blocked = {
            "root": str(ROOT), "status": "STALE", "grounded_status": "BLOCKED",
            "freshness": "STALE", "coverage": {"observed_at": "2026-12-17T00:00:00Z"},
            "grounded_reasons": ["selected Graphify shard is STALE"],
        }
        recommendation = {
            "name": "aec-implementation", "path": "/tmp/skills/aec-implementation/SKILL.md",
            "role": "primary", "component_scope": "aec_local_only",
            "rights_review_status": "generated_output_no_license_grant",
        }
        with patch.object(skill_route_hook, "_query_graphify_before_routing", return_value=blocked), \
             patch.object(skill_route_hook, "route_task", return_value={
                 "recommendations": [recommendation],
             }) as route:
            context = skill_route_hook.handle_route_hook("claude", {
                "hook_event_name": "UserPromptSubmit", "prompt": "Fix a bug in this project.",
                "cwd": str(ROOT),
            })

        route.assert_called_once_with(ROOT, "Fix a bug in this project.", graph_evidence=[])
        self.assertIn("grounding=NOT_READY", context)
        self.assertIn("unverified advice", context)
        self.assertIn("aec-implementation", context)
        self.assertIn("selected Graphify shard is STALE", context)

    def test_prompt_hook_routes_without_graph_evidence_when_semantic_docs_are_pending(self):
        partial = {
            "root": str(ROOT), "status": "PARTIAL", "grounded_status": "BLOCKED",
            "freshness": "CURRENT", "coverage": {"observed_at": "2026-12-26T07:00:00Z"},
            "graph_evidence": [{"label": "unverified", "source_file": "README.md"}],
            "grounded_reasons": ["semantic documents remain pending"],
        }
        with patch.object(skill_route_hook, "_query_graphify_before_routing", return_value=partial), \
             patch.object(skill_route_hook, "route_task", return_value={"recommendations": []}) as route:
            context = skill_route_hook.handle_route_hook("codex", {
                "event_name": "UserPromptSubmit", "prompt": "Continue the project implementation.",
                "cwd": str(ROOT),
            })

        route.assert_called_once_with(ROOT, "Continue the project implementation.", graph_evidence=[])
        self.assertIn("Graphify PARTIAL; grounding=NOT_READY", context)
        self.assertIn("semantic documents remain pending", context)
        self.assertNotIn("; grounding=READY;", context)

    def test_selected_root_resolution_uses_the_deepest_registered_ancestor(self):
        with tempfile.TemporaryDirectory(prefix="aec-hook-root-resolution-") as temp:
            workspace = Path(temp) / "workspace"
            project = workspace / "project"
            current = project / "src" / "module"
            current.mkdir(parents=True)
            registry = {"roots": [
                {"root_path": str(workspace)},
                {"root_path": str(project)},
            ]}
            with patch.object(skill_route_hook, "load_registry", return_value=registry):
                selected = skill_route_hook._resolve_registered_workspace_root(current)

        self.assertEqual(selected, project.resolve())

    def test_home_directory_graphify_task_resolves_to_the_registered_aec_root(self):
        with tempfile.TemporaryDirectory(prefix="aec-hook-home-root-") as temp:
            home = Path(temp) / "home"
            home.mkdir()
            (home / ".git").mkdir()
            registry = {"roots": [{"root_path": str(ROOT), "label": "ai-engineering"}]}
            with patch.object(skill_route_hook, "load_registry", return_value=registry), \
                 patch.object(Path, "home", return_value=home):
                selected = skill_route_hook._resolve_registered_workspace_root(
                    home, "raphify query still PARTIAL with coverage UNKNOWN."
                )

        self.assertEqual(selected, ROOT.resolve())

    def test_home_directory_without_explicit_project_context_stays_unresolved(self):
        with tempfile.TemporaryDirectory(prefix="aec-hook-home-unresolved-") as temp:
            home = Path(temp) / "home"
            home.mkdir()
            (home / ".git").mkdir()
            registry = {"roots": [{"root_path": str(ROOT), "label": "ai-engineering"}]}
            with patch.object(skill_route_hook, "load_registry", return_value=registry), \
                 patch.object(Path, "home", return_value=home):
                selected = skill_route_hook._resolve_registered_workspace_root(home, "Thanks!")

        self.assertIsNone(selected)

    def test_home_directory_uses_explicit_registered_project_mentioned_in_prompt(self):
        with tempfile.TemporaryDirectory(prefix="aec-hook-home-project-") as temp:
            home = Path(temp) / "home"
            project = Path(temp) / "external" / "samplechat_workspace"
            home.mkdir()
            project.mkdir(parents=True)
            registry = {"roots": [
                {"root_path": str(ROOT), "label": "ai-engineering"},
                {"root_path": str(project), "label": "samplechat_workspace"},
            ]}
            with patch.object(skill_route_hook, "load_registry", return_value=registry), \
                 patch.object(Path, "home", return_value=home):
                selected = skill_route_hook._resolve_registered_workspace_root(
                    home, "Fix samplechat_workspace Graphify query."
                )

        self.assertEqual(selected, project.resolve())

    def test_graphify_seed_selection_prefers_a_specific_task_node(self):
        with tempfile.TemporaryDirectory(prefix="aec-hook-query-seed-") as temp:
            graph_path = Path(temp) / "graph.json"
            graph_path.write_text(json.dumps({"nodes": [
                {"id": "graphify_registry", "label": "Graphify registry refresh", "source_file": "src/graphify_registry.py", "_callable": True},
                {"id": "coverage", "label": "COVERAGE", "source_file": "src/sources/adapters/example.ts"},
                {"id": "coverage", "label": "COVERAGE", "source_file": "src/sources/adapters/adzuna.ts"},
            ]}), encoding="utf-8")
            with patch.object(skill_route_hook, "resolve_registered_root", return_value={
                "resolved_shard_path": str(graph_path),
            }):
                selected = skill_route_hook._select_graphify_query_seed(
                    ROOT, "Graphify query still partial coverage unknown. Fix registry refresh."
                )

        self.assertEqual(selected, "graphify_registry")

    def test_graphify_seed_selection_skips_underspecified_prompt_terms(self):
        with tempfile.TemporaryDirectory(prefix="aec-hook-query-seed-weak-") as temp:
            graph_path = Path(temp) / "graph.json"
            graph_path.write_text(json.dumps({"nodes": [
                {"id": "coverage", "label": "COVERAGE", "source_file": "src/sources/adapters/adzuna.ts"},
                {"id": "source_query", "label": "SourceQuery", "source_file": "src/sources/types.ts"},
            ]}), encoding="utf-8")
            with patch.object(skill_route_hook, "resolve_registered_root", return_value={
                "resolved_shard_path": str(graph_path),
            }):
                selected = skill_route_hook._select_graphify_query_seed(
                    ROOT, "Graphify query is partial with coverage unknown."
                )

        self.assertIsNone(selected)

    def test_graphify_seed_selection_prefers_exact_project_identity_over_common_acronym_tests(self):
        with tempfile.TemporaryDirectory(prefix="aec-hook-query-seed-identity-") as temp:
            graph_path = Path(temp) / "graph.json"
            graph_path.write_text(json.dumps({"nodes": [
                {"id": "aec_identity", "label": "Agent Ecosystem Core (AEC)",
                 "source_file": "README.md", "file_type": "concept"},
                {"id": "aec_test", "label": ".test_aec_configuration()",
                 "source_file": "tests/test_aec.py", "file_type": "code", "_callable": True},
            ]}), encoding="utf-8")
            with patch.object(skill_route_hook, "resolve_registered_root", return_value={
                "resolved_shard_path": str(graph_path),
            }):
                selected = skill_route_hook._select_graphify_query_seeds(ROOT, "What is AEC?")

        self.assertEqual(selected, ("aec_identity",))

    def test_graphify_seed_selection_drops_negated_and_superseded_goal_terms(self):
        packet = skill_route_hook.build_intent_packet(
            "Previously fix login; instead explain behavior."
        )

        self.assertNotIn("login", packet["graphify_terms"])
        self.assertNotIn("previously", packet["graphify_terms"])
        self.assertNotIn("instead", packet["graphify_terms"])
        self.assertFalse(packet["graphify_query_eligible"])
        negated = skill_route_hook.build_intent_packet("Jangan test, jelaskan saja.")
        self.assertNotIn("test", negated["graphify_terms"])
        self.assertFalse(negated["acceptance_requested"])

    def test_graphify_seed_selection_refuses_high_degree_file_without_a_narrow_topic(self):
        with tempfile.TemporaryDirectory(prefix="aec-hook-query-seed-wide-file-") as temp:
            graph_path = Path(temp) / "graph.json"
            nodes = [{"id": "hook_file", "label": "skill_route_hook.py",
                      "source_file": "scripts/skill_route_hook.py"}]
            links = []
            for index in range(skill_route_hook._MAX_QUERY_SEED_DEGREE + 1):
                node_id = f"hook_symbol_{index}"
                nodes.append({"id": node_id, "label": f"hook_symbol_{index}()",
                              "source_file": "scripts/skill_route_hook.py", "_callable": True})
                links.append({"source": "hook_file", "target": node_id, "relation": "contains"})
            graph_path.write_text(json.dumps({"nodes": nodes, "links": links}), encoding="utf-8")
            with patch.object(skill_route_hook, "resolve_registered_root", return_value={
                "resolved_shard_path": str(graph_path),
            }):
                selected = skill_route_hook._select_graphify_query_seeds(
                    ROOT, "Fix scripts/skill_route_hook.py"
                )

        self.assertEqual(selected, ())

    def test_graphify_preflight_uses_bounded_orientation_query_without_task_topic(self):
        current = {
            "status": "READY", "resolution_status": "READY", "freshness": "CURRENT",
            "coverage": {"file_count": 75, "word_count": 1000, "observed_at": "now"},
        }
        query_result = {
            "status": "READY", "grounded_status": "READY", "freshness": "CURRENT",
            "coverage": current["coverage"], "grounded_reasons": [],
            "parent": {"returncode": 0,
                       "stdout": "NODE Agent Ecosystem Core (AEC) [src=README.md loc=L1 community=identity]"},
        }
        with patch.object(skill_route_hook, "_resolve_registered_workspace_root", return_value=ROOT), \
             patch.object(skill_route_hook, "resolve_registered_root", return_value=current), \
             patch.object(skill_route_hook, "parent_graph_status", return_value={"status": "CURRENT"}), \
             patch.object(skill_route_hook, "_select_project_orientation_seed", return_value="aec_identity"), \
             patch.object(skill_route_hook, "query_parent_first", return_value=query_result) as query:
            result = skill_route_hook._query_graphify_before_routing(
                ROOT, "Previously fix login; instead explain behavior."
            )

        query.assert_called_once_with(
            ROOT, "Orient to the selected project's purpose and current engineering workflow.",
            depth=1,
            seeds=("aec_identity",), max_shards=1,
        )
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["grounded_status"], "BLOCKED")
        self.assertEqual(result["freshness"], "CURRENT")
        self.assertIn("only selected-project orientation", " ".join(result["grounded_reasons"]).lower())

    def test_orientation_query_does_not_repeat_central_recovery(self):
        current = {
            "status": "READY", "resolution_status": "READY", "freshness": "CURRENT",
            "coverage": {"file_count": 75, "word_count": 1000, "observed_at": "now"},
        }
        blocked = {
            "status": "BLOCKED", "membership": "REGISTERED", "freshness": "CURRENT",
            "budget_exceeded": True, "parent": {"returncode": 0},
            "parent_index": {"status": "CURRENT"}, "coverage": current["coverage"],
            "grounded_reasons": ["Graphify query status is BLOCKED",
                                 "Graphify query answer exceeded the requested output budget"],
        }
        with patch.object(skill_route_hook, "_resolve_registered_workspace_root", return_value=ROOT), \
             patch.object(skill_route_hook, "resolve_registered_root", return_value=current), \
             patch.object(skill_route_hook, "parent_graph_status", return_value={"status": "CURRENT"}), \
             patch.object(skill_route_hook, "_select_project_orientation_seed", return_value="aec_identity"), \
             patch.object(skill_route_hook, "query_parent_first", return_value=blocked) as query:
            result = skill_route_hook._query_graphify_before_routing(
                ROOT, "Previously fix login; instead explain behavior."
            )

        self.assertEqual(query.call_count, 1)
        self.assertNotIn("budget", query.call_args.kwargs)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["grounded_status"], "BLOCKED")

    def test_capture_notice_reserves_global_hook_context_budget(self):
        preflight = {
            "root": str(ROOT), "status": "READY", "grounded_status": "BLOCKED",
            "freshness": "CURRENT", "coverage": {"observed_at": "now"},
            "grounded_reasons": ["Only selected-project orientation was queried; no unique task-specific Graphify seed was available."],
        }
        recommendations = [{
            "name": f"aec-skill-{index}",
            "path": f"/tmp/skills/aec-skill-{index}/SKILL.md",
            "role": "primary", "component_scope": "aec_local_only",
            "rights_scope": "generated_output",
            "rights_review_status": "generated_output_no_license_grant",
        } for index in range(1, 4)]
        capture_note = "AEC task list detected but not saved because this prompt has no stable session identifier."
        with patch.object(skill_route_hook, "_query_graphify_before_routing", return_value=preflight), \
             patch.object(skill_route_hook, "capture_prompt_tasks", return_value={
                 "status": "MANUAL_IMPORT_REQUIRED", "task_count": 2,
             }), \
             patch.object(skill_route_hook, "route_task", return_value={
                 "recommendations": recommendations,
             }), \
             patch.object(skill_route_hook, "render_capture_note", return_value=capture_note):
            context = skill_route_hook.handle_route_hook("codex", {
                "event_name": "UserPromptSubmit", "prompt": "1. Task one\n2. Task two",
                "cwd": str(ROOT),
            })

        self.assertIn(capture_note, context)
        self.assertLessEqual(len(context.split()), skill_route_hook._MAX_CONTEXT_WORDS)
        self.assertLessEqual(len(context), skill_route_hook._MAX_CONTEXT)

    def test_graphify_query_without_source_evidence_is_not_grounded(self):
        graph_result = {
            "status": "READY", "grounded_status": "READY", "freshness": "CURRENT",
            "membership": "REGISTERED", "truncated": False, "budget_exceeded": False,
            "coverage": {"observed_at": "now", "file_count": 1, "word_count": 1},
            "parent_index": {"status": "CURRENT"},
            "parent": {"returncode": 0, "stdout": "No matching nodes found."},
            "grounded_reasons": [],
        }
        with patch.object(skill_route_hook, "_resolve_registered_workspace_root", return_value=ROOT), \
             patch.object(skill_route_hook, "_select_graphify_query_seeds", return_value=()), \
             patch.object(skill_route_hook, "query_parent_first", return_value=graph_result):
            result = skill_route_hook._query_graphify_before_routing(ROOT, "Fix login.")

        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["grounded_status"], "BLOCKED")
        self.assertEqual(result["graph_evidence"], [])
        self.assertIn("no validated source nodes", " ".join(result["grounded_reasons"]).lower())

    def test_graphify_seed_selection_accepts_one_explicit_source_path(self):
        with tempfile.TemporaryDirectory(prefix="aec-hook-explicit-source-") as temp:
            graph_path = Path(temp) / "graph.json"
            graph_path.write_text(json.dumps({"nodes": [
                {"id": "file_node", "label": "payment.py", "source_file": "src/payment.py"},
                {"id": "call_node", "label": "charge", "source_file": "src/payment.py", "_callable": True},
                {"id": "other", "label": "payment.py", "source_file": "other/payment.py"},
            ]}), encoding="utf-8")
            with patch.object(skill_route_hook, "resolve_registered_root", return_value={"resolved_shard_path": str(graph_path)}):
                self.assertEqual(skill_route_hook._select_graphify_query_seeds(ROOT, "Fix src/payment.py"), ("file_node",))
                self.assertEqual(skill_route_hook._select_graphify_query_seeds(ROOT, "Fix payment.py"), ())

    def test_intent_packet_builds_english_graphify_question_and_preserves_identifiers(self):
        prompt = "Graphify gimana statusnya, masih dipakai? Cek scripts/skill_route_hook.py dan test."

        packet = skill_route_hook.build_intent_packet(prompt)
        question = packet["graphify_question"]

        self.assertEqual(packet["response_language"], "id")
        self.assertIn("currently", question)
        self.assertIn("status", question)
        self.assertIn("used", question)
        self.assertIn("scripts/skill_route_hook.py", question)
        self.assertNotIn("gimana", question)
        self.assertNotIn("dipakai", question)
        self.assertTrue(question.startswith("Find relevant source nodes for AEC task:"))

    def test_intent_packet_counts_task_items_without_echoing_prompt(self):
        prompt = "Fix routing.\n1. Update query.\n2. Test routing.\nMake sure both pass."

        packet = skill_route_hook.build_intent_packet(prompt)

        self.assertEqual(packet["task_item_count"], 2)
        self.assertTrue(packet["acceptance_requested"])
        self.assertTrue(packet["constraints_present"])
        self.assertEqual(packet["critical_unknowns"], ["selected project root"])
        self.assertNotIn(prompt, json.dumps(packet))

    def test_english_query_keeps_partial_coverage_terms_for_misspelled_graphify(self):
        packet = skill_route_hook.build_intent_packet(
            "raphify query masih PARTIAL dengan coverage UNKNOWN"
        )

        self.assertIn("graphify", packet["graphify_terms"])
        self.assertIn("partial", packet["graphify_terms"])
        self.assertIn("coverage", packet["graphify_terms"])
        self.assertIn("unknown", packet["graphify_terms"])
        self.assertNotIn("masih", packet["graphify_question"])

    def test_graphify_seed_selection_rejects_tied_relevant_nodes(self):
        with tempfile.TemporaryDirectory(prefix="aec-hook-query-seed-ties-") as temp:
            graph_path = Path(temp) / "graph.json"
            graph_path.write_text(json.dumps({"nodes": [
                {"id": "routing_a", "label": "routing hook", "source_file": "scripts/skill_route_hook.py"},
                {"id": "routing_b", "label": "routing hook", "source_file": "scripts/skill_route_hook.py"},
                {"id": "routing_c", "label": "routing hook", "source_file": "scripts/skill_route_hook.py"},
                {"id": "unrelated", "label": "storage quota", "source_file": "scripts/graphify_registry.py"},
            ]}), encoding="utf-8")
            with patch.object(skill_route_hook, "resolve_registered_root", return_value={
                "resolved_shard_path": str(graph_path),
            }):
                selected = skill_route_hook._select_graphify_query_seeds(
                    ROOT, "Fix the routing hook and update its test."
                )

        self.assertEqual(selected, ())

    def test_graphify_output_parser_keeps_only_bounded_in_root_source_evidence(self):
        evidence = skill_route_hook._parse_graphify_evidence(
            ROOT,
            "NODE skill routing [src=scripts/skill_route_hook.py loc=L1 community=A]\n"
            "NODE escape [src=../outside.py loc=L2 community=B]\n"
            "not a node line\n",
        )

        self.assertEqual(evidence, [{
            "label": "skill routing", "source_file": "scripts/skill_route_hook.py",
        }])

    def test_graphify_partial_truncation_is_not_retried_by_hook_caller(self):
        first = {
            "status": "PARTIAL", "grounded_status": "BLOCKED", "freshness": "CURRENT",
            "membership": "REGISTERED", "truncated": True, "budget_exceeded": False,
            "coverage": {"observed_at": "now", "file_count": 1, "word_count": 1},
            "parent_index": {"status": "CURRENT"}, "parent": {"stdout": "[!] TRUNCATED: answer"},
            "grounded_reasons": ["Graphify query output was truncated"],
        }
        second = {
            "status": "READY", "grounded_status": "READY", "freshness": "CURRENT",
            "membership": "REGISTERED", "truncated": False, "budget_exceeded": False,
            "coverage": {"observed_at": "now", "file_count": 1, "word_count": 1},
            "parent_index": {"status": "CURRENT"}, "parent": {"stdout": "NODE route [src=scripts/skill_route_hook.py]"},
            "grounded_reasons": [],
        }
        with patch.object(skill_route_hook, "_resolve_registered_workspace_root", return_value=ROOT), \
             patch.object(skill_route_hook, "_select_graphify_query_seeds", return_value=("route",)), \
             patch.object(skill_route_hook, "query_parent_first", side_effect=[first, second]) as query:
            result = skill_route_hook._query_graphify_before_routing(ROOT, "Fix routing hook.")

        self.assertEqual(query.call_count, 1)
        self.assertNotIn("budget", query.call_args.kwargs)
        self.assertEqual(result["grounded_status"], "BLOCKED")
        self.assertEqual(result["graph_evidence"], [])

    def test_graphify_stale_root_refresh_failure_stays_blocked_without_requery(self):
        stale = {
            "status": "BLOCKED", "resolution_status": "READY", "freshness": "STALE",
            "coverage": {"observed_at": "now", "file_count": 1, "word_count": 1},
        }
        with patch.object(skill_route_hook, "_resolve_registered_workspace_root", return_value=ROOT), \
             patch.object(skill_route_hook, "_select_graphify_query_seeds", return_value=()), \
             patch.object(skill_route_hook, "resolve_registered_root", return_value=stale), \
             patch.object(skill_route_hook, "parent_graph_status", return_value={"status": "CURRENT"}), \
             patch.object(skill_route_hook, "_root_readiness_blockers", return_value=(["stale source hash"], [])), \
             patch.object(skill_route_hook, "refresh_registered_root", return_value={
                 "status": "BLOCKED", "reason": "Graphify CLI unavailable",
             }) as refresh, \
             patch.object(skill_route_hook, "_select_project_orientation_seed", return_value="aec_identity"), \
             patch.object(skill_route_hook, "query_parent_first", return_value=stale) as query:
            result = skill_route_hook._query_graphify_before_routing(ROOT, "Fix routing hook.")

        query.assert_called_once()
        refresh.assert_called_once_with(ROOT)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("Graphify CLI unavailable", " ".join(result["grounded_reasons"]))
        self.assertEqual(result["grounded_status"], "BLOCKED")

    def test_graphify_stale_root_gets_one_selected_refresh_then_one_query(self):
        stale = {
            "status": "BLOCKED", "resolution_status": "READY", "freshness": "STALE",
            "coverage": {"observed_at": "now", "file_count": 1, "word_count": 1},
        }
        current = {
            "status": "READY", "resolution_status": "READY", "freshness": "CURRENT",
            "coverage": {"observed_at": "now", "file_count": 1, "word_count": 1},
        }
        blocked_query = {"status": "BLOCKED", "grounded_status": "BLOCKED", "grounded_reasons": ["stale"]}
        ready_query = {
            "status": "READY", "grounded_status": "READY", "freshness": "CURRENT",
            "coverage": current["coverage"], "grounded_reasons": [],
            "parent": {"stdout": "NODE routing hook [src=scripts/skill_route_hook.py loc=L1 community=hook]"},
        }
        with patch.object(skill_route_hook, "_resolve_registered_workspace_root", return_value=ROOT), \
             patch.object(skill_route_hook, "_select_graphify_query_seeds", return_value=("route",)), \
             patch.object(skill_route_hook, "resolve_registered_root", side_effect=[stale, current]), \
             patch.object(skill_route_hook, "parent_graph_status", return_value={"status": "CURRENT"}), \
             patch.object(skill_route_hook, "_root_readiness_blockers", side_effect=[(["stale source hash"], []), ([], [])]), \
             patch.object(skill_route_hook, "refresh_registered_root", return_value={"status": "UPDATED"}) as refresh, \
             patch.object(skill_route_hook, "sync_parent_graph") as parent_sync, \
             patch.object(skill_route_hook, "query_parent_first", side_effect=[blocked_query, ready_query]) as query:
            result = skill_route_hook._query_graphify_before_routing(ROOT, "Fix routing hook.")

        refresh.assert_called_once_with(ROOT)
        parent_sync.assert_not_called()
        self.assertEqual(query.call_count, 2)
        self.assertEqual(query.call_args.kwargs["max_shards"], 1)
        self.assertTrue(result["auto_repair"]["ready"])
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["grounded_status"], "READY")

    def test_graphify_missing_shard_gets_one_registered_root_rebuild(self):
        missing = {"status": "BLOCKED", "resolution_status": "MISSING_SHARD", "freshness": "MISSING"}
        current = {
            "status": "READY", "resolution_status": "READY", "freshness": "CURRENT",
            "resolved_shard_path": str(ROOT / "external-graph.json"),
            "coverage": {"observed_at": "now", "file_count": 1, "word_count": 1},
        }
        blocked_query = {"status": "BLOCKED", "grounded_status": "BLOCKED", "grounded_reasons": ["shard missing"]}
        ready_query = {
            "status": "READY", "grounded_status": "READY", "freshness": "CURRENT",
            "coverage": current["coverage"], "grounded_reasons": [],
            "parent": {"stdout": "NODE routing hook [src=scripts/skill_route_hook.py loc=L1]"},
        }
        with patch.object(skill_route_hook, "_resolve_registered_workspace_root", return_value=ROOT), \
             patch.object(skill_route_hook, "_select_graphify_query_seeds", return_value=("route",)), \
             patch.object(skill_route_hook, "resolve_registered_root", side_effect=[missing, current]), \
             patch.object(skill_route_hook, "parent_graph_status", return_value={"status": "CURRENT"}), \
             patch.object(skill_route_hook, "_root_readiness_blockers", return_value=([], [])), \
             patch.object(skill_route_hook, "refresh_registered_root", return_value={"status": "UPDATED"}) as refresh, \
             patch.object(skill_route_hook, "query_parent_first", side_effect=[blocked_query, ready_query]) as query:
            result = skill_route_hook._query_graphify_before_routing(ROOT, "Fix routing hook.")

        refresh.assert_called_once_with(ROOT)
        self.assertEqual(query.call_count, 2)
        self.assertEqual(result["grounded_status"], "READY")

    def test_graphify_stale_parent_reconciles_membership_without_refreshing_roots(self):
        current = {
            "status": "READY", "resolution_status": "READY", "freshness": "CURRENT",
            "resolved_shard_path": str(ROOT / "external-graph.json"),
            "coverage": {"observed_at": "now", "file_count": 1, "word_count": 1},
        }
        blocked_query = {"status": "BLOCKED", "grounded_status": "BLOCKED", "grounded_reasons": ["parent stale"]}
        ready_query = {
            "status": "READY", "grounded_status": "READY", "freshness": "CURRENT",
            "coverage": current["coverage"], "grounded_reasons": [],
            "parent": {"stdout": "NODE routing hook [src=scripts/skill_route_hook.py loc=L1]"},
        }
        with patch.object(skill_route_hook, "_resolve_registered_workspace_root", return_value=ROOT), \
             patch.object(skill_route_hook, "_select_graphify_query_seeds", return_value=("route",)), \
             patch.object(skill_route_hook, "resolve_registered_root", return_value=current), \
             patch.object(skill_route_hook, "_root_readiness_blockers", return_value=([], [])), \
             patch.object(skill_route_hook, "parent_graph_status", side_effect=[
                 {"status": "STALE"}, {"status": "CURRENT"}, {"status": "CURRENT"},
             ]), \
             patch.object(skill_route_hook, "sync_parent_graph", return_value={"status": "CURRENT"}) as parent_sync, \
             patch.object(skill_route_hook, "refresh_registered_root") as refresh, \
             patch.object(skill_route_hook, "query_parent_first", side_effect=[blocked_query, ready_query]) as query:
            result = skill_route_hook._query_graphify_before_routing(ROOT, "Fix routing hook.")

        parent_sync.assert_called_once()
        refresh.assert_not_called()
        self.assertEqual(query.call_count, 2)
        self.assertEqual(result["grounded_status"], "READY")

    def test_unregistered_graphify_root_is_never_auto_registered_or_refreshed(self):
        blocked_query = {"status": "BLOCKED", "grounded_status": "BLOCKED", "grounded_reasons": ["not registered"]}
        with patch.object(skill_route_hook, "_resolve_registered_workspace_root", return_value=ROOT), \
             patch.object(skill_route_hook, "_select_graphify_query_seeds", return_value=("route",)), \
             patch.object(skill_route_hook, "query_parent_first", return_value=blocked_query) as query, \
             patch.object(skill_route_hook, "resolve_registered_root", side_effect=ValueError("not registered")), \
             patch.object(skill_route_hook, "refresh_registered_root") as refresh:
            result = skill_route_hook._query_graphify_before_routing(ROOT, "Fix routing hook.")

        query.assert_called_once()
        refresh.assert_not_called()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["grounded_status"], "BLOCKED")

    def test_route_context_is_compact_for_three_recommendations(self):
        recommendations = [{
            "name": f"aec-skill-{index}", "path": f"/home/user/.codex/skills/aec-skill-{index}/SKILL.md",
            "role": "primary" if index == 0 else "supporting", "component_scope": "aec_local_only",
            "rights_scope": "generated_output", "rights_review_status": "generated_output_no_license_grant",
            "creation_origin": "assistant_generated",
        } for index in range(3)]

        context = render_route_context({
            "recommendations": recommendations,
            "unavailable_requested_skills": ["missing-aec-skill"],
            "blocking_conflicts": ["graphify-skill"],
        }, {
            "root": str(ROOT), "status": "READY", "grounded_status": "READY",
            "freshness": "CURRENT", "coverage": {"observed_at": "now"}, "grounded_reasons": [],
        })

        self.assertLessEqual(len(context.split()), 120, context)
        self.assertNotIn("response language", context.lower())
        self.assertIn("Graphify READY; grounding=READY", context)
        self.assertIn("rights_scope=generated_output", context)
        self.assertIn("rights_review_status=generated_output_no_license_grant", context)
        self.assertIn("creation_origin=assistant_generated", context)
        self.assertIn("ASK_CLIENT", context)
        self.assertIn("missing-aec-skill", context)
        self.assertIn("graphify-skill", context)

    def test_route_metrics_never_invent_token_counts(self):
        absent = skill_route_hook.route_metrics("Hi", "Context", {"parent": {"stdout": "NODE x"}})
        present = skill_route_hook.route_metrics(
            "Hi", "Context", {"parent": {"stdout": "NODE x"}},
            token_usage={"input_tokens": 10, "output_tokens": 3},
        )

        self.assertEqual(absent["token_usage_status"], "UNMEASURED")
        self.assertIsNone(absent["input_tokens"])
        self.assertEqual(present["token_usage_status"], "MEASURED")
        self.assertEqual(present["input_tokens"], 10)
        self.assertEqual(present["output_tokens"], 3)

    def test_cli_opt_in_route_metrics_report_sizes_without_prompt_or_fake_tokens(self):
        with tempfile.TemporaryDirectory(prefix="aec-hook-metrics-") as temp, \
             patch.dict(os.environ, {"AEC_ROUTE_METRICS": "1"}):
            result = self._run(Path(temp), "skill", "route-hook", "codex", payload={
                "event_name": "UserPromptSubmit", "prompt": "Design the architecture for this project.",
                "cwd": str(ROOT),
            })

        self.assertEqual(result.returncode, 0, result.stderr)
        line = next(line for line in result.stderr.splitlines() if line.startswith("AEC_ROUTE_METRICS "))
        metrics = json.loads(line.removeprefix("AEC_ROUTE_METRICS "))
        self.assertEqual(metrics["token_usage_status"], "UNMEASURED")
        self.assertIsNone(metrics["input_tokens"])
        self.assertGreater(metrics["user_prompt_words"], 0)
        self.assertGreater(metrics["hook_context_words"], 0)
        self.assertNotIn("Design the architecture", line)

    def test_graphify_status_warning_selects_coverage_metadata_node(self):
        with tempfile.TemporaryDirectory(prefix="aec-hook-query-seed-coverage-") as temp:
            graph_path = Path(temp) / "graph.json"
            graph_path.write_text(json.dumps({"nodes": [
                {"id": "coverage_complete", "label": "_coverage_complete()",
                 "source_file": "scripts/graphify_registry.py", "_callable": True},
                {"id": "unrelated", "label": "unrelated()", "source_file": "scripts/skill_router.py",
                 "_callable": True},
            ]}), encoding="utf-8")
            with patch.object(skill_route_hook, "resolve_registered_root", return_value={
                "resolved_shard_path": str(graph_path),
            }):
                selected = skill_route_hook._select_graphify_query_seed(
                    ROOT, "raphify query still PARTIAL with coverage UNKNOWN."
                )

        self.assertEqual(selected, "coverage_complete")

    def test_graphify_preflight_uses_a_specific_seed_and_shallow_traversal(self):
        with patch.object(skill_route_hook, "_resolve_registered_workspace_root", return_value=ROOT), \
             patch.object(skill_route_hook, "_select_graphify_query_seeds", return_value=("selected-node",)), \
             patch.object(skill_route_hook, "query_parent_first", return_value={"status": "READY"}) as query:
            result = skill_route_hook._query_graphify_before_routing(ROOT, "Fix this module.")

        self.assertEqual(result["root"], str(ROOT))
        self.assertTrue(result["query"].startswith("Find relevant source nodes for AEC task:"))
        query.assert_called_once_with(
            ROOT, result["query"], depth=1,
            seeds=("selected-node",), max_shards=1,
        )

    def test_prompt_graph_query_work_stays_on_one_selected_root_as_registry_grows(self):
        query_result = {
            "status": "READY", "grounded_status": "READY", "freshness": "CURRENT",
            "membership": "REGISTERED", "truncated": False, "budget_exceeded": False,
            "coverage": {"observed_at": "now", "file_count": 1, "word_count": 1},
            "parent_index": {"status": "CURRENT"},
            "parent": {"stdout": "NODE selected [src=README.md loc=L1]"},
        }

        for root_count in (1, 4, 16, 64):
            unrelated = [
                {"root_path": f"/tmp/aec-unrelated-project-{index}", "label": f"unrelated-{index}"}
                for index in range(root_count - 1)
            ]
            registry = {"roots": [{"root_path": str(ROOT), "label": "ai-engineering"}, *unrelated]}
            with self.subTest(root_count=root_count), \
                 patch.object(skill_route_hook, "load_registry", return_value=registry), \
                 patch.object(skill_route_hook, "_select_graphify_query_seeds", return_value=("selected-node",)), \
                 patch.object(skill_route_hook, "query_parent_first", return_value=query_result) as query:
                result = skill_route_hook._query_graphify_before_routing(ROOT, "Fix the skill router.")

            self.assertEqual(result["root"], str(ROOT))
            query.assert_called_once_with(
                ROOT, result["query"], depth=1,
                seeds=("selected-node",), max_shards=1,
            )

    def test_home_graphify_warning_runs_seeded_aec_query_before_skill_routing(self):
        prompt = "raphify query still PARTIAL with coverage UNKNOWN."
        events = []
        with tempfile.TemporaryDirectory(prefix="aec-hook-home-query-") as temp:
            home = Path(temp) / "home"
            home.mkdir()
            (home / ".git").mkdir()
            graph_path = Path(temp) / "graph.json"
            graph_path.write_text(json.dumps({"nodes": [
                {"id": "coverage_complete", "label": "_coverage_complete()",
                 "source_file": "scripts/graphify_registry.py", "_callable": True},
            ]}), encoding="utf-8")
            registry = {"roots": [{"root_path": str(ROOT), "label": "ai-engineering"}]}

            def query_first(project, query_prompt, **kwargs):
                events.append(("graphify", Path(project), query_prompt, kwargs))
                return {
                    "status": "READY", "grounded_status": "READY", "freshness": "CURRENT",
                    "coverage": {"observed_at": "2026-12-19T01:15:38Z"}, "grounded_reasons": [],
                    "parent": {"returncode": 0,
                               "stdout": "NODE _coverage_complete() [src=scripts/graphify_registry.py loc=L1 community=test]"},
                }

            def route_after(project, route_prompt, **kwargs):
                events.append(("route", Path(project), route_prompt, kwargs))
                return {"recommendations": []}

            with patch.object(skill_route_hook, "load_registry", return_value=registry), \
                 patch.object(skill_route_hook, "resolve_registered_root", return_value={
                     "resolved_shard_path": str(graph_path),
                 }), patch.object(Path, "home", return_value=home), \
                 patch.object(skill_route_hook, "query_parent_first", side_effect=query_first), \
                 patch.object(skill_route_hook, "route_task", side_effect=route_after):
                context = skill_route_hook.handle_route_hook("codex", {
                    "event_name": "UserPromptSubmit", "prompt": prompt, "cwd": str(home),
                })

        self.assertEqual([event[0] for event in events], ["graphify", "route"])
        self.assertEqual(events[0][1], ROOT)
        self.assertEqual(events[0][3], {
            "depth": 1, "seeds": ("coverage_complete",), "max_shards": 1,
        })
        self.assertEqual(events[1][1], ROOT)
        self.assertIn("Graphify READY; grounding=READY", context)
        self.assertIn(f"root={ROOT}", context)

    def test_selected_unregistered_nested_repository_is_not_mapped_to_parent_project(self):
        with tempfile.TemporaryDirectory(prefix="aec-hook-nested-root-") as temp:
            workspace = Path(temp) / "workspace"
            nested = workspace / "separate-project"
            nested.mkdir(parents=True)
            self._make_git_checkout(nested)
            registry = {"roots": [{"root_path": str(workspace)}]}
            with patch.object(skill_route_hook, "load_registry", return_value=registry):
                selected = skill_route_hook._resolve_registered_workspace_root(nested)

        self.assertEqual(selected, nested.resolve())

    def test_prompt_hook_routes_unregistered_nested_project_without_registering_it(self):
        with tempfile.TemporaryDirectory(prefix="aec-hook-unregistered-project-") as temp:
            home = Path(temp) / "home"
            home.mkdir()
            project = Path(temp) / "workspace" / "unregistered-project"
            project.mkdir(parents=True)
            self._make_git_checkout(project)
            result = self._run(home, "skill", "route-hook", "codex", payload={
                "event_name": "UserPromptSubmit",
                "prompt": "Fix a bug in this project and verify the change with tests.",
                "cwd": str(project),
            })

            self.assertEqual(result.returncode, 0, result.stderr)
            output = json.loads(result.stdout)
            context = output["hookSpecificOutput"]["additionalContext"]
            registry = graphify_registry.load_registry(
                graph_root=home / "external Graphify store",
            )

        self.assertIn("grounding=NOT_READY", context)
        self.assertIn("unverified advice", context)
        self.assertIn("aec-implementation", context)
        self.assertEqual([row["root_path"] for row in registry["roots"]], [str(ROOT)])

    def test_hook_context_surfaces_relevant_matches_beyond_the_five_skill_cap(self):
        context = render_route_context({
            "recommendations": [],
            "omitted_recommendation_count": 1,
            "omitted_recommendations": [{
                "name": "aec-context-efficiency",
                "path": "/tmp/skills/aec-context-efficiency/SKILL.md",
                "component_scope": "aec_bundle",
                "rights_review_status": "generated_output_license_pending",
            }],
        })

        self.assertIn("Shortlist cap: 1 additional", context)
        self.assertIn("aec-context-efficiency", context)
        self.assertIn("component_scope=aec_bundle", context)
        self.assertIn("rights_review_status=generated_output_license_pending", context)

    def test_hook_context_reports_catalog_scan_limit(self):
        context = render_route_context({"recommendations": [], "catalog_summary": {"truncated": True}})

        self.assertIn("Skill catalog scan reached its 256-entry limit", context)

    def test_codex_prompt_hook_routes_real_prompt_and_preserves_rights_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            prompt = "Map automatic skill routing for Agent Ecosystem Core and preserve third-party licenses."
            result = self._run(home, "skill", "route-hook", "codex", payload={
                "event_name": "UserPromptSubmit",
                "prompt": prompt,
                "cwd": str(ROOT),
            })

        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        context = output["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(output["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("aec-architecture", context)
        self.assertIn("aec-security-performance", context)
        self.assertIn("component_scope=aec_local_only", context)
        self.assertIn("creation_origin=assistant_generated", context)
        self.assertIn("rights_scope=generated_output", context)
        self.assertIn("rights_review_status=generated_output_no_license_grant", context)
        self.assertIn("Routes are unverified advice, unopened until source check", context)
        self.assertIn("user/project/aec rules govern", context.lower())
        self.assertIn("no tool approval", context)
        self.assertNotIn(prompt, context)

    def test_bilingual_router_optimization_hook_recommends_task_skills_in_order(self):
        prompts = (
            "Optimize algorith for all optimize the skill and can be call all skill if AI was running "
            "and need to be perfect for problem solving and make sure the skill was right for optimize "
            "the AI models agent!",
            "Optimalkan algoritme routing skill agar agent memilih semua skill relevan saat mulai "
            "menyelesaikan masalah; perbarui router dan pastikan skill yang dipilih tepat.",
        )
        expected = ("aec-architecture", "aec-implementation", "aec-quality-assurance")

        for prompt in prompts:
            with self.subTest(prompt=prompt), tempfile.TemporaryDirectory() as tmp:
                result = self._run(Path(tmp), "skill", "route-hook", "codex", payload={
                    "event_name": "UserPromptSubmit",
                    "prompt": prompt,
                    "cwd": str(ROOT),
                })

            self.assertEqual(result.returncode, 0, result.stderr)
            context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
            positions = [context.find(skill) for skill in expected]
            self.assertTrue(all(position >= 0 for position in positions), context)
            self.assertEqual(positions, sorted(positions), context)
            self.assertNotIn("aec-security-performance", context)

    def test_hook_json_output_escapes_unicode_for_legacy_console_encoding(self):
        output_buffer = io.BytesIO()
        stdout = io.TextIOWrapper(output_buffer, encoding="cp1252")
        payload = json.dumps({"event_name": "UserPromptSubmit", "prompt": "test"}).encode("utf-8")
        stdin = type("Input", (), {"buffer": io.BytesIO(payload)})()
        context = "Apply relevant steps: inspect → test → verify"

        with patch.object(skill_route_hook.sys, "stdin", stdin), \
             patch.object(skill_route_hook.sys, "stdout", stdout), \
             patch.object(skill_route_hook, "handle_route_hook", return_value=context):
            self.assertEqual(skill_route_hook.cli_main("codex"), 0)
        stdout.flush()

        encoded = output_buffer.getvalue()
        self.assertTrue(encoded.isascii())
        self.assertIn(b"\\u2192", encoded)
        decoded = json.loads(encoded.decode("ascii"))
        self.assertEqual(decoded["hookSpecificOutput"]["additionalContext"], context)

    def test_claude_prompt_hook_uses_claude_event_name_and_returns_additional_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(Path(tmp), "skill", "route-hook", "claude", payload={
                "hook_event_name": "UserPromptSubmit",
                "prompt": "Design the architecture for this project.",
                "cwd": str(ROOT),
            })

        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("aec-architecture", output["hookSpecificOutput"]["additionalContext"])

    def test_explicit_missing_skill_is_reported_without_a_similar_substitute(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(Path(tmp), "skill", "route-hook", "codex", payload={
                "event_name": "UserPromptSubmit",
                "prompt": "Use UI UX Pro Max for this design task.",
                "cwd": str(ROOT),
            })

        self.assertEqual(result.returncode, 0, result.stderr)
        context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("ui-ux-pro-max", context)
        self.assertIn("ASK_CLIENT", context)
        self.assertNotIn("aec-uiux-browser", context)

    def test_prompt_hook_emits_graphify_gate_without_skill_match_and_ignores_non_prompt_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            greeting = self._run(home, "skill", "route-hook", "codex", payload={
                "event_name": "UserPromptSubmit", "prompt": "thanks!", "cwd": str(ROOT),
            })
            tool_event = self._run(home, "skill", "route-hook", "codex", payload={
                "event_name": "PostToolUse", "prompt": "design the architecture", "cwd": str(ROOT),
            })

        self.assertEqual(greeting.returncode, 0, greeting.stderr)
        self.assertIn("Query selected-root Graphify",
                      json.loads(greeting.stdout)["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(tool_event.returncode, 0, tool_event.stderr)
        self.assertEqual(tool_event.stdout, "")

    def test_routing_status_and_dry_run_do_not_create_client_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            status = self._run(home, "skill", "routing", "status")
            dry_run = self._run(home, "skill", "routing", "setup", "--dry-run")

            self.assertEqual(status.returncode, 0, status.stderr)
            status_report = json.loads(status.stdout)
            self.assertEqual(status_report["status"], "NOT_CONFIGURED")
            self.assertFalse(status_report["clients"]["codex"]["configured"])
            self.assertEqual(dry_run.returncode, 0, dry_run.stderr)
            self.assertEqual(json.loads(dry_run.stdout)["status"], "DRY_RUN")
            self.assertFalse((home / ".codex" / "hooks.json").exists())
            self.assertFalse((home / ".claude" / "settings.json").exists())

    def test_setup_and_remove_preserve_existing_claude_hooks_and_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            claude_settings = home / ".claude" / "settings.json"
            claude_settings.parent.mkdir(parents=True)
            original = {
                "permissions": {"allow": ["Read"]},
                "hooks": {"UserPromptSubmit": [{
                    "matcher": "",
                    "hooks": [{"type": "command", "command": "user-owned-hook"}],
                }]},
            }
            claude_settings.write_text(json.dumps(original))

            setup = self._run(home, "skill", "routing", "setup")
            self.assertEqual(setup.returncode, 0, setup.stderr)
            self.assertEqual(json.loads(setup.stdout)["status"], "CONFIGURED")
            configured = json.loads(claude_settings.read_text())
            self.assertEqual(configured["permissions"], original["permissions"])
            entries = configured["hooks"]["UserPromptSubmit"]
            self.assertEqual(entries[0], original["hooks"]["UserPromptSubmit"][0])
            self.assertTrue(any(
                "route-hook" in json.dumps(entry) for entry in entries[1:]
            ))

            remove = self._run(home, "skill", "routing", "remove")
            self.assertEqual(remove.returncode, 0, remove.stderr)
            removed = json.loads(claude_settings.read_text())
            self.assertEqual(removed["permissions"], original["permissions"])
            self.assertEqual(removed["hooks"]["UserPromptSubmit"], original["hooks"]["UserPromptSubmit"])
            codex_config = json.loads((home / ".codex" / "hooks.json").read_text())
            self.assertNotIn("UserPromptSubmit", codex_config.get("hooks", {}))

    def test_route_removal_keeps_the_separate_aec_memory_hook(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            codex_hooks = home / ".codex" / "hooks.json"
            codex_hooks.parent.mkdir(parents=True)
            memory_command = [sys.executable, str(AEC), "memory", "hook", "codex"]
            memory_command_text = shlex.join(memory_command)
            codex_hooks.write_text(json.dumps({"hooks": {"UserPromptSubmit": [{
                "matcher": "",
                "hooks": [{"type": "command", "command": memory_command_text}],
            }]}}))

            setup = self._run(home, "skill", "routing", "setup", "--client", "codex")
            self.assertEqual(setup.returncode, 0, setup.stderr)
            remove = self._run(home, "skill", "routing", "remove", "--client", "codex")
            self.assertEqual(remove.returncode, 0, remove.stderr)

            saved = json.loads(codex_hooks.read_text())
            commands = [child["command"] for entry in saved["hooks"]["UserPromptSubmit"]
                        for child in entry["hooks"]]
            self.assertEqual(commands, [memory_command_text])

    def test_setup_reports_partial_client_config_failure_without_hiding_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            claude_settings = home / ".claude" / "settings.json"
            claude_settings.parent.mkdir(parents=True)
            claude_settings.write_text("{invalid")

            result = self._run(home, "skill", "routing", "setup")

            self.assertEqual(result.returncode, 3)
            report = json.loads(result.stdout)
            self.assertEqual(report["status"], "PARTIAL")
            clients = {row["client"]: row for row in report["clients"]}
            self.assertEqual(clients["codex"]["status"], "INSTALLED")
            self.assertEqual(clients["claude"]["status"], "ERROR")
            self.assertTrue((home / ".codex" / "hooks.json").is_file())
            self.assertEqual(claude_settings.read_text(), "{invalid")

    def test_global_setup_dry_run_includes_routing_without_writing_client_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            result = self._run(home, "setup", "--dry-run")

            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertIn("skill_routing", report)
            self.assertEqual(report["skill_routing"]["status"], "DRY_RUN")
            self.assertFalse((home / ".codex" / "hooks.json").exists())
            self.assertFalse((home / ".claude" / "settings.json").exists())


if __name__ == "__main__":
    unittest.main()
