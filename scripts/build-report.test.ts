import assert from 'node:assert/strict';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { buildReport, findSecret, generate, removeAnalytics } from './build-report.ts';

const root = mkdtempSync(join(tmpdir(), 'report-'));
after(() => rmSync(root, { recursive: true, force: true }));
const secret = 'Planted/Secret+12345';
const title = 'Address is private';
let count = 0;

const step = (name: string, more = {}) => ({ name, status: 'passed', stage: 'finished', steps: [], attachments: [], parameters: [], start: 1, stop: 2, ...more });
const result = {
  ...step(title),
  uuid: '7eef9012-97c7-4804-8e0d-9f84dc74fa11',
  historyId: 'a',
  testCaseId: 'a',
  fullName: 'a.spec.ts',
  status: 'failed',
  statusDetails: { message: `Expected: "support"\nReceived: "agent.a.private" ${secret}`, trace: `at login(${secret})` },
  labels: [{ name: 'tag', value: 'TC-001' }],
  parameters: [{ name: 'access-token', value: 'session-value-1' }, { name: 'note', value: secret }],
  steps: [step(`Sign in with ${secret}`, { steps: [step('Fill "typed-value-1"')] })],
  attachments: [
    { name: 'transcript', type: 'text/plain', source: '1-attachment.txt' },
    { name: 'headers', type: 'application/json', source: '2-attachment.json' },
  ],
};
const files = {
  '1-result.json': JSON.stringify(result),
  '1-attachment.txt': `mail for ${secret}\nencoded ${Buffer.from(`user:${secret}`).toString('base64')}\nFrom: agent.a.private@staff.example.test`,
  '2-attachment.json': JSON.stringify({ headers: [{ name: 'Cookie', value: 'session-value-2' }], password: 'session-value-3' }),
};
const outcomes = { version: 'v1', startedAt: '', errors: [], tests: [{ id: 'TC-001', title, outcome: 'failed' }] };

function setup(raw: Record<string, string | Buffer> = files, recorded: object = outcomes) {
  const folder = join(root, String(count++));
  mkdirSync(join(folder, 'raw'), { recursive: true });
  for (const [name, text] of Object.entries(raw)) writeFileSync(join(folder, 'raw', name), text);
  writeFileSync(join(folder, 'outcomes.json'), JSON.stringify(recorded));
  return [join(folder, 'raw'), join(folder, 'outcomes.json'), join(folder, 'report')] as const;
}
const decoded = (html: string) => [...html.matchAll(/d\("[^"]+","([^"]+)"\)/g)].map((match) => Buffer.from(match[1]!, 'base64').toString()).join('\n');

test('builds one readable file without secrets or analytics, and deletes the raw data', () => {
  const [raw, recorded, report] = setup();
  buildReport(raw, recorded, report, [secret]);
  const html = readFileSync(join(report, 'index.html'), 'utf8');
  const text = decoded(html);
  assert.equal(findSecret(html, [secret]), false);
  for (const hidden of [secret, 'session-value', 'typed-value']) assert.ok(!text.includes(hidden), hidden);
  for (const kept of ['TC-001', title, 'support', 'agent.a.private', 'agent.a.private@staff.example.test', 'Sign in with [REDACTED]']) {
    assert.ok(text.includes(kept), kept);
  }
  assert.ok(!html.includes('googletagmanager'));
  assert.equal(existsSync(raw), false);
});

test('the same search finds the secret in a report built from unmasked data', () => {
  const [raw, , report] = setup();
  const html = generate(raw, report, 'unmasked');
  assert.equal(html.includes(secret), false, 'a plain search misses it');
  assert.equal(findSecret(html, [secret]), true);
});

const wrapped = `${secret.slice(0, 9)}\n${secret.slice(9)}`;
const withTests = (...tests: object[]) => ({ ...outcomes, tests });
for (const [name, raw, recorded, reason] of [
  ['no raw results', {}, outcomes, /No raw results/],
  ['a file that is not text', { ...files, '3-attachment.zip': Buffer.from([80, 75, 3, 4, 0, 255]) }, outcomes, /3-attachment\.zip is not text/],
  ['a file with broken text', { ...files, '3-attachment.txt': Buffer.from([65, 255, 254]) }, outcomes, /3-attachment\.txt is not text/],
  ['a result that is not valid JSON', { ...files, '1-result.json': '{' }, outcomes, /1-result\.json is not valid/],
  ['a secret that masking cannot remove', { ...files, '1-attachment.txt': wrapped }, outcomes, /1-attachment\.txt still contains/],
  ['another result than recorded', files, withTests({ id: 'TC-001', title, outcome: 'passed' }), /differ/],
  ['another case than recorded', files, withTests({ id: 'TC-002', title, outcome: 'failed' }), /differ/],
  ['a recorded test that is missing', files, withTests(...outcomes.tests, { id: 'TC-002', title: 'Other', outcome: 'passed' }), /differ/],
  ['a test that ran twice', { ...files, '2-result.json': JSON.stringify({ ...result, status: 'passed' }) }, outcomes, /differ/],
] as [string, Record<string, string | Buffer>, object, RegExp][]) {
  test(`refuses ${name}, leaves nothing and does not print the secret`, () => {
    const [rawFolder, recordedFile, report] = setup(raw, recorded);
    assert.throws(
      () => buildReport(rawFolder, recordedFile, report, [secret]),
      (error: Error) => reason.test(error.message) && !error.message.includes(secret.slice(0, 9)),
    );
    assert.equal(existsSync(report), false);
    assert.equal(existsSync(rawFolder), false);
  });
}

test('searches inside encoded blocks, also for a line-wrapped secret', () => {
  assert.equal(findSecret(`d("a","${Buffer.from(`text ${wrapped} text`).toString('base64')}")`, [secret]), true);
  assert.equal(findSecret(`d("a","${Buffer.from('text without it, long enough').toString('base64')}")`, [secret]), false);
});

test('deletes the raw data even if the outcomes are missing', () => {
  const [raw, , report] = setup();
  assert.throws(() => buildReport(raw, join(root, 'none.json'), report, [secret]));
  assert.equal(existsSync(raw), false);
});

test('refuses a report without exactly one analytics block', () => {
  const block = `<script async src="https://www.googletagmanager.com/gtag/js?id=G-1"></script>\n<script>\n gtag('config', 'G-1');\n</script>`;
  assert.equal(removeAnalytics(`<a>${block}<b>`), '<a><b>');
  for (const html of ['<a><b>', block + block]) assert.throws(() => removeAnalytics(html), /analytics/);
});

test('a skipped or failed result agrees with blocked, a passed one does not', () => {
  const at = (status: string) => () => {
    const [raw, recorded, report] = setup({ ...files, '1-result.json': JSON.stringify({ ...result, status }) }, withTests({ id: 'TC-001', title, outcome: 'blocked' }));
    buildReport(raw, recorded, report, [secret]);
  };
  assert.throws(at('passed'), /differ/);
  assert.doesNotThrow(at('skipped'));
});
