// Removes secrets from text before it is stored, printed or given to an AI.
const mark = '[REDACTED]';
const minLength = 8;

const sensitive = '[\\w-]*(?:password|passwd|token|secret|authorization|cookie|api[-_]?key|private[-_]?key)[\\w-]*';
// Quoted value, as in JSON, escaped JSON or a Ruby hash. The closing quote must match the opening one.
const quotedField = new RegExp(
  `(${sensitive}(?:\\\\*["'])?\\s*(?::|=>|=)\\s*)(\\\\*["'])((?:(?!\\2)(?:\\\\.|[^\\\\\\n])|\\\\(?!["']))*)\\2`,
  'gi',
);
const headerField = /((?:authorization|cookie)\s*[:=]\s*)(?!\\*["'])[^\r\n]+/gi;
const plainField = new RegExp(`(${sensitive}\\s*[:=]\\s*)(?!\\\\*["']|\\[REDACTED\\])[^\\s,;&"'}\\\\]+`, 'gi');

// Playwright writes the value of a field without its name: in the call log, the page snapshot and failed checks.
const typedValue = /(\b(?:fill|type|pressSequentially)\()(\\*["'`])(?:(?!\2)[^\n])*\2/g;
const passwordSnapshot = /(textbox \\*"[^"\n]*passw[^"\n]*"[^:\n]*: )(?:"(?:\\.|[^"\\\n])*"|[^\n"\\]+)/gi;
const checkedValue = /((?:Expected|Received)(?: \w+)?:\s*|unexpected value )"[^\n]*"/g;
const passwordCheck = /Locator:.*passw|type=\\*["']password/i;

function redactPasswordFields(text: string): string {
  if (!/passw/i.test(text)) return text;
  const result = text.replace(typedValue, `$1$2${mark}$2`).replace(passwordSnapshot, `$1${mark}`);
  return passwordCheck.test(text) ? result.replace(checkedValue, `$1"${mark}"`) : result;
}

function base64Forms(secret: string): string[] {
  // A secret inside a longer encoded string has one of three alignments; the edges depend on its neighbours.
  const bytes = Buffer.from(secret);
  return [0, 1, 2].flatMap((offset) => {
    const encoded = Buffer.concat([Buffer.alloc(offset), bytes]).toString('base64').replaceAll('=', '');
    const start = Math.ceil((offset * 8) / 6);
    const end = Math.floor(((offset + bytes.length) * 8) / 6);
    const core = encoded.slice(start, end);
    return [core, core.replaceAll('+', '-').replaceAll('/', '_')];
  });
}

function forms(secret: string): string[] {
  const all = [secret, encodeURIComponent(secret), JSON.stringify(secret).slice(1, -1), ...base64Forms(secret)];
  return [...new Set(all)].sort((a, b) => b.length - a.length);
}

export function knownSecrets(env: Record<string, string | undefined> = process.env): string[] {
  return Object.entries(env).flatMap(([name, value]) => {
    if (!value || !/(PASSWORD|TOKEN|SECRET|PRIVATE_KEY|API_KEY)(?![A-Z])/i.test(name)) return [];
    if (value.length < minLength) throw new Error(`${name} is too short to redact safely; use at least ${minLength} characters`);
    return [value];
  });
}

function maskKnown(text: string, secrets: string[]): string {
  let result = text;
  for (const form of secrets.flatMap(forms)) result = result.replaceAll(form, mark);
  return result;
}

// Slack, GitHub, Anthropic and OpenAI, Amazon, Google, and a private key with its content.
const keyFormats = new RegExp(
  [
    'xox[a-z]-[\\w-]{10,}',
    'xapp-[\\w-]{10,}',
    '\\bgh[a-z]_\\w{30,}',
    '\\bgithub_pat_\\w{30,}',
    '\\bsk-[\\w-]{20,}',
    '\\bAKIA[A-Z0-9]{16}\\b',
    '\\bAIza[\\w-]{35}',
    '-----BEGIN [A-Z ]*PRIVATE KEY-----(?:\\\\n|\\s)*[A-Za-z0-9+/=]{40,}(?:\\\\n|[A-Za-z0-9+/=\\s])*(?:-----END [A-Z ]*PRIVATE KEY-----)?',
  ].join('|'),
  'g',
);

/**
 * Masks only real secrets, for text that is public already: a secret value of this computer in any form,
 * or a text in the fixed format of a key. Words, names and made-up examples stay. Evidence needs redact().
 */
export function maskRealSecrets(text: string, secrets: string[] = knownSecrets()): string {
  return maskKnown(text, secrets).replace(keyFormats, mark);
}

export function redact(text: string, secrets: string[] = knownSecrets()): string {
  return redactPasswordFields(maskKnown(text, secrets))
    .replace(quotedField, `$1$2${mark}$2`)
    .replace(headerField, `$1${mark}`)
    .replace(plainField, `$1${mark}`);
}

/** Whether a value with this name is removed, for data that keeps names and values apart. */
export function isSecretName(name: string): boolean {
  return redact(`${name}=x`, []) !== `${name}=x`;
}

/** Independent last check: ignores line breaks, spaces and escapes that hide a secret from redact(). */
export function containsSecret(text: string, secrets: string[] = knownSecrets()): boolean {
  const squash = (value: string) => value.replace(/\\[nrt]|[\s\\]/g, '');
  const squashed = squash(text);
  return secrets.flatMap(forms).some((form) => squashed.includes(squash(form)));
}
