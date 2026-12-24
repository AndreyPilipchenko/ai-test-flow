// Playwright reporter: maps every test to one of six outcomes and writes them, redacted, to one file.
// An outcome says what happened, not why. Root cause analysis decides that, using the diagnostics.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { get } from 'node:http';
import { dirname } from 'node:path';
import { text } from 'node:stream/consumers';
import type { FullConfig, FullResult, Reporter, Suite, TestCase, TestError, TestResult, TestStep } from '@playwright/test/reporter';
import { redact } from './redact.ts';

export type Outcome = 'passed' | 'failed' | 'blocked' | 'timeout' | 'cancelled' | 'error';
export type Diagnostics = { checkedAt: string; healthy: boolean; status: number | null; body: string };
export type TestOutcome = {
  id: string | null;
  title: string;
  outcome: Outcome;
  startedAt: string | null;
  durationMs: number;
  errors: string[];
  /** State of the application right after a test that ran and did not pass. */
  diagnostics: Diagnostics | null;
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

// shortcut: http only, which covers local Docker and an SSH tunnel; add https if an app needs it.
// Not fetch(): its open connections crashed Node on Windows when Playwright exited right after a check.
function checkApp(url: string, healthyPattern: RegExp): Promise<Diagnostics> {
  const checkedAt = new Date().toISOString();
  return new Promise((resolve) => {
    const failed = (error: Error) => resolve({ checkedAt, healthy: false, status: null, body: redact(error.message || String(error)) });
    get(url, { agent: false, signal: AbortSignal.timeout(5000) }, (response) => {
      text(response).then((body) => {
        const status = response.statusCode ?? 0;
        const healthy = status >= 200 && status < 300 && healthyPattern.test(body);
        resolve({ checkedAt, healthy, status, body: redact(body.slice(0, 2000)) });
      }, failed);
    }).on('error', failed);
  });
}

export default class OutcomeReporter implements Reporter {
  private readonly outputFile: string;
  private readonly healthUrl: string | undefined;
  private readonly healthyPattern: RegExp;
  private readonly diagnostics = new Map<TestResult, Promise<Diagnostics>>();
  private suite?: Suite;
  private startedAt = new Date().toISOString();
  private readonly errors: string[] = [];

  constructor(options: { outputFile?: string; healthUrl?: string; healthyPattern?: RegExp }) {
    this.outputFile = options.outputFile ?? 'test-results/outcomes.json';
    this.healthUrl = options.healthUrl;
    // An app can answer 200 while its database is down, so the body counts too.
    this.healthyPattern = options.healthyPattern ?? /^/;
  }

  printsToStdio(): boolean {
    return true;
  }

  onBegin(_config: FullConfig, suite: Suite): void {
    this.suite = suite;
    this.startedAt = new Date().toISOString();
  }

  onTestEnd(_test: TestCase, result: TestResult): void {
    if (this.healthUrl && !['passed', 'skipped'].includes(result.status)) {
      this.diagnostics.set(result, checkApp(this.healthUrl, this.healthyPattern));
    }
  }

  onError(error: TestError): void {
    this.errors.push(redact(messageOf(error)));
  }

  async onEnd(run: FullResult): Promise<{ status: FullResult['status'] }> {
    const tests = await Promise.all((this.suite?.allTests() ?? []).map(async (test): Promise<TestOutcome> => {
      const result = test.results.at(-1);
      return {
        id: test.tags.map((tag) => /^@(TC-\d+)$/.exec(tag)?.[1]).find(Boolean) ?? null,
        title: redact(test.title),
        outcome: classify(test, result),
        startedAt: result?.startTime.toISOString() ?? null,
        durationMs: result?.duration ?? 0,
        errors: (result?.errors ?? []).map((error) => redact(messageOf(error))),
        diagnostics: (result && (await this.diagnostics.get(result))) ?? null,
        attachments: textAttachments(result),
      };
    }));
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
      if (test.diagnostics) {
        const { healthy, status, body } = test.diagnostics;
        console.log(`    app state: ${healthy ? 'healthy' : 'unhealthy'}, HTTP ${status ?? 'no answer'}: ${body}`);
      }
    }
    for (const error of this.errors) console.log(`run error: ${error}`);
    // Playwright treats skipped tests as fine; here an unproven case must not leave the run green.
    const green = run.status === 'passed' && tests.every(({ outcome }) => outcome === 'passed');
    return { status: green ? 'passed' : run.status === 'passed' ? 'failed' : run.status };
  }
}
