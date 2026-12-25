// Last check before evidence is given to an AI: no known secret, and nothing that masking would still change.
// Prints file names only. Usage: node --env-file=.env scripts/check-evidence.ts <folder>
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { containsSecret, knownSecrets, redact } from '../src/core/redact.ts';

export function checkEvidence(folder: string, secrets: string[]): string[] {
  // Without them the search would find nothing and look like a pass.
  if (secrets.length === 0) return ['There are no known secrets to search for; is .env loaded?'];
  const files = readdirSync(folder, { recursive: true, withFileTypes: true }).filter((entry) => !entry.isDirectory());
  if (files.length === 0) return [`There are no files in ${folder}`];
  return files.flatMap((entry) => {
    const path = join(entry.parentPath, entry.name);
    const text = readFileSync(path, 'utf8');
    if (containsSecret(text, secrets)) return [`${path} contains a known secret`];
    return redact(text, secrets) === text ? [] : [`${path} contains text that looks like an unmasked secret`];
  });
}

if (import.meta.main) {
  if (!process.argv[2]) throw new Error('Usage: node --env-file=.env scripts/check-evidence.ts <folder>');
  const problems = checkEvidence(process.argv[2], knownSecrets());
  for (const problem of problems) console.error(problem);
  if (problems.length > 0) process.exitCode = 1;
}
