"""Contracts for dependencies used by the hosted portability matrix."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class HostedCiWorkflowTests(unittest.TestCase):
    def test_automated_hosted_ci_is_scoped_to_testing_ai_and_main(self):
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        triggers = workflow.split("permissions:", 1)[0]
        expected = (
            "on:\n"
            "  push:\n"
            "    branches:\n"
            "      - testing-ai\n"
            "      - main\n"
            "  pull_request:\n"
            "    branches:\n"
            "      - main\n"
            "  workflow_dispatch:\n"
        )
        self.assertIn(expected, triggers)
        guard = "if: ${{ github.event_name != 'workflow_dispatch' || github.ref_name == 'testing-ai' || github.ref_name == 'main' }}"
        self.assertEqual(workflow.count(guard), 2)

    def test_linux_distribution_images_install_git_for_repository_benchmarks(self):
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        linux_matrix = workflow.split("  linux-distributions:", 1)[1]

        commands = (
            "apt-get update && apt-get install -y git python3",
            "dnf install -y git python3",
            "pacman -Sy --noconfirm git python",
        )
        for command in commands:
            with self.subTest(command=command):
                self.assertIn(command, linux_matrix)

        install = linux_matrix.index("name: Install Git and Python")
        checkout = linux_matrix.index("uses: actions/checkout@v7")
        trust_checkout = linux_matrix.index(
            'git config --global --add safe.directory "$GITHUB_WORKSPACE"'
        )
        test_suite = linux_matrix.index("name: Run unit and portability suite")
        self.assertLess(
            install,
            checkout,
        )
        self.assertLess(checkout, trust_checkout)
        self.assertLess(trust_checkout, test_suite)


if __name__ == "__main__":
    unittest.main()
