import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { cpSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, beforeEach, test } from 'node:test';
import { preview, write, type Context } from './publish-bug.ts';

// Stand-in for GitHub and Azure DevOps. It records every change it receives.
type Item = { id: number; rev: number; fields: Record<string, string>; comments: string[] };
let items: Item[];
let changes: string[];
let github: Record<string, any>;
let fault: { on: 'create' | 'close'; how: number | 'drop' | 'drop-after' | 'alter' } | undefined;
let beforeClose: (() => void) | undefined;

const server = createServer(async (request, response) => {
  let body = '';
  for await (const chunk of request) body += chunk;
  const url = new URL(request.url!, 'http://x');
  const path = decodeURIComponent(url.pathname);
  const reply = (status: number, value: unknown) => {
    response.writeHead(status, { 'content-type': 'application/json' });
    response.end(JSON.stringify(value));
  };
  if (path.startsWith('/github/')) {
    const value = github[path.slice('/github'.length)];
    return value ? reply(200, value) : reply(404, {});
  }
  if (request.headers.authorization !== `Basic ${Buffer.from(':ado-secret-token').toString('base64')}`) {
    response.writeHead(302, { location: 'https://sign-in.example.test' });
    return response.end();
  }
  const apply = (item: Item) => {
    for (const { op, path: field, value } of JSON.parse(body)) {
      if (op !== 'add') continue;
      const name = field.replace('/fields/', '');
      if (name === 'System.History') item.comments.push(value);
      else item.fields[name] = value;
    }
    item.rev++;
  };
  const failWith = (on: string) => {
    if (fault?.on !== on) return false;
    if (typeof fault.how === 'number') reply(fault.how, { message: 'The project secret-project refused it' });
    else if (fault.how === 'drop') request.socket.destroy();
    else return false;
    return true;
  };
  const base = '/azure/secret-org/secret-project/_apis/wit';
  if (path === `${base}/wiql`) return reply(200, { workItems: items.map(({ id }) => ({ id })) });
  const type = path.match(/\/workitems\/\$(Bug|Task)$/)?.[1];
  if (type) {
    const item: Item = { id: 40 + items.length, rev: 0, fields: { 'System.State': 'New', 'System.WorkItemType': type }, comments: [] };
    apply(item);
    if (url.searchParams.get('validateOnly') === 'true') return reply(200, item);
    changes.push('create');
    if (failWith('create')) return;
    items.push(item);
    if (fault?.how === 'drop-after') return request.socket.destroy();
    if (fault?.how === 'alter') item.fields['System.Title'] = 'Something else';
    return reply(200, item);
  }
  const item = items.find(({ id }) => path.toLowerCase().startsWith(`${base}/workitems/${id}`));
  if (!item) return reply(404, {});
  if (path.endsWith('/comments')) return reply(200, { comments: item.comments.map((text) => ({ text })) });
  if (request.method === 'PATCH') {
    beforeClose?.();
    const expected = JSON.parse(body).find((operation: any) => operation.op === 'test');
    if (expected?.path !== '/rev' || expected.value !== item.rev) return reply(412, {});
    changes.push('close');
    if (failWith('close')) return;
    apply(item);
    if (fault?.how === 'alter') item.comments = [];
    return reply(200, item);
  }
  return reply(200, item);
});
await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
const base = `http://127.0.0.1:${(server.address() as { port: number }).port}`;

const scratch = mkdtempSync(join(tmpdir(), 'publish-'));
after(() => {
  server.close();
  server.closeAllConnections();
  rmSync(scratch, { recursive: true, force: true });
});

const repo = '/repos/owner/repo';
const testRepo = '/repos/owner/ai-test-flow-tests';
const outcomes = (version: string, outcome: string) =>
  JSON.stringify({ version, tests: [{ id: 'TC-001', outcome, diagnostics: { healthy: true } }], note: 'From: agent.private@example.test' });
const evidence = (run: string, version: string, outcome: string) => ({
  'outcomes.json': outcomes(version, outcome),
  'run.json': JSON.stringify({ githubRun: run, commit: 'main-repository', testsCommit: `sha-${run}` }),
  'cases.json': JSON.stringify([{ id: 'TC-001', status: 'automated', fingerprint: '1a2b3c4d' }]),
});
const run = (id: string) => ({
  id: Number(id), status: 'completed', event: 'workflow_dispatch', head_branch: 'main', head_sha: `sha-${id}`,
  path: '.github/workflows/checks.yml', head_repository: { full_name: 'owner/ai-test-flow-tests' },
});

const commit = 'c'.repeat(40);
let count = 0;
let root: string;
let finding: Record<string, any>;
let artifacts: Record<string, Record<string, string>>;
let context: Context;

function save(path: string, value: unknown): void {
  const file = join(root, 'findings', 'F-001', path);
  mkdirSync(join(file, '..'), { recursive: true });
  writeFileSync(file, typeof value === 'string' ? value : JSON.stringify(value));
}

