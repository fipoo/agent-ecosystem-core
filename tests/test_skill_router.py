"""Fast project-aware skill recommendation tests."""
import json
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from skill_router import _RULES, _WORKFLOW_PHASE, recommend_skills


class SkillRouterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="AEC Mac route ")
        self.root = Path(self.temp.name).resolve()
        self.aec_home = self.root / "aec-home"
        self.skills = self.aec_home / "skills"
        self.skills.mkdir(parents=True)
        scripts = self.aec_home / "scripts"
        scripts.mkdir()
        shutil.copy2(ROOT / "scripts" / "aec", scripts / "aec")
        shutil.copy2(ROOT / "scripts" / "paths.py", scripts / "paths.py")
        shutil.copy2(ROOT / "scripts" / "skill_router.py", scripts / "skill_router.py")
        shutil.copy2(ROOT / "scripts" / "skill_manager.py", scripts / "skill_manager.py")
        shutil.copy2(ROOT / "scripts" / "skill_components.py", scripts / "skill_components.py")
        shutil.copy2(ROOT / "manifest.json", self.aec_home / "manifest.json")

    def tearDown(self):
        self.temp.cleanup()

    def add_skills(self, *names):
        for name in names:
            folder = self.skills / name
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "SKILL.md").write_text("---\nname: " + name + "\n---\n")

    def set_skill_description(self, name, description):
        skill_file = self.skills / name / "SKILL.md"
        skill_file.write_text(
            "---\nname: " + name + "\ndescription: " + description + "\n---\n"
        )

    def run_route(self, project, task, agents_skills=None, extra_args=(), extra_env=None):
        env = os.environ.copy()
        env["HOME"] = str(self.root)
        env["USERPROFILE"] = str(self.root)
        env["AEC_HOME"] = str(self.aec_home)
        env["AEC_STATE_HOME"] = str(self.root / "state")
        if agents_skills is not None:
            env["AGENTS_SKILLS_HOME"] = str(agents_skills)
        if extra_env:
            env.update(extra_env)
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "aec"), "skill", "route",
             "--project", str(project), "--task", task, *extra_args],
            env=env,
            capture_output=True,
            text=True,
            timeout=5,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_project_markers_and_request_choose_web_accessibility_skills(self):
        project = self.root / "web-app"
        project.mkdir()
        (project / "package.json").write_text("{}\n")
        (project / "vite.config.ts").write_text("export default {}\n")
        self.add_skills("aec-uiux-browser", "design-taste-frontend", "aec-implementation")

        result = self.run_route(project, "Make mobile navigation responsive and check keyboard accessibility.")

        names = [item["name"] for item in result["recommendations"]]
        self.assertEqual(result["project"]["stack"], ["javascript", "web"])
        self.assertEqual(names[0], "aec-uiux-browser")
        self.assertLessEqual(len(names), 2)
        self.assertEqual(result["recommendations"][0]["role"], "primary")
        self.assertTrue(result["recommendations"][0]["reason"])

    def test_continuation_resume_does_not_route_career_profile(self):
        project = self.root / "aec-resume-task"
        project.mkdir()
        self.add_skills("aec-career-profile")

        prompt = (
            "Continue the numbered AEC implementation tasks; finish and test each task before "
            "preparing its successor; resume troubleshooting and compact task state; keep Mac "
            "and Windows tests skipped."
        )
        result = self.run_route(project, prompt)

        self.assertNotIn("aec-career-profile", [item["name"] for item in result["recommendations"]])

    def test_project_lifecycle_intent_routes_project_discovery_in_english_and_indonesian(self):
        project = self.root / "project-lifecycle-routing"
        project.mkdir()
        self.add_skills("aec-project-discovery")

        for prompt in (
            "Determine whether this is a fresh or continuing project.",
            "Tentukan apakah project ini fresh atau project lanjutan.",
        ):
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                self.assertEqual(
                    [item["name"] for item in result["recommendations"]],
                    ["aec-project-discovery"],
                )

    def test_requirement_driven_fresh_project_routes_discovery_and_product_requirements(self):
        project = self.root / "fresh-project-requirements-routing"
        project.mkdir()
        self.add_skills("aec-project-discovery", "aec-product-requirements")

        for prompt in (
            "Build a fresh project from user-approved requirements.",
            "Buat project fresh sesuai requirement pengguna.",
        ):
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                self.assertEqual(
                    [item["name"] for item in result["recommendations"]],
                    ["aec-project-discovery", "aec-product-requirements"],
                )

    def test_current_fresh_and_continuing_readiness_request_routes_requirements(self):
        project = self.root / "fresh-continuing-readiness-routing"
        project.mkdir()
        self.add_skills(
            "aec-project-discovery", "aec-product-requirements",
            "aec-quality-assurance", "graphify",
        )

        prompt = (
            "Pastikan semua kondisi selalu ready dan bisa dipakai dengan baik untuk project fresh "
            "maupun lanjutan; fresh harus dibuat sesuai requirement, lanjutan harus melanjutkan "
            "konteks dan Graphify current."
        )
        result = recommend_skills(project, prompt, (self.skills,))
        names = [item["name"] for item in result["recommendations"]]

        self.assertEqual(names[:2], ["aec-project-discovery", "aec-product-requirements"])
        self.assertIn("aec-quality-assurance", names)
        self.assertIn("graphify", names)

    def test_exact_fresh_continue_readiness_prompt_routes_project_flow(self):
        project = self.root / "exact-fresh-continue-readiness-routing"
        project.mkdir()
        self.add_skills("aec-project-discovery", "aec-product-requirements")

        result = recommend_skills(
            project,
            "pastikan semua kondisi selalu ready dan bisa di pakai dengan baik mau fresh / continue",
            (self.skills,),
        )

        self.assertEqual(
            [item["name"] for item in result["recommendations"]],
            ["aec-project-discovery", "aec-product-requirements"],
        )

    def test_career_resume_review_still_routes_career_profile(self):
        project = self.root / "career-review"
        project.mkdir()
        self.add_skills("aec-career-profile")

        for prompt in (
            "Review my resume and suggest improvements.",
            "Review my résumé and suggest improvements.",
            "Is my CV good?",
        ):
            with self.subTest(prompt=prompt):
                result = self.run_route(project, prompt)
                self.assertEqual(result["recommendations"][0]["name"], "aec-career-profile")

    def test_subagent_delegation_routes_subagent_skill_and_ignores_generic_design_terms(self):
        project = self.root / "subagent-delegation"
        project.mkdir()
        self.add_skills("subagent-driven-development", "design-taste-frontend")
        self.set_skill_description(
            "subagent-driven-development",
            "Split planned coding work into separate assignments and reconcile the results before integration.",
        )
        self.set_skill_description(
            "design-taste-frontend",
            "Use for frontend page design and visual review. Create one coherent system with one section per screen.",
        )

        prompts = (
            "Delegate one bounded source review to a subagent and return test proposals to the coordinator.",
            "Tugaskan satu subagent untuk review source terbatas dan minta koordinator merangkum usulan tes.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                result = self.run_route(project, prompt)
                names = [item["name"] for item in result["recommendations"]]
                self.assertEqual(names[0], "subagent-driven-development")
                self.assertNotIn("design-taste-frontend", names)

    def test_task1_multiclient_orchestration_route_does_not_elevate_frontend_design(self):
        project = self.root / "aec-client-orchestration"
        project.mkdir()
        self.add_skills("aec-architecture", "aec-engineering-governance",
                        "design-taste-frontend", "aec-implementation")

        # Task 1 recorded a client-scope prompt with design-taste-frontend as primary;
        # that exact prompt was not retained. This representative prompt captures its
        # CLI/VS Code + coordinator/worker-model intent for a labeled regression.
        prompt = (
            "Can Codex run this Graphify-first multi-agent workflow from the CLI and VS Code extension, "
            "with the coordinator using the active session model and coding workers using the model selected by the user?"
        )
        result = self.run_route(project, prompt)

        recommendations = result["recommendations"]
        self.assertEqual(recommendations[0]["name"], "aec-architecture")
        self.assertEqual(recommendations[0]["role"], "primary")
        self.assertNotEqual(recommendations[0]["name"], "design-taste-frontend")
        self.assertNotIn("design-taste-frontend", [item["name"] for item in recommendations])
        self.assertNotIn("unavailable_requested_skills", result)

    def test_troubleshooting_can_reroute_a_new_skill_need_with_rights_metadata(self):
        project = self.root / "aec-troubleshooting"
        project.mkdir()
        self.add_skills("systematic-debugging", "aec-security-performance")
        registry = self.root / "state" / "installation" / "skills.json"

        initial = self.run_route(project, "Debug the worker failure and trace the cause.")
        self.assertEqual(initial["recommendations"][0]["name"], "systematic-debugging")
        self.assertFalse(registry.exists())

        # A new evidence-backed subtask is routed independently; routing does not
        # install a skill or convert its pending rights review into clearance.
        followup = self.run_route(
            project,
            "Audit third-party skill license provenance in the worker handoff.",
        )
        recommendation = followup["recommendations"][0]
        self.assertEqual(recommendation["name"], "aec-security-performance")
        self.assertEqual(recommendation["component_scope"], "aec_local_only")
        self.assertEqual(recommendation["rights_scope"], "generated_output")
        self.assertEqual(recommendation["rights_review_status"], "generated_output_no_license_grant")
        self.assertFalse(registry.exists())

    def test_graph_evidence_boosts_only_an_already_relevant_skill_candidate(self):
        project = self.root / "graph-supported-route"
        project.mkdir()
        (project / "scripts").mkdir()
        (project / "scripts" / "skill_route_hook.py").write_text("# route hook\n", encoding="utf-8")
        self.add_skills("aec-route-hook-helper")
        self.set_skill_description("aec-route-hook-helper", "Route task hooks through relevant project source.")
        roots = (self.skills,)

        prompt_only = recommend_skills(project, "Please route this hook task.", roots)
        graph_supported = recommend_skills(
            project, "Please route this hook task.", roots,
            graph_evidence=[{"label": "route hook component", "source_file": "scripts/skill_route_hook.py"}],
        )

        self.assertEqual(prompt_only["recommendations"][0]["name"], "aec-route-hook-helper")
        self.assertEqual(graph_supported["recommendations"][0]["name"], "aec-route-hook-helper")
        self.assertEqual(graph_supported["recommendations"][0]["score"], prompt_only["recommendations"][0]["score"] + 1)
        self.assertEqual(graph_supported["recommendations"][0]["graph_support"], ["scripts/skill_route_hook.py"])

    def test_repair_workflow_distinguishes_code_from_host(self):
        self.add_skills("systematic-debugging", "mattpocock-diagnosing-bugs", "aec-implementation",
                        "aec-quality-assurance", "aec-linux-diagnostics", "aec-dev-environment")
        for prompt, expected in (
            ("Fix the login bug on Linux", ["systematic-debugging", "aec-implementation", "aec-quality-assurance"]),
            ("Perbaiki bug aplikasi", ["systematic-debugging", "aec-implementation", "aec-quality-assurance"]),
            ("Fix the difficult bug", ["mattpocock-diagnosing-bugs", "aec-implementation", "aec-quality-assurance"]),
            ("Fix Linux boot", ["aec-linux-diagnostics"]),
            ("Optimasi Linux", ["aec-linux-diagnostics"]),
            ("Fix the build fails only in CI", ["aec-dev-environment", "aec-quality-assurance"]),
            ("Implement a feature on Linux", ["aec-implementation", "aec-quality-assurance"]),
        ):
            with self.subTest(prompt=prompt):
                result = recommend_skills(self.root, prompt, (self.skills,))
                self.assertEqual([r["name"] for r in result["recommendations"]], expected)

    def test_developer_and_linux_routes_are_scoped(self):
        self.add_skills("aec-linux-diagnostics", "aec-dev-environment", "mattpocock-diagnosing-bugs",
                        "aec-implementation", "aec-quality-assurance")
        for prompt, expected in (
            ("Pop!_OS lemot", "aec-linux-diagnostics"),
            ("Diagnose Linux memory pressure", "aec-linux-diagnostics"),
            ("Build fails only in CI", "aec-dev-environment"),
            ("Versi Python beda di terminal dan VS Code", "aec-dev-environment"),
            ("Repeated failed fixes for a difficult bug", "mattpocock-diagnosing-bugs"),
            ("Implement a feature on Linux", "aec-implementation"),
        ):
            with self.subTest(prompt=prompt):
                result = recommend_skills(self.root, prompt, (self.skills,))
                self.assertEqual(result["recommendations"][0]["name"], expected)
        result = recommend_skills(self.root, "Linux service failed and test the fix", (self.skills,))
        self.assertEqual([r["name"] for r in result["recommendations"]],
                         ["aec-linux-diagnostics", "aec-quality-assurance"])

    def test_router_root_cause_work_uses_matt_without_ui_false_activation(self):
        self.add_skills("mattpocock-diagnosing-bugs", "aec-uiux-browser", "design-taste-frontend")
        self.set_skill_description("aec-uiux-browser", "Review and improve frontend interface usability.")
        self.set_skill_description("design-taste-frontend", "Design polished visual systems for frontend work.")
        result = recommend_skills(
            self.root,
            "Find the root cause of a false UI skill activation in the router.",
            (self.skills,),
        )
        self.assertEqual(
            [item["name"] for item in result["recommendations"]],
            ["mattpocock-diagnosing-bugs"],
        )

    def test_skill_review_ignores_generic_frontend_terms(self):
        self.add_skills("aec-quality-assurance", "design-taste-frontend")
        self.set_skill_description("design-taste-frontend", "Improve every existing frontend layout.")
        result = recommend_skills(self.root, "Analyze the existing skill in every section.", (self.skills,))
        self.assertEqual([r["name"] for r in result["recommendations"]], ["aec-quality-assurance"])

    def test_frontend_availability_policy_does_not_activate_visual_design_noun(self):
        self.add_skills("aec-uiux-browser", "design-taste-frontend")
        self.set_skill_description("aec-uiux-browser", "Review and improve frontend interface usability.")
        self.set_skill_description("design-taste-frontend", "Design polished visual systems for frontend work.")

        for prompt in (
            "Keep visual-design skills available for future frontend requests.",
            "Keep visual design skills available for future frontend requests.",
        ):
            with self.subTest(prompt=prompt):
                result = recommend_skills(self.root, prompt, (self.skills,))
                self.assertEqual(result["recommendations"], [])

        active = recommend_skills(
            self.root, "Design a visual-design system for the current frontend.", (self.skills,)
        )
        self.assertIn("aec-uiux-browser", [item["name"] for item in active["recommendations"]])

    def test_prompt_anchor_joins_graph_source_to_installed_skill(self):
        project = self.root / "billing"
        project.mkdir()
        (project / "ledger.py").write_text("pass")
        self.add_skills("invoice-audit")
        self.set_skill_description("invoice-audit", "Review invoice reconciliation discrepancies.")
        evidence = [{"source_file": "ledger.py", "label": "Invoice reconciliation"}]
        for prompt in ("Review ledger", "Periksa ledger"):
            result = recommend_skills(project, prompt, (self.skills,), graph_evidence=evidence)
            self.assertEqual(result["recommendations"][0]["name"], "invoice-audit")
            self.assertEqual(result["recommendations"][0]["graph_support"], ["ledger.py"])
        for prompt in ("Review payroll", "Do not review ledger"):
            result = recommend_skills(project, prompt, (self.skills,), graph_evidence=evidence)
            self.assertFalse(result["recommendations"])

    def test_missing_capability_is_advice_only(self):
        project = self.root / "project"
        project.mkdir()
        self.add_skills("aec-implementation")
        result = recommend_skills(project, "Implement a feature and test it", (self.skills,))
        self.assertEqual(result["recommendations"][0]["name"], "aec-implementation")
        self.assertIn("aec-quality-assurance", result["missing_capabilities"])
        self.assertFalse((self.skills / "aec-quality-assurance").exists())
        self.add_skills("aec-skill-gap")
        reviewed = recommend_skills(project, "Implement a feature and test it", (self.skills,))
        self.assertEqual(reviewed["gap_review_skill"], "aec-skill-gap")
        disabled = recommend_skills(project, "Implement a feature and test it", (self.skills,),
                                    disabled_skill_names=["aec-skill-gap"])
        self.assertNotIn("gap_review_skill", disabled)

    def test_graph_evidence_cannot_create_a_skill_match_on_its_own(self):
        project = self.root / "graph-no-route"
        project.mkdir()
        (project / "scripts").mkdir()
        (project / "scripts" / "skill_route_hook.py").write_text("# route hook\n", encoding="utf-8")
        self.add_skills("aec-route-hook-helper")
        self.set_skill_description("aec-route-hook-helper", "Route task hooks through relevant project source.")

        result = recommend_skills(
            project, "Explain the business impact.", (self.skills,),
            graph_evidence=[{"label": "route hook component", "source_file": "scripts/skill_route_hook.py"}],
        )

        self.assertEqual(result["recommendations"], [])

    def test_router_rejects_third_party_skill_mislabeled_as_aec_bundle(self):
        project = self.root / "conflicting-rights-project"
        project.mkdir()
        manifest_path = self.aec_home / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        component = next(row for row in manifest["components"]
                         if row.get("name") == "brainstorming" and row.get("type") == "skill")
        component["distribution_scope"] = "aec_bundle"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        env = os.environ.copy()
        env["HOME"] = str(self.root)
        env["USERPROFILE"] = str(self.root)
        env["AEC_HOME"] = str(self.aec_home)
        env["AEC_STATE_HOME"] = str(self.root / "state")
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "aec"), "skill", "route",
             "--project", str(project), "--task", "Use brainstorming for product design."],
            env=env,
            capture_output=True,
            text=True,
            timeout=5,
        )

        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("third-party skill brainstorming must use local_external", result.stderr)

    def test_router_rejects_skill_component_without_explicit_rights_scope(self):
        manifest_path = self.aec_home / "manifest.json"
        env = os.environ.copy()
        env["HOME"] = str(self.root)
        env["USERPROFILE"] = str(self.root)
        env["AEC_HOME"] = str(self.aec_home)
        env["AEC_STATE_HOME"] = str(self.root / "state")
        for invalid_scope in (None, "unreviewed-third-party"):
            with self.subTest(invalid_scope=invalid_scope):
                project = self.root / ("invalid-rights-scope-" + str(invalid_scope))
                project.mkdir()
                manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
                component = next(row for row in manifest["components"]
                                 if row.get("name") == "aec-architecture" and row.get("type") == "skill")
                if invalid_scope is None:
                    component.pop("rights_scope", None)
                else:
                    component["rights_scope"] = invalid_scope
                manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
                result = subprocess.run(
                    [sys.executable, str(ROOT / "scripts" / "aec"), "skill", "route",
                     "--project", str(project), "--task", "Design the system architecture."],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=5,
                )

                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("must declare a recognized rights_scope", result.stderr)

    def test_project_stack_alone_does_not_choose_a_skill(self):
        project = self.root / "python-app"
        project.mkdir()
        (project / "pyproject.toml").write_text("[project]\nname='demo'\n")
        self.add_skills("aec-implementation", "test-driven-development")

        result = self.run_route(project, "Explain the business impact of this project.")

        self.assertEqual(result["project"]["stack"], ["python"])
        self.assertEqual(result["recommendations"], [])
        self.assertEqual(result["status"], "ASK_CLIENT")

    def test_aec_repository_markers_and_routing_task_choose_architecture(self):
        project = self.root / "aec-project"
        for name in ("core", "skills", "templates", "scripts"):
            (project / name).mkdir(parents=True, exist_ok=True)
        (project / "scripts" / "aec").write_text("#!/usr/bin/env python3\n")
        (project / "scripts" / "router.py").write_text("pass\n")
        self.add_skills("aec-architecture", "aec-security-performance", "aec-implementation")

        result = self.run_route(project, "Optimize AEC skill routing to 0.3 seconds and choose project skills quickly.")

        self.assertEqual(result["project"].get("type"), "aec")
        self.assertIn("python", result["project"]["stack"])
        self.assertEqual(result["recommendations"][0]["name"], "aec-architecture")

    def test_only_installed_skills_are_recommended(self):
        project = self.root / "python-app"
        project.mkdir()
        (project / "pyproject.toml").write_text("[project]\nname='demo'\n")
        self.add_skills("aec-implementation")
        result = self.run_route(project, "Implement a feature and add a regression test.")

        names = [item["name"] for item in result["recommendations"]]
        self.assertIn("aec-implementation", names)
        self.assertNotIn("test-driven-development", names)

    def test_macos_style_paths_and_agent_skill_override_are_supported(self):
        project = self.root / "MacBook Project"
        project.mkdir()
        (project / "package.json").write_text("{}\n")
        custom_root = self.root / "Agent Skills With Spaces"
        skill = custom_root / "aec-implementation" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("---\nname: aec-implementation\n---\n")

        result = self.run_route(project, "Implement a feature in this project.", custom_root)

        self.assertEqual(result["project"]["path"], str(project.resolve()))
        self.assertEqual(result["recommendations"][0]["name"], "aec-implementation")
        self.assertEqual(Path(result["recommendations"][0]["path"]), skill.resolve())

    def test_prompt_routing_meets_ninety_percent_labeled_intent_matrix(self):
        cases = (
            ("Review my resume and improve my career profile.", "aec-career-profile"),
            ("Onboard me to this unfamiliar repository.", "aec-project-discovery"),
            ("Write product requirements and a PRD for checkout.", "aec-product-requirements"),
            ("Review the system architecture and API design.", "aec-architecture"),
            ("Check security and performance bottlenecks.", "aec-security-performance"),
            ("Debug the crash in this failing test.", "systematic-debugging"),
            ("Check responsive accessibility in the browser.", "aec-uiux-browser"),
            ("Design a landing page with a strong visual direction.", "design-taste-frontend"),
            ("Run the tests and verify they passed.", "aec-quality-assurance"),
            ("Write a failing test first for this feature.", "test-driven-development"),
            ("Prepare this build for release and deployment.", "aec-release-readiness"),
            ("Save chat history and compact context.", "aec-context-efficiency"),
            ("Generate an illustration image for the app.", "aec-image-generation"),
            ("Query the project graph with Graphify.", "graphify"),
            ("Implement a new feature in the code.", "aec-implementation"),
            ("Make a plan for this multi-step feature.", "writing-plans"),
            ("Brainstorm product ideas.", "brainstorming"),
            ("Review this code and provide a code review.", "aec-quality-assurance"),
            ("Create a new skill instruction file.", "writing-skills"),
            ("Find an agent-native CLI for managing a calendar.", "cli-hub-meta-skill"),
            ("Use the Superpowers skills workflow.", "using-superpowers"),
            ("Reverse engineer this shipped mobile application.", "reverse-engineer-anything"),
            ("Use UI UX Pro Max to design a mobile dashboard.", "ui-ux-pro-max"),
            ("Check engineering governance and approval gates for this project.", "aec-engineering-governance"),
            ("Use the desktop app and take a screenshot.", "aec-desktop-bridge"),
            ("Several fixes failed on this difficult bug; root cause is still unclear.", "mattpocock-diagnosing-bugs"),
            ("Why did the skill not fire in this session?", "diagnosing-superpowers"),
            ("Execute this plan inline in the current session.", "executing-plans"),
            ("Handle two independent tasks in parallel with agents.", "dispatching-parallel-agents"),
            ("Delegate one bounded source review to a subagent and return test proposals to the coordinator.",
             "subagent-driven-development"),
            ("Tugaskan satu subagent untuk review source terbatas dan minta koordinator merangkum usulan tes.",
             "subagent-driven-development"),
            ("Use subagent-driven development for this plan.", "subagent-driven-development"),
            ("Finish this development branch and decide whether to merge it.", "finishing-a-development-branch"),
            ("Create an isolated git worktree for this feature.", "using-git-worktrees"),
            ("Please request a code review before merge.", "requesting-code-review"),
            ("I received review feedback; help me assess the suggestions.", "receiving-code-review"),
            ("This interface copy sounds generic; avoid AI slop.", "antislop"),
            ("Keep this code change minimal and don't overengineer it.", "aec-implementation"),
            ("Run final verification before completion.", "verification-before-completion"),
            ("Tolong susun rencana implementasi fitur ini.", "writing-plans"),
            ("Brainstorm ide fitur checkout.", "brainstorming"),
            ("Tolong review kode yang aku ubah.", "aec-quality-assurance"),
            ("Saya sudah menerima komentar code review dan mau menanggapinya.", "receiving-code-review"),
            ("Tulis instruksi skill baru.", "writing-skills"),
            ("Pastikan semua tes lulus.", "aec-quality-assurance"),
            ("Tolong debug error aplikasi ini.", "systematic-debugging"),
            ("Optimasi penggunaan CPU aplikasi yang lambat.", "aec-security-performance"),
            ("AEC as Agent Ecosystem Core should orchestrate compatible skills.", "aec-architecture"),
            ("Tolong pastikan AEC menggabungkan skill pihak ketiga tanpa menyentuh lisensinya.", "aec-architecture"),
            ("Tolong pastikan lisensi skill pihak ketiga tetap terpisah.", "aec-security-performance"),
            ("Simpan riwayat chat dan hemat token.", "aec-context-efficiency"),
            ("Tinjau arsitektur sistem ini.", "aec-architecture"),
            ("Tolong buat ilustrasi untuk aplikasi.", "aec-image-generation"),
            ("Siapkan rilis ke production.", "aec-release-readiness"),
            ("Buat fitur baru di project ini.", "aec-implementation"),
            ("Rute skill sesuai intent pengguna berbahasa Indonesia.", "aec-architecture"),
            ("Auto-running skill prediction accurate 100%; map semua skill dan adapt berdasarkan case.", "aec-architecture"),
            ("Pastikan prediksi skill akurat.", "aec-quality-assurance"),
            ("Pastikan router portabel untuk Mac dan Windows.", "aec-security-performance"),
            ("I want to play Mobile Legends!", None),
            ("Gua mau main Mobile Legends!", None),
        )
        self.add_skills(*(skill for _, skill in cases if skill))
        project = self.root / "general-project"
        project.mkdir()

        correct = 0
        misses = []
        for task, expected in cases:
            result = recommend_skills(project, task, (self.skills,))
            actual = result["recommendations"][0]["name"] if result["recommendations"] else None
            if actual == expected:
                correct += 1
            else:
                misses.append((task, expected, actual))

        self.assertGreaterEqual(correct / len(cases), 0.90, misses)
        self.assertEqual(correct, len(cases), misses)
        mobile_legends = recommend_skills(project, "I want to play Mobile Legends!", (self.skills,))
        self.assertEqual(mobile_legends["status"], "ASK_CLIENT")
        self.assertEqual(mobile_legends["recommendations"], [])

    def test_bilingual_quality_assurance_activation_matrix(self):
        project = self.root / "bilingual-quality-assurance-matrix-project"
        project.mkdir()
        self.add_skills("aec-quality-assurance", "aec-implementation", "aec-release-readiness")

        cases = (
            ("direct-en", "Run final tests and verify they passed.", ["aec-quality-assurance"]),
            ("direct-id", "Jalankan tes terakhir dan pastikan lulus.", ["aec-quality-assurance"]),
            ("casual-en", "Can you make sure this change didn't break anything?",
             ["aec-quality-assurance"]),
            ("casual-id", "Cek perubahan ini ya, jangan sampai ada yang rusak.",
             ["aec-quality-assurance"]),
            ("neighbor-implementation", "Implement a new feature in the code.",
             ["aec-implementation", "aec-quality-assurance"]),
            ("build-intent", "Build a tool for internal use.", ["aec-implementation", "aec-quality-assurance"]),
            ("neighbor-release", "Prepare this build for release and deployment.",
             ["aec-release-readiness"]),
            ("unrelated-en", "I want to play Mobile Legends!", []),
            ("unrelated-id", "Gua mau main Mobile Legends!", []),
        )

        for label, prompt, expected in cases:
            with self.subTest(label=label, prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                names = [item["name"] for item in result["recommendations"]]
                self.assertEqual(names, expected)
                if not expected:
                    self.assertEqual(result["status"], "ASK_CLIENT")

    def test_orchestrator_and_licensing_prompt_composes_primary_and_supporting_skills(self):
        project = self.root / "aec-orchestrator-project"
        project.mkdir()
        self.add_skills("aec-architecture", "aec-security-performance", "aec-quality-assurance")

        result = recommend_skills(
            project,
            "Tolong pastikan AEC itu Agent Ecosystem Core, menggabungkan skill pihak ketiga "
            "tanpa menyentuh lisensinya.",
            (self.skills,),
        )

        names = [item["name"] for item in result["recommendations"]]
        self.assertEqual(result["status"], "ROUTED")
        self.assertEqual(names[0], "aec-architecture")
        self.assertIn("aec-security-performance", names)
        self.assertIn("aec-quality-assurance", names)

    def test_generic_aec_skill_terms_do_not_add_quality_assurance_as_support(self):
        project = self.root / "aec-orchestrator-project"
        project.mkdir()

        result = recommend_skills(
            project,
            "AEC as Agent Ecosystem Core should orchestrate compatible skills and preserve third-party licenses.",
            (ROOT / "skills",),
        )

        names = [item["name"] for item in result["recommendations"]]
        self.assertEqual(names[:2], ["aec-architecture", "aec-security-performance"])
        self.assertNotIn("aec-quality-assurance", names)

    def test_indonesian_routing_adapts_to_prompt_and_keeps_distinct_skills(self):
        project = self.root / "Proyek Routing"
        project.mkdir()
        self.add_skills("aec-architecture", "aec-quality-assurance", "aec-security-performance")

        result = recommend_skills(
            project,
            "Pastikan routing menyesuaikan bahasa Indonesia, rangkum semua kemungkinan, portablenya, "
            "auto running skill prediction accurate 100%, map semua skill, dan adapt berdasarkan case "
            "yang diperlukan saat merespons dan bekerja.",
            (self.skills,),
        )

        names = [item["name"] for item in result["recommendations"]]
        self.assertEqual(result["status"], "ROUTED")
        self.assertEqual(names[0], "aec-architecture")
        self.assertIn("aec-quality-assurance", names)
        self.assertIn("aec-security-performance", names)
        self.assertLessEqual(len(names), 5)

    def test_indonesian_old_chat_save_and_summary_routes_to_context_efficiency(self):
        project = self.root / "Proyek Memori Chat"
        project.mkdir()

        for prompt in (
            "Tolong simpan dan rangkum chat lama untuk menghemat token.",
            "Bisa ringkas chat lama supaya hemat token?",
            "Simpan riwayat percakapan untuk dipanggil lagi nanti.",
        ):
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (ROOT / "skills",))
                self.assertEqual(result["status"], "ROUTED")
                self.assertEqual(result["recommendations"][0]["name"], "aec-context-efficiency")

    def test_mixed_prompt_returns_each_material_skill_within_five_skill_budget(self):
        project = self.root / "general-project"
        project.mkdir()
        self.add_skills("aec-architecture", "aec-security-performance", "ponytail", "aec-quality-assurance")

        result = recommend_skills(
            project,
            "Design the system architecture, make it portable, keep the change minimal, and verify the tests.",
            (self.skills,),
        )

        names = [item["name"] for item in result["recommendations"]]
        self.assertEqual(names[0], "aec-architecture")
        self.assertEqual(set(names), {"aec-architecture", "aec-security-performance", "ponytail", "aec-quality-assurance"})
        self.assertEqual([item["role"] for item in result["recommendations"]],
                         ["primary", "supporting", "supporting", "supporting"])

    def test_bilingual_skill_routing_optimization_selects_architecture_implementation_and_qa(self):
        project = self.root / "skill-routing-optimization-project"
        project.mkdir()
        self.add_skills("aec-architecture", "aec-implementation", "aec-quality-assurance",
                        "aec-security-performance")

        prompts = (
            "Optimize algorith for all optimize the skill and can be call all skill if AI was running "
            "and need to be perfect for problem solving and make sure the skill was right for optimize "
            "the AI models agent!",
            "Optimalkan algoritme routing skill agar agent memilih semua skill relevan saat mulai "
            "menyelesaikan masalah; perbarui router dan pastikan skill yang dipilih tepat.",
        )
        expected = ["aec-architecture", "aec-implementation", "aec-quality-assurance"]
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                self.assertEqual([item["name"] for item in result["recommendations"]], expected)
                self.assertNotIn("aec-security-performance",
                                 [item["name"] for item in result["recommendations"]])

    def test_recommendation_cap_reports_distinct_omitted_skills(self):
        project = self.root / "skill-routing-cap-project"
        project.mkdir()
        names = ("aec-architecture", "aec-implementation", "aec-quality-assurance",
                 "aec-release-readiness", "aec-security-performance", "aec-project-discovery")
        self.add_skills(*names)

        prompt = " and ".join("use " + name for name in names)
        result = recommend_skills(project, prompt, (self.skills,))

        self.assertEqual(len(result["recommendations"]), 5)
        self.assertTrue(result["selection_truncated"])
        self.assertEqual(result["omitted_recommendation_count"], 1)
        self.assertEqual(result["omitted_recommendations"][0]["name"], "aec-project-discovery")

    def test_all_current_skills_are_explicitly_mapped_and_catalog_is_portable(self):
        project = self.root / "Mac Intel 测试项目"
        project.mkdir()
        self.add_skills("cli-hub-meta-skill", "graphify")

        manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
        first_party = self.root / "first-party-skills"
        expected_names = {"cli-hub-meta-skill", "graphify"}
        for component in manifest["components"]:
            if (component.get("type") != "skill"
                    or component.get("distribution_scope") not in {"aec_bundle", "aec_local_only"}):
                continue
            source = ROOT / component["path"]
            if not source.is_file():
                continue
            target = first_party / source.parent.name / source.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            expected_names.add(source.parent.name)

        result = recommend_skills(project, "List the available skill catalog.",
                                  (first_party, self.skills))

        summary = result["catalog_summary"]
        self.assertEqual(summary["available_count"], len(expected_names))
        self.assertEqual(summary["explicit_trigger_count"], len(expected_names))
        self.assertEqual(summary["unmapped_without_description_count"], 0)
        self.assertFalse(summary["truncated"])

    def test_missing_skill_root_is_ignored_when_iteration_fails_lazily(self):
        project = self.root / "project-without-skill-roots"
        project.mkdir()
        self.add_skills("aec-implementation")
        original_iterdir = Path.iterdir

        def lazy_iterdir(path):
            if not path.exists():
                def missing_root():
                    raise FileNotFoundError(str(path))
                    yield None
                return missing_root()
            return original_iterdir(path)

        with patch.object(Path, "iterdir", lazy_iterdir):
            result = recommend_skills(project, "Implement a feature.", (self.skills,))

        self.assertEqual([item["name"] for item in result["recommendations"]], ["aec-implementation"])

    def test_unmapped_installed_skill_uses_bounded_frontmatter_metadata(self):
        project = self.root / "general-project"
        project.mkdir()
        skill_file = self.skills / "custom-brand-voice" / "SKILL.md"
        skill_file.parent.mkdir(parents=True)
        skill_file.write_text(
            "---\nname: custom-brand-voice\ndescription: Use when defining product brand voice and editorial tone.\n---\n\n# Skill\n",
            encoding="utf-8",
        )

        result = recommend_skills(project, "Help define a brand voice and editorial tone for this product.",
                                  (self.skills,))

        self.assertEqual(result["recommendations"][0]["name"], "custom-brand-voice")
        self.assertGreaterEqual(result["catalog_summary"]["metadata_fallback_count"], 1)

    def test_explicit_unavailable_skill_name_does_not_silently_substitute_similar_aec_skill(self):
        project = self.root / "design-project"
        project.mkdir()
        self.add_skills("aec-uiux-browser")

        for prompt in (
            "Use UI UX Pro Max to design a mobile dashboard.",
            "Use UI/UX Pro Max to design a mobile dashboard.",
        ):
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                self.assertEqual(result["status"], "ASK_CLIENT")
                self.assertEqual(result["recommendations"], [])
                self.assertEqual(result["unavailable_requested_skills"], ["ui-ux-pro-max"])

        ignored = recommend_skills(
            project,
            "Do not use UI/UX Pro Max; design a mobile dashboard.",
            (self.skills,),
        )
        self.assertNotIn("unavailable_requested_skills", ignored)

    def test_explicit_available_skill_name_is_routed_instead_of_similar_intent_match(self):
        project = self.root / "named-skill-project"
        project.mkdir()
        self.add_skills("writing-plans", "executing-plans", "test-driven-development")

        result = recommend_skills(
            project,
            "Use writing-plans to plan this multi-step implementation.",
            (self.skills,),
        )

        self.assertEqual(result["status"], "ROUTED")
        self.assertEqual(result["recommendations"][0]["name"], "writing-plans")
        self.assertNotIn("executing-plans", [item["name"] for item in result["recommendations"]])

    def test_negated_available_skill_name_is_not_routed(self):
        project = self.root / "negated-skill-project"
        project.mkdir()
        self.add_skills("writing-plans", "executing-plans")

        result = recommend_skills(
            project,
            "Do not use writing-plans for planning; use executing-plans to execute the approved plan.",
            (self.skills,),
        )

        names = [item["name"] for item in result["recommendations"]]
        self.assertIn("executing-plans", names)
        self.assertNotIn("writing-plans", names)

    def test_aec_orchestration_and_third_party_rights_audit_routes_required_skills(self):
        project = self.root / "aec-rights-audit-project"
        project.mkdir()
        self.add_skills("aec-architecture", "aec-security-performance", "aec-release-readiness")

        prompts = (
            "Review the AEC skill orchestrator, audit third-party licensing provenance, and assess release readiness.",
            "Tinjau orkestrasi skill AEC, audit asal-usul lisensi pihak ketiga, dan cek kesiapan publikasi.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                names = [item["name"] for item in result["recommendations"]]
                self.assertEqual(result["status"], "ROUTED")
                self.assertEqual(names[0], "aec-architecture")
                self.assertIn("aec-security-performance", names)
                self.assertIn("aec-release-readiness", names)

    def test_english_third_party_skill_license_audit_routes_security_with_rights_metadata(self):
        project = self.root / "english-third-party-rights-audit-project"
        project.mkdir()
        self.add_skills("aec-quality-assurance", "aec-security-performance", "aec-release-readiness")

        payload = self.run_route(
            project,
            "Audit third-party skill licenses, verify routing and rights metadata, then test the AEC release bundle.",
        )

        recommendations = payload["recommendations"]
        self.assertEqual(
            [item["name"] for item in recommendations],
            ["aec-quality-assurance", "aec-security-performance", "aec-release-readiness"],
        )
        security = recommendations[1]
        self.assertEqual(security["component_scope"], "aec_local_only")
        self.assertEqual(security["creation_origin"], "assistant_generated")
        self.assertEqual(security["rights_scope"], "generated_output")
        self.assertEqual(security["rights_review_status"], "generated_output_no_license_grant")

    def test_bilingual_rights_and_orchestration_probe_matrix(self):
        project = self.root / "bilingual-rights-orchestration-probe-project"
        project.mkdir()
        self.add_skills("aec-architecture", "aec-security-performance",
                        "aec-quality-assurance", "aec-release-readiness")

        cases = (
            (
                "en",
                "Audit third-party skill licenses and their rights metadata.",
                ["aec-security-performance"],
            ),
            (
                "id",
                "Audit lisensi skill pihak ketiga dan metadata haknya.",
                ["aec-security-performance"],
            ),
            (
                "en",
                "Audit third-party license provenance and release readiness.",
                ["aec-security-performance", "aec-release-readiness"],
            ),
            (
                "id",
                "Audit asal-usul lisensi pihak ketiga dan kesiapan rilis.",
                ["aec-security-performance", "aec-release-readiness"],
            ),
            (
                "en",
                "Review licenses for third-party skills and ensure AEC never redistributes them.",
                ["aec-security-performance"],
            ),
            (
                "id",
                "Tinjau lisensi untuk skill pihak ketiga dan pastikan AEC tidak pernah mendistribusikannya ulang.",
                ["aec-security-performance", "aec-quality-assurance"],
            ),
            (
                "en",
                "Review third-party licensing and verify AEC skill-routing hierarchy.",
                ["aec-architecture", "aec-security-performance", "aec-quality-assurance"],
            ),
            (
                "id",
                "Tinjau lisensi pihak ketiga dan verifikasi hierarki routing skill AEC.",
                ["aec-architecture", "aec-security-performance", "aec-quality-assurance"],
            ),
        )
        for language, prompt, expected in cases:
            with self.subTest(language=language, prompt=prompt):
                payload = self.run_route(project, prompt)
                recommendations = payload["recommendations"]
                self.assertEqual(payload["status"], "ROUTED")
                self.assertEqual([item["name"] for item in recommendations], expected)
                security = next(item for item in recommendations
                                if item["name"] == "aec-security-performance")
                self.assertEqual(security["component_scope"], "aec_local_only")
                self.assertEqual(security["rights_review_status"], "generated_output_no_license_grant")

    def test_router_excludes_mismatched_skill_identity(self):
        project = self.root / "identity-project"
        project.mkdir()
        folder = self.skills / "aec-implementation"
        folder.mkdir()
        (folder / "SKILL.md").write_text(
            "---\nname: third-party-pretender\ndescription: Implement requested project code changes.\n---\n\nInstructions.\n",
            encoding="utf-8",
        )

        result = recommend_skills(project, "Implement a feature.", (self.skills,))

        self.assertEqual(result["status"], "ASK_CLIENT")
        self.assertEqual(result["recommendations"], [])
        self.assertEqual(result["catalog_summary"]["invalid_count"], 1)
        self.assertIn("frontmatter name does not match", result["invalid_skills"][0]["error"])

    def test_router_quarantines_relevant_duplicate_names_but_not_unrelated_collisions(self):
        project = self.root / "conflict-project"
        project.mkdir()
        self.add_skills("aec-implementation")
        other_root = self.root / "other-skills"
        duplicate = other_root / "aec-implementation"
        duplicate.mkdir(parents=True)
        (duplicate / "SKILL.md").write_text(
            "---\nname: aec-implementation\ndescription: Implement requested code features.\n---\n\nOther copy.\n",
            encoding="utf-8",
        )

        blocked = recommend_skills(project, "Implement a feature.", (self.skills, other_root))
        self.assertEqual(blocked["status"], "ASK_CLIENT")
        self.assertEqual(blocked["recommendations"], [])
        self.assertEqual(blocked["blocking_conflicts"], ["aec-implementation"])
        self.assertEqual(blocked["catalog_summary"]["available_count"], 0)

        (self.skills / "aec-implementation").rename(self.skills / "safe-implementation")
        safe_skill = self.skills / "safe-implementation"
        (safe_skill / "SKILL.md").write_text(
            "---\nname: safe-implementation\ndescription: Implement project source code features.\n---\n\nSafe copy.\n",
            encoding="utf-8",
        )
        unrelated = other_root / "conflicting-meal-planner"
        unrelated.mkdir()
        (unrelated / "SKILL.md").write_text(
            "---\nname: conflicting-meal-planner\ndescription: Plan recipes and weekly meal preparation.\n---\n\nOther copy.\n",
            encoding="utf-8",
        )
        other_copy_root = self.root / "other-skill-copies"
        conflicting_copy = other_copy_root / "conflicting-meal-planner"
        conflicting_copy.mkdir(parents=True)
        (conflicting_copy / "SKILL.md").write_text(
            "---\nname: conflicting-meal-planner\ndescription: Plan a weekly recipe menu and meal preparation.\n---\n\nConflicting copy.\n",
            encoding="utf-8",
        )
        routed = recommend_skills(project, "Implement project code features.",
                                  (self.skills, other_root, other_copy_root))
        self.assertEqual(routed["status"], "ROUTED")
        self.assertIn("safe-implementation", [item["name"] for item in routed["recommendations"]])
        self.assertEqual(routed["blocking_conflicts"] if "blocking_conflicts" in routed else [], [])
        self.assertEqual(routed["catalog_summary"]["conflict_count"], 1)

    def test_router_deduplicates_alias_paths_to_the_same_skill_source(self):
        project = self.root / "alias-project"
        project.mkdir()
        self.add_skills("aec-implementation")
        alias_root = self.root / "skill-aliases"
        alias_root.mkdir()
        (alias_root / "aec-implementation").symlink_to(self.skills / "aec-implementation", target_is_directory=True)

        result = recommend_skills(project, "Implement a feature.", (self.skills, alias_root))

        self.assertEqual(result["status"], "ROUTED")
        self.assertEqual(result["catalog_summary"]["conflict_count"], 0)

    def test_project_local_skill_roots_are_discovered_portably(self):
        project = self.root / "Project With Spaces"
        local_skill = project / ".agents" / "skills" / "custom-brand-voice" / "SKILL.md"
        local_skill.parent.mkdir(parents=True)
        local_skill.write_text(
            "---\nname: custom-brand-voice\ndescription: Define product brand voice and editorial tone.\n---\n",
            encoding="utf-8",
        )

        result = recommend_skills(project, "Help define a brand voice and editorial tone.", (self.skills,))

        self.assertEqual(result["recommendations"][0]["name"], "custom-brand-voice")
        self.assertEqual(Path(result["recommendations"][0]["path"]), local_skill.resolve())
        self.assertEqual(result["catalog_summary"]["available_count"], 1)

    def test_claude_config_directory_override_is_used_for_skill_discovery(self):
        project = self.root / "Project Root"
        project.mkdir()
        claude_home = self.root / "Claude Config With Spaces"
        skill_file = claude_home / "skills" / "meal-planning" / "SKILL.md"
        skill_file.parent.mkdir(parents=True)
        skill_file.write_text(
            "---\nname: meal-planning\ndescription: Plan meal preparation and create recipe menus.\n---\n",
            encoding="utf-8",
        )

        result = self.run_route(project, "Help me plan meal preparation and create a recipe menu.",
                                extra_env={"CLAUDE_CONFIG_DIR": str(claude_home)})

        self.assertEqual(result["recommendations"][0]["name"], "meal-planning")
        self.assertEqual(Path(result["recommendations"][0]["path"]), skill_file.resolve())

    def test_implementation_includes_qa_once_even_when_explicit(self):
        project = self.root / "general-project"
        project.mkdir()
        self.add_skills("aec-implementation", "aec-quality-assurance", "aec-uiux-browser", "design-taste-frontend",
                        "ponytail")

        one_intent = recommend_skills(project, "Implement a feature.", (self.skills,))
        two_intents = recommend_skills(project, "Implement a feature and verify its tests.", (self.skills,))

        self.assertEqual([item["name"] for item in one_intent["recommendations"]], ["aec-implementation", "aec-quality-assurance"])
        self.assertEqual([item["role"] for item in one_intent["recommendations"]], ["primary", "supporting"])
        self.assertEqual([item["name"] for item in two_intents["recommendations"]],
                         ["aec-implementation", "aec-quality-assurance"])
        self.assertEqual([item["role"] for item in two_intents["recommendations"]], ["primary", "supporting"])
        self.assertLessEqual(len(two_intents["recommendations"]), 2)

        concise_change = recommend_skills(project, "Implement this change and keep it minimal.", (self.skills,))
        self.assertEqual([item["name"] for item in concise_change["recommendations"]],
                         ["ponytail", "aec-implementation", "aec-quality-assurance"])

    def test_phase_leads_cover_root_cause_minimal_change_and_bilingual_task_closeout(self):
        project = self.root / "skill-phase-project"
        project.mkdir()
        self.add_skills("graphify", "mattpocock-diagnosing-bugs", "systematic-debugging",
                        "ponytail", "aec-implementation", "aec-quality-assurance",
                        "diagnosing-superpowers", "design-taste-frontend")
        self.set_skill_description(
            "design-taste-frontend",
            "Use a visual design gate only for frontend layout work.",
        )

        diagnosis_prompts = (
            "Graphify retries keep failing after repeated fixes; the root cause is unclear.",
            "Retry Graphify tetap gagal setelah beberapa perbaikan; akar masalahnya belum jelas.",
            ("Diagnose why a focused Graphify query exhausts three native-default retries with a broad seed, "
             "fix the retry or seed selection safely, and measure multi-root scale only after the gate returns grounded READY."),
            "Diagnosa kenapa retry Graphify tetap gagal setelah perbaikan sebelumnya.",
        )
        for prompt in diagnosis_prompts:
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                self.assertEqual(result["recommendations"][0]["name"], "mattpocock-diagnosing-bugs")
                self.assertNotIn("design-taste-frontend", [item["name"] for item in result["recommendations"]])

        minimal_prompts = (
            "Make the smallest code fix for Graphify retry seed ambiguity, then verify the change.",
            "Buat perbaikan kode paling kecil untuk ambiguitas seed retry Graphify, lalu verifikasi hasilnya.",
        )
        for prompt in minimal_prompts:
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                names = [item["name"] for item in result["recommendations"]]
                self.assertEqual(names[0], "ponytail")
                self.assertIn("aec-implementation", names)
                self.assertIn("aec-quality-assurance", names)
                self.assertLess(names.index("aec-implementation"), names.index("aec-quality-assurance"))
                qa = next(item for item in result["recommendations"]
                          if item["name"] == "aec-quality-assurance")
                self.assertEqual(qa["load_when"], "task_close")
                self.assertEqual(qa["phase"], 3)
                implementation = next(item for item in result["recommendations"]
                                      if item["name"] == "aec-implementation")
                self.assertLess(implementation["phase"], qa["phase"])

        closeout_prompts = (
            "The task is finished; check acceptance evidence and record the result.",
            "Tugas selesai; cek bukti penerimaan dan catat hasilnya.",
        )
        for prompt in closeout_prompts:
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                self.assertEqual(result["recommendations"][0]["name"], "aec-quality-assurance")

        skill_miss_prompts = (
            "Why did the skill never come out?",
            "Kenapa skill itu tidak pernah muncul? Cari tahu mengapa router melewatkan skill yang dibutuhkan.",
        )
        for prompt in skill_miss_prompts:
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                self.assertEqual(result["recommendations"][0]["name"], "diagnosing-superpowers")

    def test_skill_name_aliases_resolve_matt_and_ponytail_without_copying_payloads(self):
        project = self.root / "skill-alias-project"
        project.mkdir()
        self.add_skills("mattpocock-diagnosing-bugs", "ponytail")

        cases = (
            ("Use the Matt Pocock skill.", "mattpocock-diagnosing-bugs"),
            ("Gunakan skill Pony Tail.", "ponytail"),
        )
        for prompt, expected in cases:
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                self.assertEqual(result["recommendations"][0]["name"], expected)
                self.assertEqual(result["recommendations"][0]["match_source"], "explicit_skill_name")

    def test_matt_pocock_primary_role_routes_root_cause_diagnosis_without_action_word(self):
        project = self.root / "matt-primary-role-routing"
        project.mkdir()
        self.add_skills("mattpocock-diagnosing-bugs", "systematic-debugging", "aec-quality-assurance")

        result = recommend_skills(
            project,
            "Keep Matt Pocock as the primary diagnosis skill for this code bug.",
            (self.skills,),
        )

        self.assertEqual(result["recommendations"][0]["name"], "mattpocock-diagnosing-bugs")

    def test_matt_routes_intermittent_test_diagnosis_but_not_routine_test_runs(self):
        project = self.root / "matt-flaky-test-routing"
        project.mkdir()
        self.add_skills("mattpocock-diagnosing-bugs", "systematic-debugging", "aec-quality-assurance")

        diagnoses = (
            "One test flakes intermittently and I do not know why; help me trace the cause.",
            "Tesnya kadang gagal dan belum ketemu penyebabnya.",
        )
        routine = recommend_skills(
            project,
            "Run the unit tests after this code change and confirm they pass.",
            (self.skills,),
        )

        for prompt in diagnoses:
            with self.subTest(prompt=prompt):
                diagnosis = recommend_skills(project, prompt, (self.skills,))
                self.assertEqual(
                    diagnosis["recommendations"][0]["name"], "mattpocock-diagnosing-bugs"
                )
        self.assertNotIn("mattpocock-diagnosing-bugs", [
            item["name"] for item in routine["recommendations"]
        ])

    def test_qa_closeout_survives_five_skill_cap_with_many_competing_matches(self):
        project = self.root / "qa-closeout-skill-cap"
        project.mkdir()
        self.add_skills(
            "aec-architecture", "aec-context-efficiency", "aec-uiux-browser", "graphify",
            "mattpocock-diagnosing-bugs", "ponytail", "systematic-debugging",
            "aec-implementation", "aec-quality-assurance",
        )

        result = recommend_skills(
            project,
            "Optimize Graphify skill routing and compact repeated prompt context. Keep Matt Pocock "
            "primary for root-cause diagnosis; use Ponytail for the smallest code change, then test "
            "and verify acceptance with QA before task close. Keep frontend skills available when "
            "projects need actual UI work.",
            (self.skills,),
            max_skills=5,
        )
        names = [item["name"] for item in result["recommendations"]]

        self.assertLessEqual(len(names), 5)
        self.assertEqual(names[0], "mattpocock-diagnosing-bugs")
        self.assertIn("aec-quality-assurance", names)

    def test_frontend_policy_mention_does_not_trigger_ui_work_but_actual_ui_does(self):
        project = self.root / "frontend-policy-routing"
        project.mkdir()
        self.add_skills("aec-uiux-browser", "design-taste-frontend")

        policy_prompts = (
            "Keep frontend skills available when a project needs UI work; preserve this support.",
            "Keep aec-uiux-browser available when frontend projects need actual UI work.",
        )
        actual_ui = recommend_skills(
            project,
            "Make the settings page responsive and improve keyboard navigation.",
            (self.skills,),
        )

        for prompt in policy_prompts:
            with self.subTest(prompt=prompt):
                policy = recommend_skills(project, prompt, (self.skills,))
                self.assertFalse(policy["recommendations"])
        self.assertEqual(actual_ui["recommendations"][0]["name"], "aec-uiux-browser")

    def test_negated_code_intent_does_not_recommend_implementation(self):
        project = self.root / "negative-code-intent-project"
        project.mkdir()
        self.add_skills("aec-architecture", "aec-implementation")

        for prompt in (
            "Do not implement a feature; only explain the current architecture.",
            "Jangan ubah kode project; cukup jelaskan arsitektur yang ada.",
        ):
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                names = [item["name"] for item in result["recommendations"]]
                self.assertEqual(names, ["aec-architecture"])

    def test_linux_network_diagnostic_does_not_trigger_project_implementation(self):
        project = self.root / "linux-network-diagnostic-project"
        project.mkdir()
        self.add_skills("aec-linux-diagnostics", "aec-implementation")

        result = recommend_skills(
            project, "Cek penggunaan jaringan Linux saja; jangan ubah kode project.", (self.skills,)
        )
        names = [item["name"] for item in result["recommendations"]]
        self.assertEqual(names[0], "aec-linux-diagnostics")
        self.assertNotIn("aec-implementation", names)

    def test_linux_readonly_mount_and_rw_failures_route_to_host_diagnostics(self):
        project = self.root / "linux-mount-diagnostic-project"
        project.mkdir()
        self.add_skills("aec-linux-diagnostics", "aec-implementation", "mattpocock-diagnosing-bugs")

        cases = (
            "Check Linux mount read-only status and diagnose failed writes.",
            "Cek mount Linux rw; HDD saya tidak bisa ditulis.",
        )
        for prompt in cases:
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                names = [item["name"] for item in result["recommendations"]]
                self.assertEqual(names[0], "aec-linux-diagnostics")
                self.assertNotIn("aec-implementation", names)

    def test_cross_sector_routing_keeps_host_sandbox_review_ui_and_session_boundaries(self):
        project = self.root / "cross-sector-boundaries"
        project.mkdir()
        self.add_skills(
            "aec-linux-diagnostics", "mattpocock-diagnosing-bugs", "aec-desktop-bridge",
            "aec-uiux-browser", "design-taste-frontend", "aec-quality-assurance",
            "requesting-code-review", "receiving-code-review", "diagnosing-superpowers",
            "systematic-debugging", "graphify",
        )
        cases = (
            ("linux_host", "Diagnose why Linux mount /dev/sdb2 is read-only even though NTFS supports read/write.",
             "aec-linux-diagnostics", "mattpocock-diagnosing-bugs"),
            ("sandbox_bridge", "Probe the workspace.write client permission bridge; the sandbox is read-only.",
             "aec-desktop-bridge", "aec-linux-diagnostics"),
            ("general_review", "Review these code changes and report correctness findings.",
             "aec-quality-assurance", "requesting-code-review"),
            ("request_review", "Prepare a bounded request for another reviewer to inspect the implementation.",
             "requesting-code-review", "receiving-code-review"),
            ("frontend", "Make the settings page responsive and improve keyboard focus.",
             "aec-uiux-browser", "aec-desktop-bridge"),
            ("desktop", "Inspect the VS Code window and click its Allow dialog after I confirm.",
             "aec-desktop-bridge", "aec-uiux-browser"),
            ("session_failure", "The Codex session repeatedly crashes and loses context; investigate the session issue.",
             "diagnosing-superpowers", "aec-desktop-bridge"),
        )
        for label, prompt, expected_primary, forbidden in cases:
            with self.subTest(case=label):
                result = recommend_skills(project, prompt, (self.skills,))
                names = [item["name"] for item in result["recommendations"]]
                self.assertTrue(names, result)
                self.assertEqual(names[0], expected_primary)
                self.assertNotIn(forbidden, names)

        difficult = recommend_skills(
            project,
            "Linux NTFS mount stays read-only after several failed fixes; find the root cause.",
            (self.skills,),
        )
        self.assertIn("mattpocock-diagnosing-bugs",
                      [item["name"] for item in difficult["recommendations"]])

    def test_mixed_linux_mount_and_sandbox_prompt_keeps_both_scopes(self):
        project = self.root / "mixed-host-sandbox-boundary"
        project.mkdir()
        self.add_skills("aec-linux-diagnostics", "aec-desktop-bridge")

        result = recommend_skills(
            project,
            "Linux mount is read-only, but workspace.write says the client approval is missing.",
            (self.skills,),
        )
        names = [item["name"] for item in result["recommendations"]]
        self.assertIn("aec-linux-diagnostics", names)
        self.assertIn("aec-desktop-bridge", names)

    def test_every_router_rule_has_an_explicit_workflow_phase(self):
        names = {rule[0] for rule in _RULES}
        self.assertEqual(names - set(_WORKFLOW_PHASE), set())
        self.assertTrue(all(isinstance(value, int) and 0 <= value <= 4
                            for value in _WORKFLOW_PHASE.values()))

    def test_context_efficiency_routes_for_token_and_repetition_goals(self):
        project = self.root / "context-efficiency-routing"
        project.mkdir()
        self.add_skills("aec-context-efficiency", "aec-quality-assurance")

        for prompt in (
            "Optimize AEC context efficiency and token usage; avoid repeated context.",
            "Optimalkan efisiensi konteks dan penggunaan token; hindari pengulangan konteks.",
        ):
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                names = [item["name"] for item in result["recommendations"]]
                self.assertEqual(names[0], "aec-context-efficiency")

    def test_existing_skill_usage_map_routes_architecture_and_keeps_qa_review_distinct(self):
        project = self.root / "existing-skill-usage-map-routing"
        project.mkdir()
        self.add_skills(
            "aec-architecture", "aec-quality-assurance", "aec-skill-gap",
            "aec-uiux-browser", "design-taste-frontend",
        )

        map_prompts = (
            "Create a Mermaid map of the existing AEC skills and estimate their likelihood of use.",
            "Buat Mermaid peta skill AEC yang ada dan jelaskan peluang terpakainya.",
            "tolong beb bikin kan mermaid dari skill existing dan chance terpakai nya bagaimana",
            "Tolong detailkan semua skill yang sudah terinstall dan petakan setiap skill external AEC secara individual dalam diagram Mermaid sesuai struktur AEC saat ini.",
            "Map every installed skill and each external skill individually in the current AEC Mermaid architecture.",
        )
        for prompt in map_prompts:
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                names = [item["name"] for item in result["recommendations"]]
                self.assertEqual(names[:1], ["aec-architecture"])
                self.assertNotIn("aec-uiux-browser", names)
                self.assertNotIn("design-taste-frontend", names)

        qa_review = recommend_skills(
            project, "Review existing skills and verify the routing accuracy.", (self.skills,)
        )
        qa_names = [item["name"] for item in qa_review["recommendations"]]
        self.assertEqual(qa_names[:1], ["aec-quality-assurance"])
        self.assertNotIn("aec-architecture", qa_names)

        unrelated = recommend_skills(project, "What is the sum of seven and eight?", (self.skills,))
        self.assertEqual(unrelated["status"], "ASK_CLIENT")
        self.assertEqual(unrelated["recommendations"], [])

    def test_plain_code_review_routes_to_qa(self):
        project = self.root / "plain-code-review-project"
        project.mkdir()
        self.add_skills("aec-quality-assurance", "requesting-code-review", "finishing-a-development-branch")

        for prompt in ("Review these changes and provide a code review.",
                       "Tinjau perubahan kode ini dan cari defect."):
            with self.subTest(prompt=prompt):
                result = recommend_skills(project, prompt, (self.skills,))
                self.assertEqual(result["recommendations"][0]["name"], "aec-quality-assurance")

    def test_frontend_checks_do_not_route_desktop_without_browser_action(self):
        project = self.root / "frontend-without-desktop-project"
        project.mkdir()
        self.add_skills("aec-uiux-browser", "design-taste-frontend", "aec-desktop-bridge")

        frontend = recommend_skills(project, "Make the page responsive and improve accessibility checks.",
                                   (self.skills,))
        browser = recommend_skills(project, "Use computer use to open a website and inspect keyboard navigation.",
                                   (self.skills,))

        self.assertNotIn("aec-desktop-bridge", [item["name"] for item in frontend["recommendations"]])
        self.assertIn("aec-desktop-bridge", [item["name"] for item in browser["recommendations"]])

    def test_graphify_root_cause_does_not_route_skill_session_diagnosis(self):
        project = self.root / "graphify-root-cause-project"
        project.mkdir()
        self.add_skills("mattpocock-diagnosing-bugs", "diagnosing-superpowers", "graphify")

        result = recommend_skills(project,
            "Diagnose why Graphify retries stay blocked after repeated fixes.", (self.skills,))
        names = [item["name"] for item in result["recommendations"]]
        self.assertEqual(names[0], "mattpocock-diagnosing-bugs")
        self.assertNotIn("diagnosing-superpowers", names)

    def test_every_registered_rule_has_positive_and_explicit_negative_coverage(self):
        project = self.root / "all-skill-route-matrix-project"
        project.mkdir()
        names = tuple(name for name, _, _ in _RULES)
        self.add_skills(*names)
        indonesian_prompts = {
            "aec-linux-diagnostics": "Linux lambat",
            "aec-dev-environment": "Build gagal di CI",
            "aec-skill-gap": "Skill apa yang kurang untuk tugas ini?",
            "aec-career-profile": "Perbaiki profil karier saya",
            "linkedin-profile-editor": "Perbaiki profil LinkedIn saya",
            "aec-project-discovery": "Pahami struktur project ini",
            "aec-product-requirements": "Susun kebutuhan produk ini",
            "aec-architecture": "Tinjau arsitektur sistem",
            "aec-engineering-governance": "Periksa tata kelola engineering",
            "aec-desktop-bridge": "Lakukan otomasi desktop",
            "aec-security-performance": "Cek keamanan aplikasi",
            "systematic-debugging": "Cari akar masalah error ini",
            "mattpocock-diagnosing-bugs": "Akar masalahnya belum jelas setelah beberapa perbaikan gagal",
            "diagnosing-superpowers": "Kenapa skill itu tidak pernah muncul?",
            "aec-uiux-browser": "Periksa aksesibilitas antarmuka",
            "design-taste-frontend": "Buat desain visual yang kuat",
            "aec-quality-assurance": "Jalankan tes terakhir",
            "verification-before-completion": "Lakukan verifikasi akhir",
            "test-driven-development": "Buat tes sebelum implementasi",
            "aec-release-readiness": "Pastikan siap rilis",
            "aec-context-efficiency": "Ringkas riwayat chat",
            "aec-image-generation": "Buat gambar untuk aplikasi",
            "graphify": "Telusuri graf pengetahuan proyek",
            "cli-hub-meta-skill": "Cari alat CLI yang sesuai",
            "using-superpowers": "Pakai skill Superpowers",
            "reverse-engineer-anything": "Lakukan rekayasa balik aplikasi",
            "ui-ux-pro-max": "Gunakan UI UX Pro Max",
            "writing-plans": "Susun rencana implementasi",
            "brainstorming": "Curah ide untuk fitur ini",
            "executing-plans": "Jalankan rencana yang disetujui",
            "dispatching-parallel-agents": "Jalankan beberapa agent secara paralel",
            "subagent-driven-development": "Gunakan subagent untuk implementasi",
            "finishing-a-development-branch": "Selesaikan branch ini",
            "using-git-worktrees": "Buat worktree terpisah",
            "requesting-code-review": "Minta review kode sebelum merge",
            "receiving-code-review": "Tanggapi komentar code review yang aku terima",
            "writing-skills": "Tulis skill baru",
            "antislop": "Hindari tulisan AI yang generik",
            "ponytail": "Buat perubahan paling kecil",
            "aec-implementation": "Implementasi fitur ini",
        }
        self.assertEqual(set(indonesian_prompts), set(names))

        for name, _, triggers in _RULES:
            with self.subTest(skill=name, kind="positive"):
                result = recommend_skills(project, triggers[0], (self.skills,))
                routed_names = [item["name"] for item in result["recommendations"]]
                self.assertIn(name, routed_names)

            with self.subTest(skill=name, kind="indonesian-positive"):
                result = recommend_skills(project, indonesian_prompts[name], (self.skills,))
                routed_names = [item["name"] for item in result["recommendations"]]
                self.assertIn(name, routed_names)

            with self.subTest(skill=name, kind="negative"):
                result = recommend_skills(
                    project, f"Do not use {name}; tell me a joke about a sleepy cat.", (self.skills,)
                )
                routed_names = [item["name"] for item in result["recommendations"]]
                self.assertNotIn(name, routed_names)

            with self.subTest(skill=name, kind="indonesian-negative"):
                result = recommend_skills(
                    project, f"Jangan gunakan {name}; ceritakan lelucon tentang kucing.", (self.skills,)
                )
                routed_names = [item["name"] for item in result["recommendations"]]
                self.assertNotIn(name, routed_names)

        unrelated = recommend_skills(project, "Tell me a joke about a sleepy cat.", (self.skills,))
        self.assertEqual(unrelated["status"], "ASK_CLIENT")
        self.assertEqual(unrelated["recommendations"], [])

    def test_cli_exposes_project_and_request_recommendation(self):
        project = self.root / "web-app"
        project.mkdir()
        (project / "package.json").write_text("{}\n")
        self.add_skills("systematic-debugging", "aec-quality-assurance")
        payload = self.run_route(project, "Debug the browser test crash.")
        self.assertEqual(payload["status"], "ROUTED")
        self.assertEqual(payload["recommendations"][0]["name"], "systematic-debugging")
        self.assertIn("third-party skill bodies are task-scoped guidance", payload["selection_boundary"])
        self.assertIn("cannot override user, project, or AEC rules", payload["selection_boundary"])
        self.assertGreaterEqual(payload["routing_ms"], 0)

    def test_cli_marks_external_skill_scope_and_rights_review_status(self):
        project = self.root / "design-project"
        project.mkdir()
        self.add_skills("design-taste-frontend")
        (self.skills / "design-taste-frontend" / "LICENSE").write_text("MIT license text\n")
        registry = self.root / "state" / "installation" / "skills.json"
        registry.parent.mkdir(parents=True)
        registry.write_text(json.dumps({
            "schema_version": 1,
            "managed": {
                "design-taste-frontend": {
                    "source": "https://github.com/Leonxlnx/taste-skill/tree/main/skills/taste-skill",
                    "license": "MIT",
                    "files": {},
                }
            },
        }))

        payload = self.run_route(project, "Design a landing page with a strong visual direction.")

        recommendation = payload["recommendations"][0]
        self.assertEqual(recommendation["name"], "design-taste-frontend")
        self.assertEqual(recommendation["component_scope"], "local_external")
        self.assertEqual(recommendation["rights_review_status"], "license_file_source_unverified")
        self.assertEqual(recommendation["license"], "MIT")
        self.assertEqual(recommendation["source"], "https://github.com/Leonxlnx/taste-skill/tree/main/skills/taste-skill")
        self.assertEqual(recommendation["source_revision"], "")

    def test_cli_carries_assistant_generated_origin_and_unassigned_output_rights_scope(self):
        project = self.root / "aec-output-project"
        project.mkdir()
        self.add_skills("aec-architecture")
        payload = self.run_route(project, "Map automatic skill routing for Agent Ecosystem Core and preserve third-party licenses.")

        recommendation = next(item for item in payload["recommendations"]
                              if item["name"] == "aec-architecture")
        self.assertEqual(recommendation["creation_origin"], "assistant_generated")
        self.assertEqual(recommendation["rights_scope"], "generated_output")
        self.assertEqual(recommendation["component_scope"], "aec_local_only")
        self.assertEqual(recommendation["rights_review_status"], "generated_output_no_license_grant")

    def test_cli_carries_assistant_generated_origin_without_distribution_license(self):
        project = self.root / "aec-project-created-skill-project"
        project.mkdir()
        self.add_skills("aec-context-efficiency")
        payload = self.run_route(project, "Save this chat history and reduce context reloads.")

        recommendation = next(item for item in payload["recommendations"]
                              if item["name"] == "aec-context-efficiency")
        self.assertEqual(recommendation["creation_origin"], "assistant_generated")
        self.assertEqual(recommendation["rights_scope"], "generated_output")
        self.assertEqual(recommendation["component_scope"], "aec_local_only")
        self.assertEqual(recommendation["rights_review_status"], "generated_output_no_license_grant")

    def test_cli_uses_current_managed_license_evidence_over_stale_manifest_status(self):
        project = self.root / "verified-design-project"
        project.mkdir()
        self.add_skills("design-taste-frontend")
        license_text = "MIT license text recorded for this installed copy.\n"
        license_path = self.skills / "design-taste-frontend" / "LICENSE"
        license_path.write_bytes(license_text.encode("utf-8"))

        manifest_path = self.aec_home / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        component = next(row for row in manifest["components"]
                         if row.get("type") == "skill" and row.get("name") == "design-taste-frontend")
        component["rights_review_status"] = "license_file_source_unverified"
        component["source_revision"] = ""
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

        revision = "a" * 40
        source = f"https://github.com/Leonxlnx/taste-skill/tree/{revision}/skills/taste-skill"
        registry = self.root / "state" / "installation" / "skills.json"
        registry.parent.mkdir(parents=True)
        registry.write_text(json.dumps({"schema_version": 1, "managed": {
            "design-taste-frontend": {
                "source": source,
                "source_revision": revision,
                "license": "MIT",
                "files": {"LICENSE": hashlib.sha256(license_text.encode()).hexdigest()},
            }
        }}))

        payload = self.run_route(project, "Design a landing page with a strong visual direction.")

        recommendation = payload["recommendations"][0]
        self.assertEqual(recommendation["component_scope"], "local_external")
        self.assertEqual(recommendation["rights_review_status"], "upstream_license_retained")
        self.assertEqual(recommendation["source"], source)
        self.assertEqual(recommendation["source_revision"], revision)

    def test_client_owned_external_skill_keeps_external_scope_and_unreviewed_rights(self):
        project = self.root / "linkedin-project"
        project.mkdir()
        client_skills = self.root / "client-skills"
        skill_file = client_skills / "independent-portfolio-advisor" / "SKILL.md"
        skill_file.parent.mkdir(parents=True)
        skill_file.write_text(
            "---\nname: independent-portfolio-advisor\n"
            "description: Edit a LinkedIn profile and improve career presentation.\n---\n\nClient skill.\n",
            encoding="utf-8",
        )

        payload = self.run_route(
            project,
            "Use independent-portfolio-advisor to edit a LinkedIn profile.",
            extra_env={"AGENTS_SKILLS_HOME": str(client_skills)},
        )

        recommendation = payload["recommendations"][0]
        self.assertEqual(recommendation["name"], "independent-portfolio-advisor")
        self.assertEqual(recommendation["component_scope"], "client_external")
        self.assertEqual(recommendation["rights_review_status"], "not_reviewed_by_aec")
        self.assertNotIn("license", recommendation)
        self.assertIn("third-party skill bodies are task-scoped guidance", payload["selection_boundary"])

    def test_client_external_rights_metadata_requires_matching_copy_and_notice_files(self):
        project = self.root / "graphify-project"
        project.mkdir()
        client_skills = self.root / "client-skills"
        skill_dir = client_skills / "graphify"
        skill_dir.mkdir(parents=True)
        skill_text = (
            "---\nname: graphify\ndescription: Build and query a knowledge graph from project code.\n---\n\n"
            "# Graphify\nUse the project graph to inspect relationships.\n"
        )
        (skill_dir / "SKILL.md").write_bytes(skill_text.encode("utf-8"))
        revision = "a" * 40
        source = ("https://github.com/Graphify-Labs/graphify/tree/" + revision
                  + "/tools/skillgen/expected/graphify__skill-codex.md")
        evidence_dir = self.root / "state" / "installation" / "client-external-rights" / "graphify"
        evidence_dir.mkdir(parents=True)
        license_text = "Apache license evidence\n"
        supplemental_license_text = "Supplemental license evidence\n"
        notice_text = "Upstream notice evidence\n"
        (evidence_dir / "LICENSE").write_bytes(license_text.encode("utf-8"))
        (evidence_dir / "LICENSE-MIT").write_bytes(supplemental_license_text.encode("utf-8"))
        (evidence_dir / "NOTICE").write_bytes(notice_text.encode("utf-8"))
        registry = self.root / "state" / "installation" / "skills.json"
        registry.parent.mkdir(parents=True, exist_ok=True)
        registry.write_text(json.dumps({
            "schema_version": 1,
            "managed": {},
            "client_external": {
                "graphify": {
                    "rights_scope": "third_party",
                    "license": "Apache-2.0",
                    "source": source,
                    "source_revision": revision,
                    "required_evidence_files": ["LICENSE", "LICENSE-MIT", "NOTICE"],
                    "verified_files": {
                        "SKILL.md": hashlib.sha256(skill_text.encode()).hexdigest(),
                    },
                    "evidence_files": {
                        "LICENSE": hashlib.sha256(license_text.encode()).hexdigest(),
                        "LICENSE-MIT": hashlib.sha256(supplemental_license_text.encode()).hexdigest(),
                        "NOTICE": hashlib.sha256(notice_text.encode()).hexdigest(),
                    },
                },
            },
        }), encoding="utf-8")

        payload = self.run_route(
            project,
            "Use graphify to inspect this project's architecture.",
            agents_skills=client_skills,
        )
        recommendation = payload["recommendations"][0]
        self.assertEqual(recommendation["name"], "graphify")
        self.assertEqual(recommendation["component_scope"], "client_external")
        self.assertEqual(recommendation["rights_scope"], "third_party")
        self.assertEqual(recommendation["rights_review_status"], "upstream_license_retained")
        self.assertEqual(recommendation["license"], "Apache-2.0")
        self.assertEqual(recommendation["source"], source)
        self.assertEqual(recommendation["source_revision"], revision)

        (evidence_dir / "NOTICE").write_text("Changed notice\n", encoding="utf-8")
        changed_notice = self.run_route(
            project,
            "Use graphify to inspect this project's architecture.",
            agents_skills=client_skills,
        )
        notice_recommendation = changed_notice["recommendations"][0]
        self.assertEqual(notice_recommendation["rights_review_status"],
                         "client_external_provenance_unverified")
        self.assertNotIn("license", notice_recommendation)
        (evidence_dir / "NOTICE").write_bytes(notice_text.encode("utf-8"))

        (skill_dir / "SKILL.md").write_text(skill_text + "\nlocal change\n", encoding="utf-8")
        changed = self.run_route(
            project,
            "Use graphify to inspect this project's architecture.",
            agents_skills=client_skills,
        )
        changed_recommendation = changed["recommendations"][0]
        self.assertEqual(changed_recommendation["rights_review_status"], "client_external_provenance_unverified")
        self.assertNotIn("license", changed_recommendation)

    def test_repair_request_includes_implementation_before_verification(self):
        self.add_skills("systematic-debugging", "aec-implementation", "aec-quality-assurance",
                        "aec-release-readiness")
        result = recommend_skills(self.root, "Perbaiki bug lalu uji dan publish", (self.skills,))
        self.assertEqual([item["name"] for item in result["recommendations"]],
                         ["systematic-debugging", "aec-implementation", "aec-quality-assurance",
                          "aec-release-readiness"])

    def test_debug_implement_verify_recommendations_follow_workflow_order(self):
        project = self.root / "debug-fix-project"
        project.mkdir()
        self.add_skills("systematic-debugging", "aec-implementation", "aec-quality-assurance")

        result = recommend_skills(
            project,
            "Debug this failing test, implement the regression fix, and verify the result.",
            (self.skills,),
        )

        self.assertEqual([item["name"] for item in result["recommendations"]],
                         ["systematic-debugging", "aec-implementation", "aec-quality-assurance"])

    def test_cli_can_show_skill_catalog_without_loading_skill_bodies(self):
        project = self.root / "catalog-project"
        project.mkdir()
        self.add_skills("aec-implementation", "aec-quality-assurance")

        payload = self.run_route(project, "Implement a feature and verify the tests.",
                                 extra_args=("--max-skills", "3", "--catalog"))

        self.assertEqual(payload["catalog_summary"]["available_count"], 2)
        self.assertEqual(len(payload["skill_catalog"]), 2)
        self.assertEqual(len(payload["recommendations"]), 2)
        self.assertEqual(payload["recommendations"][0]["role"], "primary")


if __name__ == "__main__":
    unittest.main()
