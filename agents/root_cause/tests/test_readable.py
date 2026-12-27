import json
import re
import tempfile
import unittest
from pathlib import Path

from root_cause import readable

FINDINGS = Path(__file__).resolve().parents[3] / "findings"


class ReadableTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        (self.folder / "evidence").mkdir()
        self.finding = {
            "id": "F-002", "status": "open", "case": "TC-001", "spec": "SPEC-001", "criteria": ["AC-1"],
            "causes": [{
                "route": "environment", "summary": "The database <b>stopped</b> [here](http://x.test)", "confidence": "probable",
                "whyProbable": "There is no second run", "nextCheck": "Run it again",
                "evidence": [
                    {"file": "logs/app.log", "quote": "a ``` b\nsecond line", "line": 4, "supports": True},
                    {"file": "spec.md", "quote": "Speaks against it", "line": 2, "supports": False},
                ],
            }],
            "application": {"healthy": False}, "doubts": ["Not sure"], "notRead": {"logs/app.log": 7},
            "ai": {"model": "m", "calls": 2, "durationSeconds": 3.5, "costUsd": 0.5},
        }  # fmt: skip

    def text(self) -> str:
        (self.folder / "finding.json").write_text(json.dumps(self.finding), encoding="utf-8")
        return readable.text(self.folder)

    def test_every_quote_links_to_its_line(self):
        text = self.text()
        self.assertIn("[logs/app.log, line 4](evidence/logs/app.log#L4)", text)
        # GitHub shows line numbers of a Markdown file only in its plain view.
        self.assertIn("[spec.md, line 2](evidence/spec.md?plain=1#L2)", text)
        self.assertLess(text.index("Speaks for it"), text.index("app.log, line 4"))
        self.assertLess(text.index("Speaks against it"), text.index("spec.md, line 2"))

    def test_shows_what_is_uncertain(self):
        for part in ("Environment, probable", "There is no second run", "Run it again", "- Not sure", "logs/app.log: 7", "not healthy"):
            self.assertIn(part, self.text())

    def test_says_which_model_was_used_and_how(self):
        # A finding from before the configuration file.
        self.assertIn("(m, 2 calls, 3.5 s, $0.50)", self.text())
        self.finding["ai"] |= {"provider": "openai", "thinking": "high", "costFrom": "calculated"}
        self.assertIn("(openai, m, thinking level high, 2 calls, 3.5 s, $0.50 calculated)", self.text())

    def test_shows_intermittent_behaviour(self):
        self.assertNotIn("Intermittent", self.text())
        self.finding["intermittent"] = True
        self.assertIn("| **Behaviour** | Intermittent:", self.text())

    def test_names_the_other_tests_with_the_same_cause(self):
        self.assertNotIn("Other tests", self.text())
        self.finding["alsoCases"] = [{"case": "TC-005", "file": "outcomes.json", "quote": "Received: 5", "line": 9}]
        text = self.text()
        self.assertIn("| **Also fails** | TC-005 |", text)
        self.assertIn("## Other tests with this cause\n\n**TC-005**\n\n[outcomes.json, line 9](evidence/outcomes.json#L9)\n\n```text\nReceived: 5\n```", text)

    def test_text_from_the_evidence_or_model_cannot_become_markup(self):
        text = self.text()
        self.assertIn("````text\na ``` b\nsecond line\n````", text)
        self.assertNotIn("<b>", text)
        self.assertNotIn("[here](", text)

    def test_shows_the_error_of_this_case_only(self):
        tests = [{"id": "TC-002", "title": "Other", "errors": ["other error"]}, {"id": "TC-001", "title": "TC-001: Mine", "errors": ["Received: 5"]}]
        (self.folder / "evidence" / "outcomes.json").write_text(json.dumps({"version": "v1", "tests": tests}))
        text = self.text()
        self.assertIn("# F-002: Mine", text)
        self.assertIn("Received: 5", text)
        self.assertNotIn("other error", text)

    def test_explains_and_links_the_case_spec_and_criteria(self):
        spec = "# SPEC-001: Privacy\n\n- **AC-1:** No *private* address\n- **AC-2:** Not covered here\n"
        (self.folder / "evidence" / "spec.md").write_text(spec)
        (self.folder / "evidence" / "test-cases.md").write_text("cases")
        self.finding["causes"][0]["summary"] = "Breaks AC-1, not AC-2"
        text = self.text()
        self.assertIn("[TC-001](evidence/test-cases.md) of [SPEC-001: Privacy](evidence/spec.md)", text)
        self.assertIn("- [AC-1](evidence/spec.md?plain=1#L3): No \\*private\\* address\n", text)
        self.assertNotIn("Not covered here", text)
        self.assertIn("Breaks [AC-1](evidence/spec.md?plain=1#L3), not [AC-2](evidence/spec.md?plain=1#L4)", text)

    def test_without_the_spec_there_are_names_but_no_links(self):
        text = self.text()
        self.assertIn("| **Test case** | TC-001 of SPEC-001 |", text)
        self.assertIn("- AC-1\n", text)

    def test_committed_findings_are_up_to_date_and_their_links_lead_to_the_quote(self):
        for path in FINDINGS.glob("F-*/finding.json"):
            folder = path.parent
            text = (folder / "finding.md").read_text(encoding="utf-8")
            self.assertEqual(text, readable.text(folder), f"Run: python agents/root_cause/readable.py findings/{folder.name}")
            finding = json.loads(path.read_text(encoding="utf-8"))
            for quote in [quote for cause in finding["causes"] for quote in [*cause["evidence"], *cause.get("proof", {}).get("evidence", [])]]:
                self.assertIn(readable.link(quote), text)
                line = (folder / "evidence" / quote["file"]).read_text(encoding="utf-8").split("\n")[quote["line"] - 1]
                self.assertIn(quote["quote"].split("\n")[0], line)
            for target in re.findall(r"\]\(([^)?#]+)", text):
                self.assertTrue((folder / target).exists(), target)


if __name__ == "__main__":
    unittest.main()
