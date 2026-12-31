// Starts a pinned Chatwoot version from empty volumes, seeds it, and reports
// startup time and memory. Usage: node aut/chatwoot/start.ts v4.20.0 [--down]
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const images: Record<string, string> = {
  'v4.18.0': 'v4.18.0-ce@sha256:faaa58a911cda8f2ab9d717ddf8ca4332163b07da4c5da10711d896e5d667442',
  'v4.19.0': 'v4.19.0-ce@sha256:6f296843097eee1eb8b6968027908fb4bb3de0b72236aa6a8f21386603266c91',
  'v4.20.0': 'v4.20.0-ce@sha256:03cc2004299fec8142481a411906947928678fa0e126beb5248962183593f8be',
  'v4.20.3': 'v4.20.3-ce@sha256:eda5a2836db540b421d9f6ab16b89d6d7efe60e8ebf9e8c7331cc13190a29013',
  'v4.21.0': 'v4.21.0-ce@sha256:e27f75dd02652da0da511d5f19cf025272ef883937be5e6da145b4e136232a95',
};

const version = process.argv[2] ?? '';
const image = images[version];
if (!image) {
  console.error(`Choose a version: ${Object.keys(images).join(', ')}`);
  process.exit(2);
}

const root = fileURLToPath(new URL('../../', import.meta.url));
const project = `chatwoot-${version.replaceAll('.', '-')}`;
const env = { ...process.env, CHATWOOT_IMAGE: image };

function compose(args: string[], capture = false): string {
  const base = ['compose', '--env-file', '.env', '-f', 'aut/chatwoot/compose.yaml', '-p', project];
  const output = execFileSync('docker', [...base, ...args], {
    cwd: root,
    env,
    encoding: 'utf8',
    stdio: ['ignore', capture ? 'pipe' : 'inherit', 'inherit'],
  });
  return output ?? '';
}

function timed(label: string, action: () => void): void {
  const start = performance.now();
  action();
  results[label] = `${((performance.now() - start) / 1000).toFixed(1)} s`;
}

const results: Record<string, string> = {};

// Removes only this version's own containers and synthetic data.
compose(['--profile', 'seed', 'down', '--volumes']);
if (process.argv.includes('--down')) process.exit(0);

timed('image pull', () => compose(['--profile', 'seed', 'pull', '--quiet']));
timed('start until healthy', () => compose(['up', '--detach', '--wait', 'rails', 'worker', 'mailpit']));
timed('seed', () => compose(['run', '--rm', 'seed']));

const api = await fetch('http://localhost:3000/api');
const body = (await api.json()) as { version: string; queue_services: string; data_services: string };
results['health'] = `HTTP ${api.status}, version ${body.version}, Redis ${body.queue_services}, Postgres ${body.data_services}`;
if (`v${body.version}` !== version) throw new Error(`Expected ${version}, but the app reports ${body.version}`);

const ids = compose(['ps', '--quiet'], true).trim().split('\n');
results['memory'] = execFileSync(
  'docker',
  ['stats', '--no-stream', '--format', '{{.Name}} {{.MemUsage}}', ...ids],
  { encoding: 'utf8' },
).trim();

console.log(`\nResults for ${image}`);
for (const [label, value] of Object.entries(results)) console.log(`${label}: ${value}`);
