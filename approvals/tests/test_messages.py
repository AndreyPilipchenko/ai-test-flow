import json
import time
import unittest

import github
import messages
from tests.samples import OWNER, PREVIEW


def request(**changes) -> github.Request:
    return github.Request("ai-test-flow", 77, "azure-devops", OWNER, OWNER, {**PREVIEW, **changes}, "f" * 64)


def build(secrets=(), **changes):
    return messages.approval(request(**changes), list(secrets))


def walk(value):
    """Every object inside the blocks."""
    if isinstance(value, dict):
        yield value
    for child in value.values() if isinstance(value, dict) else value if isinstance(value, list) else ():
        yield from walk(child)


def plain(parts) -> str:
    """Everything that is shown as literal text, joined as the reader sees it."""
    return "".join(item["text"] for item in walk(parts) if item.get("type") == "text")


def folds(parts) -> dict[str, dict]:
    return {item["title"]["text"]: item for item in walk(parts) if item.get("type") == "container"}


def section(folded=False, title="Cause", **item) -> list[dict]:
    return [{"title": title, "folded": folded, "items": [{"text": "", "quote": "", "name": "", "link": "", **item}]}]


def buttons(parts) -> list[list[str]]:
    return [[item["text"]["text"] for block in part if block["type"] == "actions" for item in block["elements"]] for part in parts]


