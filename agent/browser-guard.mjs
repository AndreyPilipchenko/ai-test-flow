// Sits between the AI agent and @playwright/mcp. M0 trial code.
// Enforces a tool allowlist, a step limit, and an allowed-site check before and
// after each action. Playwright's own --allowed-origins does not stop redirects.
// Usage: node browser-guard.mjs <max steps> <origin,origin> -- <server command...>
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';

const [maxSteps, originList, , command, ...args] = process.argv.slice(2);
const limit = Number(maxSteps);
if (!Number.isInteger(limit) || limit < 1 || !originList || !command) throw new Error('Bad arguments');
const origins = new Set(originList.split(',').map((origin) => new URL(origin).origin));
const tools = new Set(['browser_navigate', 'browser_snapshot', 'browser_click', 'browser_type', 'browser_fill_form', 'browser_wait_for']);

const server = spawn(command, args, { stdio: ['pipe', 'pipe', 'inherit'] });
server.on('exit', (code) => process.exit(code ?? 1));
const waiting = new Map();
let steps = 0;
let nextId = 0;
let queue = Promise.resolve();

const toAgent = (message) => process.stdout.write(`${JSON.stringify(message)}\n`);
const toServer = (message) => server.stdin.write(`${JSON.stringify(message)}\n`);
const log = (text) => console.error(`[guard] step ${steps}/${limit} ${text}`);

function callServer(name, toolArgs) {
  const id = `guard-${++nextId}`;
  return new Promise((resolve) => {
    waiting.set(id, resolve);
    toServer({ jsonrpc: '2.0', id, method: 'tools/call', params: { name, arguments: toolArgs } });
  });
}

function allowed(address) {
  if (address === 'about:blank') return true;
  try {
    return origins.has(new URL(address).origin);
  } catch {
    return false;
  }
}

// Every open tab counts, so a pop-up cannot escape the check. Anything unreadable is refused.
async function outsideAddresses() {
  const reply = await callServer('browser_tabs', { action: 'list' });
  const text = reply.result?.content?.map((part) => part.text ?? '').join('\n') ?? '';
  const addresses = [...text.matchAll(/\]\(([^)\s]*)\)/g)].map((match) => match[1]);
  if (reply.error || reply.result?.isError || addresses.length === 0) return ['unknown address'];
  return addresses.filter((address) => !allowed(address));
}

async function callTool({ id, params }) {
  const refuse = (reason) => {
    log(`REFUSED ${params.name}: ${reason}`);
    toAgent({ jsonrpc: '2.0', id, result: { isError: true, content: [{ type: 'text', text: `Refused by guard: ${reason}` }] } });
  };
  if (steps >= limit) return refuse('step limit reached, stop and report');
  steps += 1;
  if (!tools.has(params.name)) return refuse('tool is not allowed');
  if (params.name === 'browser_navigate' && !allowed(params.arguments?.url)) return refuse('site is not allowed');

  const reply = await callServer(params.name, params.arguments);
  const outside = await outsideAddresses();
  if (outside.length > 0) {
    // Leave the page and withhold what it showed.
    await callServer('browser_close', {});
    return refuse(`the action led to a site that is not allowed (${outside.join(', ')})`);
  }
  log(`ok ${params.name}`);
  toAgent({ ...reply, id });
}

createInterface({ input: process.stdin }).on('line', (line) => {
  const message = JSON.parse(line);
  if (message.method === 'tools/call') queue = queue.then(() => callTool(message));
  else toServer(message);
}).on('close', () => server.kill());

createInterface({ input: server.stdout }).on('line', (line) => {
  const message = JSON.parse(line);
  const resolve = waiting.get(message.id);
  if (resolve) {
    waiting.delete(message.id);
    resolve(message);
    return;
  }
  if (message.result?.tools) message.result.tools = message.result.tools.filter((tool) => tools.has(tool.name));
  toAgent(message);
});
