import type React from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { UiLanguageProvider } from '../../contexts/UiLanguageContext';
import { resolveWebBuildInfo } from '../../utils/constants';
import { UI_LANGUAGE_STORAGE_KEY } from '../../utils/uiLanguage';
import SettingsPage from '../SettingsPage';

const {
  exportEnv,
  importEnv,
  updateSystemConfig,
  desktopCheckForUpdates,
  desktopGetUpdateState,
  desktopInstallDownloadedUpdate,
  desktopOnUpdateStateChange,
  desktopOpenReleasePage,
  load,
  clearToast,
  setActiveCategory,
  save,
  resetDraft,
  setDraftValue,
  applyPartialUpdate,
  refreshAfterExternalSave,
  settingsPanelErrorBoundary,
  useSystemConfigMock,
  webBuildInfoMock,
} = vi.hoisted(() => ({
  exportEnv: vi.fn(),
  importEnv: vi.fn(),
  updateSystemConfig: vi.fn(),
  desktopCheckForUpdates: vi.fn(),
  desktopGetUpdateState: vi.fn(),
  desktopInstallDownloadedUpdate: vi.fn(),
  desktopOnUpdateStateChange: vi.fn(),
  desktopOpenReleasePage: vi.fn(),
  load: vi.fn(),
  clearToast: vi.fn(),
  setActiveCategory: vi.fn(),
  save: vi.fn(),
  resetDraft: vi.fn(),
  setDraftValue: vi.fn(),
  applyPartialUpdate: vi.fn(),
  refreshAfterExternalSave: vi.fn(),
  settingsPanelErrorBoundary: vi.fn(),
  useSystemConfigMock: vi.fn(),
  webBuildInfoMock: {
    version: '3.11.0',
    rawVersion: '3.11.0',
    buildId: 'build-20260329-021530Z',
    buildTime: '2026-03-29T02:15:30.000Z',
    isFallbackVersion: false,
  },
}));

const mockedAnchorClick = vi.fn();

vi.mock('../../hooks', () => ({
  useSystemConfig: () => useSystemConfigMock(),
}));

vi.mock('../../api/systemConfig', () => ({
  systemConfigApi: {
    exportEnv: (...args: unknown[]) => exportEnv(...args),
    importEnv: (...args: unknown[]) => importEnv(...args),
    update: (...args: unknown[]) => updateSystemConfig(...args),
  },
}));

vi.mock('../../utils/constants', async () => {
  const actual =
    await vi.importActual<typeof import('../../utils/constants')>('../../utils/constants');
  return {
    ...actual,
    WEB_BUILD_INFO: webBuildInfoMock,
  };
});

vi.mock('../../components/settings', () => ({
  NotificationTestPanel: ({ items }: { items: Array<{ key: string; value: string }> }) => (
    <div>通知测试面板:{items.map((item) => item.key).join(',')}</div>
  ),
  SettingsAlert: ({
    title,
    message,
    actionLabel,
    onAction,
  }: {
    title: string;
    message: string;
    actionLabel?: string;
    onAction?: () => void;
  }) => (
    <div>
      {title}:{message}
      {actionLabel ? (
        <button type="button" onClick={onAction}>
          {actionLabel}
        </button>
      ) : null}
    </div>
  ),
  SettingsCategoryNav: ({
    categories,
    activeCategory,
    onSelect,
  }: {
    categories: Array<{ category: string; title: string }>;
    activeCategory: string;
    onSelect: (value: string) => void;
  }) => (
    <nav>
      {categories.map((category) => (
        <button
          key={category.category}
          type="button"
          aria-pressed={activeCategory === category.category}
          onClick={() => onSelect(category.category)}
        >
          {category.title}
        </button>
      ))}
    </nav>
  ),
  SettingsField: ({
    item,
    compact,
    labelPrefix,
    value,
    onChange,
  }: {
    item: {
      key: string;
      schema?: {
        description?: string;
        options?: Array<string | { label: string; value: string }>;
      };
    };
    compact?: boolean;
    labelPrefix?: string;
    value: string;
    onChange: (key: string, value: string) => void;
  }) => (
    <div
      data-testid={`settings-field-${item.key}`}
      data-compact={compact || undefined}
      data-prefix={labelPrefix}
      data-value={value}
    >
      <div>{item.key}</div>
      {item.key === 'ANSPIRE_API_KEYS' ? (
        <input
          aria-label="Anspire key editor"
          value={value}
          onChange={(event) => onChange(item.key, event.target.value)}
        />
      ) : null}
      {item.schema?.description ? <p>{item.schema.description}</p> : null}
      {item.schema?.options?.map((option) => {
        const label = typeof option === 'string' ? option : option.label;
        const value = typeof option === 'string' ? option : option.value;
        return <span key={`${item.key}-${value}`}>{label}</span>;
      })}
    </div>
  ),
  SettingsLoading: () => <div>loading</div>,
  SettingsPanelErrorBoundary: ({
    title,
    diagnosticHint,
    children,
  }: {
    title: string;
    diagnosticHint?: React.ReactNode;
    children: React.ReactNode;
  }) => {
    settingsPanelErrorBoundary(title);
    return (
      <>
        {diagnosticHint ? <div>{diagnosticHint}</div> : null}
        {children}
      </>
    );
  },
  SettingsSectionCard: ({
    title,
    description,
    children,
  }: {
    title: string;
    description?: string;
    children: React.ReactNode;
  }) => (
    <section>
      <h2>{title}</h2>
      {description ? <p>{description}</p> : null}
      {children}
    </section>
  ),
}));

