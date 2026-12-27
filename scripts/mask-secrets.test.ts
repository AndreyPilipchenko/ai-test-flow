import assert from 'node:assert/strict';
import { test } from 'node:test';
import { maskTexts } from './mask-secrets.ts';

const secret = 'planted-Value-4711';
const mask = (text: string) => maskTexts([text], [secret])[0];
// Put together here, so that no scanner takes this file for a leak.
const key = (...parts: string[]) => parts.join('');

for (const [name, text] of [
  ['a value from .env', secret],
  ['a value from .env, encoded for a link', encodeURIComponent('planted-Value-4711')],
  ['a Slack bot token', key('xo', 'xb-', '1234567890-abcdefghij')],
  ['a Slack app token', key('xa', 'pp-', '1-A0123456789-abcdef')],
  ['a GitHub token', key('gh', 'p_', 'a1B2'.repeat(9))],
  ['a fine-grained GitHub token', key('github', '_pat_', 'a1B2'.repeat(9))],
  ['an Anthropic key', key('sk', '-ant-api03-', 'a1B2'.repeat(9))],
  ['an OpenAI key', key('sk', '-proj-', 'a1B2'.repeat(9))],
  ['an Amazon key', key('AK', 'IA', 'A1B2C3D4E5F6G7H8')],
  ['a Google key', key('AI', 'za', 'a1B2c'.repeat(7))],
  ['a private key', `-----BEGIN RSA ${key('PRIVATE', ' KEY')}-----\n${'a1B2'.repeat(16)}\n${'c3D4'.repeat(4)}==\n-----END RSA ${key('PRIVATE', ' KEY')}-----`],
]) {
  test(`masks ${name} and keeps the words around it`, () => assert.equal(mask(`before ${text} after`), 'before [REDACTED] after'));
}

test('masks a value from .env inside base64', () => {
  const encoded = Buffer.from(`user:${secret}`).toString('base64');
  assert.match(mask(`blob ${encoded}`)!, /\[REDACTED\]/);
});

test('gives nothing back when a secret is split over lines', () => {
  assert.deepEqual(maskTexts(['fine', 'planted-Value\n-4711'], [secret]), ['fine', null]);
});

for (const text of [
  'Set `SEED_USER_PASSWORD` and `SLACK_BOT_TOKEN` in .env.',
  'A planted `password=letmein123` or `"token": "example"` is found.',
  'Tokens start with `xoxb-` or `xapp-`, a key with `-----BEGIN PRIVATE KEY-----` and then its text, over many ordinary words.',
  'The task-based-approach-to-risk-management-is-long. Commit bcf3d7b0123456789012345678901234567890ab.',
]) {
  test(`keeps ordinary text: ${text.slice(0, 40)}`, () => assert.equal(mask(text), text));
}

test('stops without known secrets', () => assert.throws(() => maskTexts(['x'], []), /no known secrets/));
