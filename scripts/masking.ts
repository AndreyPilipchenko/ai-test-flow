// Lets the Python scripts use the masking of the reporter, so that its rules exist only once. See masking.py.
// Reads and writes JSON; the secrets come from the environment, never from the input. It prints no text in an error.
import { readFileSync } from 'node:fs';
import { containsSecret, isSecretName, knownSecrets, redact } from '../src/core/redact.ts';

const secrets = knownSecrets();
const { job, texts } = JSON.parse(readFileSync(0, 'utf8')) as { job: string; texts: string[] };
const jobs: Record<string, (text: string) => string | boolean> = {
  redact: (text) => redact(text, secrets),
  contains: (text) => containsSecret(text, secrets),
  names: isSecretName,
};
process.stdout.write(JSON.stringify(texts.map((text) => jobs[job]!(text))));
