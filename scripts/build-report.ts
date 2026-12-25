// Builds the readable report of a run from masked data only. It never decides pass or fail.
// The raw data is always deleted; any problem means no report.
// Usage: node --env-file=.env scripts/build-report.ts <raw results> <outcomes.json> <report folder>
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import type { Outcome, RunOutcomes } from '../src/core/outcome-reporter.ts';
import { containsSecret, isSecretName, knownSecrets, redact } from '../src/core/redact.ts';

const mark = '[REDACTED]';
const allure = fileURLToPath(new URL('../ai-test-flow-tests/node_modules/allure/cli.js', import.meta.url));
const settings = fileURLToPath(new URL('./allure.json', import.meta.url));

// A step like 'Fill "text"' does not say which field it was, so every typed value goes.
const maskText = (text: string, secrets: string[]) => redact(text, secrets).replace(/^(Fill|Type) "[^]*"/, `$1 "${mark}"`);

function maskJson(value: any, secrets: string[]): any {
  if (typeof value === 'string') return maskText(value, secrets);
  if (Array.isArray(value)) return value.map((item) => maskJson(item, secrets));
  if (!value || typeof value !== 'object') return value;
  // Allure keeps { name, value } pairs, which masking by field name does not see.
  const secretPair = typeof value.name === 'string' && isSecretName(value.name);
  return Object.fromEntries(
    Object.entries(value).map(([key, item]) => [
      redact(key, secrets),
      isSecretName(key) || (secretPair && key === 'value') ? mark : maskJson(item, secrets),
    ]),
  );
}

function maskFile(name: string, bytes: Buffer, secrets: string[]): string {
  let text: string;
  try {
    text = new TextDecoder('utf-8', { fatal: true }).decode(bytes);
  } catch {
    throw new Error(`${name} is not text and cannot be masked`);
  }
  if (text.includes('\0')) throw new Error(`${name} is not text and cannot be masked`);
  let json: unknown;
  try {
    json = JSON.parse(text);
  } catch {
    // Not the parser's own message, because it quotes the text.
    if (name.endsWith('-result.json') || name.endsWith('-container.json')) throw new Error(`${name} is not valid JSON`);
  }
  const masked = json === undefined ? maskText(text, secrets) : JSON.stringify(maskJson(json, secrets), null, 2);
  if (containsSecret(masked, secrets)) throw new Error(`${name} still contains a known secret`);
  return masked;
}

const allowed = (outcome: Outcome) =>
  outcome === 'passed' ? ['passed'] : outcome === 'blocked' ? ['skipped', 'failed', 'broken'] : ['failed', 'broken'];

/** Each recorded test needs exactly one result, so a test that was retried is refused too. */
function sameResults(results: any[], outcomes: RunOutcomes, secrets: string[]): boolean {
  const left = [...results];
  for (const { id, title, outcome } of outcomes.tests) {
    const index = left.findIndex((result) => {
      const tags = (result.labels ?? []).filter((label: any) => label.name === 'tag').map((label: any) => label.value);
      const sameCase = (tags.find((tag: string) => /^TC-\d+$/.test(tag)) ?? null) === id;
      return sameCase && result.name === maskText(title, secrets) && allowed(outcome).includes(result.status);
    });
    if (index < 0) return false;
    left.splice(index, 1);
  }
  return left.length === 0;
}

export function generate(results: string, output: string, name: string): string {
  // No environment values with secrets are passed on, and the output is not printed.
  const { PATH, Path, SystemRoot, HOME, USERPROFILE, TEMP, TMP } = process.env;
  const args = [allure, 'generate', resolve(results), '--config', settings, '--output', resolve(output), '--report-name', name];
  const { status } = spawnSync(process.execPath, args, { env: { PATH: PATH ?? Path, SystemRoot, HOME, USERPROFILE, TEMP, TMP }, stdio: 'ignore' });
  const file = join(output, 'index.html');
  if (status !== 0 || !existsSync(file)) throw new Error(`Allure could not build the report (exit ${status})`);
  return readFileSync(file, 'utf8');
}

/** Allure adds Google Analytics to every report, without a setting to switch it off. */
export function removeAnalytics(html: string): string {
  const parts = html.split(/<script async src="https:\/\/www\.googletagmanager\.com\/[^"]*"><\/script>\s*<script>(?:(?!<\/script>)[^])*gtag\((?:(?!<\/script>)[^])*<\/script>/);
  const clean = parts.join('');
  if (parts.length !== 2 || clean.includes('googletagmanager')) throw new Error("Allure's analytics block was not found exactly once");
  return clean;
}

/** Searches the text and every encoded block in it; a plain search finds nothing in such a report. */
export function findSecret(html: string, secrets: string[]): boolean {
  if (containsSecret(html, secrets)) return true;
  return [...html.matchAll(/[A-Za-z0-9+/]{16,}={0,2}/g)].some(([block]) => containsSecret(Buffer.from(block, 'base64').toString('utf8'), secrets));
}

export function buildReport(raw: string, outcomesFile: string, report: string, secrets: string[]): void {
  const work = mkdtempSync(join(tmpdir(), 'masked-'));
  try {
    const names = existsSync(raw) ? readdirSync(raw) : [];
    if (!names.some((name) => name.endsWith('-result.json'))) throw new Error('No raw results');
    if (existsSync(report)) throw new Error(`${report} already exists`);
    const outcomes: RunOutcomes = JSON.parse(readFileSync(outcomesFile, 'utf8'));
    const masked = names.map((name) => [name, maskFile(name, readFileSync(join(raw, name)), secrets)] as const);
    const results = masked.filter(([name]) => name.endsWith('-result.json')).map(([, text]) => JSON.parse(text));
    if (!sameResults(results, outcomes, secrets)) throw new Error('The results differ from the recorded outcomes');

    mkdirSync(join(work, 'results'));
    for (const [name, text] of masked) writeFileSync(join(work, 'results', name), text);
    const html = removeAnalytics(generate(join(work, 'results'), join(work, 'report'), `Chatwoot ${outcomes.version ?? 'unknown version'}`));
    if (findSecret(html, secrets)) throw new Error('The finished report still contains a known secret');
    mkdirSync(report, { recursive: true });
    writeFileSync(join(report, 'index.html'), html);
  } finally {
    rmSync(raw, { recursive: true, force: true });
    rmSync(work, { recursive: true, force: true });
  }
}

if (import.meta.main) {
  const [raw, outcomes, report] = process.argv.slice(2);
  if (!raw || !outcomes || !report) throw new Error('Usage: build-report.ts <raw results> <outcomes.json> <report folder>');
  try {
    buildReport(raw, outcomes, report, knownSecrets());
    console.log(`Wrote the masked report to ${report}`);
  } catch (error) {
    console.error(`No report: ${(error as Error).message}`);
    process.exitCode = 1;
  }
}