function createDesktopRuntime(overrides: Record<string, unknown> = {}) {
  return {
    version: '3.12.0',
    getUpdateState: desktopGetUpdateState,
    checkForUpdates: desktopCheckForUpdates,
    installDownloadedUpdate: desktopInstallDownloadedUpdate,
    openReleasePage: desktopOpenReleasePage,
    onUpdateStateChange: desktopOnUpdateStateChange,
    ...overrides,
  };
}

const settingsCategories = [
  { category: 'system', title: 'System', description: '系统设置', displayOrder: 1, fields: [] },
  { category: 'ai_model', title: 'AI', description: '模型配置', displayOrder: 3, fields: [] },
  {
    category: 'notification',
    title: 'Notification',
    description: '通知配置',
    displayOrder: 4,
    fields: [],
  },
  { category: 'agent', title: 'Agent', description: 'Agent 配置', displayOrder: 5, fields: [] },
];

type ConfigState = {
  categories: Array<{
    category: string;
    title: string;
    description: string;
    displayOrder: number;
    fields: [];
  }>;
  itemsByCategory: Record<string, Array<Record<string, unknown>>>;
  issueByKey: Record<string, unknown[]>;
  activeCategory: string;
  setActiveCategory: typeof setActiveCategory;
  hasDirty: boolean;
  dirtyCount: number;
  toast: null;
  clearToast: typeof clearToast;
  isLoading: boolean;
  isSaving: boolean;
  loadError: null;
  saveError: null;
  retryAction: null;
  load: typeof load;
  retry: ReturnType<typeof vi.fn>;
  save: typeof save;
  resetDraft: typeof resetDraft;
  setDraftValue: typeof setDraftValue;
  applyPartialUpdate: typeof applyPartialUpdate;
  getChangedItems: () => Array<{ key: string; value: string }>;
  refreshAfterExternalSave: typeof refreshAfterExternalSave;
  configVersion: string;
  maskToken: string;
  effectivePrimaryModel?: string;
  effectivePrimaryProvider?: string;
};

type ConfigOverride = Partial<ConfigState>;

function buildSystemConfigState(overrides: ConfigOverride = {}) {
  return {
    categories: settingsCategories,
    itemsByCategory: {
      system: [],
      ai_model: [
        {
          key: 'LLM_TEMPERATURE',
          value: '0.7',
          rawValueExists: true,
          isMasked: false,
          schema: {
            key: 'LLM_TEMPERATURE',
            category: 'ai_model',
            dataType: 'number',
            uiControl: 'number',
            isSensitive: false,
            isRequired: false,
            isEditable: true,
            options: [],
            validation: {},
            displayOrder: 1,
          },
        },
      ],
      agent: [
        {
          key: 'AGENT_ORCHESTRATOR_TIMEOUT_S',
          value: '600',
          rawValueExists: true,
          isMasked: false,
          schema: {
            key: 'AGENT_ORCHESTRATOR_TIMEOUT_S',
            category: 'agent',
            dataType: 'integer',
            uiControl: 'number',
            isSensitive: false,
            isRequired: false,
            isEditable: true,
            options: [],
            validation: {},
            displayOrder: 1,
          },
        },
      ],
      notification: [
        {
          key: 'WECHAT_WEBHOOK_URL',
          value: 'https://qyapi.example.com/hook',
          rawValueExists: true,
          isMasked: false,
          schema: {
            key: 'WECHAT_WEBHOOK_URL',
            category: 'notification',
            dataType: 'string',
            uiControl: 'password',
            isSensitive: true,
            isRequired: false,
            isEditable: true,
            options: [],
            validation: {},
            displayOrder: 1,
          },
        },
      ],
    },
    issueByKey: {},
    activeCategory: 'system',
    setActiveCategory,
    hasDirty: false,
    dirtyCount: 0,
    toast: null,
    clearToast,
    isLoading: false,
    isSaving: false,
    loadError: null,
    saveError: null,
    retryAction: null,
    load,
    retry: vi.fn(),
    save,
    resetDraft,
    setDraftValue,
    applyPartialUpdate,
    getChangedItems: () => [],
    refreshAfterExternalSave,
    configVersion: 'v1',
    maskToken: '******',
    ...overrides,
  };
}

