// Runs one of the Python checks in this folder for a TypeScript script.
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

// On Windows, "python3" can be a link to the Microsoft Store.
const python = process.platform === 'win32' ? 'python' : 'python3';

export function runPython(script: string, args: string[], cwd?: string) {
  const result = spawnSync(python, [fileURLToPath(new URL(script, import.meta.url)), ...args], { cwd, encoding: 'utf8' });
  if (result.error) throw result.error;
  return result;
}