beforeEach(() => {
  items = [];
  changes = [];
  fault = undefined;
  beforeClose = undefined;
  root = join(scratch, String(count++));
  const cite = { file: 'outcomes.json', quote: 'From: agent.private@example.test' };
  finding = {
    id: 'F-001', case: 'TC-001', status: 'open', affectedVersion: 'v1.0.0', fixedVersion: 'v1.0.1',
    causes: [{
      route: 'product-defect', confidence: 'confirmed', summary: 'Wrong address',
      evidence: [{ ...cite, supports: true }], proof: { check: 'Fixed version passes', evidence: [cite] },
    }],
    ai: { model: 'm', durationSeconds: 1, costUsd: 0, result: 'passed' },
  };
  save('finding.json', finding);
  save('bug.md', '# Transcript shows <private> address\n\nSteps & result:\n1. Send a "transcript"\n');
  artifacts = { '100': evidence('100', 'v1.0.0', 'failed'), '200': evidence('200', 'v1.0.1', 'passed') };
  for (const [name, text] of Object.entries(artifacts['100']!)) save(`evidence/${name}`, text);
  github = {
    [`${testRepo}/actions/runs/100`]: run('100'),
    [`${testRepo}/actions/runs/200`]: run('200'),
    [`${repo}/environments/azure-devops`]: {
      can_admins_bypass: false,
      deployment_branch_policy: { custom_branch_policies: true, protected_branches: false },
      protection_rules: [{ type: 'branch_policy' }],
    },
    [`${repo}/environments/azure-devops/deployment_protection_rules`]: {
      custom_deployment_protection_rules: [{ enabled: true, app: { slug: 'ai-test-flow-approvals' } }],
    },
    [`${repo}/environments/azure-devops/deployment-branch-policies`]: { branch_policies: [{ name: 'main', type: 'branch' }] },
  };
  context = {
    root,
    githubApi: `${base}/github`,
    repositoryUrl: join(scratch, 'none'),
    azureApi: `${base}/azure`,
    downloadEvidence: (id, folder) => {
      if (!artifacts[id]) throw new Error('no artifact');
      for (const [name, text] of Object.entries(artifacts[id])) writeFileSync(join(folder, name), text);
    },
    env: {
      FINDING: 'F-001', ACTION: 'file', RETEST_RUN: '', GH_TOKEN: 'gh-secret-token',
      GITHUB_REPOSITORY: 'owner/repo', GITHUB_REPOSITORY_OWNER: 'owner', GITHUB_ACTOR: 'owner', GITHUB_TRIGGERING_ACTOR: 'owner',
      GITHUB_REF: 'refs/heads/main', GITHUB_RUN_ID: '900', GITHUB_SHA: commit, GITHUB_EVENT_NAME: 'workflow_dispatch', GITHUB_SERVER_URL: 'https://github.com',
      AZURE_DEVOPS_ORG: 'secret-org', AZURE_DEVOPS_PROJECT: 'secret-project', AZURE_DEVOPS_TOKEN: 'ado-secret-token',
    },
  };
});

function prepareClose(): void {
  const fields = { 'System.State': 'New', 'System.WorkItemType': 'Bug', 'System.Tags': 'other; ai-test-flow-F-001', 'System.Title': 'Edited by a person' };
  items = [{ id: 40, rev: 5, fields, comments: [] }];
  save('finding.json', { ...finding, status: 'filed' });
  context.env = { ...context.env, ACTION: 'close', RETEST_RUN: '200' };
}
async function approveAndWrite() {
  approve((await preview(context)).fingerprint);
  return write(context);
}
/** What GitHub keeps after the approval bot passed on the owner's press. */
const approval = (fingerprint: string, values: object = {}) => ({
  state: 'approved', user: { login: 'ai-test-flow-approvals[bot]' }, environments: [{ name: 'azure-devops' }],
  comment: `Approved in Slack by owner. Fingerprint: ${fingerprint}`, ...values,
});
function approve(fingerprint: string): void {
  github[`${repo}/actions/runs/900/approvals`] = [approval(fingerprint)];
}

test('file: the preview shows the exact text and writes nothing', async () => {
  const shown = await preview(context);
  assert.equal(shown.title, 'Transcript shows <private> address');
  assert.equal(
    shown.text,
    'Steps & result:\n1. Send a "transcript"\n\nFinding: F-001\nTest case: TC-001\nAffected version: v1.0.0\nTest run: https://github.com/owner/ai-test-flow-tests/actions/runs/100',
  );
  assert.deepEqual(changes, []);
});

test('file: creates one bug that equals the preview', async () => {
  const receipt = await approveAndWrite();
  assert.equal(receipt.result, 'written');
  assert.deepEqual(changes, ['create']);
  assert.equal(receipt.workItem, 40);
  assert.equal(items[0]!.fields['System.Title'], 'Transcript shows <private> address');
  assert.ok(items[0]!.fields['Microsoft.VSTS.TCM.ReproSteps']!.startsWith('Steps &amp; result:<br>1. Send a &quot;transcript&quot;'));
});

test('file: a second approved request creates no second bug', async () => {
  await approveAndWrite();
  const again = await approveAndWrite();
  assert.deepEqual(changes, ['create']);
  assert.deepEqual([again.result, again.workItem, again.alreadyExisted], ['written', 40, true]);
});

test('file: an existing bug with other text stops the request', async () => {
  await approveAndWrite();
  items[0]!.fields['System.Title'] = 'Edited by a person';
  const receipt = await approveAndWrite();
  assert.deepEqual([receipt.result, changes.length], ['not-written', 1]);
  assert.match(receipt.reason!, /40 .*different text/);
});

