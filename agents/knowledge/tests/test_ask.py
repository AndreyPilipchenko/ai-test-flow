import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from knowledge import ask, sources
from knowledge.tests.samples import SECRET, repositories


class AskTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        repositories(self.root)
        self.runs = mock.Mock(**{"finished.return_value": []})
        for patch in (mock.patch.object(ask, "FILE", self.root / "agent-runs" / "knowledge" / "search.db"), mock.patch.object(ask, "fetch"),
                      mock.patch.object(ask, "test_runs", lambda: self.runs), mock.patch.object(sources, "ROOT", self.root),
                      mock.patch.object(sources, "mask", side_effect=list), mock.patch.dict("os.environ", APP_PASSWORD=SECRET)):  # fmt: skip
            patch.start()
            self.addCleanup(patch.stop)

    def run_command(self, *arguments: str) -> tuple[int, str]:
        with redirect_stdout(io.StringIO()) as output:
            code = ask.main(list(arguments))
        return code, output.getvalue()

    def test_update_then_search(self):
        code, text = self.run_command("update")
        self.assertEqual(code, 0)
        self.assertIn("requirement", text)
        self.assertEqual([call.args[0].name for call in ask.fetch.call_args_list], [self.root.name, "ai-test-flow-tests"])
        code, text = self.run_command("search", "which", "lantern")
        self.assertEqual(code, 0)
        for wanted in ("1. 0001: Colour", "decision, 2026-12-20", "We chose blue lanterns.", "https://github.com/someone/ai-test-flow/blob/"):
            self.assertIn(wanted, text)

    def test_nothing_found(self):
        self.run_command("update")
        self.assertEqual(self.run_command("search", "pizza"), (0, "Not found\n"))

    def test_search_before_the_first_update(self):
        code, text = self.run_command("search", "lantern")
        self.assertEqual(code, 2)
        self.assertIn("Run update first", text)

    def test_without_the_test_results_the_rest_is_still_built(self):
        self.runs.finished.side_effect = ask.Unavailable("GitHub answered HTTP 500")
        code, text = self.run_command("update")
        self.assertEqual(code, 0)
        self.assertIn("Without the latest test results: GitHub answered HTTP 500", text)
        self.assertIn("0001: Colour", self.run_command("search", "lantern")[1])

    def test_a_failed_update_keeps_the_old_file(self):
        self.run_command("update")
        ask.fetch.side_effect = sources.Refused("git fetch failed")
        self.assertEqual(self.run_command("update")[0], 2)
        self.assertIn("0001: Colour", self.run_command("search", "lantern")[1])

    def test_names_where_a_secret_was(self):
        with mock.patch.object(sources, "mask", side_effect=lambda texts: [None, *texts[1:]]):
            text = self.run_command("update")[1]
        self.assertIn("A real secret was masked here. Replace it, because others may have seen it:", text)
        self.assertIn("line 1", text)


if __name__ == "__main__":
    unittest.main()
