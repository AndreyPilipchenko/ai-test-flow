// Used only to test the outcome reporter; never evidence about the application.
import { expect, test } from '@playwright/test';

test('passes', { tag: '@TC-901' }, () => expect(1).toBe(1));
test('wrong value', { tag: '@TC-902' }, () => expect('wrong').toBe('right'));
test('wrong value in a step', { tag: '@TC-903' }, () => test.step('check', () => expect('wrong').toBe('right')));
test('app stopped', { tag: '@TC-904' }, async ({ request }) => {
  await request.get('http://127.0.0.1:9/', { headers: { 'access-token': 'field-secret-value' } });
});
test('times out', { tag: '@TC-905' }, async () => {
  test.setTimeout(200);
  await new Promise(() => {});
});
test('skipped', { tag: '@TC-906' }, () => test.skip());
test('handled assertion, then another error', { tag: '@TC-907' }, () => {
  try {
    expect(1).toBe(2);
  } catch {
    throw new Error(`No email arrived ${process.env['PLANTED_SECRET']}`);
  }
});
test.describe('hook', () => {
  test.beforeEach(() => expect('setup').toBe('ready'));
  test('assertion in a hook', { tag: '@TC-908' }, () => {});
});
test('attaches text', { tag: '@TC-909' }, async ({}, info) => {
  await info.attach('transcript', { body: `text ${process.env['PLANTED_SECRET']}`, contentType: 'text/plain' });
});
