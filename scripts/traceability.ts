// Checks every link: criterion -> case -> test -> result, and finding -> case -> bug receipts.
// Specs, cases and tests are read from the test repository in ai-test-flow-tests/. A case is automated if a test
// names it, and outdated if the test records the fingerprint of an earlier text. With a base folder, no case may lose its only test.
// Usage: node scripts/traceability.ts [outcomes.json] [--base <folder with the main branch>]
import { createHash } from 'node:crypto';
import { existsSync, globSync, readFileSync } from 'node:fs';
import { basename, dirname, join } from 'node:path';
import { parseArgs } from 'node:util';
import type { RunOutcomes } from '../src/core/outcome-reporter.ts';

type Case = { spec: string; criteria: string[] };
export type CaseStatus = { status: 'planned' | 'automated' | 'outdated' | 'error'; fingerprint: string; outdatedTests: string[] };

const matches = (text: string, pattern: RegExp) => [...text.matchAll(pattern)].map((match) => match[1]!);
const reader = (root: string) => ({
  find: (pattern: string) => globSync(pattern, { cwd: root }).map((path) => path.replaceAll('\\', '/')).sort(),
  read: (path: string) => readFileSync(join(root, path), 'utf8').replaceAll('\r\n', '\n'),
});
const caseRow = /^\| *(TC-\d+) *\|[^|]*\|([^|]*)\|/gm;

/** Changes with the text of the case or of a criterion it covers, but not with spacing or other cases. */
export function caseFingerprint(casesText: string, specText: string, id: string): string {
  const tidy = (text: string) => text.trim().replace(/\s+/g, ' ');
  const rows = casesText.split('\n').filter((line) => line.startsWith('|')).map((line) => line.trim().split('|').map(tidy));
  const start = rows.findIndex((row) => row[1] === id);
  // The next case may share the table or bring its own table heading.
  const end = rows.findIndex((row, index) => index > start && /^(TC-\d+|\*\*1\. CASE DETAILS\*\*|\*\*ID\*\*)$/.test(row[1]!));
  const own = rows.slice(start, end === -1 ? undefined : end);
  const covered = matches(own[0]![3] ?? '', /(AC-\d+)/g);
  const criteria = specText.split('\n').filter((line) => covered.includes(/^- \*\*(AC-\d+):/.exec(line)?.[1] ?? ''));
  return createHash('sha256').update([...own.map((row) => row.join('|')), ...criteria.map(tidy)].join('\n')).digest('hex').slice(0, 8);
}

