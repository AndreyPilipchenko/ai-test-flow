// Files or closes one bug, or creates one investigation task, in Azure DevOps after the owner approved its exact text in Slack.
// Contracts: docs/features/001-bug-approval/contracts/publish-command.md and 004-slack-approvals/contracts/approval.md
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { appendFileSync, existsSync, globSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, relative } from 'node:path';
import type { RunOutcomes } from '../src/core/outcome-reporter.ts';
import { knownSecrets, redact } from '../src/core/redact.ts';
import { runPython } from './run-python.ts';

const gate = 'azure-devops';
const approvalBot = 'ai-test-flow-approvals';
const agentBot = 'ai-test-flow-bot-ap[bot]';
const maxDraftBytes = 20_000_000;
const testWorkflow = '.github/workflows/checks.yml';
const rerunWorkflow = '.github/workflows/rerun.yml';
const closedState = 'Done';
const kinds = { file: 'file-bug', close: 'close-bug', task: 'create-task' } as const;
type Action = keyof typeof kinds;
const headings = { file: 'File a new bug', close: 'Close the bug', task: 'Create an investigation task' };

export type Context = {
  root: string;
  /** Where drafts are fetched from. */
  repositoryUrl: string;
  githubApi: string;
  azureApi: string;
  env: Record<string, string | undefined>;
  downloadEvidence: (run: string, folder: string) => void;
};
export type Preview = {
  finding: string;
  action: Action;
  title: string;
  text: string;
  testRun: string;
  version: string;
  commit: string;
  /** The file preview.json, and its SHA-256. */
  content: string;
  fingerprint: string;
};
type Item = { text: string; quote: string; name: string; link: string };
type Section = { title: string; folded: boolean; items: Item[] };
export type Receipt = {
  finding: string;
  action: Action;
  fingerprint: string;
  result: 'written' | 'uncertain' | 'not-written';
  reason: string | null;
  workItem: number | null;
  alreadyExisted: boolean;
  approvedBy: string;
  writeStartedAt: string;
  approvalRun: string;
  testRun: string | null;
  commit: string;
};

/** A plain reason to stop. Its message is safe to show. */
class Stop extends Error {}
class AzureError extends Error {
  readonly status: number | null;
  constructor(status: number | null) {
    super(status === null ? 'Azure DevOps did not answer' : `Azure DevOps answered HTTP ${status}`);
    this.status = status;
  }
}

const readText = (path: string) => readFileSync(path, 'utf8').replaceAll('\r\n', '\n');
// Only runs of the test repository are proof.
const testRepository = (env: Context['env']) => `${env['GITHUB_REPOSITORY_OWNER']}/ai-test-flow-tests`;
const runLink = ({ env }: Context, id: string, repository = env['GITHUB_REPOSITORY']) => `${env['GITHUB_SERVER_URL']}/${repository}/actions/runs/${id}`;

async function github(context: Context, path: string, repository = context.env['GITHUB_REPOSITORY']): Promise<any> {
  const response = await fetch(`${context.githubApi}/repos/${repository}${path}`, {
    headers: { authorization: `Bearer ${context.env['GH_TOKEN']}`, accept: 'application/vnd.github+json' },
    signal: AbortSignal.timeout(30_000),
  });
  if (!response.ok) throw new Stop(`GitHub answered HTTP ${response.status} for ${path}`);
  return response.json();
}

function checkStarter({ env }: Context): void {
  if (env['GITHUB_REF'] !== 'refs/heads/main') throw new Stop('Start this from main');
  const startedBy = (login: string | undefined, event: string) =>
    login && env['GITHUB_ACTOR'] === login && env['GITHUB_TRIGGERING_ACTOR'] === login && env['GITHUB_EVENT_NAME'] === event;
  const byAgent = ['file', 'task'].includes(env['ACTION']!) && startedBy(agentBot, 'repository_dispatch');
  if (!byAgent && !startedBy(env['GITHUB_REPOSITORY_OWNER'], 'workflow_dispatch')) {
    throw new Stop('Only the repository owner may start this, or the agent bot to file a bug or create a task');
  }
}

