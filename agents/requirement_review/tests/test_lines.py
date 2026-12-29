import unittest

from requirement_review import lines

DRAFT = "# SPEC-101: Letters\n\n## Acceptance criteria\n\n- **AC-1:** One.\n- **AC-2:** Two.\n\n## Sources\n\n| Source | Used for |\n|---|---|\n| Our own addition | All |\n\n## Open questions\n\nNone.\n"
ROW = "| Decision of the owner, 2026-12-28 | Burning counts as a change (AC-2) |"


def change(action, first, last, text):
    return {"action": action, "first": first, "last": last, "text": text, "answers": [1]}


class LinesTest(unittest.TestCase):
    def test_changes_only_the_named_lines(self):
        result = lines.apply(DRAFT, [change("replace", 6, 6, "- **AC-2:** Second."), change("add", 5, 5, "- **AC-3:** New."), change("replace", 5, 5, "- **AC-1:** First.")])
        self.assertEqual(result, DRAFT.replace("- **AC-1:** One.\n- **AC-2:** Two.", "- **AC-1:** First.\n- **AC-3:** New.\n- **AC-2:** Second."))

    def test_an_empty_text_deletes_the_line(self):
        self.assertEqual(lines.apply(DRAFT, [change("replace", 6, 6, "")]), DRAFT.replace("- **AC-2:** Two.\n", ""))

    def test_headings_and_the_two_last_sections_belong_to_code(self):
        self.assertEqual(sorted(lines.protected(DRAFT)), [3, *range(8, 18)])

    def test_adds_rows_and_questions_to_their_sections(self):
        result = lines.add_questions(lines.add_sources(DRAFT, [ROW]), ["How old is old?"])
        self.assertEqual(result, DRAFT.replace("| Our own addition | All |\n", f"| Our own addition | All |\n{ROW}\n").replace("None.\n", "- How old is old?\n"))

    def test_keeps_questions_that_are_there_and_adds_none_twice(self):
        draft = DRAFT.replace("None.", "- First?")
        self.assertEqual(lines.add_questions(draft, ["First?", "Second?"]), draft.replace("- First?", "- First?\n- Second?"))
        self.assertEqual(lines.add_questions(DRAFT.replace("None.", "A text."), ["Second?"]), DRAFT.replace("None.", "A text.\n\n- Second?"))

    def test_creates_missing_sections_in_their_order(self):
        short = DRAFT[: DRAFT.index("## Sources")]
        table = f"## Sources\n\n| Source | Used for |\n|---|---|\n{ROW}\n"
        self.assertEqual(lines.add_sources(short, [ROW]), short + table)
        self.assertEqual(lines.add_questions(short, ["Why?"]), short + "## Open questions\n\n- Why?\n")
        self.assertEqual(lines.add_sources(short + "## Open questions\n\nNone.\n", [ROW]), short + table + "\n## Open questions\n\nNone.\n")

    def test_sources_without_a_table_get_one(self):
        for body in ("None.", ""):
            with self.subTest(body):
                draft = DRAFT.replace("| Source | Used for |\n|---|---|\n| Our own addition | All |\n", f"{body}\n" if body else "")
                self.assertIn(f"## Sources\n\n| Source | Used for |\n|---|---|\n{ROW}\n\n## Open questions", lines.add_sources(draft, [ROW]))

    def test_the_same_decision_stands_there_once(self):
        once = lines.add_sources(DRAFT, [ROW])
        self.assertEqual(lines.add_sources(DRAFT, [ROW, ROW]), once)
        self.assertEqual(lines.add_sources(once, [ROW]), once)

    def test_nothing_to_add_changes_nothing(self):
        self.assertEqual(lines.add_questions(lines.add_sources(DRAFT, []), []), DRAFT)

    def test_a_row_cannot_break_the_table(self):
        self.assertEqual(lines.row("2026-12-28", {"sentence": "Use a|b", "criteria": []}), r"| Decision of the owner, 2026-12-28 | Use a\|b |")
        self.assertEqual(lines.row("2026-12-28", {"sentence": "Burning counts as a change.", "criteria": ["AC-2"]}), ROW)


if __name__ == "__main__":
    unittest.main()
