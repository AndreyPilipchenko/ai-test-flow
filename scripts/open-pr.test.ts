import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { chmodSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';

const root = mkdtempSync(join(tmpdir(), 'open-pr-')).replaceAll('\\', '/');
after(() => rmSync(root, { recursive: true, force: true }));
for (const name of ['main', 'tests']) mkdirSync(join(root, name));
writeFileSync(join(root, 'tests', 'a.spec.ts'), '');

// On Windows, plain "bash" may start WSL instead of Git Bash.
const bash = process.platform === 'win32' ? 'C:/Program Files/Git/bin/bash.exe' : 'bash';
const openPr = (repo: string, args = ['bot/x', 'Title', 'body.md', 'a.spec.ts']) =>
  spawnSync(bash, ['agent/open-pr.sh', ...args], {
    encoding: 'utf8',
    // GIT_DIR points nowhere, so the script always stops before it reaches GitHub.
    env: { ...process.env, GH_TOKEN: 'not-a-real-token', GIT_DIR: `${root}/none`, MAIN_DIR: `${root}/main`, TESTS_DIR: `${root}/tests`, REPO: repo },
  });

test('works in the folder of the chosen repository', () => {
  assert.match(openPr('ai-test-flow').stderr, /a\.spec\.ts is not a file/);
  assert.doesNotMatch(openPr('ai-test-flow-tests').stderr, /is not a file|unknown repository/);
});

test('refuses any other repository', () => {
  const { status, stderr } = openPr('someone/else');
  assert.equal(status, 2);
  assert.match(stderr, /unknown repository/);
});

test('a draft names only its finding', () => {
  for (const args of [['--draft'], ['--draft', '../F-001'], ['--draft', 'F-002', 'README.md']]) assert.match(openPr('ai-test-flow', args).stderr, /usage: open-pr --draft/);
  assert.match(openPr('ai-test-flow', ['--draft', 'F-002']).stderr, /findings\/F-002\/finding\.json does not exist/);
  assert.match(openPr('ai-test-flow-tests', ['--draft', 'F-002']).stderr, /belongs to ai-test-flow/);
});

test('a draft is pushed to its branch, with nothing else and without a pull request', () => {
  const git = (cwd: string, ...args: string[]) => {
    const identity = ['-c', 'user.name=t', '-c', 'user.email=t@example.test', '-c', 'core.autocrlf=false', '-c', 'commit.gpgsign=false'];
    const { status, stdout, stderr } = spawnSync('git', [...identity, ...args], { cwd, encoding: 'utf8' });
    assert.equal(status, 0, stderr);
    return stdout.trim();
  };
  const [origin, clone, bin] = ['origin.git', 'clone', 'bin'].map((name) => join(root, name)) as [string, string, string];
  git(root, 'init', '-q', '--bare', '-b', 'main', origin);
  git(root, 'clone', '-q', origin, clone);
  mkdirSync(join(clone, 'scripts'));
  for (const name of ['check_local_files.py', 'check_work_item_links.py']) writeFileSync(join(clone, 'scripts', name), '');
  writeFileSync(join(clone, 'other.txt'), 'main');
  git(clone, 'add', '.');
  git(clone, 'commit', '-qm', 'main');
  git(clone, 'push', '-q', 'origin', 'HEAD:main');
  mkdirSync(join(clone, 'findings', 'F-002'), { recursive: true });
  writeFileSync(join(clone, 'findings', 'F-002', 'finding.json'), '{}');
  // As after a copy from Windows. Git on Windows itself ignores this.
  chmodSync(join(clone, 'findings', 'F-002', 'finding.json'), 0o755);
  writeFileSync(join(clone, 'other.txt'), 'not part of the draft');
  mkdirSync(join(clone, 'ai-test-flow-tests', '.git'), { recursive: true });
  // Stands in for GitHub, npm, Python and the clone of the test repository. A call of curl would be a pull request.
  mkdirSync(bin);
  writeFileSync(join(bin, 'npm'), '#!/bin/bash\n');
  // Reads its input like the real check; otherwise the pipe may break.
  writeFileSync(join(bin, 'python3'), '#!/bin/bash\ncat > /dev/null\n');
  writeFileSync(join(bin, 'curl'), '#!/bin/bash\necho "curl was called" >&2; exit 9\n');
  writeFileSync(join(bin, 'git'), `#!/bin/bash\n[ "$1" = -C ] && exit 0\nexec "${process.platform === 'win32' ? '/mingw64/bin/git' : '/usr/bin/git'}" -c "url.${origin.replaceAll('\\\\', '/')}.insteadOf=https://github.com/AndreyPilipchenko/ai-test-flow.git" "$@"\n`);
  const unix = (path: string) => (process.platform === 'win32' ? path.replaceAll('\\', '/').replace(/^(\w):/, (_, drive) => `/${drive.toLowerCase()}`) : path);
  const { GIT_DIR: _, ...env } = process.env;
  const result = spawnSync(bash, ['-c', `chmod +x "${unix(bin)}"/*; PATH="${unix(bin)}:$PATH" bash agent/open-pr.sh --draft F-002`], {
    encoding: 'utf8', env: { ...env, GH_TOKEN: 'not-a-real-token', MAIN_DIR: unix(clone), REPO: 'ai-test-flow' },
  });
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /Pushed bot\/finding-f-002/);
  assert.equal(git(origin, 'diff', '--name-only', 'main', 'bot/finding-f-002'), 'findings/F-002/finding.json');
  assert.match(git(origin, 'ls-tree', '-r', 'bot/finding-f-002', 'findings'), /^100644 /);
});