/** The approval means nothing if someone loosened the environment, so check it every time. */
async function checkGate(context: Context): Promise<void> {
  const settings = await github(context, `/environments/${gate}`);
  const branches = await github(context, `/environments/${gate}/deployment-branch-policies`);
  const custom = await github(context, `/environments/${gate}/deployment_protection_rules`);
  const apps = custom.custom_deployment_protection_rules.filter(({ enabled }: any) => enabled).map(({ app }: any) => app.slug);
  const strict =
    settings.can_admins_bypass === false &&
    settings.protection_rules.every(({ type }: any) => type === 'branch_policy') &&
    apps.length === 1 &&
    apps[0] === approvalBot &&
    settings.deployment_branch_policy?.custom_branch_policies === true &&
    branches.branch_policies.length === 1 &&
    branches.branch_policies[0].name === 'main' &&
    branches.branch_policies[0].type === 'branch';
  if (!strict) throw new Stop(`The approval gate "${gate}" must have the approval bot as only approver, allow only main, and not let admins skip it`);
}

/** Returns the evidence of a manual run on main of the test repository, straight from GitHub. */
async function fetchEvidence(context: Context, id: string): Promise<{ text: string; outcomes: RunOutcomes; cases: { id: string; status: string }[]; attempt: number }> {
  const repository = testRepository(context.env);
  const run = await github(context, `/actions/runs/${id}`, repository);
  if (run.path === rerunWorkflow) throw new Stop(`Run ${id} is a rerun, which only shows whether a failure is stable. Start ${testWorkflow} by hand on main`);
  const trusted =
    run.event === 'workflow_dispatch' &&
    run.status === 'completed' &&
    run.head_branch === 'main' &&
    run.head_repository?.full_name === repository &&
    run.path === testWorkflow;
  if (!trusted) throw new Stop(`Run ${id} is not a finished manual run of ${testWorkflow} on main of ${repository}`);

  const folder = mkdtempSync(join(tmpdir(), 'evidence-'));
  try {
    context.downloadEvidence(id, folder);
    const text = readText(join(folder, 'outcomes.json'));
    const { githubRun, testsCommit } = JSON.parse(readText(join(folder, 'run.json')));
    if (String(githubRun) !== id || testsCommit !== run.head_sha) throw new Stop(`The evidence of run ${id} names another run or commit`);
    const casesFile = join(folder, 'cases.json');
    return { text, outcomes: JSON.parse(text), cases: existsSync(casesFile) ? JSON.parse(readText(casesFile)) : [], attempt: run.run_attempt };
  } catch (error) {
    if (error instanceof Stop) throw error;
    throw new Stop(`Run ${id} has no usable evidence; it may have expired`);
  } finally {
    rmSync(folder, { recursive: true, force: true });
  }
}

/** Copies a draft from its bot branch into a folder of its own. Git reads it as data; nothing in it is run. */
function copyDraft({ root, repositoryUrl }: Context, id: string, target: string): string {
  const branch = `bot/finding-${id.toLowerCase()}`;
  const git = (...args: string[]) => execFileSync('git', args, { cwd: root, stdio: 'pipe', maxBuffer: 2 * maxDraftBytes });
  const list = (...args: string[]) => git(...args).toString('utf8').split('\0').filter(Boolean);
  try {
    git('fetch', '--quiet', '--no-tags', repositoryUrl, `refs/heads/${branch}`);
  } catch {
    throw new Stop(`${id} is neither on main nor on the branch ${branch}`);
  }
  const commit = git('rev-parse', 'FETCH_HEAD').toString('utf8').trim();
  const own = `findings/${id}/`;
  const foreign = list('diff', '--name-only', '--no-renames', '-z', `HEAD...${commit}`).filter((path) => !path.startsWith(own));
  if (foreign.length) throw new Stop(`The draft changes files outside ${own}`);

  const files = list('ls-tree', '-r', '-l', '-z', commit, '--', own).map((line) => {
    const [, mode, type, blob, size, path] = line.match(/^(\d+) (\w+) (\w+) +(\S+)\t([^]+)$/)!;
    return { ordinary: mode === '100644' && type === 'blob' && /^[\w./-]+$/.test(path!), blob: blob!, size: Number(size), path: path! };
  });
  if (files.some(({ ordinary }) => !ordinary)) throw new Stop('The draft may contain only ordinary files with simple names');
  if (files.some(({ path }) => path.startsWith(`${own}receipts/`))) throw new Stop('A draft cannot bring its own receipt');
  if (files.reduce((sum, { size }) => sum + size, 0) > maxDraftBytes) throw new Stop('The draft is too large');
  for (const { blob, path } of files) {
    mkdirSync(dirname(join(target, path)), { recursive: true });
    writeFileSync(join(target, path), git('cat-file', 'blob', blob));
  }
  return commit;
}

