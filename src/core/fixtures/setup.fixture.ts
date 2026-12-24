import { expect, test } from '@playwright/test';

test('app is healthy', () => expect(process.env['APP_STATE']).toBe('healthy'));
