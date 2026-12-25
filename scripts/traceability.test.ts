import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { after, test } from 'node:test';
import { caseStatus, checkTraceability } from './traceability.ts';

const spec = '# SPEC-001: Transcript privacy\n\n- **AC-1:** First rule\n- **AC-2:** Second rule\n';
const cases = `# Test cases

| **1. CASE DETAILS** |  |  |  |  |
|---|---|---|---|---|
| **ID** | **Title** | **Coverage reference** | **Test type** | **Scenario type** |
| TC-001 | Address is private | AC-1, AC-2 | Functional | Negative |
`;
const finding = { id: 'F-001', spec: 'SPEC-001', case: 'TC-001', criteria: ['AC-1'], status: 'closed' };
const receipt = (action: string) => ({ finding: 'F-001', action, result: 'written', workItem: 7 });
const good: Record<string, string> = {
  'ai-test-flow-tests/specs/SPEC-001-transcript-privacy/spec.md': spec,
  'ai-test-flow-tests/specs/SPEC-001-transcript-privacy/test-cases.md': cases,
  'ai-test-flow-tests/package.json': '{}',
  'ai-test-flow-tests/tests/a.spec.ts': "test('x', { tag: '@TC-001' }, () => {});",
  'findings/F-001/finding.json': JSON.stringify(finding),
  'findings/F-001/receipts/file.json': JSON.stringify(receipt('file')),
  'findings/F-001/receipts/close.json': JSON.stringify(receipt('close')),
};
const outcomes = { version: 'v1', startedAt: '', errors: [], tests: [{ id: 'TC-001', title: 'x', outcome: 'passed' as const, startedAt: null, diagnostics: null, durationMs: 1, errors: [], attachments: [] }] };

const roots: string[] = [];
after(() => roots.forEach((root) => rmSync(root, { recursive: true, force: true })));

function project(changes: Record<string, string | null> = {}): string {
  const root = mkdtempSync(join(tmpdir(), 'trace-'));
  roots.push(root);
  for (const [path, text] of Object.entries({ ...good, ...changes })) {
    if (text === null) continue;
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), text);
  }
  return root;
}
const check = (changes = {}, results = outcomes) => checkTraceability(project(changes), results);
const s = 'ai-test-flow-tests/specs/SPEC-001-transcript-privacy/spec.md';
const c = 'ai-test-flow-tests/specs/SPEC-001-transcript-privacy/test-cases.md';
const f = 'findings/F-001/finding.json';

test('a complete chain has no problems', () => assert.deepEqual(check(), []));
test('Windows line endings are accepted', () =>
  assert.deepEqual(check({ [s]: spec.replaceAll('\n', '\r\n'), [c]: cases.replaceAll('\n', '\r\n') }), []));

