// Runs one command in the agent container as the GitHub App bot. M0 trial code.
// The private key stays on the host. The container gets a token that covers this
// repository only and is revoked when the command ends.
// Usage: node --env-file=.env agent/as-bot.ts [--tests] <command> [args...]
// --tests works in the test repository instead of this one.
import { spawnSync } from 'node:child_process';
import { createSign } from 'node:crypto';

const forTests = process.argv[2] === '--tests';
const repository = forTests ? 'ai-test-flow-tests' : 'ai-test-flow';
const { GITHUB_APP_ID: appId, GITHUB_APP_PRIVATE_KEY: key } = process.env;
const command = process.argv.slice(forTests ? 3 : 2);
if (!appId || !key || command.length === 0) {
  console.error('Set GITHUB_APP_ID and GITHUB_APP_PRIVATE_KEY in .env, and give a command to run.');
  process.exit(2);
}

function appToken(): string {
  const encode = (value: object) => Buffer.from(JSON.stringify(value)).toString('base64url');
  const now = Math.floor(Date.now() / 1000);
  const content = `${encode({ alg: 'RS256', typ: 'JWT' })}.${encode({ iat: now - 60, exp: now + 300, iss: appId })}`;
  return `${content}.${createSign('RSA-SHA256').update(content).sign(key!, 'base64url')}`;
}

async function github(method: string, path: string, token: string, body?: object): Promise<any> {
  const response = await fetch(`https://api.github.com${path}`, {
    method,
    headers: { authorization: `Bearer ${token}`, accept: 'application/vnd.github+json', 'x-github-api-version': '2022-11-28' },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) throw new Error(`${method} ${path} returned ${response.status}`);
  return response.status === 204 ? undefined : response.json();
}

const installations = await github('GET', '/app/installations', appToken());
if (installations.length !== 1) throw new Error(`Expected 1 installation of the App, found ${installations.length}`);
const { token, permissions } = await github('POST', `/app/installations/${installations[0].id}/access_tokens`, appToken(), {
  repositories: [repository],
  permissions: { contents: 'write', pull_requests: 'write' },
});
console.log(`Bot permissions: ${JSON.stringify(permissions)}`);

// Only the token is passed on, by name, so it never appears on a command line.
const {
  GITHUB_APP_PRIVATE_KEY, AZURE_DEVOPS_TOKEN, AZURE_DEVOPS_TOKEN_RESTRICTED, SECRET_KEY_BASE, SEED_USER_PASSWORD,
  SLACK_APP_TOKEN, SLACK_BOT_TOKEN, APPROVAL_APP_PRIVATE_KEY, ...rest } = process.env;
// Nor the key of any AI provider.
const passed = Object.fromEntries(Object.entries(rest).filter(([name]) => !name.endsWith('_API_KEY')));
try {
  const args = ['compose', '-f', 'agent/compose.yaml', 'exec', '-T', '-e', 'GH_TOKEN', '-e', `REPO=${repository}`, 'agent', ...command];
  process.exitCode = spawnSync('docker', args, { stdio: ['ignore', 'inherit', 'inherit'], env: { ...passed, GH_TOKEN: token } }).status ?? 1;
} finally {
  await github('DELETE', '/installation/token', token);
}
