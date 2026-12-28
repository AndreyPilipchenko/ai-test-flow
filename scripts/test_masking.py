import tempfile
import unittest
from pathlib import Path

from masking import Masking

SECRET = "Planted-Secret-12345"


class MaskingTest(unittest.TestCase):
    masking = Masking({"APP_PASSWORD": SECRET})

    def test_uses_the_rules_of_the_reporter(self):
        texts = [f"größer {SECRET}\r\n", "access-token: abc123", "plain"]
        self.assertEqual(self.masking.redact(texts), ["größer [REDACTED]\r\n", "access-token: [REDACTED]", "plain"])
        self.assertEqual(self.masking.contains_secret([f"{SECRET[:9]}\n{SECRET[9:]}", "plain"]), [True, False])
        self.assertEqual(self.masking.secret_names(["Cookie", "note"]), [True, False])

    def test_reads_the_secrets_of_an_env_file(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / ".env"
            file.write_text(f"APP_PASSWORD={SECRET}\n")
            self.assertEqual(Masking({}, file).redact([SECRET]), ["[REDACTED]"])

    def test_stops_instead_of_returning_unmasked_text(self):
        for masking in (Masking({}, Path("does-not-exist.env")), Masking({"APP_PASSWORD": "short"})):
            with self.assertRaisesRegex(RuntimeError, "masking"):
                masking.redact(["text"])


if __name__ == "__main__":
    unittest.main()
