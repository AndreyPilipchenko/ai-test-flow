import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import settings
import write_tests

GOOD = Path(__file__).with_name("config.toml").read_text(encoding="utf-8")


class WriteTestsTest(unittest.TestCase):
    def go(self, own=""):
        """The section of this agent, with other lines."""
        before, writing = GOOD.split("[test-writing]\n")
        for line in own.splitlines():
            old = next(entry for entry in writing.splitlines() if entry.split()[0] == line.split()[0])
            writing = writing.replace(old, line, 1)
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "config.toml"
            file.write_text(f"{before}[test-writing]\n{writing}", encoding="utf-8")
            with mock.patch.object(settings, "FILE", file), mock.patch.object(subprocess, "run") as run:
                run.return_value.returncode = 0
                code = write_tests.main()
        return code, run.call_args and run.call_args.args[0]

    def test_starts_claude_code_with_the_model_of_the_file(self):
        code, command = self.go()
        self.assertEqual((code, command[:2]), (0, ["docker", "compose"]))
        self.assertEqual(command[-5:], ["exec", "agent", "claude", "--model", "claude-opus-5-6"])
        _, command = self.go('model = "claude-sonnet-5-6"\nthinking = "high"')
        self.assertEqual(command[-4:], ["--model", "claude-sonnet-5-6", "--effort", "high"])

    def test_refuses_another_provider_and_a_wrong_file(self):
        for own in ('provider = "openai"\nmodel = "gpt-6.2-sol"', 'thinking = "huge"'):
            with self.subTest(own):
                self.assertEqual(self.go(own), (2, None))


if __name__ == "__main__":
    unittest.main()
