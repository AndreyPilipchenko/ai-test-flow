import json
import tempfile
import unittest
from pathlib import Path

from root_cause import rewrite
from root_cause.tests.test_graph import FakeModel

BUG = """# Not true in Chatwoot v1: The sender

Version: Chatwoot v1
Test case: TC-001

Steps:
1. Send the transcript

Actual result:
Error: wrong sender

Expected: "support@example.test"
Received: "agent.private@example.test"

Cause (probable): The wrong sender is shown
To prove it: Run it on the fixed version

Evidence:
- logs/app.log, line 4: PG::ConnectionBad
"""
TITLE, TEXT = "The transcript names a private address", BUG.split("\n", 2)[2]


class RewriteTest(unittest.TestCase):
    def rewrite(self, *answers, name="bug.md", text=BUG):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        evidence, self.output = Path(temporary.name) / "evidence", Path(temporary.name) / "output"
        evidence.mkdir()
        self.output.mkdir()
        (evidence / name).write_text(text, encoding="utf-8")
        (evidence / "finding.json").write_text(json.dumps({"id": "F-001", "causes": [{"route": "product-defect", "confidence": "probable"}]}), encoding="utf-8")
        (evidence / "hint.json").write_text(json.dumps({"note": "Name the effect", "earlier": []}), encoding="utf-8")
        self.model = FakeModel(*answers)
        self.code = rewrite.main(["--finding", "F-001", "--evidence", str(evidence), "--output", str(self.output)], self.model)
        self.result = json.loads((self.output / "result.json").read_text(encoding="utf-8"))
        new = self.output / "draft" / name
        return new.read_text(encoding="utf-8") if new.is_file() else None

    def answer(self, old="", new="", title=TITLE):
        assert old in TEXT
        return {"title": title, "text": TEXT.replace(old, new) if old else TEXT}

    def test_writes_only_the_new_title_and_text(self):
        text = self.rewrite(self.answer("Send the transcript", "Send the transcript of a solved conversation"))
        self.assertEqual(text.splitlines()[0], f"# {TITLE}")
        self.assertIn("of a solved conversation", text)
        self.assertEqual((self.code, [path.name for path in (self.output / "draft").iterdir()]), (0, ["bug.md"]))
        self.assertIn("Name the effect", self.model.requests[0])

    def test_changed_facts_are_sent_back(self):
        changes = {
            "confidence": ("Cause (probable)", "Cause (confirmed)"),
            "cause": ("The wrong sender is shown", "The template is wrong"),
            "quote": ("PG::ConnectionBad", "PG::Other"),
            "error": ("agent.private@example.test", "someone@example.test"),
            "version": ("Chatwoot v1", "Chatwoot v2"),
            "removed": ("Evidence:\n- logs/app.log, line 4: PG::ConnectionBad\n", ""),
            "claim": ("Send the transcript", "Send the transcript. The cause is confirmed"),
            "new quote": ("Send the transcript", "Send the transcript, see logs/app.log, line 9: something"),
            "second cause": ("Steps:", "Cause (probable): Another one\n\nSteps:"),
        }
        for name, change in changes.items():
            with self.subTest(name):
                self.assertIn(TITLE, self.rewrite(self.answer(*change), self.answer()))
                self.assertEqual(len(self.model.requests), 2)
                self.assertIn("sent back", self.model.requests[1])

    def test_a_title_must_be_one_short_line(self):
        for title in ("", "a\nb", "x" * 251):
            with self.subTest(title[:5]):
                self.rewrite(self.answer(title=title), self.answer())
                self.assertEqual(len(self.model.requests), 2)

    def test_after_three_wrong_answers_there_is_no_new_text(self):
        self.assertIsNone(self.rewrite(*[self.answer("(probable)", "(confirmed)")] * 3))
        self.assertEqual((self.code, self.result["result"]), (1, "cancelled"))

    def test_a_task_keeps_what_is_known(self):
        task = "# Find out why\n\nVersion: Chatwoot v1\nTest case: TC-001\n\nWhat failed:\nError: late\n\nRuled out:\n- Nothing yet\n\nMissing:\n- The worker log\n\nNext check:\nRead the log\n"
        body = task.split("\n", 2)[2]
        good = {"title": "New", "text": body.replace("Read the log", "Read the worker log")}
        self.assertIn("Read the worker log", self.rewrite({"title": "New", "text": body.replace("Nothing yet", "The worker")}, good, name="task.md", text=task))
        self.assertEqual(len(self.model.requests), 2)


if __name__ == "__main__":
    unittest.main()
