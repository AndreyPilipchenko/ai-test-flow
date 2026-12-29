import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import settings
from settings import Wrong, load

SAMPLE = Path(__file__).with_name("config.toml")
GOOD = SAMPLE.read_text(encoding="utf-8")
CLAUDE = '"claude-code"        # the Claude sign-in, or the name of an entry [providers.<name>]\nmodel = "claude-opus-5-6"'


class SettingsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "config.toml"

    def load(self, text: str, agent: str = "root-cause"):
        self.file.write_text(text, encoding="utf-8")
        return load(agent, self.file)

    def changed(self, old: str, new: str) -> str:
        self.assertIn(old, GOOD)
        # The first agent in the file is root-cause.
        return GOOD.replace(old, new, 1)

    def other(self) -> str:
        """The root cause agent with a provider that needs a key."""
        return self.changed(CLAUDE, '"openai"\nmodel = "gpt-6.2-sol"')

    def refused(self, text: str, *named: str) -> str:
        with self.assertRaises(Wrong) as caught:
            self.load(text)
        for name in named:
            self.assertIn(name, str(caught.exception))
        return str(caught.exception)

    def test_the_committed_file_is_valid(self):
        for agent in settings.AGENTS:
            load(agent)

    def test_reads_every_value(self):
        config = load("root-cause", SAMPLE)
        self.assertEqual((config.provider, config.model, config.thinking), ("claude-code", "claude-opus-5-6", "default"))
        self.assertEqual((config.rounds, config.minutes, config.usd_per_analysis, config.usd_per_run), (3, 15, 2.0, 6.0))
        self.assertEqual((config.failures_without_question, config.new_versions), (3, 3))
        self.assertEqual((config.price, config.connection, config.cost_from), (None, None, "reported"))

    def test_reads_the_values_of_the_requirement_review(self):
        config = load("requirement-review", SAMPLE)
        self.assertEqual((config.rounds, config.minutes, config.usd_per_step, config.passages), (3, 5, 1.0, 40))
        self.refused(self.changed("usd_per_step = 1.0", "usd_per_step = 0"), "[requirement-review]", "usd_per_step")

    def test_the_test_case_agent_runs_only_with_claude_code(self):
        config = load("test-cases", SAMPLE)
        self.assertEqual((config.rounds, config.minutes, config.usd_per_draft, config.passages), (3, 15, 4.0, 40))
        self.assertEqual((config.minutes_per_change, config.usd_per_change), (5, 1.5))
        head, section = SAMPLE.read_text(encoding="utf-8").split("[test-cases]")
        other = section.replace('"claude-code"', '"openai"', 1).replace('"claude-opus-5-6"', '"gpt-6.2-sol"', 1)
        self.refused(f"{head}[test-cases]{other}", "[test-cases]", "claude-code")

    def test_reads_the_values_of_the_knowledge_base(self):
        config = load("knowledge", SAMPLE)
        self.assertEqual((config.rounds, config.minutes, config.usd_per_question, config.usd_per_day, config.passages), (2, 2, 0.5, 3.0, 30))
        self.refused(self.changed("passages = 30", "passages = 0"), "[knowledge]", "passages")

    def test_a_change_for_one_agent_changes_no_other(self):
        text = self.changed('model = "claude-opus-5-6"\nthinking = "default"', 'model = "claude-sonnet-5-6"\nthinking = "high"')
        self.assertEqual((self.load(text).model, self.load(text).thinking), ("claude-sonnet-5-6", "high"))
        other = self.load(text, "test-writing")
        self.assertEqual((other.model, other.thinking), ("claude-opus-5-6", "default"))

    def test_every_agent_needs_its_own_complete_section(self):
        before, writing = GOOD.split("[test-writing]\n")
        self.refused(before, "[test-writing]", "provider")
        for line in writing.splitlines()[:3]:
            with self.subTest(line):
                self.refused(GOOD.replace(f"[test-writing]\n{writing}", f"[test-writing]\n{writing.replace(line, '', 1)}"), "[test-writing]", line.split()[0])
        # A limit that would do nothing.
        self.refused(GOOD.replace("[test-writing]", "[test-writing]\nrounds = 3"), "[test-writing]", "rounds")
        self.refused(f"{GOOD}\n[shared]\nrounds = 3\n", "shared")

    def test_a_model_with_a_price(self):
        config = self.load(self.other())
        self.assertEqual((config.price.input, config.price.output, config.cost_from), (2.0, 10.0, "calculated"))
        self.assertEqual((config.connection.site, config.connection.env, config.connection.options["store"]), ("api.openai.com", "OPENAI_API_KEY", False))
        # The provider checks its words itself.
        self.assertEqual(self.load(self.other().replace('thinking = "default"', 'thinking = "minimal"', 1)).thinking, "minimal")

    def test_a_provider_that_the_program_does_not_know(self):
        entry = '\n[providers.some_new_one]\nsite = "api.some-new.example"\nenv = "SOME_NEW_API_KEY"\n'
        config = self.load(self.other().replace('"openai"', '"some_new_one"', 1) + entry)
        self.assertEqual((config.provider, config.connection), ("some_new_one", settings.Provider("api.some-new.example", "SOME_NEW_API_KEY", {})))

    def test_a_wrong_entry_of_a_provider(self):
        for old, new, named in (
            ('site = "api.openai.com"', 'site = ".openai.com"', "site"), ('site = "api.openai.com"', 'site = "*.openai.com"', "site"),
            ('site = "api.openai.com"', 'site = "https://api.openai.com"', "site"), ('site = "api.openai.com"', 'site = "a.example b.example"', "site"),
            ('site = "api.openai.com"', 'site = "a.example\\nb.example"', "site"), ('site = "api.openai.com"', 'site = "10.0.0.1"', "site"),
            ('site = "api.openai.com"', "", "site"), ('env = "OPENAI_API_KEY"', "", "env"),
            ('env = "OPENAI_API_KEY"', 'env = "SLACK_BOT_TOKEN"', "env"), ('env = "OPENAI_API_KEY"', 'env = "openai_api_key"', "env"),
            ("store = false", "tools = []", "options"), ("store = false", 'base_url = "https://x.example"', "options"), ("store = false", "max_retries = 5", "options"),
            ("store = false", 'api_key = "planted-4711"', "options"), ("store = false", "model_kwargs = { tools = [] }", "options"),
            ("store = false", 'max_output_tokens = 5', "options"), ("store = false", 'reasoning_effort = "low"', "options"),
            ("options = {", "option = {", "option"), ("[providers.openai]", "[providers.claude-code]", "claude-code"),
        ):  # fmt: skip
            with self.subTest(new):
                self.assertNotIn("planted", self.refused(self.changed(old, new), "providers", named))
        self.refused(self.changed("[providers.openai]", "[providers]\nopenai = 3\n[other]"), "other")
        self.refused("providers = 3\n" + GOOD.split("[providers.openai]")[0], "providers")

    # The ten mistakes of SC-003.

    def test_a_missing_file(self):
        with self.assertRaisesRegex(Wrong, "missing"):
            load("root-cause", self.file)

    def test_not_toml(self):
        self.refused("[root-cause", "not valid TOML")

    def test_an_unknown_section(self):
        self.refused(f"{GOOD}\n[root_cause]\nrounds = 2\n", "root_cause")

    def test_an_unknown_field(self):
        self.refused(self.changed("rounds = 3", "rounds = 3\nround = 2"), "[root-cause]", "round")

    def test_a_missing_field(self):
        for field in ("provider", "model", "thinking", "rounds", "minutes", "usd_per_analysis", "usd_per_run", "failures_without_question", "new_versions"):
            with self.subTest(field):
                lines = [line for line in GOOD.splitlines() if not line.startswith(f"{field} =")]
                self.refused("\n".join(lines), "[root-cause]", field)

    def test_a_wrong_type(self):
        for old, new in (("rounds = 3", 'rounds = "3"'), ("rounds = 3", "rounds = true"), ("rounds = 3", "rounds = 2.5"),
                         ("minutes = 15", "minutes = true"), ('model = "claude-opus-5-6"', "model = 5"), ("usd_per_run = 6.0", 'usd_per_run = "6"')):  # fmt: skip
            with self.subTest(new):
                self.refused(self.changed(old, new), "[root-cause]", new.split()[0])

    def test_a_limit_that_is_no_limit(self):
        for field, value in (("rounds = 3", 0), ("minutes = 15", 0), ("usd_per_analysis = 2.0", -1), ("usd_per_run = 6.0", "inf"),
                             ("usd_per_run = 6.0", "nan"), ("failures_without_question = 3", 0), ("new_versions = 3", -3)):  # fmt: skip
            with self.subTest(field, value=value):
                name = field.split()[0]
                self.refused(self.changed(field, f"{name} = {value}"), "[root-cause]", name)

    def test_an_unknown_provider(self):
        self.refused(self.changed('"claude-code"', '"opnai"'), "provider", "claude-code, openai")

    def test_an_unknown_thinking_level(self):
        self.refused(self.changed('"default"  ', '"huge"  '), "thinking", "xhigh")

    def test_a_model_without_a_price(self):
        self.refused(self.changed(CLAUDE, '"openai"\nmodel = "gpt-9"'), "gpt-9", "prices")

    # More rules

    def test_a_claude_model_that_would_silently_think_less(self):
        # Claude Code replaces a level that the model does not know, without a message.
        for model in ("claude-opus-4-6", "claude-haiku-4-5", "claude-sonnet-4-6"):
            with self.subTest(model):
                self.refused(self.changed('claude-opus-5-6"\nthinking = "default"', f'{model}"\nthinking = "xhigh"'), "thinking", model)
        for model in ("claude-opus-5-6", "claude-opus-4-7", "claude-sonnet-5", "claude-haiku-5-5", "claude-fable-5-2"):
            with self.subTest(model):
                self.assertEqual(self.load(self.changed('claude-opus-5-6"\nthinking = "default"', f'{model}"\nthinking = "xhigh"')).thinking, "xhigh")

    def test_a_model_name_that_could_be_an_option(self):
        for name in ("", "--tools", "two words"):
            with self.subTest(name):
                self.refused(self.changed('model = "claude-opus-5-6"', f'model = "{name}"'), "model")

    def test_a_wrong_price(self):
        for old, new in (("input = 2.0", "input = 0"), ("output = 10.0", ""), ("most_output = 128000", "most_output = 1.5"), ("input = 2.0", "input = 2.0\ncached = 1")):
            with self.subTest(new):
                self.refused(self.changed(f"\n{old}", f"\n{new}"), "gpt-6.2-sol")

    def test_the_values_of_every_agent_are_checked(self):
        before, writing = GOOD.split("[test-writing]\n")
        self.refused(f"{before}[test-writing]\n{writing.replace('default', 'huge')}", "[test-writing]", "thinking")

    def test_the_check_for_secrets_accepts_the_committed_file(self):
        # A copy of it lies next to the evidence.
        with tempfile.TemporaryDirectory() as folder:
            shutil.copyfile(settings.FILE, Path(folder) / "config.toml")
            script = settings.FILE.parents[1] / "scripts" / "check-evidence.ts"
            done = subprocess.run(["node", str(script), folder], env={**os.environ, "APP_PASSWORD": "planted-Value-4711"}, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)

    def test_never_shows_what_could_be_a_key(self):
        for text in (self.changed("rounds = 3", 'rounds = 3\napi_key = "planted-4711"'), self.changed('"claude-code"', '"planted-4711"'), f'{GOOD}\nkey = planted-4711\n'):
            with self.subTest(text[-30:]):
                self.assertNotIn("planted", self.refused(text))


if __name__ == "__main__":
    unittest.main()
