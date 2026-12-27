import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { isSecretName } from '../src/core/redact.ts';

const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');
const secrets = read('.env.example').match(/^[A-Z_]+(?==)/gm)!.filter(isSecretName);

test('no secret of .env reaches the command that enters the agent container', () => {
  const kept = read('agent/as-bot.ts').match(/const \{([^}]*)\.\.\.rest \} = process\.env/)![1]!.split(',').map((name) => name.trim());
  assert.ok(secrets.includes('SLACK_BOT_TOKEN') && secrets.includes('APPROVAL_APP_PRIVATE_KEY'), String(secrets));
  // The key of any AI provider, also one that is added later.
  assert.match(read('agent/as-bot.ts'), /filter\(\(\[name\]\) => !name\.endsWith\('_API_KEY'\)\)/);
  assert.deepEqual(secrets.filter((name) => !kept.includes(name) && !name.endsWith('_API_KEY')), []);
});

test('the check inside the container looks for each of them', () => {
  const pattern = new RegExp(read('agent/check-isolation.sh').match(/grep -iE '([^']+token[^']*)'|grep -iE '(token[^']*)'/)!.slice(1).find(Boolean)!.trim(), 'i');
  assert.deepEqual(secrets.filter((name) => !pattern.test(name)), []);
});
