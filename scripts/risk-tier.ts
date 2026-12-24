// Prints the risk tier of a change: the highest tier that matches any changed file.
// Usage: node scripts/risk-tier.ts <policy.json> <base> <head>
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { posix } from 'node:path';

const evidence = {
  T0: 'Checks pass',
  T1: 'Checks and AI review',
  T2: 'T1, plus proof that affected tests can fail',
  T3: 'T2, plus a written risk and rollback note',
};
type Tier = keyof typeof evidence;
type Policy = { default: Tier; rules: { tier: Tier; paths: string[] }[] };

export function riskTier(policy: Policy, paths: string[]): { tier: Tier; files: { path: string; tier: Tier }[] } {
  if (paths.length === 0) throw new Error('No changed files found');
  const files = paths.map((path) => {
    const tiers = policy.rules.filter((rule) => rule.paths.some((glob) => posix.matchesGlob(path, glob))).map(({ tier }) => tier);
    return { path, tier: tiers.sort().at(-1) ?? policy.default };
  });
  return { tier: files.map(({ tier }) => tier).sort().at(-1)!, files };
}

if (import.meta.main) {
  const [policyFile, base, head] = process.argv.slice(2);
  if (!policyFile || !base || !head) throw new Error('Usage: risk-tier.ts <policy.json> <base> <head>');
  // --no-renames lists the old and the new path, so moving a guarded file still counts.
  const changed = execFileSync('git', ['diff', '--name-only', '--no-renames', '-z', `${base}...${head}`], { encoding: 'utf8' });
  const { tier, files } = riskTier(JSON.parse(readFileSync(policyFile, 'utf8')), changed.split('\0').filter(Boolean));
  console.log(`Risk tier: ${tier}\nEvidence needed before a person merges: ${evidence[tier]}\n`);
  for (const file of files) console.log(`- ${file.tier} ${JSON.stringify(file.path)}`);
}
