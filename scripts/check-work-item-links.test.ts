import assert from 'node:assert/strict';
import { test } from 'node:test';
import { findStateChanges } from './check-work-item-links.ts';

for (const text of ['Fixes AB#12', 'fixed AB#12', 'Done AB#12', 'Closes: AB#12', 'Validate AB#1, AB#12', 'Title (AB#12)', '- Fixes AB#12', 'text\nResolved   AB#12']) {
  test(`rejects ${JSON.stringify(text)}`, () => assert.equal(findStateChanges(text).length, 1));
}
for (const text of ['AB#12', '- AB#12', '  AB#12\r\nmore text', 'No link here', 'The rule: plain `AB#<id>` only']) {
  test(`allows ${JSON.stringify(text)}`, () => assert.deepEqual(findStateChanges(text), []));
}
