// Rejects words in front of AB#<id>: Azure Boards reads "Fixes AB#12" as an order to close the bug.
// Usage: node scripts/check-work-item-links.ts < text
import { text } from 'node:stream/consumers';

export function findStateChanges(input: string): string[] {
  return input.split(/\r?\n/).filter((line) => /AB#\d/i.test(line) && !/^\s*(- )?AB#\d+(?!.*AB#\d)/i.test(line));
}

if (import.meta.main) {
  const found = findStateChanges(await text(process.stdin));
  for (const line of found) console.error(`Write only "AB#<id>" at the start of a line: ${JSON.stringify(line)}`);
  process.exitCode = found.length ? 1 : 0;
}
