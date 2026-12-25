import assert from 'node:assert/strict';
import { test } from 'node:test';
import { containsSecret, isSecretName, knownSecrets, redact } from './redact.ts';

const secret = 'Pl4nted/Secret+Value!';

test('removes a known secret value wherever it appears', () => {
  assert.equal(redact(`before ${secret} after`, [secret]), 'before [REDACTED] after');
});

test('removes URL-encoded and JSON-escaped forms of a known secret', () => {
  const quoted = 'line1\n"line2"-secret';
  assert.ok(!redact(`x=${encodeURIComponent(secret)}`, [secret]).includes('Pl4nted'));
  assert.ok(!redact(JSON.stringify({ note: quoted }), [quoted]).includes('line2'));
});

for (const prefix of ['', 'a', 'ab']) {
  test(`removes a base64 form at offset ${prefix.length}`, () => {
    const encoded = Buffer.from(`${prefix}${secret}`).toString('base64');
    const core = encoded.slice(4, -4);
    assert.ok(!redact(`blob ${encoded}`, [secret]).includes(core));
    const url = Buffer.from(`${prefix}${secret}`).toString('base64url');
    assert.ok(!redact(`blob ${url}`, [secret]).includes(url.slice(4, -4)));
  });
}

for (const [name, text] of Object.entries({
  json: '{"password":"hidden-value","name":"Agent A"}',
  'escaped json': String.raw`{\"access_token\":\"hidden-value\",\"name\":\"Agent A\"}`,
  'json value with an escaped quote': String.raw`{"password":"a\"hidden-value","name":"Agent A"}`,
  'ruby hash': '{"api_access_token"=>"hidden-value", "name"=>"Agent A"}',
  header: 'access-token: hidden-value\nname: Agent A',
  'authorization header': 'Authorization: Bearer hidden-value\nname: Agent A',
  'cookie header': 'set-cookie: a=1; session=hidden-value\nname: Agent A',
  query: 'GET /cable?pubsub_token=hidden-value&name=Agent A',
})) {
  test(`removes a sensitive field by name: ${name}`, () => {
    const result = redact(text, []);
    assert.ok(!result.includes('hidden-value'), result);
    assert.ok(result.includes('Agent A'), result);
  });
}

test('keeps ordinary text, including email addresses', () => {
  const text = 'From: agent.a.private@staff.example.test\nExpected: 1, received: 2';
  assert.equal(redact(text, [secret]), text);
});

test('takes secret values from environment variables with secret names', () => {
  const env = { SEED_USER_PASSWORD: secret, SECRET_KEY_BASE: 'k'.repeat(64), HOME: '/home/someone', GH_TOKEN: '' };
  assert.deepEqual(knownSecrets(env), [secret, 'k'.repeat(64)]);
});

test('also recognizes secret names with a suffix, but not plain settings', () => {
  assert.deepEqual(knownSecrets({ AZURE_DEVOPS_TOKEN_RESTRICTED: secret, MAX_OUTPUT_TOKENS: '8000' }), [secret]);
});

test('refuses a secret too short to redact safely', () => {
  assert.throws(() => knownSecrets({ APP_PASSWORD: 'abc' }), /APP_PASSWORD/);
});

test('finds a secret that redaction does not remove, such as a line-wrapped one', () => {
  const wrapped = `${secret.slice(0, 9)}\n  ${secret.slice(9)}`;
  assert.equal(containsSecret(redact(wrapped, [secret]), [secret]), true);
  assert.equal(containsSecret(redact(secret, [secret]), [secret]), false);
});

// Texts as Playwright 1.63.0 writes them. The value is not a known secret, so only its place gives it away.
for (const [name, text] of Object.entries({
  'call log of fill': `  - waiting for getByLabel('Password')\n    - fill("Typed-Value")\n  - keep`,
  'page snapshot': '    - textbox "Password" [ref=e3]: Typed-Value\n    - textbox "User" [ref=e5]: keep',
  'quoted page snapshot': '    - textbox "New password" [ref=e3]: "Typed-Value: \\" #1"\n    - textbox "User": keep',
  'value check': `Locator:  getByLabel('Password')\nExpected: "Typed-Value"\nReceived: "Typed-Value"\n - unexpected value "Typed-Value"\nkeep`,
  'value check on a css locator': `Locator:  locator('#pw')\nReceived: "Typed-Value"\n locator resolved to <input type="password"/>\nkeep`,
})) {
  test(`removes a value typed into a password field: ${name}`, () => {
    const result = redact(text, []);
    assert.ok(!result.includes('Typed-Value') && !result.includes('#1'), result);
    assert.ok(result.includes('keep'), result);
  });
}

test('keeps expected and received values of other fields, even next to a password field', () => {
  const text = 'Locator:  getByTestId(\'sender\')\nExpected: "support"\nReceived: "agent.a.private"\n- textbox "Password"';
  assert.equal(redact(text, []), text);
});

test('recognizes secret names', () => {
  assert.deepEqual(['access-token', 'Password', 'api_key', 'tag', 'Project'].map(isSecretName), [true, true, true, false, false]);
});
