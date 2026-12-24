"""Source-level contracts for launchers that need native Windows CI."""
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class WindowsLauncherContractTests(unittest.TestCase):
    def test_cmd_launcher_forwards_exit_status_outside_parenthesized_if(self):
        launcher = (ROOT / "scripts" / "aec.cmd").read_text(encoding="utf-8")
        lowered = launcher.lower()

        self.assertRegex(lowered, r"(?m)^if errorlevel 1 goto :use_python\s*$")
        self.assertRegex(launcher, r'(?m)^py -3 "%~dp0aec" %\*\s*$')
        self.assertRegex(launcher, r'(?m)^python "%~dp0aec" %\*\s*$')
        self.assertEqual(len(re.findall(r"(?im)^exit /b %errorlevel%\s*$", launcher)), 2)

        in_parenthesized_if = False
        for line in launcher.splitlines():
            stripped = line.strip().lower()
            if stripped.startswith("if ") and stripped.endswith("("):
                in_parenthesized_if = True
            if in_parenthesized_if and re.search(r"(?i)^\s*exit /b %errorlevel%", line):
                self.fail("CMD expands %errorlevel% before a parenthesized IF block runs")
            if stripped == ")":
                in_parenthesized_if = False


if __name__ == "__main__":
    unittest.main()
