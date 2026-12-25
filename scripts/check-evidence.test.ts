import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterEach, beforeEach, test } from 'node:test';
import { checkEvidence } from './check-evidence.ts';

const secret = 'planted-Value-4711';
let folder: string;
beforeEach(() => {
  folder = mkdtempSync(join(tmpdir(), 'evidence-'));
  mkdirSync(join(folder, 'logs'));
  writeFileSync(join(folder, 'outcomes.json'), '{"password":"[REDACTED]"}\n');
});
afterEach(() => rmSync(folder, { recursive: true, force: true }));
const log = (text: string) => writeFileSync(join(folder, 'logs', 'app.log'), text);

test('accepts masked evidence', () => {
  log('GET /health 200\npassword=[REDACTED]\n');
  assert.deepEqual(checkEvidence(folder, [secret]), []);
});

for (const [name, text] of [
  ['a known secret', `value ${secret}`],
  ['a known secret in base64', Buffer.from(`user:${secret}`).toString('base64')],
  ['a known secret split over lines', 'planted-Value\n-4711'],
  ['an unmasked field with an unknown secret', 'password=some-other-value'],
]) {
  test(`stops for ${name}, and names only the file`, () => {
    log(`fine\n${text}\n`);
    const problems = checkEvidence(folder, [secret]);
    assert.equal(problems.length, 1);
    assert.match(problems.join(), /app\.log/);
    assert.doesNotMatch(problems.join(), /planted|4711|some-other/);
  });
}

test('stops when it could not check anything', () => {
  assert.match(checkEvidence(folder, []).join(), /no known secrets/i);
  rmSync(join(folder, 'outcomes.json'));
  assert.match(checkEvidence(folder, [secret]).join(), /no files/i);
});