test('file: a bug of finding F-0011 is not mistaken for F-001', async () => {
  items = [{ id: 39, rev: 1, fields: { 'System.WorkItemType': 'Bug', 'System.Tags': 'ai-test-flow-F-0011' }, comments: [] }];
  assert.equal((await approveAndWrite()).alreadyExisted, false);
  assert.deepEqual(changes, ['create']);
});

for (const [name, how, result, workItem] of [
  ['the connection breaks', 'drop', 'uncertain', null],
  ['the server fails', 503, 'uncertain', null],
  ['the answer is lost after creating', 'drop-after', 'uncertain', null],
  ['the stored bug differs from the preview', 'alter', 'uncertain', 40],
  ['Azure DevOps refuses', 400, 'not-written', null],
] as const) {
  test(`file: result is ${result} when ${name}, without a retry`, async () => {
    fault = { on: 'create', how };
    const receipt = await approveAndWrite();
    assert.deepEqual([receipt.result, receipt.workItem], [result, workItem]);
    assert.deepEqual(changes, ['create']);
  });
}

test('file: after a lost answer, asking again finds the bug', async () => {
  fault = { on: 'create', how: 'drop-after' };
  await approveAndWrite();
  fault = undefined;
  const receipt = await approveAndWrite();
  assert.deepEqual([receipt.result, receipt.workItem, changes.length], ['written', 40, 1]);
});

test('close: closes the bug with a note and keeps other edits', async () => {
  prepareClose();
  const receipt = await approveAndWrite();
  assert.deepEqual([receipt.result, receipt.workItem], ['written', 40]);
  assert.equal(items[0]!.fields['System.State'], 'Done');
  assert.equal(items[0]!.fields['System.Title'], 'Edited by a person');
  assert.match(items[0]!.comments[0]!, /v1\.0\.1.*actions\/runs\/200/s);
});

for (const [name, change, reason] of [
  ['already closed', () => (items[0]!.fields['System.State'] = 'Done'), /already Done/],
  ['removed', () => (items[0]!.fields['System.State'] = 'Removed'), /Removed/],
  ['of another finding', () => (items[0]!.fields['System.Tags'] = 'ai-test-flow-F-002'), /exactly one bug.*found 0/],
  ['a task', () => (items[0]!.fields['System.WorkItemType'] = 'Task'), /exactly one bug.*found 0/],
  ['one of two', () => items.push({ ...structuredClone(items[0]!), id: 41 }), /exactly one bug.*found 2/],
  ['edited at the same moment', () => (beforeClose = () => items[0]!.rev++), /412/],
] as [string, () => unknown, RegExp][]) {
  test(`close: writes nothing when the bug is ${name}`, async () => {
    prepareClose();
    change();
    const receipt = await approveAndWrite();
    assert.equal(receipt.result, 'not-written');
    assert.match(receipt.reason!, reason);
    assert.deepEqual(changes, []);
  });
}

for (const [name, how] of [['the closing note is missing', 'alter'], ['the connection breaks', 'drop']] as const) {
  test(`close: result is uncertain when ${name}`, async () => {
    prepareClose();
    fault = { on: 'close', how };
    assert.equal((await approveAndWrite()).result, 'uncertain');
    assert.deepEqual(changes, ['close']);
  });
}

/** A second test with the same cause, in the failed run and in the retest. */
function addCase(retest: string | null = 'passed', status: string | null = 'automated'): void {
  const extend = (id: string, outcome: string | null, state: string | null) => {
    const run = JSON.parse(artifacts[id]!['outcomes.json']!);
    const second = { id: 'TC-002', outcome, errors: outcome === 'passed' ? [] : ['Received: 500 again'], diagnostics: { healthy: true } };
    artifacts[id]!['outcomes.json'] = JSON.stringify({ ...run, tests: outcome ? [...run.tests, second] : run.tests });
    const cases = JSON.parse(artifacts[id]!['cases.json']!);
    artifacts[id]!['cases.json'] = JSON.stringify(state ? [...cases, { id: 'TC-002', status: state }] : cases);
  };
  extend('100', 'failed', 'automated');
  extend('200', retest, status);
  finding['alsoCases'] = [{ case: 'TC-002', file: 'outcomes.json', quote: 'Received: 500 again', line: 1 }];
  save('evidence/outcomes.json', artifacts['100']!['outcomes.json']!);
  save('finding.json', finding);
}

