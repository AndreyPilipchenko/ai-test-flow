// Playwright reporter: maps every test to one of six outcomes and writes them, redacted, to one file.
// Only "failed" suggests a product defect.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';
import type { FullConfig, FullResult, Reporter, Suite, TestCase, TestError, TestResult, TestStep } from '@playwright/test/reporter';
import { redact } from './redact.ts';

export type Outcome = 'passed' | 'failed' | 'blocked' | 'timeout' | 'cancelled' | 'error';
export type TestOutcome = {
  id: string | null;
  title: string;
  outcome: Outcome;
  durationMs: number;
  errors: string[];
  attachments: { name: string; text: string }[];
};
export type RunOutcomes = { version: string | null; startedAt: string; errors: string[]; tests: TestOutcome[] };

const messageOf = (error: TestError) => (error.message ?? error.value ?? 'Unknown error').replace(/\x1b\[[0-9;]*m/g, '');

function assertionErrors(steps: TestStep[]): (string | undefined)[] {
  return steps
    .filter((step) => step.category !== 'hook' && step.category !== 'fixture')
    .flatMap((step) => [...(step.category === 'expect' && step.error ? [step.error.message] : []), ...assertionErrors(step.steps)]);
}

function classify(test: TestCase, result: TestResult | undefined): Outcome {
  if (!result || result.status === 'skipped') return 'blocked';
  if (result.status === 'passed') return 'passed';
  if (result.status === 'interrupted') return 'cancelled';
  if (test.parent.project()?.name === 'setup') return 'blocked';
  if (result.status === 'timedOut') return 'timeout';
  // An assertion the test caught does not count; it must be an error that ended or marked the test.
  const failedAssertions = assertionErrors(result.steps);
  return result.errors.some((error) => failedAssertions.includes(error.message)) ? 'failed' : 'error';
}

function textAttachments(result: TestResult | undefined): { name: string; text: string }[] {
  return (result?.attachments ?? [])
    .filter(({ contentType }) => /^text\/|^application\/json/.test(contentType))
    .map(({ name, body, path }) => ({
      name: redact(name),
      text: redact(body?.toString('utf8') ?? (path ? readFileSync(path, 'utf8') : '')),
    }));
}

export default class OutcomeReporter implements Reporter {
  private readonly outputFile: string;
  private suite?: Suite;
  private startedAt = new Date().toISOString();
  private readonly errors: string[] = [];

  constructor(options: { outputFile?: string }) {
    this.outputFile = options.outputFile ?? 'test-results/outcomes.json';
  }

  printsToStdio(): boolean {
    return true;
  }

  onBegin(_config: FullConfig, suite: Suite): void {
    this.suite = suite;
    this.startedAt = new Date().toISOString();
  }

  onError(error: TestError): void {
    this.errors.push(redact(messageOf(error)));
  }

  async onEnd(run: FullResult): Promise<{ status: FullResult['status'] }> {
    const tests = (this.suite?.allTests() ?? []).map((test): TestOutcome => {
      const result = test.results.at(-1);
      return {
        id: test.tags.map((tag) => /^@(TC-\d+)$/.exec(tag)?.[1]).find(Boolean) ?? null,
        title: redact(test.title),
        outcome: classify(test, result),
        durationMs: result?.duration ?? 0,
        errors: (result?.errors ?? []).map((error) => redact(messageOf(error))),
        attachments: textAttachments(result),
      };
    });
    const report: RunOutcomes = {
      version: process.env['AUT_VERSION'] || null,
      startedAt: this.startedAt,
      errors: this.errors,
      tests,
    };
    mkdirSync(dirname(this.outputFile), { recursive: true });
    writeFileSync(this.outputFile, `${JSON.stringify(report, null, 2)}\n`);

    for (const test of tests) {
      console.log(`${test.id ?? 'no case'} ${test.outcome}: ${test.title} (${test.durationMs} ms)`);
      for (const error of test.errors) console.log(error.replace(/^/gm, '    '));
    }
    for (const error of this.errors) console.log(`run error: ${error}`);
    // Playwright treats skipped tests as fine; here an unproven case must not leave the run green.
    const green = run.status === 'passed' && tests.every(({ outcome }) => outcome === 'passed');
    return { status: green ? 'passed' : run.status === 'passed' ? 'failed' : run.status };
  }
}