type OtherFailure = { id: string; what: string; errors: string[]; finding: string | undefined; hasResult: boolean };

/** Tests of the retest that did not pass and do not belong to this finding, with the finding on main that describes exactly this failure. */
function otherFailures(root: string, own: string[], outcomes: RunOutcomes, cases: { id: string; status: string }[]): OtherFailure[] {
  const described = globSync('findings/F-*/finding.json', { cwd: root }).flatMap((path) => {
    const finding = JSON.parse(readText(join(root, path)));
    const evidence = join(root, dirname(path), 'evidence', 'outcomes.json');
    const run = existsSync(evidence) ? JSON.parse(readText(evidence)) : { tests: [] };
    const names = [finding.case, ...(finding.alsoCases ?? []).map((also: any) => also.case)];
    return run.version === outcomes.version ? run.tests.filter(({ id }: any) => names.includes(id)).map((test: any) => ({ ...test, finding: finding.id })) : [];
  });
  const failed = outcomes.tests.filter(({ id, outcome }) => outcome !== 'passed' && !own.includes(id!)).map(({ id, outcome, errors }) => ({
    id: id!,
    what: outcome === 'failed' ? 'failed' : `ended with ${outcome}`,
    errors,
    // Two failures without an error text are not known to be the same.
    finding: described.find((test: any) => errors.length > 0 && test.id === id && JSON.stringify(test.errors) === JSON.stringify(errors))?.finding,
    hasResult: true,
  }));
  const missing = cases.filter(({ id, status }) => status !== 'planned' && !outcomes.tests.some((test) => test.id === id));
  return [...failed, ...missing.map(({ id }) => ({ id, what: 'has no result', errors: [], finding: undefined, hasResult: false }))];
}

const routeName = (cause: any) => `${String(cause.route).replaceAll('-', ' ').replace(/^./, (first) => first.toUpperCase())}, ${cause.confidence}`;

