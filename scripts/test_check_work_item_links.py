import subprocess
import sys
import unittest
from pathlib import Path

from check_work_item_links import find_state_changes


class WorkItemLinks(unittest.TestCase):
    def test_rejects_words_in_front_of_a_link(self):
        for text in ("Fixes AB#12", "fixed AB#12", "Done AB#12", "Closes: AB#12", "Validate AB#1, AB#12", "Title (AB#12)", "- Fixes AB#12",
                     "text\nResolved   AB#12", "AB#1 and fixes AB#12"):
            with self.subTest(text):
                self.assertEqual(len(find_state_changes(text)), 1)

    def test_allows_plain_links(self):
        for text in ("AB#12", "- AB#12", "  AB#12\r\nmore text", "No link here", "The rule: plain `AB#<id>` only"):
            with self.subTest(text):
                self.assertEqual(find_state_changes(text), [])

    def test_the_command_reads_text_and_fails(self):
        script = Path(__file__).with_name("check_work_item_links.py")
        for text, code in (("Größe 日本\nAB#12\n", 0), ("Größe 日本 fixes AB#12\n", 1)):
            done = subprocess.run([sys.executable, script], input=text, capture_output=True, encoding="utf-8")
            self.assertEqual(done.returncode, code, done.stderr)


if __name__ == "__main__":
    unittest.main()