test('file: the bug names every test of the finding, and the owner sees its quote', async () => {
  addCase();
  const shown = await preview(context);
  assert.match(shown.text, /Test case: TC-001\nOther tests with this cause: TC-002\n/);
  const section = JSON.parse(shown.content).context.find(({ title }: any) => title === 'Same cause: TC-002');
  assert.equal(section.items[0].quote, 'Received: 500 again');
  assert.match(section.items[0].link, /evidence\/outcomes\.json#L1$/);
});

test('close: every test of the finding passed', async () => {
  addCase();
  prepareClose();
  assert.equal((await approveAndWrite()).result, 'written');
});

for (const [name, retest, status, reason] of [
  ['failed', 'failed', 'automated', /TC-002 did not pass/],
  ['is missing', null, null, /TC-002 did not pass/],
  ['was outdated', 'passed', 'outdated', /TC-002 was outdated/],
  ['has no recorded state', 'passed', null, /TC-002 was up to date/],
] as const) {
  test(`close: refused when another test of the finding ${name} in the retest`, async () => {
    addCase(retest, status);
    prepareClose();
    await assert.rejects(preview(context), reason);
    assert.deepEqual(changes, []);
  });
}

function prepareTask(): void {
  finding['causes'] = [{ ...finding['causes'][0], route: 'unknown', confidence: 'probable', proof: undefined, summary: 'Too little evidence' }];
  save('finding.json', finding);
  rmSync(join(root, 'findings', 'F-001', 'bug.md'));
  save('task.md', '# Find out why <it> fails\n\nMissing:\n- A log\n');
  setEnv({ ACTION: 'task' });
}

test('task: the preview shows the exact text and writes nothing', async () => {
  prepareTask();
  const shown = await preview(context);
  assert.equal(shown.title, 'Find out why <it> fails');
  assert.equal(
    shown.text,
    'Missing:\n- A log\n\nFinding: F-001\nTest case: TC-001\nTested version: v1.0.0\nTest run: https://github.com/owner/ai-test-flow-tests/actions/runs/100',
  );
  assert.equal(JSON.parse(shown.content).kind, 'create-task');
  assert.deepEqual(changes, []);
});

test('task: creates one task that equals the preview, and never a second one', async () => {
  prepareTask();
  // A bug with the same tag is no task.
  items = [{ id: 39, rev: 1, fields: { 'System.WorkItemType': 'Bug', 'System.Tags': 'ai-test-flow-F-001' }, comments: [] }];
  const receipt = await approveAndWrite();
  assert.deepEqual([receipt.action, receipt.result, receipt.workItem, receipt.alreadyExisted], ['task', 'written', 41, false]);
  assert.equal(items[1]!.fields['System.WorkItemType'], 'Task');
  assert.equal(items[1]!.fields['System.Title'], 'Find out why <it> fails');
  assert.ok(items[1]!.fields['System.Description']!.startsWith('Missing:<br>- A log'));
  const again = await approveAndWrite();
  assert.deepEqual([changes, again.workItem, again.alreadyExisted], [['create'], 41, true]);
});

test('task: a stored task that differs from the preview is uncertain', async () => {
  prepareTask();
  fault = { on: 'create', how: 'alter' };
  const receipt = await approveAndWrite();
  assert.deepEqual([receipt.result, receipt.workItem], ['uncertain', 40]);
  assert.match(receipt.reason!, /^Task 40/);
});

test('task: refused with a receipt, a retest run or a known cause', async () => {
  prepareTask();
  save('receipts/task.json', { result: 'written', workItem: 40 });
  await assert.rejects(preview(context), /already has task 40/);
  rmSync(join(root, 'findings', 'F-001', 'receipts'), { recursive: true });
  setEnv({ RETEST_RUN: '200' });
  await assert.rejects(preview(context), /only when closing/);
  setEnv({ RETEST_RUN: '', ACTION: 'file' });
  await assert.rejects(preview(context), /cause of F-001 is unknown/);
});

test('refuses a finding that fails its check, and names each problem', async () => {
  finding['causes'][0].evidence[0].quote = 'made up by somebody';
  finding['causes'][0].summary = '';
  save('finding.json', finding);
  await assert.rejects(preview(context), /F-001 fails the finding check: cause 1: summary is missing; cause 1: quote not found in outcomes\.json$/);
});

test('task: refused for a known cause', async () => {
  setEnv({ ACTION: 'task' });
  await assert.rejects(preview(context), /only for an unknown cause/);
});

test('task: the agent bot may ask for a draft, but not to close a bug', async () => {
  const byAgent = { GITHUB_ACTOR: agentBot, GITHUB_TRIGGERING_ACTOR: agentBot, GITHUB_EVENT_NAME: 'repository_dispatch' };
  prepareTask();
  setEnv(byAgent);
  assert.equal((await approveAndWrite()).result, 'written');
  setEnv({ ACTION: 'close', RETEST_RUN: '200' });
  await assert.rejects(preview(context), /owner/);
});

const later = { id: 'TC-005', title: 'TC-005: a later test', outcome: 'failed', errors: ['Received: 5'], diagnostics: { healthy: true } };
/** Another test in the retest, which this finding does not name. */
function retestAlso(test: object | null, status = 'automated'): void {
  const run = JSON.parse(artifacts['200']!['outcomes.json']!);
  artifacts['200']!['outcomes.json'] = JSON.stringify({ ...run, tests: test ? [...run.tests, test] : run.tests });
  artifacts['200']!['cases.json'] = JSON.stringify([...JSON.parse(artifacts['200']!['cases.json']!), { id: 'TC-005', status }]);
  prepareClose();
}
/** A finding on main that describes the failure of TC-005. */
function otherFinding(values: object = {}, test: object = {}, version = 'v1.0.1'): void {
  const folder = join(root, 'findings', 'F-002');
  mkdirSync(join(folder, 'evidence'), { recursive: true });
  writeFileSync(join(folder, 'finding.json'), JSON.stringify({ id: 'F-002', case: 'TC-005', status: 'open', causes: [], ...values }));
  writeFileSync(join(folder, 'evidence', 'outcomes.json'), JSON.stringify({ version, tests: [{ ...later, ...test }] }));
}

const close = async () => {
  const shown = await preview(context);
  const { context: sections, investigate } = JSON.parse(shown.content) as { context: { title: string; folded: boolean; items: any[] }[]; investigate: string[] };
  return { text: shown.text, sections, investigate };
};

for (const [name, prepare] of [
  ['passed', () => retestAlso({ ...later, outcome: 'passed', errors: [] })],
  ['has no automated test yet', () => retestAlso(null, 'planned')],
] as [string, () => void][]) {
  test(`close: no warning when a test outside the finding ${name}`, async () => {
    prepare();
    assert.doesNotMatch((await preview(context)).content, /TC-005/);
  });
}

for (const [name, prepare] of [
  ['failed as another finding on main describes', () => (retestAlso(later), otherFinding())],
  ['failed as another finding describes for several tests', () => (retestAlso(later), otherFinding({ case: 'TC-009', alsoCases: [{ case: 'TC-005' }] }))],
] as [string, () => void][]) {
  test(`close: names the finding when a test outside this one ${name}`, async () => {
    prepare();
    const { text, sections, investigate } = await close();
    assert.deepEqual(investigate, []);
    assert.match(text, /\nNot part of this bug: TC-005 failed, see F-002\n/);
    assert.equal(sections[0]!.title, 'TC-005 also failed. F-002 describes it');
    assert.match(sections[0]!.items[0].link, /owner\/repo\/blob\/c{40}\/findings\/F-002\/finding\.json$/);
  });
}

for (const [name, prepare] of [
  ['failed', () => retestAlso(later)],
  ['failed with another error than its finding', () => (retestAlso(later), otherFinding({}, { errors: ['Received: 6'] }))],
  ['failed with one more error than its finding', () => (retestAlso({ ...later, errors: ['Received: 5', 'Received: 6'] }), otherFinding())],
  ['failed without an error text, like its finding', () => (retestAlso({ ...later, errors: [] }), otherFinding({}, { errors: [] }))],
  ['failed, and its finding is about another version', () => (retestAlso(later), otherFinding({}, {}, 'v1.0.0'))],
  ['failed, and only the evidence of another finding shows it', () => (retestAlso(later), otherFinding({ case: 'TC-009' }))],
] as [string, () => void][]) {
  test(`close: warns first and in the closing note when a test outside the finding ${name}`, async () => {
    prepare();
    const { text, sections, investigate } = await close();
    assert.deepEqual(investigate, ['TC-005']);
    assert.match(text, /\nNot part of this bug: TC-005 failed, no finding yet\n/);
    assert.deepEqual([sections[0]!.title, sections[0]!.folded], ['Warning: TC-005 also failed, and no finding describes it', false]);
    assert.match(sections[0]!.items[0].text, /Approve only if this is a different problem.*Investigate.*TC-005/s);
    assert.equal((await approveAndWrite()).result, 'written');
    assert.match(items[0]!.comments[0]!, /TC-005 failed, no finding yet/);
  });
}

test('close: the warning shows the error and its test run', async () => {
  retestAlso(later);
  const [, quote] = (await close()).sections[0]!.items;
  assert.equal(quote.quote, 'Received: 5');
  assert.match(quote.link, /owner\/ai-test-flow-tests\/actions\/runs\/200$/);
});

test('close: warns when a test ended differently or has no result', async () => {
  retestAlso({ ...later, outcome: 'timeout' });
  const { text, investigate } = await close();
  assert.match(text, /TC-005 ended with timeout, no finding yet/);
  assert.deepEqual(investigate, ['TC-005']);
});

test('close: warns when a test has no result', async () => {
  retestAlso(null, 'error');
  const { text, sections, investigate } = await close();
  assert.match(text, /TC-005 has no result, no finding yet/);
  // The agent needs a result to explain.
  assert.deepEqual(investigate, []);
  assert.match(sections[0]!.items[0].text, /no result to analyse/);
});

test('close: refused when the check of the application failed in the retest', async () => {
  retestAlso({ ...later, id: null, title: 'The app is healthy' });
  await assert.rejects(preview(context), /application was not healthy in run 200/);
  assert.deepEqual(changes, []);
});

const edit = (path: string, value: object) => Object.assign(github[path], value);
const customRules = () => github[`${repo}/environments/azure-devops/deployment_protection_rules`].custom_deployment_protection_rules;
const agentBot = 'ai-test-flow-bot-ap[bot]';
const setEnv = (values: Record<string, string>) => (context.env = { ...context.env, ...values });
const saveFinding = (values: object) => save('finding.json', { ...finding, ...values });

for (const [name, change, reason] of [
  ['another branch', () => setEnv({ GITHUB_REF: 'refs/heads/bot/x' }), /main/],
  ['another bot as starter', () => setEnv({ GITHUB_ACTOR: 'bot[bot]', GITHUB_TRIGGERING_ACTOR: 'bot[bot]', GITHUB_EVENT_NAME: 'repository_dispatch' }), /owner/],
  ['the agent bot starting it by hand', () => setEnv({ GITHUB_ACTOR: agentBot, GITHUB_TRIGGERING_ACTOR: agentBot }), /owner/],
  ['the owner through another event', () => setEnv({ GITHUB_EVENT_NAME: 'repository_dispatch' }), /owner/],
  ['the bot as re-runner', () => setEnv({ GITHUB_TRIGGERING_ACTOR: 'bot[bot]' }), /owner/],
  ['a path as finding', () => setEnv({ FINDING: '../F-001' }), /FINDING/],
  ['an unknown finding', () => setEnv({ FINDING: 'F-999' }), /F-999/],
  ['an unknown action', () => setEnv({ ACTION: 'delete' }), /ACTION/],
  ['a retest run when filing', () => setEnv({ RETEST_RUN: '200' }), /only when closing/],
  ['a finding that fails its check', () => saveFinding({ ai: undefined }), /AI run/],
  ['a finding without a product defect', () => saveFinding({ causes: [{ ...finding['causes'][0], route: 'environment' }] }), /product defect/],
  ['a finding that already has a receipt', () => save('receipts/file.json', { result: 'written', workItem: 40 }), /bug 40/],
  ['evidence that differs from the real run', () => (artifacts['100'] = evidence('100', 'v1.0.0', 'error')), /differs/],
  ['evidence that no longer exists', () => delete artifacts['100'], /evidence/],
  ['a run of a branch', () => edit(`${testRepo}/actions/runs/100`, { head_branch: 'bot/x' }), /main/],
  ['a run of the main repository', () => {
    github[`${repo}/actions/runs/100`] = github[`${testRepo}/actions/runs/100`];
    delete github[`${testRepo}/actions/runs/100`];
  }, /404/],
  ['a run of a fork', () => edit(`${testRepo}/actions/runs/100`, { head_repository: { full_name: 'other/repo' } }), /main/],
  ['a run of a pull request', () => edit(`${testRepo}/actions/runs/100`, { event: 'pull_request' }), /main/],
  ['a run of another workflow', () => edit(`${testRepo}/actions/runs/100`, { path: '.github/workflows/x.yml' }), /main/],
  ['an unfinished run', () => edit(`${testRepo}/actions/runs/100`, { status: 'in_progress' }), /main/],
  ['evidence from another commit', () => edit(`${testRepo}/actions/runs/100`, { head_sha: 'other' }), /commit/],
  ['a token in the bug text', () => save('bug.md', '# Title\n\naccess-token: abcdef123456\n'), /secret/],
  ['a gate that admins can skip', () => edit(`${repo}/environments/azure-devops`, { can_admins_bypass: true }), /gate/],
  ['a gate with the owner as second approver', () => (github[`${repo}/environments/azure-devops`].protection_rules.push({ type: 'required_reviewers' })), /gate/],
  ['a gate without the approval bot', () => edit(`${repo}/environments/azure-devops/deployment_protection_rules`, { custom_deployment_protection_rules: [] }), /gate/],
  ['a gate whose approval bot is switched off', () => (customRules()[0].enabled = false), /gate/],
  ['a gate with another app', () => customRules().push({ enabled: true, app: { slug: 'other' } }), /gate/],
  ['a gate open to other branches', () => (github[`${repo}/environments/azure-devops/deployment-branch-policies`].branch_policies.push({ name: 'bot/*' })), /gate/],
] as [string, () => unknown, RegExp][]) {
  test(`file: the preview refuses ${name}`, async () => {
    change();
    await assert.rejects(preview(context), reason);
    assert.deepEqual(changes, []);
  });
}

for (const [name, change, reason] of [
  ['no retest run', () => setEnv({ RETEST_RUN: '' }), /RETEST_RUN/],
  ['a rerun as retest', () => edit(`${testRepo}/actions/runs/200`, { event: 'workflow_run', path: '.github/workflows/rerun.yml' }), /rerun/],
  ['a second attempt as retest', () => edit(`${testRepo}/actions/runs/200`, { run_attempt: 2 }), /attempt/],
  ['a failed retest', () => (artifacts['200'] = evidence('200', 'v1.0.1', 'failed')), /did not pass/],
  ['a retest in which the case was outdated', () => (artifacts['200']!['cases.json'] = '[{"id":"TC-001","status":"outdated","fingerprint":"1a2b3c4d"}]'), /TC-001 was outdated/],
  ['a retest whose evidence lists other cases', () => (artifacts['200']!['cases.json'] = '[]'), /does not say/],
  ['a retest without case statuses', () => delete artifacts['200']!['cases.json'], /does not say/],
  ['a retest without the case', () => (artifacts['200']!['outcomes.json'] = '{"version":"v1.0.1","tests":[]}'), /did not pass/],
  ['a retest on the affected version', () => (artifacts['200'] = evidence('200', 'v1.0.0', 'passed')), /v1\.0\.1/],
  ['a finding without a fixed version', () => saveFinding({ status: 'filed', fixedVersion: undefined }), /fixedVersion/],
  ['the agent bot as starter', () => setEnv({ GITHUB_ACTOR: agentBot, GITHUB_TRIGGERING_ACTOR: agentBot, GITHUB_EVENT_NAME: 'repository_dispatch' }), /owner/],
  ['a finding that is already closed', () => save('receipts/close.json', { result: 'written', workItem: 40 }), /already closed/],
] as [string, () => unknown, RegExp][]) {
  test(`close: the preview refuses ${name}`, async () => {
    prepareClose();
    change();
    await assert.rejects(preview(context), reason);
    assert.deepEqual(changes, []);
  });
}

test('write: refuses text that changed after the preview', async () => {
  approve((await preview(context)).fingerprint);
  save('bug.md', '# Another title\n\nOther text\n');
  const receipt = await write(context);
  assert.equal(receipt.result, 'not-written');
  assert.match(receipt.reason!, /changed after the preview/);
  assert.deepEqual(changes, []);
});

for (const [name, approvals] of [
  ['no approval', []],
  ['a rejection', [{ state: 'rejected' }]],
  ['an approval by someone else', [{ user: { login: 'bot[bot]' } }]],
  ['an approval by the owner without the bot', [{ user: { login: 'owner' } }]],
  ['an approval of another environment', [{ environments: [{ name: 'other' }] }]],
  ['two approvals', [{}, {}]],
] as [string, object[]][]) {
  test(`write: refuses ${name}`, async () => {
    const { fingerprint } = await preview(context);
    github[`${repo}/actions/runs/900/approvals`] = approvals.map((values) => approval(fingerprint, values));
    await assert.rejects(write(context), /not approved/);
    assert.deepEqual(changes, []);
  });
}

test('receipt: names approver, runs, commit and fingerprint', async () => {
  const { writeStartedAt, ...receipt } = await approveAndWrite();
  assert.ok(Math.abs(Date.now() - Date.parse(writeStartedAt)) < 60_000);
  assert.deepEqual(receipt, {
    finding: 'F-001', action: 'file', result: 'written', reason: null, workItem: 40, alreadyExisted: false,
    fingerprint: (await preview(context)).fingerprint, approvedBy: 'owner', approvalRun: 'https://github.com/owner/repo/actions/runs/900',
    testRun: 'https://github.com/owner/ai-test-flow-tests/actions/runs/100', commit,
  });
});

test('receipt: contains no secret and no project address, also after errors', async () => {
  fault = { on: 'create', how: 400 };
  const refused = JSON.stringify(await approveAndWrite());
  setEnv({ AZURE_DEVOPS_TOKEN: 'wrong-secret-token' });
  const signIn = await approveAndWrite();
  assert.equal(signIn.result, 'not-written');
  for (const text of [refused, JSON.stringify(signIn)]) {
    assert.doesNotMatch(text, /secret-org|secret-project|secret-token|dev\.azure/);
  }
});

for (const comment of [null, 'Approved in Slack by owner.', `Approved in Slack by owner. Fingerprint: ${'0'.repeat(64)}`]) {
  test(`write: refuses the comment ${comment}`, async () => {
    github[`${repo}/actions/runs/900/approvals`] = [approval('', { comment })];
    const receipt = await write(context);
    assert.equal(receipt.result, 'not-written');
    assert.match(receipt.reason!, /changed after the preview/);
    assert.deepEqual(changes, []);
  });
}

test('preview file: has the fields of the contract, and its fingerprint covers every byte', async () => {
  save('evidence/spec.md', '# SPEC-001: Privacy\n\n- **AC-1:** No private address\n');
  save('evidence/test-cases.md', '# Cases\n\n| TC-001 | Private | AC-1 |\n');
  save('evidence/logs/rails.log', 'first line\nsecond line\n');
  finding['causes'][0].summary = 'Breaks AC-1';
  finding['causes'][0].evidence.push({ file: 'logs/rails.log', quote: 'first line\nsecond', supports: false });
  finding['doubts'] = ['The raw email is missing'];
  save('finding.json', finding);
  const { content, fingerprint } = await preview(context);
  assert.equal(fingerprint, createHash('sha256').update(content).digest('hex'));
  assert.equal((await preview(context)).content, content);
  const file = JSON.parse(content);
  assert.deepEqual(Object.keys(file).sort(), ['commit', 'context', 'investigate', 'kind', 'links', 'references', 'source', 'text', 'title']);
  assert.deepEqual([file.kind, file.source, file.commit], ['file-bug', 'F-001', commit]);
  const evidenceUrl = `https://github.com/owner/repo/blob/${commit}/findings/F-001/evidence`;
  assert.deepEqual(file.references, {
    'AC-1': `${evidenceUrl}/spec.md?plain=1#L3`, 'TC-001': `${evidenceUrl}/test-cases.md?plain=1#L3`,
    'SPEC-001': `${evidenceUrl}/spec.md`, 'F-001': `https://github.com/owner/repo/blob/${commit}/findings/F-001/finding.json`,
  });
  const titles = file.context.map(({ title, folded }: any) => [title, folded]);
  assert.deepEqual(titles, [
    ['Cause 1: Product defect, confirmed', false], ['Why it is confirmed', false], ['Speaks for it: 1', true], ['Speaks against it: 1', true],
    ['Remaining doubts: 1', true], ['Logs', true], ['Other evidence', true],
  ]);
  const against = file.context[3].items[0];
  assert.deepEqual(against, { text: '', quote: 'first line\nsecond', name: 'rails.log, line 1', link: `${evidenceUrl}/logs/rails.log#L1` });
  for (const { items: list } of file.context) for (const item of list) assert.deepEqual(Object.keys(item).sort(), ['link', 'name', 'quote', 'text']);
});

test('close: the preview names the retest and needs no bug number', async () => {
  prepareClose();
  const file = JSON.parse((await preview(context)).content);
  assert.deepEqual([file.kind, file.title], ['close-bug', 'Close the bug of F-001']);
  assert.match(file.links['Retest'], /ai-test-flow-tests\/actions\/runs\/200$/);
});

// A draft on a bot branch, in a real Git repository. The checkout in root is main.
function makeDraft(change: (folder: string, work: string) => void = () => {}): string {
  const work = join(scratch, `work-${count}`);
  const git = (cwd: string, ...args: string[]) =>
    execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@example.test', '-c', 'core.autocrlf=false', '-c', 'commit.gpgsign=false', ...args], { cwd, encoding: 'utf8', stdio: 'pipe' }).trim();
  mkdirSync(work);
  writeFileSync(join(work, 'README.md'), 'main\n');
  git(work, 'init', '-q', '-b', 'main');
  git(work, 'add', '.');
  git(work, 'commit', '-qm', 'main');
  const source = join(root, 'findings', 'F-001');
  const checkout = join(scratch, `checkout-${count}`);
  git(scratch, 'clone', '-q', work, checkout);
  git(work, 'switch', '-qc', 'bot/finding-f-002');
  const folder = join(work, 'findings', 'F-002');
  cpSync(source, folder, { recursive: true });
  writeFileSync(join(folder, 'finding.json'), JSON.stringify({ ...finding, id: 'F-002' }));
  change(folder, work);
  git(work, 'add', '-A');
  git(work, 'commit', '-qm', 'draft', '--allow-empty');
  context.root = checkout;
  context.repositoryUrl = work;
  setEnv({ FINDING: 'F-002' });
  return git(work, 'rev-parse', 'HEAD');
}

test('draft: files the bug of a draft that is only on a bot branch', async () => {
  const head = makeDraft();
  const shown = await preview(context);
  assert.equal(JSON.parse(shown.content).commit, head);
  assert.match(shown.text, /Finding: F-002/);
  const receipt = await approveAndWrite();
  assert.deepEqual([receipt.result, receipt.commit], ['written', head]);
  assert.match(items[0]!.fields['System.Tags']!, /ai-test-flow-F-002/);
});

test('draft: the agent bot may ask for it', async () => {
  makeDraft();
  setEnv({ GITHUB_ACTOR: agentBot, GITHUB_TRIGGERING_ACTOR: agentBot, GITHUB_EVENT_NAME: 'repository_dispatch' });
  assert.equal((await approveAndWrite()).result, 'written');
});

test('draft: a new commit after the message stops the write', async () => {
  makeDraft();
  approve((await preview(context)).fingerprint);
  const work = context.repositoryUrl;
  writeFileSync(join(work, 'findings', 'F-002', 'bug.md'), '# Other\n\nOther text\n');
  execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@example.test', '-c', 'commit.gpgsign=false', 'commit', '-qam', 'later'], { cwd: work });
  const receipt = await write(context);
  assert.match(receipt.reason!, /changed after the preview/);
  assert.deepEqual(changes, []);
});

// Input only for the command that reads it: git may end before the text is written, and then Node reports EPIPE.
const gitIn = (work: string, ...args: string[]) =>
  execFileSync('git', args, { cwd: work, encoding: 'utf8', input: args.includes('--stdin') ? 'finding.json' : undefined }).trim();
for (const [name, change, reason] of [
  ['a file outside its folder', (_, work) => writeFileSync(join(work, 'README.md'), 'changed\n'), /outside/],
  ['a file of another finding', (_, work) => (mkdirSync(join(work, 'findings/F-003')), writeFileSync(join(work, 'findings/F-003/x.md'), 'x')), /outside/],
  ['a deleted file of main', (_, work) => rmSync(join(work, 'README.md')), /outside/],
  ['a receipt', (folder) => (mkdirSync(join(folder, 'receipts')), writeFileSync(join(folder, 'receipts/file.json'), '{}')), /receipt/],
  ['a file name that could be misread', (folder) => writeFileSync(join(folder, 'evidence/a b.md'), 'x'), /ordinary/],
  ['too much data', (folder) => writeFileSync(join(folder, 'evidence/big.log'), 'x'.repeat(21_000_000)), /large/],
] as [string, (folder: string, work: string) => unknown, RegExp][]) {
  test(`draft: refuses ${name}`, async () => {
    makeDraft(change);
    await assert.rejects(preview(context), reason);
  });
}

for (const [name, mode] of [['a link', '120000'], ['a program', '100755'], ['another repository', '160000']] as const) {
  test(`draft: refuses ${name}`, async () => {
    makeDraft();
    const work = context.repositoryUrl;
    const id = mode === '160000' ? gitIn(work, 'rev-parse', 'HEAD') : gitIn(work, 'hash-object', '-w', '--stdin');
    gitIn(work, 'update-index', '--add', '--cacheinfo', `${mode},${id},findings/F-002/evidence/extra`);
    gitIn(work, '-c', 'user.name=t', '-c', 'user.email=t@example.test', '-c', 'commit.gpgsign=false', 'commit', '-qm', 'x');
    await assert.rejects(preview(context), /ordinary/);
  });
}
