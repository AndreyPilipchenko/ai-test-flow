// If this fails, every test is reported as blocked, not as a product defect.
import { expect, test } from '@playwright/test';

test('Chatwoot is healthy and runs the expected version', async ({ request }) => {
  const expected = process.env['AUT_VERSION'];
  expect(expected, 'AUT_VERSION must name the version under test').toBeTruthy();
  const response = await request.get('/api');
  expect(response.status()).toBe(200);
  expect(await response.json()).toMatchObject({
    version: expected!.replace(/^v/, ''),
    queue_services: 'ok',
    data_services: 'ok',
  });
});
