// Run by a person: creates .env from .env.example and fills the blank local
// Chatwoot secrets with random values. Prints names only, never values.
import { randomBytes } from 'node:crypto';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const root = new URL('../../', import.meta.url);
const target = fileURLToPath(new URL('.env', root));
const source = existsSync(target) ? target : fileURLToPath(new URL('.env.example', root));

const values: Record<string, string> = {
  SECRET_KEY_BASE: randomBytes(64).toString('hex'),
  // The suffix meets Chatwoot's rule: upper case, lower case, number, symbol.
  SEED_USER_PASSWORD: `${randomBytes(16).toString('hex')}Aa1!`,
};

let text = readFileSync(source, 'utf8');
for (const [name, value] of Object.entries(values)) {
  if (new RegExp(`^${name}=.+$`, 'm').test(text)) {
    console.log(`${name}: already set, kept`);
    continue;
  }
  const blank = new RegExp(`^${name}=[ \\t]*$`, 'm');
  text = blank.test(text) ? text.replace(blank, `${name}=${value}`) : `${text.trimEnd()}\n${name}=${value}\n`;
  console.log(`${name}: set`);
}
writeFileSync(target, text, { mode: 0o600 });
