// Builds the only folder that may leave a test run: redacted outcomes, case statuses, versions and container logs.
// Usage: node --env-file=.env scripts/collect-evidence.ts <output folder> <container name prefix>
import { execFileSync, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { containsSecret, knownSecrets, redact } from '../src/core/redact.ts';
import { runPython } from './run-python.ts';

export function writeEvidence(folder: string, files: Record<string, string>, secrets: string[]): void {
  if (existsSync(folder)) throw new Error(`${folder} already exists; use a new folder for each run`);
  const clean = Object.entries(files).map(([name, text]) => [name, redact(text, secrets)] as const);
  // Check every file before writing any, so a leak leaves nothing behind.
  for (const [name, text] of clean) {
    if (containsSecret(text, secrets)) throw new Error(`${name} still contains a known secret; no evidence written`);
  }
  for (const [name, text] of clean) {
    mkdirSync(dirname(join(folder, name)), { recursive: true });
    writeFileSync(join(folder, name), text);
  }
}

export function commits(cwd = process.cwd()): { commit: string; testsCommit: string } {
  const git = (folder: string, what: string) => execFileSync('git', ['-C', folder, 'rev-parse', what], { encoding: 'utf8' }).trim();
  const tests = join(cwd, 'ai-test-flow-tests');
  // In an empty folder Git answers for the main repository, which would name the wrong tests.
  if (git(tests, '--show-prefix')) throw new Error('The tests are missing; clone ai-test-flow-tests into this folder');
  return { commit: git(cwd, 'HEAD'), testsCommit: git(tests, 'HEAD') };
}

/** Closing a bug needs to know whether its test matched the approved case in this run. */
export function caseList(root: string, outcomesFile: string): { id: string; status: string; fingerprint: string }[] {
  const { status, stdout, stderr } = runPython('traceability.py', [outcomesFile, '--cases'], root);
  if (status !== 0) throw new Error(`The cases could not be read: ${stderr}`);
  return JSON.parse(stdout);
}

if (import.meta.main) {
  const [folder, prefix] = process.argv.slice(2);
  if (!folder || !prefix) throw new Error('Usage: collect-evidence.ts <output folder> <container name prefix>');
  const run = (command: string, args: string[]) => execFileSync(command, args, { encoding: 'utf8' }).trim();
  const files: Record<string, string> = {};

  // A crashed run may have no outcomes; the logs then matter most.
  const outcomes = 'test-results/outcomes.json';
  let range = ['--tail', '500'];
  if (existsSync(outcomes)) {
    files['outcomes.json'] = readFileSync(outcomes, 'utf8');
    files['cases.json'] = `${JSON.stringify(caseList(process.cwd(), outcomes), null, 2)}\n`;
    // The whole run plus a minute, so that no failure falls outside the logs.
    range = ['--since', new Date(Date.parse(JSON.parse(files['outcomes.json']).startedAt) - 60_000).toISOString()];
  } else console.error(`${outcomes} is missing; collecting logs only`);

  const containers = run('docker', ['ps', '--all', '--filter', `name=^${prefix}`, '--format', '{{.Names}}\t{{.Image}}\t{{.Status}}'])
    .split('\n')
    .filter(Boolean)
    .map((line) => line.split('\t'));
  for (const [name] of containers) {
    const { stdout, stderr } = spawnSync('docker', ['logs', '--timestamps', ...range, name!], { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
    files[`logs/${name}.log`] = `${stdout}${stderr}`;
  }
  files['run.json'] = `${JSON.stringify(
    {
      ...commits(),
      githubRun: process.env['GITHUB_RUN_ID'] ?? null,
      collectedAt: new Date().toISOString(),
      containers: containers.map(([name, image, status]) => ({ name, image, status })),
    },
    null,
    2,
  )}\n`;
  writeEvidence(folder, files, knownSecrets());
  console.log(`Wrote ${Object.keys(files).length} redacted files to ${folder}`);
}
