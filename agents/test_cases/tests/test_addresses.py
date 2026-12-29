import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_cases import addresses
from test_cases.tests.samples import ADDRESSES

ROUTES = """E, [2026-12-29] ERROR -- : Failed to configure AI Agents SDK
                 letters GET    /api/v1/accounts/:account_id/letters/:id(.:format)      api/v1/letters#show {format: "json"}
                         DELETE /api/v1/accounts/:account_id/letters/:id(.:format)      api/v1/letters#destroy
"""


class AddressesTest(unittest.TestCase):
    def wrong(self, text):
        return addresses.unknown([text], ADDRESSES)

    def test_known_addresses_with_any_placeholder(self):
        for text in ("Send `GET /api/v1/accounts/<account A>/letters/<ID of the letter>`.", "GET http://localhost:3000/api/v1/accounts/1/letters/2?page=1,", "Open /api/v1/accounts/{account_id}/letters/:id",
                     "`DELETE` `/api/v1/accounts/1/letters/2.json`", "Open /app/accounts/1/letters/2", "No address"):  # fmt: skip
            self.assertEqual(self.wrong(text), [], text)

    def test_a_made_up_address_or_method(self):
        for text, named in (("GET /api/v1/accounts/1/envelopes/2", "/envelopes/"), ("`POST /api/v1/accounts/1/letters/2`", "POST"), ("/api/v1/accounts/1/letters", "/letters"), ("/api/v1/accounts/1/letters/2/pages", "/pages")):
            found = self.wrong(text)
            self.assertEqual(len(found), 1, text)
            self.assertIn(named, found[0])

    def test_reads_the_list_of_the_application(self):
        self.assertEqual(addresses.parse(ROUTES), ADDRESSES)

    def test_the_image_is_asked_once_and_without_network(self):
        done = subprocess.CompletedProcess([], 0, ROUTES, "")
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(addresses.subprocess, "run", return_value=done) as run:
            for _ in range(2):
                self.assertEqual(addresses.load(Path(folder)), ADDRESSES)
            self.assertEqual(run.call_count, 1)
            command = run.call_args.args[0]
        self.assertEqual(command[command.index("--network") + 1], "none")
        self.assertRegex(" ".join(command), rf"chatwoot/chatwoot:{addresses.VERSION}-ce@sha256:[0-9a-f]{{64}}")

    def test_an_image_that_gives_no_list(self):
        for done in (subprocess.CompletedProcess([], 1, "", "no such image"), subprocess.CompletedProcess([], 0, "nothing", "")):
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(addresses.subprocess, "run", return_value=done):
                with self.assertRaisesRegex(addresses.Refused, "API addresses"):
                    addresses.load(Path(folder))
                self.assertEqual(list(Path(folder).iterdir()), [])