for (const [name, changes, expected] of [
  ['spec heading does not match its folder', { [s]: spec.replace('SPEC-001', 'SPEC-002') }, /heading/],
  ['spec has no criteria', { [s]: '# SPEC-001: Empty\n' }, /no acceptance criteria/],
  ['criterion defined twice', { [s]: `${spec}- **AC-1:** Again\n` }, /AC-1 .*twice/],
  ['test-cases.md is missing', { [c]: null }, /test-cases\.md is missing/],
  ['criterion has no case', { [c]: cases.replace('AC-1, AC-2', 'AC-1') }, /AC-2 has no test case/],
  ['case covers an unknown criterion', { [c]: cases.replace('AC-2', 'AC-9') }, /unknown AC-9/],
  ['case covers nothing', { [c]: cases.replace('AC-1, AC-2', '') }, /TC-001 covers no criterion/],
  ['test repository was not downloaded', { 'ai-test-flow-tests/package.json': null }, /ai-test-flow-tests is empty/],
  ['test repository has no specs', { [s]: null, [c]: null }, /ai-test-flow-tests has no specs/],
  ['test has an unknown case', { 'ai-test-flow-tests/tests/b.spec.ts': "tag: '@TC-009'" }, /unknown case TC-009/],
  ['test has no case', { 'ai-test-flow-tests/tests/b.spec.ts': "test('x', () => {});" }, /b\.spec\.ts has no case tag/],
  ['test file names two cases', { [c]: `${cases}| TC-002 | Other | AC-1 | x |\n`, 'ai-test-flow-tests/tests/a.spec.ts': "tag: '@TC-001'\ntag: '@TC-002'" }, /a\.spec\.ts names more than one case/],
  ['finding names an unknown case', { [f]: JSON.stringify({ ...finding, case: 'TC-009' }) }, /unknown case TC-009/],
  ['finding names the wrong spec', { [f]: JSON.stringify({ ...finding, spec: 'SPEC-009' }) }, /SPEC-009/],
  ['finding names an uncovered criterion', { [f]: JSON.stringify({ ...finding, criteria: ['AC-9'] }) }, /AC-9/],
  ['finding names no criterion', { [f]: JSON.stringify({ ...finding, criteria: [] }) }, /no criterion/],
  ['finding is not JSON', { [f]: '{' }, /not valid JSON/],
  ['finding has an unknown status', { [f]: JSON.stringify({ ...finding, status: 'done' }) }, /status/],
  ['closed finding has no close receipt', { 'findings/F-001/receipts/close.json': null }, /close receipt/],
  ['filed finding has no file receipt', { 'findings/F-001/receipts/file.json': null }, /file receipt/],
  ['receipts name different bugs', { 'findings/F-001/receipts/close.json': JSON.stringify({ ...receipt('close'), workItem: 8 }) }, /different work items/],
  ['an uncertain write counts as filed', { 'findings/F-001/receipts/file.json': JSON.stringify({ ...receipt('file'), result: 'uncertain' }) }, /file receipt/],
] as [string, Record<string, string | null>, RegExp][]) {
  test(`reports: ${name}`, () => {
    const problems = check(changes);
    assert.ok(problems.some((problem) => expected.test(problem)), JSON.stringify(problems));
  });
}

test('reports an automated case without a result', () => {
  assert.match(check({}, { ...outcomes, tests: [] }).join(), /TC-001 has no result/);
});

const noTest = { 'ai-test-flow-tests/tests/a.spec.ts': null };
const other = { 'ai-test-flow-tests/specs/SPEC-002-other/spec.md': '# SPEC-002: Other\n\n- **AC-1:** Rule\n', 'ai-test-flow-tests/specs/SPEC-002-other/test-cases.md': '| TC-002 | Other | AC-1 | x |\n' };
const noCase = Object.fromEntries([s, c, ...Object.keys(good).filter((path) => path.startsWith('findings/'))].map((path) => [path, null]));

test('the status is calculated, and old status lines are ignored', () => {
  const lines = { [c]: `${cases}\n- **Automated:** none\n- **Planned:** TC-001\n` };
  assert.deepEqual([...caseStatus(project(lines))], [['TC-001', 'automated']]);
  assert.deepEqual([...caseStatus(project(noTest))], [['TC-001', 'planned']]);
});

test('several tests of one case may share a file', () =>
  assert.deepEqual(check({ 'ai-test-flow-tests/tests/a.spec.ts': "tag: '@TC-001'\ntag: '@TC-001'" }), []));

test('a planned case alone is not a problem', () => assert.deepEqual(check(noTest, { ...outcomes, tests: [] }), []));

test('a case that lost its test is a problem, unless the case is gone too', () => {
  const base = project();
  assert.deepEqual(checkTraceability(project(), undefined, base), []);
  assert.deepEqual(checkTraceability(project(noTest), undefined, base), ['TC-001 has lost its only test']);
  assert.deepEqual(checkTraceability(project({ ...noTest, ...noCase, ...other }), undefined, base), []);
  // A finding still needs the case it names.
  assert.match(checkTraceability(project({ ...noTest, [s]: null, [c]: null, ...other }), undefined, base).join(), /finding\.json names unknown case TC-001/);
  assert.deepEqual(checkTraceability(project(), undefined, project(noTest)), []);
});

test('a base without its test repository is a problem, not an empty comparison', () => {
  const base = project({ 'ai-test-flow-tests/package.json': null });
  assert.match(checkTraceability(project(), undefined, base).join(), /base.*ai-test-flow-tests is empty/);
});
