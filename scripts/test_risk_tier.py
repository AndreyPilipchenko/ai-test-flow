import json
import unittest
from pathlib import Path

from risk_tier import risk_tier

POLICY = Path(__file__).parents[1] / "policy"
MAIN, TESTS = (json.loads((POLICY / name).read_text(encoding="utf-8")) for name in ("risk-tiers.json", "risk-tiers-tests.json"))


class RiskTier(unittest.TestCase):
    def check(self, policy, expected):
        for tier, paths in expected.items():
            for path in paths:
                with self.subTest(path):
                    self.assertEqual(risk_tier(policy, [path])[0], tier)

    def test_this_repository(self):
        self.check(MAIN, {
            "T0": ["README.md", "docs/decisions/0002-m1a-choices.md"],
            "T1": ["findings/F-001/finding.json"],
            "T2": ["src/chatwoot/api.ts", ".claude/skills/root-cause-analysis/SKILL.md", "something/new.bin"],
            "T3": ["policy/README.md", ".github/workflows/pr.yml", ".github/CODEOWNERS", ".claude/settings.json", ".specify/memory/constitution.md",
                   ".specify/scripts/bash/common.sh", "scripts/risk_tier.py", "src/core/redact.ts", "src/core/outcome-reporter.ts", "playwright.config.ts",
                   "package-lock.json", "agent/squid.conf", "approvals/bot.py", "approvals/README.md", "CLAUDE.md", ".gitignore", ".gitmodules"],
        })

    def test_the_test_repository(self):
        self.check(TESTS, {
            "T0": ["README.md"],
            "T1": ["specs/SPEC-001-transcript-privacy/test-cases.md", "tests/transcript.spec.ts", "resources/testData/transcript.json"],
            "T2": ["src/apps/ConversationPage.ts", "new-folder/file.ts"],
            # app.setup.ts decides whether a run counts as blocked. Harness files may be named like harmless ones elsewhere.
            "T3": ["tests/app.setup.ts", "tests/deep/er/app.setup.ts", ".github/workflows/checks.yml", ".harness/project.json", "harness/scripts/cli.mjs",
                   "harness/README.md", "playwright.config.ts", "package-lock.json", "CLAUDE.md", "AGENTS.md", ".gitignore"],
        })

    def test_the_highest_tier_wins_whatever_the_order(self):
        self.assertEqual(risk_tier(MAIN, ["README.md", "policy/x.json", "src/a.ts"])[0], "T3")
        self.assertEqual(risk_tier(MAIN, ["src/a.ts", "README.md"]), ("T2", [("src/a.ts", "T2"), ("README.md", "T0")]))

    def test_a_pattern_covers_the_whole_path(self):
        policy = {"default": "T2", "rules": [{"tier": "T0", "paths": ["*.md", "docs/**"]}]}
        self.check(policy, {"T0": ["a.md", "docs/a/b"], "T2": ["a/b.md", "a.md.sh", "docs", "x/docs/a", "a.md\n", "docs/.hidden"]})

    def test_no_changed_files_is_an_error_not_a_low_tier(self):
        with self.assertRaisesRegex(ValueError, "No changed files"):
            risk_tier(MAIN, [])

    def test_an_unsupported_pattern_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "not supported"):
            risk_tier({"default": "T2", "rules": [{"tier": "T3", "paths": ["{a,b}/x"]}]}, ["a/x"])


if __name__ == "__main__":
    unittest.main()
