import io
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from knowledge import help_center
from knowledge.sources import Refused

LINK = '<a href="/hc/user-guide/articles/{0}"\n  class="x">\n {1} </a><a href="/hc/user-guide/articles/{0}"><h3>{1}</h3> and its whole text</a>'


class SyncTest(unittest.TestCase):
    """Against a made-up site on this computer."""

    def setUp(self):
        self.english = {"1-lamps": "Lamps &amp; light", "2-oil": "Oil"}
        self.dates = {"1-lamps": "2026-10-01", "2-oil": "2026-10-02", "3-lampen": "2026-10-03"}
        self.special, self.asked = {}, []
        test = self

        class Site(BaseHTTPRequestHandler):
            def do_GET(self):
                name = self.path.removeprefix("/hc/")
                test.asked.append(name)
                status, text = test.special.get(name) or (200, test.page(name))
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", text)
                self.end_headers()
                self.wfile.write(text.encode() if isinstance(text, str) else text)

            def log_message(self, *arguments):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.file = Path(temporary.name) / "knowledge" / "help-center.json"
        self.sleep = mock.Mock()
        for patch in (mock.patch.object(help_center, "SITE", f"http://127.0.0.1:{server.server_port}/hc"), mock.patch.object(help_center.time, "sleep", self.sleep)):
            patch.start()
            self.addCleanup(patch.stop)

    def page(self, name):
        if name == "en":
            return "".join(LINK.format(*item) for item in self.english.items())
        if name == "sitemap.xml":
            return "".join(f"<url><loc>https://x/hc/articles/{name}</loc>\n <lastmod>{date}</lastmod></url>" for name, date in self.dates.items())
        return f"Text of {name}.\n\n![](https://x/{'long' * 50}.png)\n\n## More\n\nThe end.\n"

    def sync(self):
        self.asked.clear()
        with redirect_stdout(io.StringIO()) as output:
            help_center.sync(self.file)
        return output.getvalue()

    def articles(self):
        return [name for name in self.asked if name.startswith("articles/")]

    def test_reads_only_english_articles_with_a_pause(self):
        text = self.sync()
        self.assertEqual(self.articles(), ["articles/1-lamps.md", "articles/2-oil.md"])
        self.assertIn("2 English articles, 2 downloaded, 0 gone", text)
        self.assertEqual([call.args for call in self.sleep.call_args_list], [(help_center.SECONDS_BETWEEN_REQUESTS,)] * 4)
        first, *_ = help_center.passages(self.file)
        self.assertEqual((first.kind, first.title, first.text, first.date), ("help center", "Lamps & light", "Text of articles/1-lamps.md.", "2026-10-01"))
        self.assertTrue(first.link.endswith("/articles/1-lamps"))

    def test_the_second_time_reads_only_what_changed(self):
        self.sync()
        self.assertIn(" 0 downloaded", self.sync())
        self.assertEqual(self.articles(), [])
        self.dates["2-oil"] = "2026-11-02"
        self.sync()
        self.assertEqual(self.articles(), ["articles/2-oil.md"])
        self.assertEqual(help_center.load(self.file)["2-oil"]["date"], "2026-11-02")

    def test_an_article_that_disappeared_is_removed(self):
        self.sync()
        del self.english["2-oil"]
        self.assertIn("1 gone", self.sync())
        self.assertEqual(list(help_center.load(self.file)), ["1-lamps"])

    def test_an_article_without_a_date_is_named(self):
        self.english["9-new"] = "New"
        self.assertIn("names no date: 9-new", self.sync())

    def test_any_problem_keeps_the_old_copy(self):
        self.sync()
        before = self.file.read_bytes()
        self.dates = dict.fromkeys(self.dates, "2026-12-01")
        for special in ({"en": (500, "")}, {"en": (200, "<html>new design</html>")}, {"sitemap.xml": (404, "")}, {"sitemap.xml": (200, "")}, {"articles/2-oil.md": (404, "")},
                        {"articles/2-oil.md": (200, "<!DOCTYPE html><p>x")}, {"articles/2-oil.md": (200, b"\xff")}, {"articles/2-oil.md": (302, help_center.SITE.replace("/hc", "/other"))}):  # fmt: skip
            with self.subTest(special):
                self.special = special
                self.assertRaises(Refused, self.sync)
                self.assertEqual(self.file.read_bytes(), before)

    def test_most_articles_gone_means_that_the_site_changed(self):
        self.english |= {f"{number}-more": "More" for number in range(10, 14)}
        self.dates |= dict.fromkeys(self.english, "2026-10-01")
        self.sync()
        self.english = {"1-lamps": "Lamps"}
        self.assertRaisesRegex(Refused, "looks different", self.sync)

    def test_a_page_that_is_too_large(self):
        with mock.patch.object(help_center, "MAX_BYTES", 10):
            self.assertRaisesRegex(Refused, "too large", self.sync)

    def test_without_a_copy_there_is_nothing(self):
        self.assertEqual(help_center.passages(self.file), [])


if __name__ == "__main__":
    unittest.main()
