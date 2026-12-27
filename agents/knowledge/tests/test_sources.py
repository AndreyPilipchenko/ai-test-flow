import tempfile
import unittest
from pathlib import Path
from unittest import mock

from knowledge import search, sources
from knowledge.tests.samples import SECRET, commit, repositories


class SourcesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(temporary.cleanup)
        cls.root = Path(temporary.name)
        repositories(cls.root)
        cls.passages = sources.read(cls.root)

    def of(self, path: str) -> list[sources.Passage]:
        return [passage for passage in self.passages if passage.path == path]

    # What gets in

    def test_every_file_gets_its_kind(self):
        kinds = {passage.path: passage.kind for passage in self.passages}
        self.assertEqual(kinds, {
            "README.md": "documentation", "docs/decisions/0001-colour.md": "decision", "docs/features/001-lamp/spec.md": "decision",
            "findings/F-001/finding.md": "finding", "findings/F-002/finding.md": "probable finding",
            "ai-test-flow-tests/README.md": "documentation", "ai-test-flow-tests/specs/README.md": "documentation",
            "ai-test-flow-tests/specs/SPEC-001-letter/spec.md": "requirement", "ai-test-flow-tests/specs/SPEC-001-letter/test-cases.md": "test",
            "ai-test-flow-tests/tests/Letter.spec.ts": "test", "ai-test-flow-tests/src/apis/Mail.ts": "test",
        })  # fmt: skip

    def test_the_order_of_the_kinds(self):
        self.assertEqual(sources.KINDS[:4], ("requirement", "decision", "finding", "probable finding"))
        self.assertLessEqual({passage.kind for passage in self.passages}, set(sources.KINDS))

    def test_manuals_plans_evidence_prompts_and_code_stay_out(self):
        self.assertNotIn("zebra", " ".join(passage.text for passage in self.passages))

    def test_only_merged_text_is_read(self):
        for name in ("draft.md", ".local/plan/plan.md", "findings/F-009/finding.md"):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text("# Draft\n\nzebra draft\n", encoding="utf-8")
        readme = self.root / "README.md"
        before = readme.read_text(encoding="utf-8")
        self.addCleanup(readme.write_text, before, encoding="utf-8")
        readme.write_text(before + "\nzebra change\n", encoding="utf-8")
        self.assertEqual(sources.read(self.root), self.passages)

    def test_version_and_date(self):
        finding = self.of("findings/F-001/finding.md")[0]
        self.assertEqual((finding.version, finding.date), ("v4.20.0", "2026-12-20"))
        self.assertEqual(self.of("README.md")[0].version, "")

    # Passages

    def test_a_section_is_a_passage_with_its_headings(self):
        intro, rules = self.of("README.md")
        self.assertEqual((intro.title, intro.text), ("Project", "# Project\n\nAn intro."))
        self.assertEqual((rules.title, rules.line), ("Project > Rules", 5))
        self.assertIn("After the code.", rules.text)

    def test_a_long_section_is_cut_between_its_items(self):
        parts = self.of("docs/features/001-lamp/spec.md")
        self.assertEqual(len(parts), 3)
        whole = " ".join(part.text for part in parts)
        for number in range(1, 11):
            self.assertEqual(whole.count(f"end{number}."), 1)
        for part in parts[1:]:
            self.assertLessEqual(len(part.text), sources.LONGEST)
            self.assertEqual(part.title, "Lamp > Requirements")
            self.assertTrue(part.text.startswith(("- **FR-", "## ")), part.text[:30])

    def test_the_text_of_a_passage_stands_at_its_line(self):
        for passage in self.passages:
            lines = (self.root / passage.path).read_text(encoding="utf-8").splitlines()
            wanted = passage.text.splitlines()
            self.assertEqual(lines[passage.line - 1 : passage.line - 1 + len(wanted)], wanted, passage.path)

    def test_a_code_block_is_never_cut(self):
        block = "```text\n" + "\n\n".join(f"line {i} {'x' * 80}" for i in range(30)) + "\n```"
        parts = sources.cut("a.md", f"# A\n\nBefore.\n\n{block}\n\nAfter.\n")
        self.assertEqual(sum(block in part.text for part in parts), 1)

    def test_the_link_names_commit_and_lines(self):
        link = self.of("ai-test-flow-tests/specs/SPEC-001-letter/spec.md")[0].link
        self.assertRegex(link, r"^https://github\.com/someone/ai-test-flow-tests/blob/[0-9a-f]{40}/specs/SPEC-001-letter/spec\.md\?plain=1#L3-L5$")

    # Building

    def build(self, **more) -> tuple[Path, list[str]]:
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        file = Path(folder.name) / "search.db"
        with mock.patch.dict("os.environ", APP_PASSWORD=SECRET):
            return file, sources.build(file, more.pop("passages", self.passages), **more)

    def test_a_real_secret_is_masked_and_the_rest_stays(self):
        bad = sources.Passage("documentation", "notes.md", f"Notes {SECRET}", f"The purple word is {SECRET}.", 7, "https://github.com/x", "2026-12-20")
        file, places = self.build(passages=[*self.passages, bad])
        self.assertEqual(places, ["notes.md, line 7"])
        found = search.search(file, "purple", 5)[0]
        self.assertEqual((found.title, found.text), ("Notes [REDACTED]", "The purple word is [REDACTED]."))
        self.assertNotIn(SECRET.encode(), file.read_bytes())

    def test_a_secret_that_cannot_be_masked_takes_its_passage_with_it(self):
        bad = sources.Passage("documentation", "notes.md", "Notes", f"The purple word is {SECRET[:9]}\n{SECRET[9:]}.", 7, "https://github.com/x", "2026-12-20")
        file, places = self.build(passages=[*self.passages, bad])
        self.assertEqual(places, ["notes.md, line 7"])
        self.assertEqual(search.search(file, "purple", 5), [])

    def test_text_about_secrets_stays_as_it_is(self):
        text = "Set `SEED_USER_PASSWORD=<your password>`. A planted `password=letmein123` and `token: abc` are examples."
        file, places = self.build(passages=[sources.Passage("documentation", "notes.md", "Notes", text, 7, "https://github.com/x", "2026-12-20")])
        self.assertEqual((places, search.search(file, "planted", 5)[0].text), ([], text))

    def test_without_known_secrets_nothing_is_built(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(sources, "ENV", Path(folder) / "missing"), mock.patch.dict("os.environ", {}, clear=False):
            for name in [name for name in __import__("os").environ if any(word in name.upper() for word in ("PASSWORD", "TOKEN", "SECRET", "KEY"))]:
                __import__("os").environ.pop(name)
            with self.assertRaisesRegex(sources.Refused, "secrets"):
                sources.build(Path(folder) / "search.db", self.passages)
            self.assertFalse((Path(folder) / "search.db").exists())

    def test_a_new_build_replaces_the_old_text(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            root = Path(folder)
            repositories(root)
            old, _ = self.build(passages=sources.read(root))
            self.assertTrue(search.search(old, "lanterns", 5))
            commit(root, {"docs/decisions/0001-colour.md": "# 0001: Colour\n\nWe chose green candles.\n"})
            with mock.patch.dict("os.environ", APP_PASSWORD=SECRET):
                sources.build(old, sources.read(root))
            self.assertEqual(search.search(old, "lanterns", 5), [])
            self.assertEqual(search.search(old, "candles", 5)[0].path, "docs/decisions/0001-colour.md")

    # Results

    def test_the_newest_result_of_each_version(self):
        def run(id, title, date):
            return {"id": id, "display_title": title, "updated_at": f"{date}T10:00:00Z", "html_url": f"https://github.com/someone/ai-test-flow-tests/actions/runs/{id}"}

        class Runs:
            asked: list = []

            def finished(self):
                return [run(1, "Checks v4.20.0", "2026-12-01"), run(2, "Checks", "2026-12-02"), run(3, "Checks v4.20.3", "2026-12-03"), run(4, "Checks v4.20.0", "2026-12-04")]

            def download(self, run, folder):
                self.asked.append(run["id"])
                tests = [{"id": None, "title": "health", "outcome": "passed", "errors": []},
                         {"id": "TC-001", "title": "TC-001: A letter", "outcome": "passed" if run["id"] == 3 else "failed", "errors": [] if run["id"] == 3 else ["Error: wrong sender\nmore"]}]  # fmt: skip
                return mock.Mock(tests=tests, version="v4.20.3" if run["id"] == 3 else "v4.20.0")

        found = sources.results(Runs())
        self.assertEqual(sorted(Runs.asked), [3, 4])
        self.assertEqual([(one.kind, one.version, one.date) for one in found], [("result", "v4.20.0", "2026-12-04"), ("result", "v4.20.3", "2026-12-03")])
        self.assertEqual(found[0].text, "TC-001: A letter: failed on Chatwoot v4.20.0 on 2026-12-04. Error: wrong sender")
        self.assertTrue(found[0].link.endswith("/actions/runs/4"))


if __name__ == "__main__":
    unittest.main()
