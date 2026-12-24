// Checks every link: criterion -> case -> test -> result, and finding -> case -> bug receipts.
// Usage: node scripts/traceability.ts [outcomes.json]
import { existsSync, globSync, readFileSync } from 'node:fs';
import { basename, dirname, join } from 'node:path';
import type { RunOutcomes } from '../src/core/outcome-reporter.ts';

type Case = { spec: string; criteria: string[] };

const matches = (text: string, pattern: RegExp) => [...text.matchAll(pattern)].map((match) => match[1]!);
const listed = (text: string, label: string) =>
  matches(new RegExp(`^- \\*\\*${label}:\\*\\*(.*)$`, 'm').exec(text)?.[1] ?? '', /(TC-\d+)/g);

export function checkTraceability(root: string, outcomes?: RunOutcomes): string[] {
  const problems: string[] = [];
  const find = (pattern: string) => globSync(pattern, { cwd: root }).map((path) => path.replaceAll('\\', '/')).sort();
  const read = (path: string) => readFileSync(join(root, path), 'utf8').replaceAll('\r\n', '\n');
  const readJson = (path: string): any => {
    try {
      return JSON.parse(read(path));
    } catch {
      problems.push(`${path} is missing or not valid JSON`);
      return undefined;
    }
  };

  const tests = new Map(find('tests/**/*.spec.ts').map((path) => [path, matches(read(path), /@(TC-\d+)/g)]));
  const tested = new Set([...tests.values()].flat());
  const cases = new Map<string, Case>();

  for (const path of find('specs/SPEC-*/spec.md')) {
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
    const automated = listed(casesText, 'Automated');
    const planned = listed(casesText, 'Planned');
    const covered = new Set<string>();
    for (const row of casesText.matchAll(/^\| *(TC-\d+) *\|[^|]*\|([^|]*)\|/gm)) {
      const id = row[1]!;
      const covers = matches(row[2]!, /(AC-\d+)/g);
      if (cases.has(id)) problems.push(`${casesPath}: ${id} is defined twice`);
      cases.set(id, { spec, criteria: covers });
      if (covers.length === 0) problems.push(`${casesPath}: ${id} covers no criterion`);
      for (const criterion of covers) {
        covered.add(criterion);
        if (!criteria.includes(criterion)) problems.push(`${casesPath}: ${id} covers unknown ${criterion}`);
      }
      if (automated.includes(id) === planned.includes(id)) {
        problems.push(`${casesPath}: ${id} must be listed as either Automated or Planned`);
      } else if (automated.includes(id) && !tested.has(id)) {
        problems.push(`${id} is automated but has no test`);
      } else if (planned.includes(id) && tested.has(id)) {
        problems.push(`${id} is planned but already has a test`);
      }
      if (outcomes && automated.includes(id) && !outcomes.tests.some((result) => result.id === id)) {
        problems.push(`${id} has no result in this run`);
      }
    }
    for (const id of criteria) if (!covered.has(id)) problems.push(`${path}: ${id} has no test case`);
  }

  // shortcut: one tag per file is enough; check each test once a file holds several.
  for (const [path, ids] of tests) {
    if (ids.length === 0) problems.push(`${path} has no case tag`);
    for (const id of ids) if (!cases.has(id)) problems.push(`${path} names unknown case ${id}`);
  }

  for (const folder of find('findings/F-*')) {
    const path = `${folder}/finding.json`;
    const finding = readJson(path);
    if (!finding) continue;
    if (finding.id !== basename(folder)) problems.push(`${path}: id must match its folder`);
    const testCase = cases.get(finding.case);
    if (!testCase) problems.push(`${path} names unknown case ${finding.case}`);
    else if (testCase.spec !== finding.spec) problems.push(`${path}: ${finding.case} does not belong to ${finding.spec}`);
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
  const file = process.argv[2];
  const problems = checkTraceability(process.cwd(), file ? JSON.parse(readFileSync(file, 'utf8')) : undefined);
  for (const problem of problems) console.error(problem);
  console.log(problems.length ? `${problems.length} traceability problems.` : 'Every link is complete.');
  process.exitCode = problems.length ? 1 : 0;
}
