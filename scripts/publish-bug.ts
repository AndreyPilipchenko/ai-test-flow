// Files or closes one bug in Azure DevOps after the owner approved its exact text.
// Contract: docs/features/001-bug-approval/contracts/publish-command.md
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { appendFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import type { RunOutcomes } from '../src/core/outcome-reporter.ts';
import { knownSecrets, redact } from '../src/core/redact.ts';
import { checkFinding } from './check-finding.ts';

const gate = 'azure-devops';
const testWorkflow = '.github/workflows/checks.yml';
const closedState = 'Done';

export type Context = {
  root: string;
  githubApi: string;
  azureApi: string;
  env: Record<string, string | undefined>;
  downloadEvidence: (run: string, folder: string) => void;
};
export type Preview = {
  finding: string;
  action: 'file' | 'close';
  workItem: number | null;
  title: string;
  text: string;
  testRun: string;
  version: string;
  fingerprint: string;
};
export type Receipt = {
  finding: string;
  action: 'file' | 'close';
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
  const owner = env['GITHUB_REPOSITORY_OWNER'];
  if (!owner || env['GITHUB_ACTOR'] !== owner || env['GITHUB_TRIGGERING_ACTOR'] !== owner) {
    throw new Stop('Only the repository owner may start this');
  }
}

/** The approval means nothing if someone loosened the environment, so check it every time. */
async function checkGate(context: Context): Promise<void> {
  const settings = await github(context, `/environments/${gate}`);
  const branches = await github(context, `/environments/${gate}/deployment-branch-policies`);
  const rules = settings.protection_rules ?? [];
  const reviewers = rules
    .filter(({ type }: any) => type === 'required_reviewers')
    .flatMap((rule: any) => rule.reviewers.map(({ reviewer }: any) => reviewer.login ?? reviewer.slug));
  const strict =
    settings.can_admins_bypass === false &&
    reviewers.length === 1 &&
    reviewers[0] === context.env['GITHUB_REPOSITORY_OWNER'] &&
    settings.deployment_branch_policy?.custom_branch_policies === true &&
    branches.branch_policies.length === 1 &&
    branches.branch_policies[0].name === 'main';
  if (!strict) throw new Stop(`The approval gate "${gate}" must have the owner as only reviewer, allow only main, and not let admins skip it`);
}

/** Returns the evidence of a manual run on main of the test repository, straight from GitHub. */
async function fetchEvidence(context: Context, id: string): Promise<{ text: string; outcomes: RunOutcomes; cases: { id: string; status: string }[] }> {
  const repository = testRepository(context.env);
  const run = await github(context, `/actions/runs/${id}`, repository);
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
    return { text, outcomes: JSON.parse(text), cases: existsSync(casesFile) ? JSON.parse(readText(casesFile)) : [] };
  } catch (error) {
    if (error instanceof Stop) throw error;
    throw new Stop(`Run ${id} has no usable evidence; it may have expired`);
  } finally {
    rmSync(folder, { recursive: true, force: true });
  }
}

