import { expect, test } from '@playwright/test';
import path from 'node:path';
import { resolveBackendCommand, resolveGuardedBackendCommand } from '../backend-command';

const repoRoot = path.resolve('repo with spaces');

test.describe('backend startup command', () => {
  test('blocks backend startup without alert monitoring acknowledgement', () => {
    const command = resolveGuardedBackendCommand(repoRoot, {
      DSA_WEB_SMOKE_BACKEND_CMD: 'custom-backend',
    });
    expect(command).toContain('The backend automatically monitors alerts');
    expect(command).not.toContain('custom-backend');
  });

  test('uses the backend command after alert monitoring acknowledgement', () => {
    expect(
      resolveGuardedBackendCommand(repoRoot, {
        DSA_WEB_ACKNOWLEDGE_ALERT_MONITORING: '1',
        DSA_WEB_SMOKE_BACKEND_CMD: 'custom-backend',
      }),
    ).toBe('custom-backend');
  });

  test('preserves an explicit command override', () => {
    expect(
      resolveBackendCommand(repoRoot, {
        env: { DSA_WEB_SMOKE_BACKEND_CMD: 'custom-backend' },
      }),
    ).toBe('custom-backend');
  });

  for (const platform of ['win32', 'darwin', 'linux'] as const) {
    const pythonParts = platform === 'win32' ? ['Scripts', 'python.exe'] : ['bin', 'python'];

    test(`${platform}: prefers the activated environment and quotes its path`, () => {
      const activeEnv = path.resolve('active environment');
      const python = path.join(activeEnv, ...pythonParts);
      const command = resolveBackendCommand(repoRoot, {
        env: { VIRTUAL_ENV: activeEnv },
        platform,
        existsSync: () => true,
      });
      expect(command).toBe(`"${python}" -m ai_stock.web_server`);
    });

    for (const name of ['.venv', '.venv314']) {
      test(`${platform}: discovers ${name} without an activated environment`, () => {
        const python = path.join(repoRoot, name, ...pythonParts);
        const command = resolveBackendCommand(repoRoot, {
          env: {},
          platform,
          existsSync: (candidate) => candidate === python,
        });
        expect(command).toBe(`"${python}" -m ai_stock.web_server`);
      });
    }
  }

  test('uses PATH when no virtual environment exists', () => {
    expect(
      resolveBackendCommand(repoRoot, {
        env: {},
        existsSync: () => false,
      }),
    ).toBe('python -m ai_stock.web_server');
  });
});
