// Takes from the test repository how to test, and decides here what counts as a result.
import type { PlaywrightTestConfig } from '@playwright/test';

// Pictures, videos and traces could show secrets that masking cannot reach.
const off = { trace: 'off', screenshot: 'off', video: 'off' } as const;

export function runConfig(tests: PlaywrightTestConfig | undefined, reporter: PlaywrightTestConfig['reporter']): PlaywrightTestConfig {
  // Without this, Playwright would search the wrong folder and could run no test at all.
  if (!tests?.testDir || !tests.projects?.length) throw new Error('The settings of ai-test-flow-tests were not loaded');
  return {
    testDir: tests.testDir,
    timeout: tests.timeout,
    expect: tests.expect,
    forbidOnly: true,
    retries: 0,
    reporter,
    use: { ...tests.use, ...off },
    projects: tests.projects.map((project) => ({ ...project, retries: 0, use: { ...project.use, ...off } })),
  };
}