/** What helps to decide, with an address for every quote and file. All addresses are made here. */
function explain({ env }: Context, folder: string, finding: any, commit: string) {
  const evidence = join(folder, 'evidence');
  const base = `${env['GITHUB_SERVER_URL']}/${env['GITHUB_REPOSITORY']}/blob/${commit}/findings/${finding.id}`;
  const files = readdirSync(evidence, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => relative(evidence, join(entry.parentPath, entry.name)).replaceAll('\\', '/'))
    .sort();
  const read = (file: string) => (files.includes(file) ? readText(join(evidence, file)) : '');
  const address = (file: string, line?: number) => `${base}/evidence/${file}${line ? `${file.endsWith('.md') ? '?plain=1' : ''}#L${line}` : ''}`;
  const short = (file: string) => file.replace(/(^|\/)logs\//, '$1');
  const lineOf = (text: string, found: number) => (found < 0 ? undefined : text.slice(0, found).split('\n').length);

  const say = (text: unknown): Item => ({ text: String(text), quote: '', name: '', link: '' });
  const cite = ({ file, quote }: any, from = 0): Item => {
    const line = lineOf(read(file), read(file).indexOf(quote, from));
    return { text: '', quote: String(quote), name: `${short(file)}, line ${line}`, link: address(file, line) };
  };
  const show = (file: string): Item => ({ text: '', quote: '', name: `${short(file)}, ${read(file).trimEnd().split('\n').length} lines`, link: address(file) });
  const section = (title: string, items: Item[], folded = true): Section[] => (items.length ? [{ title, folded, items }] : []);

  const test = JSON.parse(read('outcomes.json')).tests.find(({ id }: any) => id === finding.case);
  const context = [
    ...section('What the test reported', (test?.errors ?? []).map((error: unknown) => ({ ...say(''), quote: String(error) })), false),
    ...finding.causes.flatMap((cause: any, index: number) => [
      ...section(`Cause ${index + 1}: ${routeName(cause)}`, [say(cause.summary)], false),
      ...(cause.proof ? section('Why it is confirmed', [say(cause.proof.check), ...cause.proof.evidence.map((quote: any) => cite(quote))], false) : []),
      ...(cause.whyProbable ? section('Why it is only probable', [say(cause.whyProbable)], false) : []),
      ...(cause.nextCheck ? section('What would prove or disprove it', [say(cause.nextCheck)], false) : []),
      ...[true, false].flatMap((supports) => {
        const quotes = cause.evidence.filter((quote: any) => (quote.supports === true) === supports);
        return section(`Speaks ${supports ? 'for' : 'against'} it: ${quotes.length}`, quotes.map((quote: any) => cite(quote)));
      }),
    ]),
    // Another test may have failed with the same text, so the search starts at the result of this one.
    ...(finding.alsoCases ?? []).flatMap((also: any) =>
      section(`Same cause: ${also.case}`, [cite(also, Math.max(0, read(also.file).search(new RegExp(`"id": ?"${also.case}"`))))], false)),
    ...section(`Remaining doubts: ${finding.doubts?.length}`, (finding.doubts ?? []).map(say)),
    ...section('Logs', files.filter((file) => file.endsWith('.log')).map(show)),
    ...section('Other evidence', files.filter((file) => !file.endsWith('.log')).map(show)),
  ];

  const references: Record<string, string> = {};
  const spec = read('spec.md');
  for (const match of spec.matchAll(/^- \*\*(AC-\d+):\*\*/gm)) references[match[1]!] = address('spec.md', lineOf(spec, match.index));
  const caseLine = /^TC-\d+$/.test(finding.case) ? lineOf(read('test-cases.md'), read('test-cases.md').search(new RegExp(`\\b${finding.case}\\b`))) : undefined;
  if (caseLine) references[finding.case] = address('test-cases.md', caseLine);
  const specId = spec.match(/^# (SPEC-\d+)\b/)?.[1];
  if (specId) references[specId] = address('spec.md');
  const page = `${base}/${existsSync(join(folder, 'finding.md')) ? 'finding.md' : 'finding.json'}`;
  references[finding.id] = page;
  return { context, references, page };
}

export async function preview(context: Context): Promise<Preview> {
  const drafts = mkdtempSync(join(tmpdir(), 'draft-'));
  try {
    return await buildPreview(context, drafts);
  } finally {
    rmSync(drafts, { recursive: true, force: true });
  }
}

async function buildPreview(context: Context, drafts: string): Promise<Preview> {
  const { env } = context;
  checkStarter(context);
  const id = env['FINDING'] ?? '';
  const action = env['ACTION'];
  const retestRun = env['RETEST_RUN'] ?? '';
  if (!/^F-\d+$/.test(id)) throw new Stop('FINDING must look like F-001');
  if (action !== 'file' && action !== 'close' && action !== 'task') throw new Stop('ACTION must be file, close or task');
  await checkGate(context);

  // A finding on main was reviewed there. Only a new one is read from its bot branch.
  const onMain = existsSync(join(context.root, 'findings', id, 'finding.json'));
  const commit = onMain ? env['GITHUB_SHA'] ?? '' : copyDraft(context, id, drafts);
  const folder = join(onMain ? context.root : drafts, 'findings', id);
  if (!existsSync(join(folder, 'finding.json'))) throw new Stop(`${id} has no finding.json`);
  const finding = JSON.parse(readText(join(folder, 'finding.json')));
  const check = runPython('check_finding.py', [folder]);
  const problems = check.stderr.split(/\r?\n/).filter(Boolean).map((line) => line.replace(`${folder}: `, ''));
  if (check.status !== 0 && !problems.length) problems.push('the check stopped without a reason');
  if (finding.id !== id) problems.push('The id does not match its folder');
  if (problems.length) throw new Stop(`${id} fails the finding check: ${problems.join('; ')}`);
  const unknown = finding.causes[0].route === 'unknown';
  if (action === 'task' && !unknown) throw new Stop(`A task is only for an unknown cause, and ${id} has a known one`);
  if (action === 'file' && unknown) throw new Stop(`The cause of ${id} is unknown. Create a task instead of a bug`);
  if (action !== 'task' && !finding.causes.some(({ route }: any) => route === 'product-defect')) throw new Stop(`${id} has no product defect as a cause`);

  const receipt = (name: string) => {
    const path = join(folder, 'receipts', `${name}.json`);
    const value = existsSync(path) ? JSON.parse(readText(path)) : undefined;
    return value?.result === 'written' && Number.isInteger(value.workItem) ? value : undefined;
  };
  const testRunLink = (run: string) => runLink(context, run, testRepository(env));
  const alsoCases: string[] = (finding.alsoCases ?? []).map((also: any) => also.case);
  const lines = [`Finding: ${id}`, `Test case: ${finding.case}`, ...(alsoCases.length ? [`Other tests with this cause: ${alsoCases.join(', ')}`] : [])];
  const notes: string[] = [];
  const warnings: Section[] = [];
  // Failures without a finding. Slack offers Investigate for them.
  const investigate: string[] = [];
  let title: string;
  let text: string;
  let version: string;
  let testRun: string;

  if (action !== 'close') {
    if (retestRun) throw new Stop('Name a retest run only when closing');
    const done = receipt(action);
    if (done) throw new Stop(action === 'file' ? `${id} was already filed as bug ${done.workItem}` : `${id} already has task ${done.workItem}`);
    const evidence = join(folder, 'evidence');
    testRun = String(existsSync(join(evidence, 'run.json')) ? JSON.parse(readText(join(evidence, 'run.json'))).githubRun : '');
    if (!/^\d+$/.test(testRun)) throw new Stop(`The evidence of ${id} names no GitHub run`);
    // The finding was written by an agent, so its copy must equal the original.
    const original = await fetchEvidence(context, testRun);
    if (!existsSync(join(evidence, 'outcomes.json')) || original.text !== readText(join(evidence, 'outcomes.json'))) {
      throw new Stop(`outcomes.json of ${id} differs from the evidence of run ${testRun}`);
    }
    version = original.outcomes.version ?? 'unknown';
    const [heading, ...body] = readText(join(folder, action === 'file' ? 'bug.md' : 'task.md')).split('\n');
    title = heading!.replace(/^# /, '').trim();
    text = [body.join('\n').trim(), '', ...lines, `${action === 'file' ? 'Affected' : 'Tested'} version: ${version}`, `Test run: ${testRunLink(testRun)}`].join('\n');
  } else {
    if (!/^\d+$/.test(retestRun)) throw new Stop('RETEST_RUN must be the number of the passing run');
    if (receipt('close')) throw new Stop(`${id} was already closed`);
    if (!finding.fixedVersion) throw new Stop(`${id} names no fixedVersion`);
    testRun = retestRun;
    version = finding.fixedVersion;
    const { outcomes, cases, attempt } = await fetchEvidence(context, testRun);
    // GitHub's own button does the same as Rerun: it repeats a run until it passes.
    if (attempt > 1) throw new Stop(`Run ${testRun} was repeated (attempt ${attempt}), which only shows whether a failure is stable. Start ${testWorkflow} by hand on main`);
    if (outcomes.version !== version) throw new Stop(`Run ${testRun} tested ${outcomes.version}, but the fixed version is ${version}`);
    for (const testCase of [finding.case, ...alsoCases]) {
      const results = outcomes.tests.filter((test) => test.id === testCase);
      if (!results.length || results.some(({ outcome }) => outcome !== 'passed')) {
        throw new Stop(`${testCase} did not pass in run ${testRun}`);
      }
      // A test of an earlier text of the case may pass although the approved case would fail.
      const status = cases.find(({ id }) => id === testCase)?.status;
      if (!status) throw new Stop(`The evidence of run ${testRun} does not say whether the test of ${testCase} was up to date`);
      if (status !== 'automated') throw new Stop(`${testCase} was ${status} in run ${testRun}`);
    }
    // Tests without a number check the application itself.
    if (outcomes.tests.some(({ id, outcome }) => id === null && outcome !== 'passed')) throw new Stop(`The application was not healthy in run ${testRun}`);
    // The owner decides whether another failure is a different problem. Code cannot know it.
    for (const other of otherFailures(context.root, [finding.case, ...alsoCases], outcomes, cases)) {
      notes.push(`Not part of this bug: ${other.id} ${other.what}, ${other.finding ? `see ${other.finding}` : 'no finding yet'}`);
      if (!other.finding && other.hasResult) investigate.push(other.id);
      const page = `findings/${other.finding}/${existsSync(join(context.root, 'findings', String(other.finding), 'finding.md')) ? 'finding.md' : 'finding.json'}`;
      warnings.push({
        title: other.finding ? `${other.id} also ${other.what}. ${other.finding} describes it` : `Warning: ${other.id} also ${other.what}, and no finding describes it`,
        folded: false,
        items: [
          other.finding
            ? { text: '', quote: '', name: other.finding, link: `${env['GITHUB_SERVER_URL']}/${env['GITHUB_REPOSITORY']}/blob/${env['GITHUB_SHA']}/${page}` }
            : {
                text: `Approve only if this is a different problem. ${other.hasResult ? `To find the cause, press Investigate. It starts the root cause agent for ${other.id}` : 'There is no result to analyse'}.`,
                quote: '', name: '', link: '',
              },
          ...other.errors.map((error) => ({ text: '', quote: error, name: `Retest, run ${testRun}`, link: testRunLink(testRun) })),
        ],
      });
    }
    title = `Close the bug of ${id}`;
    text = ['Retest passed.', '', ...lines, `Fixed version: ${version}`, ...notes, `Test run: ${testRunLink(testRun)}`].join('\n');
  }

  if (redact(`${title}\n${text}`, knownSecrets(env)) !== `${title}\n${text}`) throw new Stop('The text seems to contain a secret');
  const { page, ...explained } = explain(context, folder, finding, commit);
  explained.context.unshift(...warnings);
  const links = { Finding: page, [action === 'close' ? 'Retest' : 'Failed run']: testRunLink(testRun) };
  const content = `${JSON.stringify({ kind: kinds[action], source: id, commit, title, text, ...explained, links, investigate }, null, 2)}\n`;
  const fingerprint = createHash('sha256').update(content).digest('hex');
  return { finding: id, action, title, text, testRun: testRunLink(testRun), version, commit, content, fingerprint };
}

// Azure DevOps stores HTML; plain text with line breaks can be compared exactly after reading it back.
const entities: Record<string, string> = { amp: '&', lt: '<', gt: '>', quot: '"', nbsp: ' ' };
const toHtml = (text: string) =>
  text.replace(/[&<>"]/g, (char) => `&${Object.keys(entities).find((name) => entities[name] === char)};`).replaceAll('\n', '<br>');
const fromHtml = (html: string) =>
  html
    .replace(/<br\s*\/?>/gi, '\n')
    .replace(/<[^>]*>/g, '')
    .replace(/&#(\d+);/g, (_, code) => String.fromCodePoint(Number(code)))
    .replace(/&(lt|gt|quot|nbsp|amp);/g, (_, name) => entities[name]!)
    .replaceAll(' ', ' ')
    .trim();

function azureClient({ env, azureApi }: Context) {
  const { AZURE_DEVOPS_ORG: org, AZURE_DEVOPS_PROJECT: project, AZURE_DEVOPS_TOKEN: token } = env;
  if (!org || !project || !token) throw new Stop('AZURE_DEVOPS_ORG, AZURE_DEVOPS_PROJECT and AZURE_DEVOPS_TOKEN must be set in the environment');
  const name = org.replace(/^https:\/\/dev\.azure\.com\//, '').replace(/\/+$/, '');
  const base = `${azureApi}/${encodeURIComponent(name)}/${encodeURIComponent(project)}/_apis/wit`;
  return async (method: string, path: string, body?: object, version = '7.1'): Promise<any> => {
    let response: Response;
    let text: string;
    try {
      response = await fetch(`${base}/${path}${path.includes('?') ? '&' : '?'}api-version=${version}`, {
        method,
        redirect: 'manual',
        signal: AbortSignal.timeout(30_000),
        headers: {
          authorization: `Basic ${Buffer.from(`:${token}`).toString('base64')}`,
          'content-type': Array.isArray(body) ? 'application/json-patch+json' : 'application/json',
        },
        ...(body ? { body: JSON.stringify(body) } : {}),
      });
      text = await response.text();
    } catch {
      throw new AzureError(null);
    }
    // An invalid token leads to a sign-in page: a redirect, or 203 with HTML.
    if (response.status !== 200) throw new AzureError(response.status);
    return JSON.parse(text);
  };
}

const add = (field: string, value: string) => ({ op: 'add', path: `/fields/${field}`, value });

/** Call only after the owner's approval. Makes at most one change and never retries it. */
export async function write(context: Context): Promise<Receipt> {
  const { env } = context;
  const writeStartedAt = new Date().toISOString();
  checkStarter(context);
  await checkGate(context);
  const owner = env['GITHUB_REPOSITORY_OWNER']!;
  const reviews = await github(context, `/actions/runs/${env['GITHUB_RUN_ID']}/approvals`);
  const decisions = reviews.filter((review: any) => review.environments.some(({ name }: any) => name === gate));
  const [decision] = decisions;
  if (decisions.length !== 1 || decision.state !== 'approved' || decision.user?.login !== `${approvalBot}[bot]`) {
    throw new Stop('This run was not approved exactly once by the approval bot');
  }

  const receipt: Receipt = {
    finding: env['FINDING'] ?? '',
    action: env['ACTION'] as Receipt['action'],
    fingerprint: '',
    result: 'not-written',
    reason: null,
    workItem: null,
    alreadyExisted: false,
    approvedBy: owner,
    writeStartedAt,
    approvalRun: runLink(context, env['GITHUB_RUN_ID']!),
    testRun: null,
    commit: env['GITHUB_SHA'] ?? '',
  };
  let progress: 'before' | 'sent' | 'accepted' = 'before';
  const change = async (method: string, path: string, body: object) => {
    progress = 'sent';
    const item = await azure(method, path, body);
    progress = 'accepted';
    receipt.workItem = item.id;
  };
  let azure: ReturnType<typeof azureClient>;

  try {
    const request = await preview(context);
    Object.assign(receipt, { testRun: request.testRun, commit: request.commit, fingerprint: request.fingerprint });
    if (decision.comment !== `Approved in Slack by ${owner}. Fingerprint: ${request.fingerprint}`) throw new Stop('The text changed after the preview');
    azure = azureClient(context);
    const tag = `ai-test-flow-${request.finding}`;
    const [type, textField] = request.action === 'task' ? ['Task', 'System.Description'] : ['Bug', 'Microsoft.VSTS.TCM.ReproSteps'];
    const belongs = (item: any) =>
      item.fields['System.WorkItemType'] === type && (item.fields['System.Tags'] ?? '').split(/;\s*/).includes(tag);
    const read = (id: number) => azure('GET', `workitems/${id}`);
    const query = `SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project AND [System.Tags] CONTAINS '${tag}'`;
    const found = [];
    for (const { id } of (await azure('POST', 'wiql', { query })).workItems) found.push(await read(id));
    const existing = found.filter(belongs);

    if (request.action !== 'close') {
      const matches = (item: any) =>
        item.fields['System.Title'] === request.title && fromHtml(item.fields[textField!] ?? '') === request.text;
      if (existing.length) {
        const ids = existing.map(({ id }) => id).join(', ');
        if (existing.length > 1) throw new Stop(`Several work items of type ${type} exist for ${request.finding}: ${ids}`);
        if (!matches(existing[0])) throw new Stop(`${type} ${ids} already exists for ${request.finding}, with different text`);
        return { ...receipt, result: 'written', workItem: existing[0].id, alreadyExisted: true };
      }
      const fields = [
        add('System.Title', request.title),
        add(textField!, toHtml(request.text)),
        add('System.Tags', tag),
      ];
      await azure('POST', `workitems/$${type}?validateOnly=true`, fields);
      await change('POST', `workitems/$${type}`, fields);
      const stored = await read(receipt.workItem!);
      if (!belongs(stored) || !matches(stored)) throw new Stop(`${type} ${stored.id} was created, but differs from the approved text`);
    } else {
      if (existing.length !== 1) throw new Stop(`There must be exactly one bug for ${request.finding}, found ${existing.length}`);
      const [item] = existing;
      const { id } = item;
      const state = item.fields['System.State'];
      receipt.workItem = id;
      if (state === closedState || state === 'Removed') throw new Stop(`Bug ${id} is already ${state}`);
      await change('PATCH', `workitems/${id}`, [
        { op: 'test', path: '/rev', value: item.rev },
        add('System.State', closedState),
        add('System.History', toHtml(request.text)),
      ]);
      const stored = await read(id);
      const { comments } = await azure('GET', `workItems/${id}/comments`, undefined, '7.1-preview.4');
      const noted = comments.some(({ text }: any) => fromHtml(text) === request.text);
      if (stored.fields['System.State'] !== closedState || !noted) throw new Stop(`Bug ${id} was changed, but does not show the approved closing note`);
    }
    return { ...receipt, result: 'written' };
  } catch (error) {
    // Only a clear refusal (below 500) proves that nothing was written.
    const status = error instanceof AzureError ? error.status : null;
    const refused = (progress as string) === 'sent' && status !== null && status < 500 && status !== 408;
    const result = progress === 'before' || refused ? 'not-written' : 'uncertain';
    const safe = error instanceof Stop || error instanceof AzureError;
    return { ...receipt, result, reason: safe ? error.message : `Unexpected ${(error as Error).name}` };
  }
}

function summary(request: Preview): string {
  const longest = Math.max(2, ...(request.text.match(/`+/g) ?? []).map(({ length }) => length));
  const fence = '`'.repeat(longest + 1);
  return [
    `## ${headings[request.action]} for ${request.finding}`,
    '',
    'Nothing has been written yet. Approve in Slack, and only if this exact text is right.',
    '',
    '**Title**', '', `${fence}text`, request.title, fence, '',
    '**Text**', '', `${fence}text`, request.text, fence, '',
    `Version: ${request.version}`, '', `Test run: ${request.testRun}`, '', `Fingerprint: \`${request.fingerprint}\``, '',
  ].join('\n');
}

if (import.meta.main) {
  const { env } = process;
  const context: Context = {
    root: process.cwd(),
    repositoryUrl: `${env['GITHUB_SERVER_URL']}/${env['GITHUB_REPOSITORY']}.git`,
    githubApi: env['GITHUB_API_URL'] ?? 'https://api.github.com',
    azureApi: 'https://dev.azure.com',
    env,
    downloadEvidence: (run, folder) =>
      void execFileSync('gh', ['run', 'download', run, '--repo', testRepository(env), '--name', 'evidence', '--dir', folder], { stdio: 'pipe' }),
  };
  const report = (text: string) => {
    console.log(text);
    if (env['GITHUB_STEP_SUMMARY']) appendFileSync(env['GITHUB_STEP_SUMMARY'], `${text}\n`);
  };
  try {
    if (process.argv[2] === 'preview') {
      const request = await preview(context);
      report(summary(request));
      writeFileSync('preview.json', request.content);
    } else if (process.argv[2] === 'write') {
      const receipt = await write(context);
      mkdirSync('receipt', { recursive: true });
      writeFileSync(`receipt/${receipt.action}.json`, `${JSON.stringify(receipt, null, 2)}\n`);
      report(`Result: **${receipt.result}**${receipt.workItem ? `, work item ${receipt.workItem}` : ''}. ${receipt.reason ?? ''}`);
      if (receipt.result !== 'written') process.exitCode = 1;
    } else {
      throw new Stop('Usage: publish-bug.ts preview|write');
    }
  } catch (error) {
    // Unknown errors may quote an address or a response, so only their type is shown.
    report(`Stopped, nothing written: ${error instanceof Stop ? error.message : `unexpected ${(error as Error).name}`}`);
    process.exitCode = 1;
  }
}