describe('SettingsPage', () => {
  afterEach(() => {
    localStorage.removeItem(UI_LANGUAGE_STORAGE_KEY);
  });

  beforeEach(() => {
    vi.restoreAllMocks();
    vi.clearAllMocks();
    Object.assign(webBuildInfoMock, {
      version: '3.11.0',
      rawVersion: '3.11.0',
      buildId: 'build-20260329-021530Z',
      buildTime: '2026-03-29T02:15:30.000Z',
      isFallbackVersion: false,
    });
    load.mockResolvedValue(true);
    save.mockResolvedValue({ success: true });
    exportEnv.mockResolvedValue({
      content: 'STOCK_LIST=600519\n',
      configVersion: 'v1',
      updatedAt: '2026-03-21T00:00:00Z',
    });
    importEnv.mockResolvedValue({
      success: true,
      configVersion: 'v2',
      appliedCount: 1,
      skippedMaskedCount: 0,
      reloadTriggered: true,
      updatedKeys: ['STOCK_LIST'],
      warnings: [],
    });
    updateSystemConfig.mockResolvedValue({
      success: true,
      configVersion: 'v2',
      updatedKeys: ['STOCK_LIST'],
      reloadTriggered: true,
    });
    desktopGetUpdateState.mockResolvedValue({
      status: 'idle',
      currentVersion: '3.12.0',
      latestVersion: '',
      message: '',
    });
    desktopCheckForUpdates.mockResolvedValue({
      status: 'up-to-date',
      currentVersion: '3.12.0',
      latestVersion: '3.12.0',
      message: '当前桌面端已是最新版本。',
    });
    desktopInstallDownloadedUpdate.mockResolvedValue(true);
    desktopOpenReleasePage.mockResolvedValue(true);
    desktopOnUpdateStateChange.mockImplementation(() => () => undefined);
    useSystemConfigMock.mockReturnValue(buildSystemConfigState());
    delete (window as { dsaDesktop?: unknown }).dsaDesktop;
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:mock');
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined);
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(mockedAnchorClick);
  });

  it('renders category navigation and system settings modules', async () => {
    const { container } = render(<SettingsPage />);

    expect(await screen.findByRole('heading', { name: '系统设置' })).toBeInTheDocument();
    expect(container.querySelector('.settings-page')).toHaveClass('mx-auto', 'max-w-6xl');
    expect(load).toHaveBeenCalled();
  });

  it('renders web build info in system settings', async () => {
    render(<SettingsPage />);

    expect(await screen.findByRole('heading', { name: '版本信息' })).toBeInTheDocument();
    expect(screen.getByText('3.11.0')).toBeInTheDocument();
    expect(screen.getByText('build-20260329-021530Z')).toBeInTheDocument();
    expect(screen.getByText('2026-03-29T02:15:30.000Z')).toBeInTheDocument();
  });

  it('renders desktop app version in system settings during desktop runtime', async () => {
    (window as { dsaDesktop?: unknown }).dsaDesktop = { version: '3.12.0' };

    render(<SettingsPage />);

    expect(await screen.findByRole('heading', { name: '版本信息' })).toBeInTheDocument();
    expect(screen.getByText('桌面端版本')).toBeInTheDocument();
    expect(screen.getByText('3.12.0')).toBeInTheDocument();
  });

  it('keeps version grid at three columns when desktop runtime has no usable version', async () => {
    (window as { dsaDesktop?: unknown }).dsaDesktop = { version: '   ' };

    render(<SettingsPage />);

    const section = (await screen.findByRole('heading', { name: '版本信息' })).closest('section');
    const versionGrid = section?.querySelector('div.grid.grid-cols-1.gap-3');

    expect(screen.queryByText('桌面端版本')).not.toBeInTheDocument();
    expect(versionGrid).toHaveClass('md:grid-cols-3');
    expect(versionGrid).not.toHaveClass('md:grid-cols-4');
  });

  it('ignores non-string desktop runtime version values without breaking render', async () => {
    (window as { dsaDesktop?: unknown }).dsaDesktop = { version: 3120 };

    render(<SettingsPage />);

    const section = (await screen.findByRole('heading', { name: '版本信息' })).closest('section');
    const versionGrid = section?.querySelector('div.grid.grid-cols-1.gap-3');

    expect(screen.queryByText('桌面端版本')).not.toBeInTheDocument();
    expect(versionGrid).toHaveClass('md:grid-cols-3');
  });

  it('normalizes malformed desktop update payloads instead of throwing', async () => {
    desktopGetUpdateState.mockResolvedValue({
      status: 123,
      currentVersion: 3120,
      latestVersion: null,
      releaseUrl: { href: 'https://example.com' },
      checkedAt: ['2026-04-25T01:02:00Z'],
      message: false,
      releaseName: { text: 'v3.13.0' },
      tagName: undefined,
    });
    (window as { dsaDesktop?: unknown }).dsaDesktop = createDesktopRuntime();

    render(<SettingsPage />);

    await waitFor(() => {
      expect(desktopGetUpdateState).toHaveBeenCalledTimes(1);
    });
    expect(screen.getByRole('button', { name: '检查更新' })).toBeInTheDocument();
    expect(screen.queryByText('检查更新失败')).not.toBeInTheDocument();
    expect(screen.queryByText('发现新版本')).not.toBeInTheDocument();
  });

  it('falls back to build identifier when package version is still placeholder', () => {
    expect(
      resolveWebBuildInfo({
        packageVersion: '0.0.0',
        buildTimestamp: '2026-03-29T02:15:30.000Z',
      }),
    ).toEqual({
      version: 'build-20260329-021530Z',
      rawVersion: '0.0.0',
      buildId: 'build-20260329-021530Z',
      buildTime: '2026-03-29T02:15:30.000Z',
      isFallbackVersion: true,
    });
  });

  it('renders fallback version hint when package version is placeholder', async () => {
    Object.assign(webBuildInfoMock, {
      version: 'build-20260329-021530Z',
      rawVersion: '0.0.0',
      buildId: 'build-20260329-021530Z',
      buildTime: '2026-03-29T02:15:30.000Z',
      isFallbackVersion: true,
    });

    render(<SettingsPage />);

    expect(await screen.findByRole('heading', { name: '版本信息' })).toBeInTheDocument();
    expect(screen.getByText(/当前 package\.json 仍为占位版本 0\.0\.0/)).toBeInTheDocument();
    expect(screen.getAllByText('build-20260329-021530Z')).toHaveLength(2);
  });

  it('resets local drafts from the page header button', () => {
    useSystemConfigMock.mockReturnValue(buildSystemConfigState({ hasDirty: true, dirtyCount: 2 }));

    render(<SettingsPage />);

    // Clear the initial load call from useEffect
    vi.clearAllMocks();

    fireEvent.click(screen.getByRole('button', { name: '重置' }));

    // Reset should call resetDraft and NOT call load
    expect(resetDraft).toHaveBeenCalledTimes(1);
    expect(load).not.toHaveBeenCalled();
  });

  it('shows deep research and event monitor fields in the agent category when available', () => {
    useSystemConfigMock.mockReturnValue(
      buildSystemConfigState({
        activeCategory: 'agent',
        itemsByCategory: {
          ...buildSystemConfigState().itemsByCategory,
          agent: [
            {
              key: 'AGENT_ORCHESTRATOR_TIMEOUT_S',
              value: '600',
              rawValueExists: true,
              isMasked: false,
              schema: {
                key: 'AGENT_ORCHESTRATOR_TIMEOUT_S',
                category: 'agent',
                dataType: 'integer',
                uiControl: 'number',
                isSensitive: false,
                isRequired: false,
                isEditable: true,
                options: [],
                validation: {},
                displayOrder: 1,
              },
            },
            {
              key: 'AGENT_DEEP_RESEARCH_BUDGET',
              value: '30000',
              rawValueExists: true,
              isMasked: false,
              schema: {
                key: 'AGENT_DEEP_RESEARCH_BUDGET',
                category: 'agent',
                dataType: 'integer',
                uiControl: 'number',
                isSensitive: false,
                isRequired: false,
                isEditable: true,
                options: [],
                validation: {},
                displayOrder: 2,
              },
            },
            {
              key: 'AGENT_EVENT_MONITOR_ENABLED',
              value: 'false',
              rawValueExists: true,
              isMasked: false,
              schema: {
                key: 'AGENT_EVENT_MONITOR_ENABLED',
                category: 'agent',
                dataType: 'boolean',
                uiControl: 'switch',
                isSensitive: false,
                isRequired: false,
                isEditable: true,
                options: [],
                validation: {},
                displayOrder: 3,
              },
            },
          ],
        },
      }),
    );

    render(<SettingsPage />);

    expect(screen.getByText('AGENT_ORCHESTRATOR_TIMEOUT_S')).toBeInTheDocument();
    expect(screen.getByText('AGENT_DEEP_RESEARCH_BUDGET')).toBeInTheDocument();
    expect(screen.getByText('AGENT_EVENT_MONITOR_ENABLED')).toBeInTheDocument();
    expect(settingsPanelErrorBoundary).toHaveBeenCalledWith('Agent 设置');
  });

  it('renders context compression profile labels and blank preset guidance in agent settings', () => {
    const configState = buildSystemConfigState();
    useSystemConfigMock.mockReturnValue(
      buildSystemConfigState({
        activeCategory: 'agent',
        itemsByCategory: {
          ...configState.itemsByCategory,
          agent: [
            {
              key: 'AGENT_CONTEXT_COMPRESSION_PROFILE',
              value: 'balanced',
              rawValueExists: true,
              isMasked: false,
              schema: {
                key: 'AGENT_CONTEXT_COMPRESSION_PROFILE',
                category: 'agent',
                dataType: 'string',
                uiControl: 'select',
                isSensitive: false,
                isRequired: false,
                isEditable: true,
                options: [
                  { label: '成本优先', value: 'cost' },
                  { label: '均衡推荐', value: 'balanced' },
                  { label: '长上下文原文优先', value: 'long_context_raw_first' },
                ],
                validation: {
                  enum: ['cost', 'balanced', 'long_context_raw_first'],
                },
                displayOrder: 72,
              },
            },
            {
              key: 'AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS',
              value: '',
              rawValueExists: false,
              isMasked: false,
              schema: {
                key: 'AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS',
                category: 'agent',
                dataType: 'integer',
                uiControl: 'number',
                isSensitive: false,
                isRequired: false,
                isEditable: true,
                options: [],
                validation: { min: 1000 },
                displayOrder: 73,
                description:
                  '估算历史 token 超过该值时触发摘要；留空则跟随当前上下文压缩策略 profile 默认值。',
              },
            },
            {
              key: 'AGENT_CONTEXT_PROTECTED_TURNS',
              value: '',
              rawValueExists: false,
              isMasked: false,
              schema: {
                key: 'AGENT_CONTEXT_PROTECTED_TURNS',
                category: 'agent',
                dataType: 'integer',
                uiControl: 'number',
                isSensitive: false,
                isRequired: false,
                isEditable: true,
                options: [],
                validation: { min: 1 },
                displayOrder: 74,
                description:
                  '压缩时最近 N 个用户轮次及其后的回复保持原文；留空则跟随当前上下文压缩策略 profile 默认值。',
              },
            },
          ],
        },
      }),
    );

    render(<SettingsPage />);

    expect(screen.getByText('AGENT_CONTEXT_COMPRESSION_PROFILE')).toBeInTheDocument();
    expect(screen.getByText('成本优先')).toBeInTheDocument();
    expect(screen.getByText('均衡推荐')).toBeInTheDocument();
    expect(screen.getByText('长上下文原文优先')).toBeInTheDocument();
    expect(screen.getByText(/估算历史 token 超过该值时触发摘要/)).toHaveTextContent(
      '留空则跟随当前上下文压缩策略 profile 默认值',
    );
    expect(screen.getByText(/压缩时最近 N 个用户轮次及其后的回复保持原文/)).toHaveTextContent(
      '留空则跟随当前上下文压缩策略 profile 默认值',
    );
  });

  it('reset button semantic: discards local changes without network request', () => {
    // Simulate user has unsaved drafts
    const dirtyState = buildSystemConfigState({
      hasDirty: true,
      dirtyCount: 2,
    });

    useSystemConfigMock.mockReturnValue(dirtyState);

    render(<SettingsPage />);

    // Clear initial useEffect load call
    vi.clearAllMocks();

    // Click reset button
    fireEvent.click(screen.getByRole('button', { name: '重置' }));

    // Verify semantic: reset should only discard local changes
    // It should NOT trigger a network load
    expect(resetDraft).toHaveBeenCalledTimes(1);
    expect(load).not.toHaveBeenCalled();
    expect(save).not.toHaveBeenCalled();
  });

  it('does not render the removed base settings or stock import controls', () => {
    render(<SettingsPage />);

    expect(
      screen.queryByRole('button', { name: /Base settings|基础设置/ }),
    ).not.toBeInTheDocument();
    expect(screen.queryByText(/Smart import|智能导入/)).not.toBeInTheDocument();
    expect(
      screen.queryByText(/Images, CSV\/Excel files, and clipboard text/),
    ).not.toBeInTheDocument();
  });

  it.each([
    ['en', 'Current'],
    ['zh', '当前设置'],
  ])(
    'groups AI settings by provider in %s without dropping shared fields',
    (language, currentTitle) => {
      localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, language);
      const keys = [
        'ANSPIRE_LLM_ENABLED',
        'DEEPSEEK_API_KEY',
        'LLM_USAGE_HMAC_SECRET',
        'ANSPIRE_LLM_MODEL',
        'GEMINI_API_KEY',
        'OPENAI_API_KEY',
        'OPENAI_MODEL',
        'LITELLM_MODEL',
        'LLM_USAGE_HMAC_KEY_VERSION',
        'FUTURE_SETTING',
      ];
      useSystemConfigMock.mockReturnValue(
        buildSystemConfigState({
          activeCategory: 'ai_model',
          itemsByCategory: {
            ...buildSystemConfigState().itemsByCategory,
            ai_model: keys.map((key) => ({ key, value: '', schema: { validation: {} } })),
            data_source: [
              {
                key: 'ANSPIRE_API_KEYS',
                value: 'first-key,news-key',
                schema: { validation: { multiValue: true } },
              },
            ],
          },
        }),
      );

      render(
        <UiLanguageProvider>
          <SettingsPage />
        </UiLanguageProvider>,
      );

      const expectedGroups: Array<[string, string[]]> = [
        [
          currentTitle,
          [
            'LLM_USAGE_HMAC_SECRET',
            'LITELLM_MODEL',
            'LLM_USAGE_HMAC_KEY_VERSION',
            'FUTURE_SETTING',
          ],
        ],
        ['Anspire', ['ANSPIRE_API_KEYS']],
        ['DeepSeek', ['DEEPSEEK_API_KEY']],
        ['Gemini', ['GEMINI_API_KEY']],
        ['OpenAI', ['OPENAI_API_KEY']],
      ];
      expect(
        screen.getAllByRole('heading', { level: 3 }).map((heading) => heading.textContent),
      ).toEqual(expectedGroups.map(([title]) => title));
      for (const [title, groupKeys] of expectedGroups) {
        const section = screen.getByRole('region', { name: title });
        expect(section).toHaveClass('border');
        for (const key of groupKeys) {
          const field = within(section).getByTestId(`settings-field-${key}`);
          expect(field).toHaveAttribute('data-compact', 'true');
          if (title !== currentTitle) {
            expect(field).toHaveAttribute('data-prefix', title);
          }
          expect(screen.getAllByTestId(`settings-field-${key}`)).toHaveLength(1);
        }
      }
      for (const [title] of expectedGroups.slice(1)) {
        const section = screen.getByRole('region', { name: title });
        const inputs = within(section).getAllByRole('textbox');
        expect(inputs[0]).toHaveAttribute('readonly');
        expect(inputs[1]).toHaveAttribute('readonly');
        expect((inputs[0] as HTMLInputElement).value).toMatch(/^https:\/\//);
        expect(inputs[1]).not.toHaveValue('');
      }
      expect(screen.queryByTestId('settings-field-ANSPIRE_LLM_ENABLED')).not.toBeInTheDocument();
      expect(screen.getByTestId('settings-field-ANSPIRE_API_KEYS')).toHaveAttribute(
        'data-value',
        'first-key',
      );
      fireEvent.change(screen.getByLabelText('Anspire key editor'), {
        target: { value: 'replacement' },
      });
      expect(setDraftValue).toHaveBeenCalledWith('ANSPIRE_API_KEYS', 'replacement,news-key');
      setDraftValue.mockClear();
      fireEvent.change(screen.getByLabelText('Anspire key editor'), {
        target: { value: 'one,two' },
      });
      expect(setDraftValue).not.toHaveBeenCalled();
      expect(screen.getByRole('alert')).toBeInTheDocument();
    },
  );

  it('prevents saving an empty shared Anspire key while news keys remain', async () => {
    useSystemConfigMock.mockReturnValue(
      buildSystemConfigState({
        hasDirty: true,
        dirtyCount: 1,
        activeCategory: 'ai_model',
        itemsByCategory: {
          ...buildSystemConfigState().itemsByCategory,
          data_source: [
            {
              key: 'ANSPIRE_API_KEYS',
              value: ',news-key',
              schema: { validation: { multiValue: true } },
            },
          ],
        },
      }),
    );
    render(<SettingsPage />);
    fireEvent.click(screen.getByRole('button', { name: /保存配置/ }));
    expect(save).not.toHaveBeenCalled();
    expect(screen.getByRole('alert')).toHaveTextContent('Anspire');
  });

  it('shows the selected primary model for its provider', () => {
    useSystemConfigMock.mockReturnValue(
      buildSystemConfigState({
        activeCategory: 'ai_model',
        itemsByCategory: {
          ...buildSystemConfigState().itemsByCategory,
          ai_model: [
            { key: 'LITELLM_MODEL', value: 'gemini/custom-model', schema: { validation: {} } },
            { key: 'GEMINI_API_KEY', value: '', schema: { validation: {} } },
            { key: 'GEMINI_API_BASE', value: 'https://gemini.example', schema: { validation: {} } },
          ],
        },
      }),
    );
    render(<SettingsPage />);
    const section = screen.getByRole('region', { name: 'Gemini' });
    expect(within(section).getByLabelText('Base URL')).toHaveValue('https://gemini.example');
    expect(within(section).getByLabelText('模型')).toHaveValue('gemini/custom-model');
  });

  it.each([
    ['Anspire', 'ANSPIRE_API_KEYS', 'anspire', 'openai/Doubao-Seed-2.0-lite'],
    ['DeepSeek', 'DEEPSEEK_API_KEY', 'deepseek', 'deepseek/deepseek-chat'],
    ['Gemini', 'GEMINI_API_KEY', 'gemini', 'gemini/gemini-3.1-pro-preview'],
    ['OpenAI', 'OPENAI_API_KEY', 'openai', 'openai/gpt-5.5'],
  ])('enables %s with its key and normalized model', async (title, key, provider, model) => {
    localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, 'en');
    const keys = [
      'LITELLM_MODEL',
      'DEEPSEEK_API_KEY',
      'GEMINI_API_KEY',
      'OPENAI_API_KEY',
      'LLM_ACTIVE_PROVIDER',
    ];
    const items = keys.map((itemKey) => ({
      key: itemKey,
      value: itemKey === 'LITELLM_MODEL' ? 'deepseek/deepseek-custom' : 'test-key',
      schema: { validation: {} },
    }));
    useSystemConfigMock.mockReturnValue(
      buildSystemConfigState({
        activeCategory: 'ai_model',
        effectivePrimaryProvider: title === 'DeepSeek' ? 'gemini' : 'deepseek',
        effectivePrimaryModel: title === 'DeepSeek' ? 'gemini/current' : 'deepseek/deepseek-custom',
        itemsByCategory: {
          ...buildSystemConfigState().itemsByCategory,
          ai_model:
            title === 'DeepSeek'
              ? items.map((item) =>
                  item.key === 'LITELLM_MODEL' ? { ...item, value: 'gemini/current' } : item,
                )
              : items,
          data_source: [
            {
              key: 'ANSPIRE_API_KEYS',
              value: 'first-key,news-key',
              schema: { validation: { multiValue: true } },
            },
          ],
        },
        getChangedItems: () => [
          { key, value: key === 'ANSPIRE_API_KEYS' ? 'first-key,news-key' : 'test-key' },
          { key: 'LLM_TEMPERATURE', value: '0.5' },
        ],
      }),
    );
    render(
      <UiLanguageProvider>
        <SettingsPage />
      </UiLanguageProvider>,
    );

    const section = screen.getByRole('region', { name: title });
    const enable = within(section).getByRole('button', { name: `Enable ${title}` });
    expect(enable).toHaveAttribute('data-variant', 'settings-primary');
    fireEvent.click(enable);
    await waitFor(() =>
      expect(save).toHaveBeenCalledWith([
        { key: 'LLM_ACTIVE_PROVIDER', value: provider },
        { key: 'LITELLM_MODEL', value: model },
        { key, value: key === 'ANSPIRE_API_KEYS' ? 'first-key,news-key' : 'test-key' },
        ...(provider === 'anspire' ? [{ key: 'ANSPIRE_LLM_ENABLED', value: 'true' }] : []),
      ]),
    );
    expect(screen.queryByTestId('settings-field-LLM_ACTIVE_PROVIDER')).not.toBeInTheDocument();
  });

  it.each([
    ['en', 'OpenAI enabled', 'Enable Gemini', 'Enter an API key for Gemini first.'],
    ['zh', 'OpenAI 已启用', '启用 Gemini', '请先填写 Gemini API Key。'],
  ])(
    'shows the actual active provider and rejects missing keys in %s',
    (language, enabledLabel, enableLabel, error) => {
      localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, language);
      useSystemConfigMock.mockReturnValue(
        buildSystemConfigState({
          activeCategory: 'ai_model',
          effectivePrimaryProvider: 'openai',
          effectivePrimaryModel: 'openai/gpt-5.5',
          itemsByCategory: {
            ...buildSystemConfigState().itemsByCategory,
            ai_model: [
              { key: 'LITELLM_MODEL', value: 'gemini/unsaved-model', schema: { validation: {} } },
              { key: 'OPENAI_API_KEY', value: 'configured', schema: { validation: {} } },
              { key: 'GEMINI_API_KEY', value: '', schema: { validation: {} } },
            ],
          },
        }),
      );
      render(
        <UiLanguageProvider>
          <SettingsPage />
        </UiLanguageProvider>,
      );
      const enabled = screen.getByRole('button', { name: enabledLabel });
      expect(enabled).toBeDisabled();
      expect(enabled).toHaveAttribute('data-variant', 'settings-secondary');
      fireEvent.click(screen.getByRole('button', { name: enableLabel }));
      expect(screen.getByRole('alert')).toHaveTextContent(error);
      expect(save).not.toHaveBeenCalled();
    },
  );

  it('reports when a saved provider switch is not active', async () => {
    localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, 'en');
    save.mockResolvedValue({ success: false, activationFailed: true });
    useSystemConfigMock.mockReturnValue(
      buildSystemConfigState({
        activeCategory: 'ai_model',
        effectivePrimaryProvider: 'openai',
        itemsByCategory: {
          ...buildSystemConfigState().itemsByCategory,
          ai_model: [{ key: 'GEMINI_API_KEY', value: 'test-key', schema: { validation: {} } }],
        },
      }),
    );
    render(
      <UiLanguageProvider>
        <SettingsPage />
      </UiLanguageProvider>,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Enable Gemini' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Settings were saved, but Gemini activation could not be confirmed.',
    );
  });

  it('displays only the unified temperature setting', () => {
    useSystemConfigMock.mockReturnValue(
      buildSystemConfigState({
        activeCategory: 'ai_model',
        itemsByCategory: {
          ...buildSystemConfigState().itemsByCategory,
          ai_model: [
            { key: 'LITELLM_MODEL', value: '' },
            { key: 'DEEPSEEK_API_KEY', value: 'test-key' },
            { key: 'LLM_TEMPERATURE', value: '' },
          ],
        },
      }),
    );
    render(<SettingsPage />);
    expect(screen.getByTestId('settings-field-LLM_TEMPERATURE')).toHaveAttribute('data-value', '');
    expect(screen.queryByTestId('settings-field-GEMINI_TEMPERATURE')).not.toBeInTheDocument();
    expect(screen.queryByTestId('settings-field-OPENAI_TEMPERATURE')).not.toBeInTheDocument();
  });

  it('saves generic settings without feature-specific side effects', async () => {
    save.mockResolvedValue({ success: true });
    useSystemConfigMock.mockReturnValue(
      buildSystemConfigState({
        hasDirty: true,
        dirtyCount: 1,
        getChangedItems: () => [{ key: 'LLM_TEMPERATURE', value: '0.5' }],
      }),
    );

    render(<SettingsPage />);

    fireEvent.click(screen.getByRole('button', { name: /保存配置/ }));

    await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
  });

  it('renders notification test panel before notification fields', () => {
    useSystemConfigMock.mockReturnValue(buildSystemConfigState({ activeCategory: 'notification' }));

    render(<SettingsPage />);

    expect(screen.getByText('通知测试面板:WECHAT_WEBHOOK_URL')).toBeInTheDocument();
    expect(screen.getByText('WECHAT_WEBHOOK_URL')).toBeInTheDocument();
    expect(settingsPanelErrorBoundary).toHaveBeenCalledWith('通知测试');
    expect(settingsPanelErrorBoundary).toHaveBeenCalledWith('通知设置');
  });

  it('uses browser and backend logs in settings panel diagnostic hints outside desktop runtime', () => {
    useSystemConfigMock.mockReturnValue(buildSystemConfigState({ activeCategory: 'notification' }));

    render(<SettingsPage />);

    expect(screen.getAllByText(/浏览器开发者工具控制台与后端日志/)).toHaveLength(2);
    expect(screen.queryByText('desktop.log')).not.toBeInTheDocument();
  });

  it('uses desktop log in settings panel diagnostic hints during desktop runtime', () => {
    useSystemConfigMock.mockReturnValue(buildSystemConfigState({ activeCategory: 'notification' }));
    (window as { dsaDesktop?: unknown }).dsaDesktop = createDesktopRuntime();

    render(<SettingsPage />);

    expect(screen.getAllByText('desktop.log')).toHaveLength(2);
    expect(screen.queryByText(/浏览器开发者工具控制台与后端日志/)).not.toBeInTheDocument();
  });

  it('keeps env backup actions disabled outside desktop runtime', () => {
    render(<SettingsPage />);

    expect(screen.getByRole('heading', { name: '配置备份' })).toBeInTheDocument();
    expect(screen.getByText(/Web 端不支持原始/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '导出 .env' })).toBeDisabled();
    expect(screen.getByRole('button', { name: '导入 .env' })).toBeDisabled();
    expect(screen.getByText(/Docker 部署中/)).toHaveTextContent('ENV_FILE');
  });

  it('exports saved env from config backup actions', async () => {
    (window as { dsaDesktop?: unknown }).dsaDesktop = { version: '3.12.0' };

    render(<SettingsPage />);

    vi.clearAllMocks();

    fireEvent.click(screen.getByRole('button', { name: '导出 .env' }));

    await waitFor(() => expect(exportEnv).toHaveBeenCalledTimes(1));
    expect(mockedAnchorClick).toHaveBeenCalledTimes(1);
    expect(load).not.toHaveBeenCalled();
  });

  it('asks for confirmation before importing when local drafts exist', async () => {
    (window as { dsaDesktop?: unknown }).dsaDesktop = { version: '3.12.0' };
    useSystemConfigMock.mockReturnValue(buildSystemConfigState({ hasDirty: true, dirtyCount: 2 }));

    render(<SettingsPage />);

    vi.clearAllMocks();

    fireEvent.click(screen.getByRole('button', { name: '导入 .env' }));

    expect(await screen.findByText('导入会覆盖当前草稿')).toBeInTheDocument();
    expect(importEnv).not.toHaveBeenCalled();
  });

  it('reloads config after successful env import', async () => {
    (window as { dsaDesktop?: unknown }).dsaDesktop = { version: '3.12.0' };

    const { container } = render(<SettingsPage />);

    vi.clearAllMocks();

    const input = container.querySelector('input[type="file"]');
    expect(input).not.toBeNull();

    fireEvent.change(input as HTMLInputElement, {
      target: {
        files: [new File(['STOCK_LIST=300750\n'], 'desktop-backup.env', { type: 'text/plain' })],
      },
    });

    await waitFor(() => expect(importEnv).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(load).toHaveBeenCalledTimes(1));
  });

  it('shows an error when env import succeeds but reload fails', async () => {
    (window as { dsaDesktop?: unknown }).dsaDesktop = { version: '3.12.0' };
    load.mockResolvedValue(false);

    const { container } = render(<SettingsPage />);

    vi.clearAllMocks();
    load.mockResolvedValue(false);

    const input = container.querySelector('input[type="file"]');
    expect(input).not.toBeNull();

    fireEvent.change(input as HTMLInputElement, {
      target: {
        files: [new File(['STOCK_LIST=300750\n'], 'desktop-backup.env', { type: 'text/plain' })],
      },
    });

    await waitFor(() => expect(importEnv).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(load).toHaveBeenCalledTimes(1));
    expect(screen.getByText('配置已导入但刷新失败')).toBeInTheDocument();
    expect(
      screen.getByText('备份已导入，但重新加载配置失败，请手动重载页面。'),
    ).toBeInTheDocument();
    expect(screen.queryByText('已导入 .env 备份并重新加载配置。')).not.toBeInTheDocument();
  });

  it('renders desktop update notice when a newer release is available', async () => {
    desktopGetUpdateState.mockResolvedValue({
      status: 'update-available',
      currentVersion: '3.12.0',
      latestVersion: '3.13.0',
      releaseUrl: 'https://github.com/466725/sloth-python/releases/tag/v3.13.0',
      message: '发现新版本 3.13.0，可前往 GitHub Releases 下载更新。',
    });
    (window as { dsaDesktop?: unknown }).dsaDesktop = createDesktopRuntime();

    render(<SettingsPage />);

    expect(await screen.findByText(/发现新版本:当前 3\.12\.0，最新 3\.13\.0/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '前往下载' })).toBeInTheDocument();
  });

  it('checks desktop updates on demand and renders the latest-version state', async () => {
    (window as { dsaDesktop?: unknown }).dsaDesktop = createDesktopRuntime();

    render(<SettingsPage />);

    fireEvent.click(await screen.findByRole('button', { name: '检查更新' }));

    await waitFor(() => expect(desktopCheckForUpdates).toHaveBeenCalledTimes(1));
    expect(await screen.findByText('已是最新版本:当前桌面端已是最新版本。')).toBeInTheDocument();
  });

  it('opens GitHub release page from desktop update notice', async () => {
    desktopGetUpdateState.mockResolvedValue({
      status: 'update-available',
      currentVersion: '3.12.0',
      latestVersion: '3.13.0',
      releaseUrl: 'https://github.com/466725/sloth-python/releases/tag/v3.13.0',
      message: '发现新版本 3.13.0，可前往 GitHub Releases 下载更新。',
    });
    (window as { dsaDesktop?: unknown }).dsaDesktop = createDesktopRuntime();

    render(<SettingsPage />);

    fireEvent.click(await screen.findByRole('button', { name: '前往下载' }));

    await waitFor(() => {
      expect(desktopOpenReleasePage).toHaveBeenCalledWith(
        'https://github.com/466725/sloth-python/releases/tag/v3.13.0',
      );
    });
  });

  it('renders downloaded desktop update and starts install on demand', async () => {
    desktopGetUpdateState.mockResolvedValue({
      status: 'update-downloaded',
      updateMode: 'auto',
      currentVersion: '3.12.0',
      latestVersion: '3.13.0',
      releaseUrl: 'https://github.com/466725/sloth-python/releases/tag/v3.13.0',
      message: '新版本 3.13.0 已下载，可重启应用完成安装。',
      downloadPercent: 100,
    });
    (window as { dsaDesktop?: unknown }).dsaDesktop = createDesktopRuntime();

    render(<SettingsPage />);

    expect(
      await screen.findByText('更新已下载:新版本 3.13.0 已下载，可重启应用完成安装。'),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '重启安装' }));

    await waitFor(() => expect(desktopInstallDownloadedUpdate).toHaveBeenCalledTimes(1));
  });
});