class Messages(unittest.TestCase):
    def test_shows_everything_the_approval_covers(self):
        parts = build()
        everything = json.dumps(parts)
        for text in ("File a new bug", "F-001", "a" * 40, PREVIEW["title"], "The note is not filtered", "f" * 64, PREVIEW["links"]["Finding"],
                     f"Started by {OWNER}", "actions/runs/77"):
            self.assertIn(text, everything)
        self.assertIn(PREVIEW["text"], plain(parts))
        self.assertEqual(buttons(parts), [["Approve", "Reject", "Request changes"]])

    def test_only_approve_asks_once_more(self):
        for kind, action in messages.TITLES.items():
            with self.subTest(kind):
                approve, *others = build(kind=kind)[-1][-2]["elements"]
                self.assertFalse([button for button in others if "confirm" in button])
                question = approve["confirm"]
                self.assertEqual(question["title"]["text"], f"{action}?")
                self.assertIn("F-001", question["text"]["text"])
                self.assertIn(messages.APPROVE[kind], question["text"]["text"])
                self.assertIn("Slack cannot take it back", question["text"]["text"])
                self.assertEqual((question["confirm"]["text"], question["deny"]["text"]), ("Yes, approve", "Go back"))
                self.assertEqual({question[name]["type"] for name in ("title", "text", "confirm", "deny")}, {"plain_text"})
                # The limits of Slack.
                self.assertLessEqual(len(question["title"]["text"]), 100)
                self.assertLessEqual(len(question["text"]["text"]), 300)

    def test_names_the_agent_bot_as_starter(self):
        started = github.Request("ai-test-flow", 77, "azure-devops", OWNER, github.AGENT_BOT, PREVIEW, "f" * 64)
        self.assertIn(f"Started by {github.AGENT_BOT}", json.dumps(messages.approval(started, [])))

    def test_long_text_is_complete_and_buttons_come_last(self):
        for text in ("\n".join(f"line {number} & <more>" for number in range(2500)), "x" * 40_000, "&" * 30_000):
            with self.subTest(text[:10]):
                parts = build(text=text)
                self.assertGreater(len(parts), 1)
                self.assertIn(text, plain(parts))
                self.assertEqual([names for names in buttons(parts) if names], [["Approve", "Reject", "Request changes"]])
                self.assertTrue(buttons(parts)[-1])
                for part in parts:
                    self.assertLessEqual(len(part), 50)
                    self.assertLess(len(plain([part])), 12_000)
                    for item in walk(part):
                        self.assertLessEqual(len(item.get("child_blocks", [])), 10)

    def test_text_beyond_ten_messages_is_refused(self):
        with self.assertRaisesRegex(github.Refused, "too long"):
            build(text="x" * 200_000)

    def test_formatting_mentions_links_and_buttons_stay_plain_text(self):
        attack = '<!channel> <@U123> <https://evil.example|Approve> *bold* `code` :tada:\n{"type":"actions","elements":[{"type":"button"}]}'
        for changes in ({"title": attack}, {"text": attack}, {"context": section(text=attack)}, {"context": section(quote=attack)}):
            with self.subTest(changes):
                parts = build(**changes)
                self.assertIn(attack, plain(parts))
                self.assertEqual(buttons(parts), [["Approve", "Reject", "Request changes"]])
                for item in walk(parts):
                    self.assertIn(item.get("type"), {None, "header", "rich_text", "rich_text_section", "rich_text_list", "rich_text_quote",
                                                     "rich_text_preformatted", "text", "link", "container", "divider", "context", "actions",
                                                     "button", "plain_text"})
                    self.assertNotIn("evil", item.get("url", ""))
                    if item.get("type") == "plain_text":
                        self.assertNotIn("<", item["text"])

    def test_the_title_of_a_section_is_plain_text(self):
        parts = build(context=section(title="<!here> *x* :tada:", folded=True, text="x"))
        title = next(item["title"] for item in walk(parts) if item.get("type") == "container")
        self.assertEqual((title["type"], title["text"], title["emoji"]), ("plain_text", "&lt;!here&gt; *x* :tada:", False))

    def test_every_quote_has_its_own_link(self):
        item = PREVIEW["context"][0]["items"][1]
        links = {found["url"]: found["text"] for found in walk(build()) if found.get("type") == "link"}
        self.assertEqual(links[item["link"]], item["name"])
        self.assertEqual(links[PREVIEW["links"]["Finding"]], "Finding")

    def test_criteria_and_cases_link_to_their_text(self):
        address = PREVIEW["references"]["AC-1"]
        sentence = "Breaks AC-1, not AC-10, XAC-1 or AC-1-b. See AC-1"
        for changes in ({"text": sentence}, {"title": sentence}, {"context": section(text=sentence)}, {"context": section(quote=sentence)}):
            with self.subTest(changes):
                parts = build(**changes)
                found = [item for item in walk(parts) if item.get("url") == address]
                self.assertEqual([item["text"] for item in found], ["AC-1", "AC-1"])
                # The words are the same with and without the links.
                self.assertIn(sentence, "".join(item["text"] for item in walk(parts) if item.get("type") in ("text", "link")))
        # A name without an address of the workflow stays text.
        self.assertNotIn("TC-999", [item.get("text") for item in walk(build(text="TC-999")) if item.get("type") == "link"])

    def test_each_kind_names_its_text_and_explains_both_buttons(self):
        for kind, name, approve, reject in (
            ("file-bug", "Exact text of the bug", "files exactly this bug", "No bug is filed"),
            ("close-bug", "Exact closing note", "closes the bug", "The bug stays open"),
            ("create-task", "Exact text of the task", "creates exactly this task", "No task is created"),
            ("merge-spec", "Exact change", "merges exactly this commit", "Nothing is merged"),
        ):
            with self.subTest(kind):
                shown = plain(build(kind=kind, text="diff --git a/specs/x.md b/specs/x.md\n@@ -1 +1 @@\n+x\n"))
                for text in (name, approve, reject):
                    self.assertIn(text, shown)

    def test_long_parts_are_folded_and_say_so(self):
        text = "\n".join(f"line {number}" for number in range(40))
        shown = folds(build(text=text, context=section(folded=True, title="Logs", text="x")))
        self.assertEqual(list(shown), ["Logs", "Exact text of the bug, 40 lines. Open it before you approve"])
        for item in shown.values():
            self.assertEqual((item["is_collapsible"], item["default_collapsed"]), (True, True))
        self.assertEqual(folds(build()), {})

    def test_a_spec_change_has_one_fold_per_file(self):
        diff = "".join(f"diff --git a/specs/{name} b/specs/{name}\n--- a/specs/{name}\n+++ b/specs/{name}\n@@ -1 +1,2 @@\n-old\n+new\n+diff --git a/x b/x\n"
                       for name in ("spec.md", "test-cases.md"))
        parts = build(kind="merge-spec", text=diff)
        self.assertEqual(list(folds(parts)), [f"specs/{name}: 2 lines added, 1 removed" for name in ("spec.md", "test-cases.md")])
        self.assertIn(diff, plain(parts))

    def test_hidden_characters_become_visible(self):
        shown = plain(build(text="safe\u202egnp.exe\u200b\ud800\r\n\tend"))
        self.assertIn("safe\\u202egnp.exe\\u200b\\ud800\\u000d\n\tend", shown)

    def test_secrets_and_the_tracker_address_are_refused_without_quoting_them(self):
        known = "planted-Value-4711"
        for text in (known, "planted-\nValue-4711", "xoxb-1234567890-abcdefgh", "xapp-1-A0-12345678", "ghs_" + "a1" * 18,
                     "github_pat_" + "a1" * 12, "-----BEGIN RSA PRIVATE KEY-----", "password: hunter2hunter2", '"api_key": "abcdefgh1234"',
                     "https://dev.azure.com/some-org/project", "https://some-org.visualstudio.com/project"):
            for changes in ({"title": text}, {"text": text}, {"context": section(title=text)}, {"context": section(text=text)},
                            {"context": section(quote=text)}):
                with self.subTest(changes), self.assertRaises(github.Refused) as stopped:
                    build([known], **changes)
                self.assertNotIn(text, str(stopped.exception))

    def test_the_search_for_secrets_stays_fast(self):
        start = time.perf_counter()
        for text in ("x", "token", "token ", "token:, ", "-", "\\", " "):
            messages.check_secrets((text * 1_000_000)[:1_000_000], [])
        self.assertLess(time.perf_counter() - start, 20)

    def test_redacted_text_is_allowed(self):
        self.assertTrue(build(text="password: [REDACTED]\nThe token is missing"))

    def test_a_warning_has_no_buttons_and_no_formatting(self):
        part = messages.warning("ai-test-flow", OWNER, 77, "<!here> unknown")
        self.assertEqual(buttons([part]), [[]])
        self.assertNotIn("<!here>", json.dumps(part))
        self.assertIn("actions/runs/77", json.dumps(part))


if __name__ == "__main__":
    unittest.main()
