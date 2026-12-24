import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { checkFinding } from './check-finding.ts';

const folder = mkdtempSync(join(tmpdir(), 'finding-'));
after(() => rmSync(folder, { recursive: true, force: true }));
mkdirSync(join(folder, 'evidence'));
writeFileSync(join(folder, 'secret.txt'), 'outside the evidence folder');
writeFileSync(join(folder, 'evidence', 'app.log'), 'line one\nFrom: agent.private@example.test\n');
const outcome = (value: string) =>
  writeFileSync(join(folder, 'evidence', 'outcomes.json'), JSON.stringify({ tests: [{ id: 'TC-001', outcome: value }] }));

const cite = { file: 'app.log', quote: 'From: agent.private@example.test' };
const cause = {
  route: 'product-defect',
  confidence: 'confirmed',
  summary: 'The template prints the sign-in address',
  evidence: [{ ...cite, supports: true }],
  proof: { check: 'Same test on the fixed version', evidence: [cite] },
};
const ai = { model: 'm', durationSeconds: 1, costUsd: 0.1, result: 'passed' };
const check = (change: object = {}, causes: object[] = [{ ...cause, ...change }]) =>
  checkFinding(folder, { id: 'F-001', case: 'TC-001', causes, ai }).join('\n');

test('accepts a proven cause with real quotes', () => {
  outcome('failed');
  assert.equal(check(), '');
});

test('accepts an unknown cause without proof', () => {
  assert.equal(check({ route: 'unknown', confidence: 'probable', proof: undefined }), '');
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
  ['invented confidence', { confidence: 'certain' }, /confidence/],
  ['confirmed unknown', { route: 'unknown' }, /unknown cause cannot be confirmed/],
] as [string, object, RegExp][]) {
  test(`rejects: ${name}`, () => {
    outcome('failed');
    assert.match(check(change), expected);
  });
}

test('rejects a product defect when the test did not fail an assertion', () => {
  for (const value of ['error', 'timeout', 'blocked', 'passed']) {
    outcome(value);
    assert.match(check(), /product defect needs a failed outcome/);
  }
});

test('rejects a finding without causes or AI run record', () => {
  assert.match(check({}, []), /no causes/);
  assert.match(checkFinding(folder, { id: 'F-001', case: 'TC-001', causes: [cause] }).join(), /AI run/);
});
