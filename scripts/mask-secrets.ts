// Masks the real secrets in texts for the knowledge base. Reads and writes a JSON list of texts.
// A text with a secret that cannot be masked becomes null. Usage: node --env-file=.env scripts/mask-secrets.ts < texts.json
import { readFileSync } from 'node:fs';
import { containsSecret, knownSecrets, maskRealSecrets } from '../src/core/redact.ts';

export function maskTexts(texts: string[], secrets: string[]): (string | null)[] {
  // Without them the search would find nothing and look like a pass.
  if (secrets.length === 0) throw new Error('There are no known secrets to search for; is .env loaded?');
  return texts.map((text) => {
    const masked = maskRealSecrets(text, secrets);
    return containsSecret(masked, secrets) ? null : masked;
  });
}

if (import.meta.main) process.stdout.write(JSON.stringify(maskTexts(JSON.parse(readFileSync(0, 'utf8')), knownSecrets())));
