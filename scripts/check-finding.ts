// Checks root cause findings: every conclusion quotes evidence that exists, and "confirmed" has a proving check.
// It cannot judge whether the reasoning is right; a person does that in review.
// Usage: node scripts/check-finding.ts [findings/F-001 ...]   (default: all findings)
import { existsSync, globSync, readFileSync } from 'node:fs';
import { join, relative, resolve, isAbsolute } from 'node:path';

const routes = ['product-defect', 'test-defect', 'environment', 'requirement-changed', 'unknown'];
const minQuote = 10;

type Cite = { file: string; quote: string; supports?: boolean };

export function checkFinding(folder: string, finding: any): string[] {
  const problems: string[] = [];
  const evidence = resolve(folder, 'evidence');
  const read = (file: string) => readFileSync(join(evidence, file), 'utf8').replaceAll('\r\n', '\n');

  const checkCite = (label: string, { file, quote }: Cite) => {
    const inside = relative(evidence, resolve(evidence, String(file)));
    if (inside.startsWith('..') || isAbsolute(inside)) problems.push(`${label}: ${file} is outside the evidence folder`);
    else if (!existsSync(join(evidence, inside))) problems.push(`${label}: evidence file ${file} does not exist`);
    else if (String(quote ?? '').trim().length < minQuote) problems.push(`${label}: quote from ${file} is too short`);
    else if (!read(inside).includes(quote)) problems.push(`${label}: quote not found in ${file}`);
  };

  if (!finding.causes?.length) problems.push('The finding has no causes');
  for (const [index, cause] of (finding.causes ?? []).entries()) {
    const label = `cause ${index + 1}`;
    if (!routes.includes(cause.route)) problems.push(`${label}: route must be one of ${routes.join(', ')}`);
    if (!cause.summary) problems.push(`${label}: summary is missing`);
    if (!['confirmed', 'probable'].includes(cause.confidence)) problems.push(`${label}: confidence must be confirmed or probable`);
    if (!cause.evidence?.some(({ supports }: Cite) => supports === true)) problems.push(`${label} has no supporting evidence`);
    for (const cite of [...(cause.evidence ?? []), ...(cause.proof?.evidence ?? [])]) checkCite(label, cite);
    if (cause.confidence === 'confirmed') {
      if (cause.route === 'unknown') problems.push(`${label}: an unknown cause cannot be confirmed`);
      if (!cause.proof?.check || !cause.proof.evidence?.length) problems.push(`${label}: "confirmed" needs a proving check`);
    }
    if (cause.route === 'product-defect') {
      const run = existsSync(join(evidence, 'outcomes.json')) ? JSON.parse(read('outcomes.json')) : { tests: [] };
      const result = run.tests.find((test: any) => test.id === finding.case);
      if (!result || result.outcome === 'passed') {
        problems.push(`${label}: a product defect is claimed, but ${finding.case} did not fail in the evidence`);
      } else if ((result.outcome !== 'failed' || result.diagnostics?.healthy !== true) && cause.confidence !== 'confirmed') {
        // Other outcomes, or an app that was down, usually mean an environment or test problem.
        problems.push(`${label}: a product defect must be proven when the outcome is ${result.outcome} or the app was not healthy`);
      }
    }
  }
  problems.push(...checkAlsoCases(finding, () => JSON.parse(read('outcomes.json')).tests));
  const defects = (finding.causes ?? []).filter(({ route }: any) => route === 'product-defect');
  if (defects.length > 0) {
    const tested = existsSync(join(evidence, 'outcomes.json')) ? JSON.parse(read('outcomes.json')).version : undefined;
    if (!finding.affectedVersion || finding.affectedVersion !== tested) problems.push('affectedVersion must be the version in outcomes.json');
    if (finding.fixedVersion && finding.fixedVersion === finding.affectedVersion) problems.push('fixedVersion must differ from affectedVersion');
  }
  const text = (name: string) => (existsSync(join(folder, name)) ? readFileSync(join(folder, name), 'utf8').replaceAll('\r\n', '\n') : undefined);
  const [bug, task] = [text('bug.md'), text('task.md')];
  const titled = /^# \S.*\n+\S/;
  if (finding.causes?.[0]?.route === 'unknown') {
    if (!titled.test(task ?? '')) problems.push('task.md must start with "# <title>", followed by the text of the task');
    if (bug !== undefined) problems.push('A finding with an unknown cause must not have a bug.md');
  } else {
    if (task !== undefined) problems.push('A finding with a known cause must not have a task.md');
    if (defects.length > 0 && !titled.test(bug ?? '')) problems.push('bug.md must start with "# <title>", followed by the bug text');
    else if (defects.length > 0 && !defects.some(({ confidence }: any) => confidence === 'confirmed') && !/probable/i.test(bug!)) {
      problems.push('bug.md must say that the cause is probable');
    }
  }
  const { model, durationSeconds, costUsd, result } = finding.ai ?? {};
  if (!model || !result || typeof durationSeconds !== 'number' || typeof costUsd !== 'number') {
    problems.push('The AI run record needs model, durationSeconds, costUsd and result');
  }
  return problems;
}

/** Each other test with the same cause needs a quote from its own errors, and a cause that can explain it. */
function checkAlsoCases(finding: any, readTests: () => any[]): string[] {
  const also = finding.alsoCases ?? [];
  if (!Array.isArray(also)) return ['alsoCases must be a list'];
  if (!also.length) return [];
  const problems: string[] = [];
  const tests = readTests();
  const route = finding.causes?.[0]?.route;
  if (route === 'unknown') problems.push('An unknown cause cannot explain other tests');
  const names = [finding.case, ...also.map((entry) => entry.case)];
  if (new Set(names).size < names.length) problems.push('alsoCases names a test twice');
  for (const { case: id, file, quote } of also) {
    const result = tests.find((test) => test.id === id);
    if (!result || result.outcome === 'passed') {
      problems.push(`alsoCases: ${id} did not fail in the evidence`);
      continue;
    }
    if (route === 'product-defect' && (result.outcome !== 'failed' || result.diagnostics?.healthy !== true)) {
      problems.push(`alsoCases: ${id} cannot be a product defect when the outcome is ${result.outcome} or the app was not healthy`);
    }
    if (file !== 'outcomes.json') problems.push(`alsoCases: the quote of ${id} must come from outcomes.json`);
    if (String(quote ?? '').trim().length < minQuote) problems.push(`alsoCases: the quote of ${id} is too short`);
    // Quotes are kept as they stand in the file, so the errors are compared in the same form.
    else if (!(result.errors ?? []).some((error: string) => JSON.stringify(error).includes(quote))) problems.push(`alsoCases: quote not in the errors of ${id}`);
  }
  return problems;
}

if (import.meta.main) {
  const folders = process.argv.length > 2 ? process.argv.slice(2) : globSync('findings/F-*');
  for (const folder of folders) {
    for (const problem of checkFinding(folder, JSON.parse(readFileSync(join(folder, 'finding.json'), 'utf8')))) {
      console.error(`${folder}: ${problem}`);
      process.exitCode = 1;
    }
  }
  console.log(`Checked ${folders.length} findings.`);
}
