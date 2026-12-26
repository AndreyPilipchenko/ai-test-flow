import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, beforeEach, test } from 'node:test';
import { checkFinding } from './check-finding.ts';

const folder = mkdtempSync(join(tmpdir(), 'finding-'));
after(() => rmSync(folder, { recursive: true, force: true }));
mkdirSync(join(folder, 'evidence'));
writeFileSync(join(folder, 'secret.txt'), 'outside the evidence folder');
writeFileSync(join(folder, 'evidence', 'app.log'), 'line one\nFrom: agent.private@example.test\n');
const healthy = { healthy: true, status: 200 };
const outcome = (value: string, diagnostics: object | null = healthy) =>
  writeFileSync(join(folder, 'evidence', 'outcomes.json'), JSON.stringify({ version: 'v1', tests: [{ id: 'TC-001', outcome: value, diagnostics }] }));

const cite = { file: 'app.log', quote: 'From: agent.private@example.test' };
const cause = {
  route: 'product-defect',
  confidence: 'confirmed',
  summary: 'The template prints the sign-in address',
  evidence: [{ ...cite, supports: true }],
  proof: { check: 'Same test on the fixed version', evidence: [cite] },
};
const ai = { model: 'm', durationSeconds: 1, costUsd: 0.1, result: 'passed' };
const bug = (text: string) => writeFileSync(join(folder, 'bug.md'), text);
const check = (change: object = {}, causes: object[] = [{ ...cause, ...change }], fields: object = {}) =>
  checkFinding(folder, { id: 'F-001', case: 'TC-001', affectedVersion: 'v1', causes, ai, ...fields }).join('\n');
const task = (text: string) => writeFileSync(join(folder, 'task.md'), text);
beforeEach(() => {
  bug('# Title\n\nThe probable cause is known.\n');
  rmSync(join(folder, 'task.md'), { force: true });
});
const unknown = { route: 'unknown', confidence: 'probable', proof: undefined };

test('accepts a proven cause with real quotes', () => {
  outcome('failed');
  assert.equal(check(), '');
});

test('accepts an unknown cause without proof', () => {
  rmSync(join(folder, 'bug.md'));
  task('# Title\n\nText\n');
  assert.equal(check(unknown), '');
  // A possible defect behind it changes nothing.
  outcome('failed');
  assert.equal(check({}, [{ ...cause, ...unknown }, { ...cause, confidence: 'probable', proof: undefined }]), '');
});

for (const [name, change, expected] of [
  ['confirmed without proof', { proof: undefined }, /needs a proving check/],
  ['confirmed with an empty proof', { proof: { check: 'x', evidence: [] } }, /needs a proving check/],
  ['made-up quote', { evidence: [{ file: 'app.log', quote: 'From: someone.else@example.test', supports: true }] }, /quote not found/],
  ['made-up quote in the proof', { proof: { check: 'x', evidence: [{ file: 'app.log', quote: 'not in the log' }] } }, /quote not found/],
  ['quote too short to mean anything', { evidence: [{ file: 'app.log', quote: 'line', supports: true }] }, /too short/],
  ['missing file', { evidence: [{ file: 'none.log', quote: 'From: agent.private', supports: true }] }, /none\.log/],
  ['file outside the evidence folder', { evidence: [{ file: '../secret.txt', quote: 'outside the evidence', supports: true }] }, /outside/],
  ['no evidence', { evidence: [] }, /no supporting evidence/],
  ['only contrary evidence', { evidence: [{ ...cite, supports: false }] }, /no supporting evidence/],
  ['unknown route', { route: 'gremlins' }, /route/],
  ['flaky, which says what was seen but not why', { route: 'flaky' }, /route/],
  ['invented confidence', { confidence: 'certain' }, /confidence/],
  ['confirmed unknown', { route: 'unknown' }, /unknown cause cannot be confirmed/],
] as [string, object, RegExp][]) {
  test(`rejects: ${name}`, () => {
    outcome('failed');
    assert.match(check(change), expected);
  });
}

const unproven = { confidence: 'probable', proof: undefined };

test('accepts a probable product defect after a failed assertion on a healthy app', () => {
  outcome('failed');
  assert.equal(check(unproven), '');
});

for (const [name, value, diagnostics] of [
  ['a timeout', 'timeout', healthy],
  ['an error', 'error', healthy],
  ['a failed assertion while the app was unhealthy', 'failed', { healthy: false, status: 200 }],
  ['a failed assertion without diagnostics', 'failed', null],
] as [string, string, object | null][]) {
  test(`${name} is a product defect only with a proving check`, () => {
    outcome(value, diagnostics);
    assert.match(check(unproven), /must be proven/);
    assert.equal(check(), '');
  });
}

