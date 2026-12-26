import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { riskTier } from './risk-tier.ts';

const policy = JSON.parse(readFileSync(new URL('../policy/risk-tiers.json', import.meta.url), 'utf8'));
const tierOf = (...paths: string[]) => riskTier(policy, paths).tier;

for (const [path, tier] of [
  ['README.md', 'T0'],
  ['docs/decisions/0002-m1a-choices.md', 'T0'],
  ['findings/F-001/finding.json', 'T1'],
  ['src/chatwoot/api.ts', 'T2'],
  ['.claude/skills/root-cause-analysis/SKILL.md', 'T2'],
  ['something/new.bin', 'T2'],
  ['policy/README.md', 'T3'],
  ['.github/workflows/pr.yml', 'T3'],
  ['.github/CODEOWNERS', 'T3'],
  ['.claude/settings.json', 'T3'],
  ['.specify/memory/constitution.md', 'T3'],
  ['.specify/scripts/bash/common.sh', 'T3'],
  ['scripts/risk-tier.ts', 'T3'],
  ['src/core/redact.ts', 'T3'],
  ['src/core/outcome-reporter.ts', 'T3'],
  ['playwright.config.ts', 'T3'],
  ['package-lock.json', 'T3'],
  ['agent/squid.conf', 'T3'],
  ['approvals/bot.py', 'T3'],
  ['approvals/README.md', 'T3'],
  ['CLAUDE.md', 'T3'],
  ['.gitignore', 'T3'],
  ['.gitmodules', 'T3'],
] as const) {
  test(`${path} is ${tier}`, () => assert.equal(tierOf(path), tier));
}

test('the highest tier wins, whatever the order', () => {
  assert.equal(tierOf('README.md', 'policy/x.json', 'src/a.ts'), 'T3');
  assert.equal(tierOf('src/a.ts', 'README.md'), 'T2');
});

test('no changed files is an error, not a low tier', () => {
  assert.throws(() => riskTier(policy, []), /No changed files/);
});

const testsPolicy = JSON.parse(readFileSync(new URL('../policy/risk-tiers-tests.json', import.meta.url), 'utf8'));
for (const [path, tier] of [
  ['README.md', 'T0'],
  ['specs/SPEC-001-transcript-privacy/test-cases.md', 'T1'],
  ['tests/transcript.spec.ts', 'T1'],
  ['resources/testData/transcript.json', 'T1'],
  ['src/apps/ConversationPage.ts', 'T2'],
  ['new-folder/file.ts', 'T2'],
  // It decides whether a run counts as blocked.
  ['tests/app.setup.ts', 'T3'],
  ['.github/workflows/checks.yml', 'T3'],
  ['.harness/project.json', 'T3'],
  ['harness/scripts/cli.mjs', 'T3'],
  // Harness files named like harmless ones elsewhere.
  ['harness/README.md', 'T3'],
  ['playwright.config.ts', 'T3'],
  ['package-lock.json', 'T3'],
  ['CLAUDE.md', 'T3'],
  ['AGENTS.md', 'T3'],
  ['.gitignore', 'T3'],
] as const) {
  test(`test repository: ${path} is ${tier}`, () => assert.equal(riskTier(testsPolicy, [path]).tier, tier));
}
