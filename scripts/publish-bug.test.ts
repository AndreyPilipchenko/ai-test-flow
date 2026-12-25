import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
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
  if (path === `${base}/workitems/$Bug`) {
    const item: Item = { id: 40 + items.length, rev: 0, fields: { 'System.State': 'New', 'System.WorkItemType': 'Bug' }, comments: [] };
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
    [`${repo}/actions/runs/900/approvals`]: [{ state: 'approved', user: { login: 'owner' }, environments: [{ name: 'azure-devops' }] }],
    [`${repo}/environments/azure-devops`]: {
      can_admins_bypass: false,
      deployment_branch_policy: { custom_branch_policies: true, protected_branches: false },
      protection_rules: [{ type: 'required_reviewers', reviewers: [{ reviewer: { login: 'owner' } }] }, { type: 'branch_policy' }],
    },
    [`${repo}/environments/azure-devops/deployment-branch-policies`]: { branch_policies: [{ name: 'main', type: 'branch' }] },
  };
  context = {
    root,
    githubApi: `${base}/github`,
    azureApi: `${base}/azure`,
    downloadEvidence: (id, folder) => {
      if (!artifacts[id]) throw new Error('no artifact');
      for (const [name, text] of Object.entries(artifacts[id])) writeFileSync(join(folder, name), text);
    },
    env: {
      FINDING: 'F-001', ACTION: 'file', RETEST_RUN: '', GH_TOKEN: 'gh-secret-token',
      GITHUB_REPOSITORY: 'owner/repo', GITHUB_REPOSITORY_OWNER: 'owner', GITHUB_ACTOR: 'owner', GITHUB_TRIGGERING_ACTOR: 'owner',
      GITHUB_REF: 'refs/heads/main', GITHUB_RUN_ID: '900', GITHUB_SHA: 'abc', GITHUB_SERVER_URL: 'https://github.com',
      AZURE_DEVOPS_ORG: 'secret-org', AZURE_DEVOPS_PROJECT: 'secret-project', AZURE_DEVOPS_TOKEN: 'ado-secret-token',
    },
  };
});

function prepareClose(): void {
  const fields = { 'System.State': 'New', 'System.WorkItemType': 'Bug', 'System.Tags': 'other; ai-test-flow-F-001', 'System.Title': 'Edited by a person' };
  items = [{ id: 40, rev: 5, fields, comments: [] }];
  save('receipts/file.json', { finding: 'F-001', action: 'file', result: 'written', workItem: 40 });
  save('finding.json', { ...finding, status: 'filed' });
  context.env = { ...context.env, ACTION: 'close', RETEST_RUN: '200' };
}
async function approveAndWrite() {
  context.env = { ...context.env, FINGERPRINT: (await preview(context)).fingerprint };
  return write(context);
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
  ['of another finding', () => (items[0]!.fields['System.Tags'] = 'ai-test-flow-F-002'), /does not belong/],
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

const edit = (path: string, value: object) => Object.assign(github[path], value);
const setEnv = (values: Record<string, string>) => (context.env = { ...context.env, ...values });
const saveFinding = (values: object) => save('finding.json', { ...finding, ...values });

for (const [name, change, reason] of [
  ['another branch', () => setEnv({ GITHUB_REF: 'refs/heads/bot/x' }), /main/],
  ['the bot as starter', () => setEnv({ GITHUB_ACTOR: 'bot[bot]' }), /owner/],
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
  ['a gate with another reviewer', () => (github[`${repo}/environments/azure-devops`].protection_rules[0].reviewers.push({ reviewer: { login: 'x' } })), /gate/],
  ['a gate without reviewers', () => edit(`${repo}/environments/azure-devops`, { protection_rules: [] }), /gate/],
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
  ['a failed retest', () => (artifacts['200'] = evidence('200', 'v1.0.1', 'failed')), /did not pass/],
  ['a retest in which the case was outdated', () => (artifacts['200']!['cases.json'] = '[{"id":"TC-001","status":"outdated","fingerprint":"1a2b3c4d"}]'), /TC-001 was outdated/],
  ['a retest whose evidence lists other cases', () => (artifacts['200']!['cases.json'] = '[]'), /does not say/],
  ['a retest without case statuses', () => delete artifacts['200']!['cases.json'], /does not say/],
  ['a retest without the case', () => (artifacts['200']!['outcomes.json'] = '{"version":"v1.0.1","tests":[]}'), /did not pass/],
  ['a retest on the affected version', () => (artifacts['200'] = evidence('200', 'v1.0.0', 'passed')), /v1\.0\.1/],
  ['a finding without a fixed version', () => saveFinding({ status: 'filed', fixedVersion: undefined }), /fixedVersion/],
  ['a bug that was never filed', () => rmSync(join(root, 'findings/F-001/receipts'), { recursive: true }), /receipt/],
  ['an uncertain filing', () => save('receipts/file.json', { result: 'uncertain', workItem: 40 }), /receipt/],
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
  setEnv({ FINGERPRINT: (await preview(context)).fingerprint });
  save('bug.md', '# Another title\n\nOther text\n');
  const receipt = await write(context);
  assert.equal(receipt.result, 'not-written');
  assert.match(receipt.reason!, /changed after the preview/);
  assert.deepEqual(changes, []);
});

for (const [name, approvals] of [
  ['no approval', []],
  ['a rejection', [{ state: 'rejected', user: { login: 'owner' }, environments: [{ name: 'azure-devops' }] }]],
  ['an approval by someone else', [{ state: 'approved', user: { login: 'bot[bot]' }, environments: [{ name: 'azure-devops' }] }]],
  ['an approval of another environment', [{ state: 'approved', user: { login: 'owner' }, environments: [{ name: 'other' }] }]],
] as [string, object[]][]) {
  test(`write: refuses ${name}`, async () => {
    setEnv({ FINGERPRINT: (await preview(context)).fingerprint });
    github[`${repo}/actions/runs/900/approvals`] = approvals;
    await assert.rejects(write(context), /not approved/);
    assert.deepEqual(changes, []);
  });
}

test('receipt: names approver, runs, commit and fingerprint', async () => {
  const { writeStartedAt, ...receipt } = await approveAndWrite();
  assert.ok(Math.abs(Date.now() - Date.parse(writeStartedAt)) < 60_000);
  assert.deepEqual(receipt, {
    finding: 'F-001', action: 'file', result: 'written', reason: null, workItem: 40, alreadyExisted: false,
    fingerprint: context.env['FINGERPRINT'], approvedBy: 'owner', approvalRun: 'https://github.com/owner/repo/actions/runs/900',
    testRun: 'https://github.com/owner/ai-test-flow-tests/actions/runs/100', commit: 'abc',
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