test('rejects a product defect when the case passed or has no result', () => {
  outcome('passed');
  assert.match(check(), /did not fail/);
  writeFileSync(join(folder, 'evidence', 'outcomes.json'), '{"version":"v1","tests":[]}');
  assert.match(check(), /did not fail/);
});

test('a product defect needs a bug text with a title', () => {
  outcome('failed');
  for (const text of ['Title without heading\n\ntext', '# Title only\n']) {
    bug(text);
    assert.match(check(), /bug\.md/);
  }
  rmSync(join(folder, 'bug.md'));
  assert.match(check(), /bug\.md/);
  assert.equal(check({ route: 'environment' }), '');
});

test('an unknown cause needs a task text with a title, and no bug text', () => {
  assert.match(check(unknown), /task\.md must start/);
  task('# Title only\n');
  assert.match(check(unknown), /task\.md must start/);
  task('# Title\n\nText\n');
  assert.match(check(unknown), /must not have a bug\.md/);
});

test('a known cause must not have a task text', () => {
  outcome('failed');
  task('# Title\n\nText\n');
  assert.match(check(), /must not have a task\.md/);
});

test('the bug text must say that an unproven cause is probable', () => {
  outcome('failed');
  bug('# Title\n\nThis is the cause.\n');
  assert.match(check(unproven), /probable/);
  assert.equal(check(), '');
});

test('the affected version must match the evidence, and the fixed version must differ', () => {
  outcome('failed');
  assert.match(check({}, undefined, { affectedVersion: 'v2' }), /affectedVersion/);
  assert.match(check({}, undefined, { affectedVersion: undefined }), /affectedVersion/);
  assert.match(check({}, undefined, { fixedVersion: 'v1' }), /fixedVersion/);
  assert.equal(check({}, undefined, { fixedVersion: 'v2' }), '');
});

const also = { case: 'TC-002', file: 'outcomes.json', quote: 'Received: 500', line: 1 };
const twoTests = (second: object = {}) =>
  writeFileSync(join(folder, 'evidence', 'outcomes.json'), JSON.stringify({ version: 'v1', tests: [
    { id: 'TC-001', outcome: 'failed', diagnostics: healthy, errors: ['Received: "one"'] },
    { id: 'TC-002', outcome: 'failed', diagnostics: healthy, errors: ['Error: no\n\nReceived: 500'], ...second },
  ] }));

test('accepts another test with the same cause and a quote from its own errors', () => {
  twoTests();
  assert.equal(check({}, undefined, { alsoCases: [also] }), '');
  assert.equal(check({}, undefined, { alsoCases: [] }), '');
});

for (const [name, alsoCases, expected] of [
  ['the quote of another test', [{ ...also, quote: 'Received: "one"' }], /not in the errors of TC-002/],
  ['a quote that is too short', [{ ...also, quote: '500' }], /too short/],
  ['no quote', [{ ...also, quote: undefined }], /too short/],
  ['another file', [{ ...also, file: 'app.log' }], /outcomes\.json/],
  ['a test that is not in the run', [{ ...also, case: 'TC-009' }], /TC-009 did not fail/],
  ['the same test twice', [also, also], /twice/],
  ['the test of the finding itself', [{ ...also, case: 'TC-001', quote: 'Received: "one"' }], /twice/],
  ['something that is not a list', { also }, /list/],
] as [string, unknown, RegExp][]) {
  test(`rejects as other test: ${name}`, () => {
    twoTests();
    assert.match(check({}, undefined, { alsoCases }), expected);
  });
}

test('rejects other tests that this cause cannot explain', () => {
  twoTests({ outcome: 'passed' });
  assert.match(check({}, undefined, { alsoCases: [also] }), /TC-002 did not fail/);
  for (const second of [{ outcome: 'timeout' }, { diagnostics: { healthy: false } }, { diagnostics: null }]) {
    twoTests(second);
    assert.match(check({}, undefined, { alsoCases: [also] }), /cannot be a product defect/);
    assert.equal(check({ route: 'environment' }, undefined, { alsoCases: [also] }), '');
  }
  twoTests();
  assert.match(check({ route: 'unknown', confidence: 'probable', proof: undefined }, undefined, { alsoCases: [also] }), /unknown cause/);
});

test('rejects a finding without causes or AI run record', () => {
  assert.match(check({}, []), /no causes/);
  assert.match(checkFinding(folder, { id: 'F-001', case: 'TC-001', causes: [cause] }).join(), /AI run/);
});
