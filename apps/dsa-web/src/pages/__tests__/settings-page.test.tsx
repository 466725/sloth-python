import type React from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { UiLanguageProvider } from '../../contexts/ui-language-context';
import { UI_LANGUAGE_STORAGE_KEY } from '../../utils/ui-language';
import SettingsPage from '../settings-page';

const {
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
} = vi.hoisted(() => ({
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
}));

vi.mock('../../hooks', () => ({
  useSystemConfig: () => useSystemConfigMock(),
}));

vi.mock('../../components/settings', () => ({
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
      {item.key.startsWith('AGENT_CONTEXT_') ? (
        <input
          aria-label={item.key}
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
          key: 'EMAIL_SENDER',
          value: 'sender@example.com',
          rawValueExists: true,
          isMasked: false,
          schema: {
            key: 'EMAIL_SENDER',
            category: 'notification',
            dataType: 'string',
            uiControl: 'text',
            isSensitive: false,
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
    load.mockResolvedValue(true);
    save.mockResolvedValue({ success: true });
    useSystemConfigMock.mockReturnValue(buildSystemConfigState());
  });

  it('renders category navigation and system settings modules', async () => {
    const { container } = render(<SettingsPage />);

    expect(await screen.findByRole('heading', { name: '系统设置' })).toBeInTheDocument();
    expect(container.querySelector('.settings-page')).toHaveClass('mx-auto', 'max-w-6xl');
    expect(load).toHaveBeenCalled();
  });

  it('does not render the removed version info panel', async () => {
    render(<SettingsPage />);

    expect(await screen.findByRole('heading', { name: '系统设置' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: '版本信息' })).not.toBeInTheDocument();
  });

  it('groups all data and search providers while retaining editable settings', () => {
    localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, 'en');
    const state = buildSystemConfigState();
    const searchKeys = [
      'ANSPIRE_API_KEYS',
      'BOCHA_API_KEYS',
      'TAVILY_API_KEYS',
      'BRAVE_API_KEYS',
      'SERPAPI_API_KEYS',
    ];
    useSystemConfigMock.mockReturnValue(
      buildSystemConfigState({
        activeCategory: 'data_source',
        itemsByCategory: {
          ...state.itemsByCategory,
          data_source: [...searchKeys, 'REALTIME_SOURCE_PRIORITY'].map((key) => ({
            key,
            value: '',
            rawValueExists: false,
            isMasked: false,
            schema: {
              key,
              title: key,
              category: 'data_source',
              dataType: 'string',
              uiControl: key === 'REALTIME_SOURCE_PRIORITY' ? 'text' : 'password',
              isSensitive: key !== 'REALTIME_SOURCE_PRIORITY',
              isRequired: false,
              isEditable: true,
              options: [],
              validation: key === 'REALTIME_SOURCE_PRIORITY' ? {} : { multiValue: true },
              displayOrder: 1,
            },
          })),
        },
      }),
    );

    render(
      <UiLanguageProvider>
        <SettingsPage />
      </UiLanguageProvider>,
    );

    const stock = screen.getByRole('region', { name: 'Stock-data integrations' });
    for (const name of [
      'efinance',
      'Tencent',
      'AKShare',
      'Yahoo Finance',
      'Finnhub',
      'Alpha Vantage',
    ]) {
      expect(within(stock).getByText(name)).toBeInTheDocument();
    }
    expect(within(stock).getByText('FINNHUB_API_KEY')).toBeInTheDocument();
    expect(within(stock).getByText('ALPHAVANTAGE_API_KEY')).toBeInTheDocument();
    const search = screen.getByRole('region', { name: 'Web-search services' });
    for (const name of [
      'Anspire Search',
      'Bocha',
      'Tavily',
      'Brave Search',
      'SerpAPI',
      'SearXNG',
    ]) {
      expect(within(search).getByText(name)).toBeInTheDocument();
    }
    for (const key of searchKeys) {
      expect(within(search).getByLabelText(key)).toBeEnabled();
    }
    const anspireInput = within(search).getByLabelText('ANSPIRE_API_KEYS');
    fireEvent.focus(anspireInput);
    fireEvent.change(anspireInput, {
      target: { value: 'new-key' },
    });
    expect(setDraftValue).toHaveBeenCalledWith('ANSPIRE_API_KEYS', 'new-key');
    expect(screen.getByLabelText('REALTIME_SOURCE_PRIORITY')).toBeEnabled();
  });

  it('labels provider details in Chinese without inventing missing search settings', () => {
    const state = buildSystemConfigState();
    useSystemConfigMock.mockReturnValue(
      buildSystemConfigState({
        activeCategory: 'data_source',
        itemsByCategory: {
          ...state.itemsByCategory,
          data_source: [{ key: 'REALTIME_SOURCE_PRIORITY', value: '' }],
        },
      }),
    );
    render(<SettingsPage />);
    expect(screen.getByRole('region', { name: '股票行情数据源' })).toBeInTheDocument();
    expect(screen.getByRole('region', { name: '网页搜索服务' })).toBeInTheDocument();
    expect(screen.getAllByText('当前后端未提供此设置。')).toHaveLength(5);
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
              key: 'AGENT_EVENT_MONITOR_INTERVAL_MINUTES',
              value: '5',
              rawValueExists: true,
              isMasked: false,
              schema: {
                key: 'AGENT_EVENT_MONITOR_INTERVAL_MINUTES',
                category: 'agent',
                dataType: 'integer',
                uiControl: 'number',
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
    expect(screen.getByText('AGENT_EVENT_MONITOR_INTERVAL_MINUTES')).toBeInTheDocument();
    expect(settingsPanelErrorBoundary).toHaveBeenCalledWith('Agent 设置');
  });

  it('groups context settings behind advanced options without changing their values', () => {
    const configState = buildSystemConfigState();
    useSystemConfigMock.mockReturnValue(
      buildSystemConfigState({
        activeCategory: 'agent',
        itemsByCategory: {
          ...configState.itemsByCategory,
          agent: [
            {
              key: 'AGENT_CONTEXT_COMPRESSION_ENABLED',
              value: 'false',
              rawValueExists: true,
              isMasked: false,
            },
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
              value: '8000',
              rawValueExists: true,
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

    expect(screen.getByTestId('settings-field-AGENT_CONTEXT_COMPRESSION_ENABLED')).toBeVisible();
    const advanced = screen.getByRole('button', { name: /高级选项/ });
    expect(advanced).toHaveAttribute('aria-expanded', 'false');
    expect(
      screen.getByTestId('settings-field-AGENT_CONTEXT_COMPRESSION_PROFILE'),
    ).not.toBeVisible();
    expect(setDraftValue).not.toHaveBeenCalled();

    fireEvent.click(advanced);
    expect(advanced).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByTestId('settings-field-AGENT_CONTEXT_COMPRESSION_PROFILE')).toBeVisible();
    expect(screen.getByLabelText('AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS')).toHaveValue('8000');
    fireEvent.change(screen.getByLabelText('AGENT_CONTEXT_PROTECTED_TURNS'), {
      target: { value: '7' },
    });
    expect(setDraftValue).toHaveBeenCalledWith('AGENT_CONTEXT_PROTECTED_TURNS', '7');
    fireEvent.click(advanced);
    fireEvent.click(advanced);
    expect(screen.getByLabelText('AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS')).toHaveValue('8000');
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

  it('opens advanced options when an advanced value has a validation issue', () => {
    const state = buildSystemConfigState();
    useSystemConfigMock.mockReturnValue(
      buildSystemConfigState({
        activeCategory: 'agent',
        itemsByCategory: {
          ...state.itemsByCategory,
          agent: [
            { key: 'AGENT_CONTEXT_COMPRESSION_ENABLED', value: 'true' },
            { key: 'AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS', value: '0' },
          ],
        },
        issueByKey: {
          AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS: [
            {
              key: 'AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS',
              severity: 'error',
              message: 'Invalid',
            },
          ],
        },
      }),
    );
    render(<SettingsPage />);
    expect(screen.getByRole('button', { name: /高级选项/ })).toHaveAttribute(
      'aria-expanded',
      'true',
    );
    expect(screen.getByText('请检查高级选项中的提示。')).toBeVisible();
    expect(screen.getByLabelText('AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS')).toBeVisible();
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

  it('renders email settings without a notification test panel', () => {
    useSystemConfigMock.mockReturnValue(buildSystemConfigState({ activeCategory: 'notification' }));

    render(<SettingsPage />);

    expect(screen.queryByText('通知测试')).not.toBeInTheDocument();
    expect(screen.getByTestId('settings-field-EMAIL_SENDER')).toHaveAttribute(
      'data-value',
      'sender@example.com',
    );
    expect(settingsPanelErrorBoundary).not.toHaveBeenCalledWith('通知测试');
    expect(settingsPanelErrorBoundary).toHaveBeenCalledWith('通知设置');
  });

  it('uses browser and backend logs in settings panel diagnostic hints', () => {
    useSystemConfigMock.mockReturnValue(buildSystemConfigState({ activeCategory: 'notification' }));

    render(<SettingsPage />);

    expect(screen.getAllByText(/浏览器开发者工具控制台与后端日志/)).toHaveLength(1);
  });
});
