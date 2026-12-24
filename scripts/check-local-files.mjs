// Fails if Git tracks a file that must stay local, even one that was force-added.
import { execFileSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';

const forbidden = [
  /^\.local(\/|$)/i,
  /^CLAUDE\.local\.md$/i,
  /^\.claude\/settings\.local\.json$/i,
  /(^|\/)\.env$/i,
  /(^|\/)\.env\.(?!example$)[^/]+$/i,
  /(^|\/)(node_modules|test-results|playwright-report|blob-report|\.auth)\//i,
];

export function findForbidden(paths) {
  return paths.filter((path) => forbidden.some((pattern) => pattern.test(path)));
}

export function trackedFiles(cwd = process.cwd()) {
  // --full-name and :/ cover the whole repository from any subfolder.
  const output = execFileSync('git', ['ls-files', '-z', '--full-name', ':/'], {
    cwd,
    encoding: 'utf8',
  });
  return output.split('\0').filter(Boolean);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const found = findForbidden(trackedFiles());
  if (found.length > 0) {
    console.error('These files must stay local but are tracked by Git:');
    for (const path of found) console.error(`  ${path}`);
    console.error('Untrack each one with: git rm --cached <file>');
    process.exitCode = 1;
  } else {
    console.log('No local-only files are tracked.');
  }
}
