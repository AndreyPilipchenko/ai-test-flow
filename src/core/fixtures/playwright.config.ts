import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: '.',
  outputDir: process.env['OUTPUT_DIR'],
  reporter: [['../outcome-reporter.ts', { outputFile: process.env['OUTCOMES_FILE'], healthUrl: process.env['HEALTH_URL'], healthyPattern: /database ok/ }]],
  projects: [
    { name: 'setup', testMatch: 'setup.fixture.ts' },
    { name: 'tests', testMatch: 'outcomes.fixture.ts', dependencies: ['setup'] },
  ],
});