/** The case numbers and recorded case fingerprints in each test file. */
function taggedTests(root: string): Map<string, { ids: string[]; recorded: string[][] }> {
  const { find, read } = reader(root);
  return new Map(find('ai-test-flow-tests/tests/**/*.spec.ts').map((path) => {
    const text = read(path);
    const recorded = [...text.matchAll(/type: *['"]case['"], *description: *['"](TC-\d+) ([0-9a-f]{8})['"]/g)].map((match) => match.slice(1));
    return [path, { ids: matches(text, /@(TC-\d+)/g), recorded }];
  }));
}

/** Every tag needs its own recorded fingerprint, so that no test in a file stays unreviewed. */
const lacksFingerprint = ({ ids, recorded }: { ids: string[]; recorded: string[][] }, id: string) =>
  recorded.filter(([name]) => name === id).length < ids.filter((name) => name === id).length;

export function caseStatus(root: string, outcomes?: RunOutcomes): Map<string, CaseStatus> {
  const { find, read } = reader(root);
  const tests = [...taggedTests(root)];
  const result = new Map<string, CaseStatus>();
  for (const path of find('ai-test-flow-tests/specs/SPEC-*/test-cases.md')) {
    const specPath = `${dirname(path)}/spec.md`;
    const casesText = read(path);
    for (const id of matches(casesText, caseRow)) {
      const fingerprint = caseFingerprint(casesText, existsSync(join(root, specPath)) ? read(specPath) : '', id);
      const own = tests.filter(([, { ids }]) => ids.includes(id));
      const outdatedTests = own.filter(([, { recorded }]) => recorded.some(([name, value]) => name === id && value !== fingerprint)).map(([file]) => file);
      const broken = own.some(([, test]) => lacksFingerprint(test, id)) || (outcomes && !outcomes.tests.some((test) => test.id === id));
      const status = !own.length ? 'planned' : broken ? 'error' : outdatedTests.length ? 'outdated' : 'automated';
      result.set(id, { status, fingerprint, outdatedTests });
    }
  }
  return result;
}

export function checkTraceability(root: string, outcomes?: RunOutcomes, base?: string): string[] {
  const problems: string[] = [];
  const { find, read } = reader(root);
  const readJson = (path: string): any => {
    try {
      return JSON.parse(read(path));
    } catch {
      problems.push(`${path} is missing or not valid JSON`);
      return undefined;
    }
  };

  // An empty folder must not look like a project whose cases are all still planned.
  for (const [name, folder] of [['', root], ['base: ', base]] as const) {
    if (folder && !existsSync(join(folder, 'ai-test-flow-tests/package.json'))) {
      problems.push(`${name}ai-test-flow-tests is empty; clone the test repository into it`);
    } else if (folder && !reader(folder).find('ai-test-flow-tests/specs/SPEC-*/spec.md').length) {
      problems.push(`${name}ai-test-flow-tests has no specs`);
    }
  }
  const tests = taggedTests(root);
  const status = caseStatus(root);
  const cases = new Map<string, Case>();

  for (const path of find('ai-test-flow-tests/specs/SPEC-*/spec.md')) {
    const text = read(path);
    const spec = /^SPEC-\d+/.exec(basename(dirname(path)))?.[0] ?? '';
    if (!text.startsWith(`# ${spec}: `)) problems.push(`${path}: heading must start with "# ${spec}: "`);
    const criteria = matches(text, /^- \*\*(AC-\d+):\*\* \S/gm);
    if (criteria.length === 0) problems.push(`${path} has no acceptance criteria`);
    for (const id of new Set(criteria)) {
      if (criteria.filter((other) => other === id).length > 1) problems.push(`${path}: ${id} is defined twice`);
    }

    const casesPath = `${dirname(path)}/test-cases.md`;
    if (!existsSync(join(root, casesPath))) {
      problems.push(`${casesPath} is missing`);
      continue;
    }
    const casesText = read(casesPath);
    const covered = new Set<string>();
    for (const row of casesText.matchAll(caseRow)) {
      const id = row[1]!;
      const covers = matches(row[2]!, /(AC-\d+)/g);
      if (cases.has(id)) problems.push(`${casesPath}: ${id} is defined twice`);
      cases.set(id, { spec, criteria: covers });
      if (covers.length === 0) problems.push(`${casesPath}: ${id} covers no criterion`);
      for (const criterion of covers) {
        covered.add(criterion);
        if (!criteria.includes(criterion)) problems.push(`${casesPath}: ${id} covers unknown ${criterion}`);
      }
      if (outcomes && status.get(id)?.status !== 'planned' && !outcomes.tests.some((result) => result.id === id)) {
        problems.push(`${id} has no result in this run`);
      }
    }
    for (const id of criteria) if (!covered.has(id)) problems.push(`${path}: ${id} has no test case`);
  }

  for (const [id, before] of base ? caseStatus(base) : []) {
    if (before.status !== 'planned' && status.get(id)?.status === 'planned') problems.push(`${id} has lost its only test`);
  }

  // shortcut: one tag per file is enough; check each test once a file holds several.
  for (const [path, test] of tests) {
    const { ids } = test;
    if (ids.length === 0) problems.push(`${path} has no case tag`);
    // A case and its test are deleted together, which needs a file that belongs to one case.
    if (new Set(ids).size > 1) problems.push(`${path} names more than one case`);
    for (const id of new Set(ids)) {
      if (!cases.has(id)) problems.push(`${path} names unknown case ${id}`);
      else if (lacksFingerprint(test, id)) {
        problems.push(`${path}: each test of ${id} needs annotation: { type: 'case', description: '${id} ${status.get(id)!.fingerprint}' }`);
      }
    }
  }

  for (const folder of find('findings/F-*')) {
    const path = `${folder}/finding.json`;
    const finding = readJson(path);
    if (!finding) continue;
    if (finding.id !== basename(folder)) problems.push(`${path}: id must match its folder`);
    const testCase = cases.get(finding.case);
    if (!testCase) problems.push(`${path} names unknown case ${finding.case}`);
    else if (testCase.spec !== finding.spec) problems.push(`${path}: ${finding.case} does not belong to ${finding.spec}`);
    for (const { case: id } of finding.alsoCases ?? []) if (!cases.has(id)) problems.push(`${path} names unknown case ${id}`);
    if (!finding.criteria?.length) problems.push(`${path} names no criterion`);
    for (const id of finding.criteria ?? []) {
      if (testCase && !testCase.criteria.includes(id)) problems.push(`${path}: ${id} is not covered by ${finding.case}`);
    }
    if (!['open', 'filed', 'closed'].includes(finding.status)) problems.push(`${path}: status must be open, filed or closed`);

    const needed = finding.status === 'closed' ? ['file', 'close'] : finding.status === 'filed' ? ['file'] : [];
    const receipts = needed.map((action) => {
      const receiptPath = `${folder}/receipts/${action}.json`;
      const receipt = existsSync(join(root, receiptPath)) ? readJson(receiptPath) : undefined;
      const valid = receipt?.finding === finding.id && receipt.action === action && receipt.result === 'written' && receipt.workItem;
      if (!valid) problems.push(`${path} is ${finding.status} but has no valid ${action} receipt`);
      return valid ? receipt.workItem : undefined;
    });
    if (new Set(receipts.filter(Boolean)).size > 1) problems.push(`${path}: receipts name different work items`);
  }
  return problems;
}

if (import.meta.main) {
  const { positionals, values } = parseArgs({ allowPositionals: true, options: { base: { type: 'string' } } });
  const file = positionals[0];
  const outcomes = file ? JSON.parse(readFileSync(file, 'utf8')) : undefined;
  const problems = checkTraceability(process.cwd(), outcomes, values.base);
  for (const [id, { status, fingerprint, outdatedTests }] of caseStatus(process.cwd(), outcomes)) {
    console.log(`${id} ${status}`);
    for (const path of outdatedTests) console.log(`- ${path} was written for an earlier text of ${id}. After reviewing it, record '${id} ${fingerprint}'`);
  }
  for (const problem of problems) console.error(problem);
  console.log(problems.length ? `${problems.length} traceability problems.` : 'Every link is complete.');
  process.exitCode = problems.length ? 1 : 0;
}