export async function preview(context: Context): Promise<Preview> {
  const { env } = context;
  checkStarter(context);
  const id = env['FINDING'] ?? '';
  const action = env['ACTION'];
  const retestRun = env['RETEST_RUN'] ?? '';
  if (!/^F-\d+$/.test(id)) throw new Stop('FINDING must look like F-001');
  if (action !== 'file' && action !== 'close') throw new Stop('ACTION must be file or close');
  await checkGate(context);

  const folder = join(context.root, 'findings', id);
  if (!existsSync(join(folder, 'finding.json'))) throw new Stop(`${id} does not exist on main`);
  const finding = JSON.parse(readText(join(folder, 'finding.json')));
  const problems = checkFinding(folder, finding);
  if (finding.id !== id) problems.push('The id does not match its folder');
  if (problems.length) throw new Stop(`${id} fails the finding check: ${problems.join('; ')}`);
  if (!finding.causes.some(({ route }: any) => route === 'product-defect')) throw new Stop(`${id} has no product defect as a cause`);

  const receipt = (name: string) => {
    const path = join(folder, 'receipts', `${name}.json`);
    const value = existsSync(path) ? JSON.parse(readText(path)) : undefined;
    return value?.result === 'written' && Number.isInteger(value.workItem) ? value : undefined;
  };
  const filed = receipt('file');
  const testRunLink = (run: string) => runLink(context, run, testRepository(env));
  const lines = [`Finding: ${id}`, `Test case: ${finding.case}`];
  let title: string;
  let text: string;
  let version: string;
  let testRun: string;

  if (action === 'file') {
    if (retestRun) throw new Stop('Name a retest run only when closing');
    if (filed) throw new Stop(`${id} was already filed as bug ${filed.workItem}`);
    const evidence = join(folder, 'evidence');
    testRun = String(existsSync(join(evidence, 'run.json')) ? JSON.parse(readText(join(evidence, 'run.json'))).githubRun : '');
    if (!/^\d+$/.test(testRun)) throw new Stop(`The evidence of ${id} names no GitHub run`);
    // The finding was written by an agent, so its copy must equal the original.
    if ((await fetchEvidence(context, testRun)).text !== readText(join(evidence, 'outcomes.json'))) {
      throw new Stop(`outcomes.json of ${id} differs from the evidence of run ${testRun}`);
    }
    version = finding.affectedVersion;
    const [heading, ...body] = readText(join(folder, 'bug.md')).split('\n');
    title = heading!.replace(/^# /, '').trim();
    text = [body.join('\n').trim(), '', ...lines, `Affected version: ${version}`, `Test run: ${testRunLink(testRun)}`].join('\n');
  } else {
    if (!/^\d+$/.test(retestRun)) throw new Stop('RETEST_RUN must be the number of the passing run');
    if (!filed) throw new Stop(`${id} has no receipt for a filed bug on main`);
    if (receipt('close')) throw new Stop(`${id} was already closed`);
    if (!finding.fixedVersion) throw new Stop(`${id} names no fixedVersion`);
    testRun = retestRun;
    version = finding.fixedVersion;
    const { outcomes, cases } = await fetchEvidence(context, testRun);
    if (outcomes.version !== version) throw new Stop(`Run ${testRun} tested ${outcomes.version}, but the fixed version is ${version}`);
    const results = outcomes.tests.filter((test) => test.id === finding.case);
    if (!results.length || results.some(({ outcome }) => outcome !== 'passed')) {
      throw new Stop(`${finding.case} did not pass in run ${testRun}`);
    }
    // A test of an earlier text of the case may pass although the approved case would fail.
    const status = cases.find(({ id }) => id === finding.case)?.status;
    if (!status) throw new Stop(`The evidence of run ${testRun} does not say whether the test of ${finding.case} was up to date`);
    if (status !== 'automated') throw new Stop(`${finding.case} was ${status} in run ${testRun}`);
    title = `Close bug ${filed.workItem}`;
    text = ['Retest passed.', '', ...lines, `Fixed version: ${version}`, `Test run: ${testRunLink(testRun)}`].join('\n');
  }

  if (redact(`${title}\n${text}`, knownSecrets(env)) !== `${title}\n${text}`) throw new Stop('The text seems to contain a secret');
  const workItem = action === 'close' ? filed.workItem : null;
  const fingerprint = createHash('sha256').update(JSON.stringify([action, id, workItem, title, text])).digest('hex');
  return { finding: id, action, workItem, title, text, testRun: testRunLink(testRun), version, fingerprint };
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
  const approved = reviews.some(
    (review: any) => review.state === 'approved' && review.user?.login === owner && review.environments.some(({ name }: any) => name === gate),
  );
  if (!approved) throw new Stop('This run was not approved by the owner');

  const receipt: Receipt = {
    finding: env['FINDING'] ?? '',
    action: env['ACTION'] as Receipt['action'],
    fingerprint: env['FINGERPRINT'] ?? '',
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
    receipt.testRun = request.testRun;
    if (request.fingerprint !== receipt.fingerprint) throw new Stop('The text changed after the preview');
    azure = azureClient(context);
    const tag = `ai-test-flow-${request.finding}`;
    const belongs = (item: any) =>
      item.fields['System.WorkItemType'] === 'Bug' && (item.fields['System.Tags'] ?? '').split(/;\s*/).includes(tag);
    const read = (id: number) => azure('GET', `workitems/${id}`);

    if (request.action === 'file') {
      const matches = (item: any) =>
        item.fields['System.Title'] === request.title && fromHtml(item.fields['Microsoft.VSTS.TCM.ReproSteps'] ?? '') === request.text;
      const query = `SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project AND [System.Tags] CONTAINS '${tag}'`;
      const found = [];
      for (const { id } of (await azure('POST', 'wiql', { query })).workItems) found.push(await read(id));
      const existing = found.filter(belongs);
      if (existing.length) {
        const ids = existing.map(({ id }) => id).join(', ');
        if (existing.length > 1) throw new Stop(`Several bugs exist for ${request.finding}: ${ids}`);
        if (!matches(existing[0])) throw new Stop(`Bug ${ids} already exists for ${request.finding}, with different text`);
        return { ...receipt, result: 'written', workItem: existing[0].id, alreadyExisted: true };
      }
      const fields = [
        add('System.Title', request.title),
        add('Microsoft.VSTS.TCM.ReproSteps', toHtml(request.text)),
        add('System.Tags', tag),
      ];
      await azure('POST', 'workitems/$Bug?validateOnly=true', fields);
      await change('POST', 'workitems/$Bug', fields);
      const stored = await read(receipt.workItem!);
      if (!belongs(stored) || !matches(stored)) throw new Stop(`Bug ${stored.id} was created, but differs from the approved text`);
    } else {
      const id = request.workItem!;
      const item = await read(id);
      const state = item.fields['System.State'];
      if (!belongs(item)) throw new Stop(`Work item ${id} does not belong to ${request.finding}`);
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
    `## ${request.action === 'file' ? 'File a new bug' : `Close bug ${request.workItem}`} for ${request.finding}`,
    '',
    'Nothing has been written yet. Approve only if this exact text is right.',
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
      if (env['GITHUB_OUTPUT']) appendFileSync(env['GITHUB_OUTPUT'], `fingerprint=${request.fingerprint}\n`);
    } else if (process.argv[2] === 'write') {
      const receipt = await write(context);
      mkdirSync('receipt', { recursive: true });
      writeFileSync(`receipt/${receipt.action}.json`, `${JSON.stringify(receipt, null, 2)}\n`);
      report(`Result: **${receipt.result}**${receipt.workItem ? `, bug ${receipt.workItem}` : ''}. ${receipt.reason ?? ''}`);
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
