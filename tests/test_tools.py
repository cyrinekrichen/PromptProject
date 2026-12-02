"""Offline tests for tools.run_command (blocklist, confirmation, output handling).

Nothing is executed: subprocess.run is replaced by a fake.
Run from the project folder:  python -m unittest discover tests -v
"""
import io
import unittest
from unittest import mock

import assistant
import tools


def run(command, answer=False, stdout="ok", returncode=0):
    """Call run_command with a fake subprocess and a stub confirmation."""
    asked = []

    def confirm(text):
        asked.append(text)
        return answer

    with mock.patch.object(tools.subprocess, "run") as fake:
        fake.return_value = mock.Mock(stdout=stdout, stderr="", returncode=returncode)
        out = tools.run_command(command, confirm_fn=confirm)
    return out, asked, fake.called


class BlocklistTests(unittest.TestCase):
    def test_dangerous_commands_are_blocked_without_asking(self):
        for command in ("shutdown /s /t 0", "Format-Volume -DriveLetter D", "format c:",
                        "diskpart", "bcdedit /set", "reg delete HKLM\\Software\\X",
                        "net user bob /add", "Restart-Computer", "format d: /q",
                        "Remove-Item -Recurse -Force C:\\"):
            with self.subTest(command=command):
                out, asked, ran = run(command, answer=True)
                self.assertIn("blocked", out)
                self.assertEqual((asked, ran), ([], False))


class ConfirmationTests(unittest.TestCase):
    def test_risky_command_asks_and_respects_no(self):
        out, asked, ran = run("Remove-Item ~/Desktop/old.txt", answer=False)
        self.assertEqual(out, "Command cancelled by the user.")
        self.assertEqual(asked, ["Remove-Item ~/Desktop/old.txt"])
        self.assertFalse(ran)

    def test_risky_command_runs_after_yes(self):
        out, asked, ran = run("Move-Item a.txt b.txt", answer=True)
        self.assertTrue(ran)
        self.assertEqual(len(asked), 1)

    def test_redirection_counts_as_risky(self):
        out, asked, ran = run("Get-Date > ~/Desktop/date.txt")
        self.assertEqual(len(asked), 1)

    def test_safe_command_runs_without_asking(self):
        out, asked, ran = run("Get-ChildItem ~/Desktop")
        self.assertEqual((out, asked, ran), ("ok", [], True))


class OutputTests(unittest.TestCase):
    def test_empty_output_messages(self):
        self.assertEqual(run("Get-Date", stdout="")[0], "Command ran with no output.")
        self.assertIn("exit code 1", run("Get-Date", stdout="", returncode=1)[0])

    def test_long_output_is_truncated(self):
        out = run("Get-ChildItem", stdout="x" * 5000)[0]
        self.assertTrue(out.endswith("...(output truncated)"))
        self.assertLess(len(out), 3100)


class ConsoleEncodingTests(unittest.TestCase):
    """The forced confirmation after /search starts with ⚠, which cp1252 consoles can't encode."""

    def ask(self, safe):
        out = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
        if safe:
            assistant.make_console_safe(out)
        with mock.patch("sys.stdout", out), mock.patch("sys.stdin", io.StringIO("y\n")):
            return tools._console_confirm("⚠ This command was proposed after reading web content.")

    def test_warning_sign_crashes_a_plain_cp1252_console(self):
        with self.assertRaises(UnicodeEncodeError):
            self.ask(safe=False)

    def test_console_safe_confirmation_works(self):
        self.assertTrue(self.ask(safe=True))


if __name__ == "__main__":
    unittest.main()
