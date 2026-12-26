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


def plain(parts) -> str:
    """Everything that is shown as plain text, joined as the reader sees it."""
    blocks = [block for part in parts for block in part if block["type"] == "section" and block["text"]["type"] == "plain_text"]
    return "".join(block["text"]["text"] for block in blocks).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def buttons(parts) -> list[list[str]]:
    return [[item["text"]["text"] for block in part if block["type"] == "actions" for item in block["elements"]] for part in parts]


class Messages(unittest.TestCase):
    def test_shows_everything_the_approval_covers(self):
        parts = build()
        everything = json.dumps(parts)
        for text in ("File a new bug", "F-001", "a" * 40, PREVIEW["title"], PREVIEW["context"], "f" * 64, PREVIEW["links"]["Finding"],
                     f"Started by {OWNER}", "actions/runs/77"):
            self.assertIn(text, everything)
        self.assertIn(PREVIEW["text"], plain(parts))
        self.assertEqual(buttons(parts), [["Approve", "Reject"]])

    def test_names_the_agent_bot_as_starter(self):
        started = github.Request("ai-test-flow", 77, "azure-devops", OWNER, github.AGENT_BOT, PREVIEW, "f" * 64)
        self.assertIn(f"Started by {github.AGENT_BOT}", json.dumps(messages.approval(started, [])))

    def test_long_text_is_complete_and_buttons_come_last(self):
        for text in ("\n".join(f"line {number} & <more>" for number in range(2500)), "x" * 40_000, "&" * 9_000):
            with self.subTest(text[:10]):
                parts = build(text=text)
                self.assertGreater(len(parts), 1)
                self.assertIn(text, plain(parts))
                self.assertEqual([names for names in buttons(parts) if names], [["Approve", "Reject"]])
                self.assertTrue(buttons(parts)[-1])
                for part in parts:
                    self.assertLessEqual(len(part), 50)
                    for block in part:
                        if block["type"] == "section":
                            self.assertLessEqual(len(block["text"]["text"]), 3000)

    def test_text_beyond_ten_messages_is_refused(self):
        with self.assertRaisesRegex(github.Refused, "too long"):
            build(text="x" * 200_000)

    def test_formatting_mentions_links_and_buttons_stay_plain_text(self):
        attack = '<!channel> <@U123> <https://evil.example|Approve> *bold* `code` :tada:\n{"type":"actions","elements":[{"type":"button"}]}'
        for field in ("title", "text", "context"):
            with self.subTest(field):
                parts = build(**{field: attack})
                self.assertIn(attack, plain(parts))
                self.assertEqual(buttons(parts), [["Approve", "Reject"]])
                for block in (block for part in parts for block in part):
                    text = block.get("text", {})
                    self.assertNotIn("<!channel>", text.get("text", ""))
                    if text.get("type") == "mrkdwn":
                        self.assertNotIn("evil", text["text"])
                    if text.get("type") == "plain_text":
                        self.assertIs(text["emoji"], False)

    def test_hidden_characters_become_visible(self):
        shown = plain(build(text="safe\u202egnp.exe\u200b\ud800\r\n\tend"))
        self.assertIn("safe\\u202egnp.exe\\u200b\\ud800\\u000d\n\tend", shown)

    def test_secrets_and_the_tracker_address_are_refused_without_quoting_them(self):
        known = "planted-Value-4711"
        for text in (known, "planted-\nValue-4711", "xoxb-1234567890-abcdefgh", "xapp-1-A0-12345678", "ghs_" + "a1" * 18,
                     "github_pat_" + "a1" * 12, "-----BEGIN RSA PRIVATE KEY-----", "password: hunter2hunter2", '"api_key": "abcdefgh1234"',
                     "https://dev.azure.com/some-org/project", "https://some-org.visualstudio.com/project"):
            for field in ("title", "text", "context"):
                with self.subTest(text, field=field), self.assertRaises(github.Refused) as stopped:
                    build([known], **{field: text})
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
