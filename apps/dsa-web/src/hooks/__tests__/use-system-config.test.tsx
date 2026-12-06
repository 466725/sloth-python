import { act, renderHook, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useSystemConfig } from '../use-system-config';

const { getConfig, validate, update } = vi.hoisted(() => ({
  getConfig: vi.fn(),
  validate: vi.fn(),
  update: vi.fn(),
}));

vi.mock('../../api/system-config', () => ({
  systemConfigApi: {
    getConfig,
    validate,
    update,
  },
  SystemConfigConflictError: class extends Error {},
  SystemConfigValidationError: class extends Error {
    issues: unknown[] = [];
    parsedError = {
      title: 'validation error',
      message: 'validation error',
      rawMessage: 'validation error',
      category: 'http_error',
    };
  },
}));

const sampleConfig = {
  configVersion: 'v1',
  maskToken: '******',
  items: [
    {
      key: 'LOG_LEVEL',
      value: 'INFO',
      rawValueExists: true,
      isMasked: false,
      schema: {
        key: 'LOG_LEVEL',
        category: 'system',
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
};

const sampleLlmConfig = {
  ...sampleConfig,
  items: [
    ...sampleConfig.items,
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
        displayOrder: 10,
      },
    },
    {
      key: 'LITELLM_MODEL',
      value: 'gpt-5.0',
      rawValueExists: true,
      isMasked: false,
      schema: {
        key: 'LITELLM_MODEL',
        category: 'ai_model',
        dataType: 'string',
        uiControl: 'text',
        isSensitive: false,
        isRequired: false,
        isEditable: true,
        options: [],
        validation: {},
        displayOrder: 20,
      },
    },
    {
      key: 'OPENAI_BASE_URL',
      value: 'https://api.openai.com/v1',
      rawValueExists: true,
      isMasked: false,
      schema: {
        key: 'OPENAI_BASE_URL',
        category: 'ai_model',
        dataType: 'string',
        uiControl: 'text',
        isSensitive: false,
        isRequired: false,
        isEditable: true,
        options: [],
        validation: {},
        displayOrder: 30,
      },
    },
    {
      key: 'OPENAI_MODEL',
      value: 'gpt-4o',
      rawValueExists: true,
      isMasked: false,
      schema: {
        key: 'OPENAI_MODEL',
        category: 'ai_model',
        dataType: 'string',
        uiControl: 'text',
        isSensitive: false,
        isRequired: false,
        isEditable: true,
        options: [],
        validation: {},
        displayOrder: 35,
      },
    },
  ],
};

describe('useSystemConfig', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getConfig.mockResolvedValue(sampleConfig);
    validate.mockResolvedValue({ valid: true, issues: [] });
    update.mockResolvedValue({ warnings: [] });
  });

  it('keeps load callback stable after a successful load', async () => {
    const { result } = renderHook(() => useSystemConfig());
    const firstLoad = result.current.load;

    await act(async () => {
      await result.current.load();
    });

    await waitFor(() => {
      expect(result.current.isLoading).toBe(false);
    });

    expect(getConfig).toHaveBeenCalledTimes(1);
    expect(result.current.load).toBe(firstLoad);
  });

  it('does not save an untouched field merely because it has a default', async () => {
    getConfig.mockResolvedValue({
      ...sampleConfig,
      items: [
        ...sampleConfig.items,
        {
          key: 'BIAS_THRESHOLD',
          value: '',
          rawValueExists: false,
          isMasked: false,
          schema: {
            key: 'BIAS_THRESHOLD',
            category: 'data_source',
            dataType: 'number',
            uiControl: 'number',
            isSensitive: false,
            isRequired: false,
            isEditable: true,
            defaultValue: '5.0',
            options: [],
            validation: {},
            displayOrder: 2,
          },
        },
      ],
    });
    const { result } = renderHook(() => useSystemConfig());
    await act(async () => {
      await result.current.load();
    });
    expect(result.current.hasDirty).toBe(false);
    expect(result.current.getChangedItems()).toEqual([]);
    act(() => result.current.setDraftValue('LOG_LEVEL', 'DEBUG'));
    await act(async () => {
      await result.current.save();
    });
    expect(update.mock.calls[0][0].items).toEqual([{ key: 'LOG_LEVEL', value: 'DEBUG' }]);
  });

  it('hides notification options from UI while retaining loaded backend values', async () => {
    const hiddenKeys = [
      'EMAIL_SENDER_NAME',
      'MARKDOWN_TO_IMAGE_CHANNELS',
      'MARKDOWN_TO_IMAGE_MAX_CHARS',
      'MD2IMG_ENGINE',
      'SINGLE_STOCK_NOTIFY',
    ];
    const emailItems = [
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
      ...hiddenKeys.map((key, index) => ({
        key,
        value: key === 'SINGLE_STOCK_NOTIFY' ? 'false' : `backend-value-${index}`,
        rawValueExists: true,
        isMasked: false,
        schema: {
          key,
          category: 'notification',
          dataType: 'string',
          uiControl: 'text',
          isSensitive: false,
          isRequired: false,
          isEditable: true,
          options: [],
          validation: {},
          displayOrder: index + 2,
        },
      })),
    ];
    getConfig.mockResolvedValueOnce({
      ...sampleConfig,
      items: [...sampleConfig.items, ...emailItems],
    });

    const { result } = renderHook(() => useSystemConfig());
    await act(async () => {
      await result.current.load();
    });

    expect(result.current.itemsByCategory.notification.map((item) => item.key)).toEqual([
      'EMAIL_SENDER',
    ]);
    expect(
      result.current.categories.find((category) => category.category === 'notification')?.fields,
    ).toHaveLength(1);
    expect(result.current.serverItems.map((item) => item.key)).toEqual(
      expect.arrayContaining(hiddenKeys),
    );
    expect(
      result.current.serverItems.find((item) => item.key === 'SINGLE_STOCK_NOTIFY')?.value,
    ).toBe('false');
  });

  it('updates the runtime model after save without persisting an inferred override', async () => {
    const inferredConfig = {
      ...sampleLlmConfig,
      effectivePrimaryModel: 'openai/Doubao-Seed-2.0-lite',
      items: sampleLlmConfig.items.map((item) =>
        item.key === 'LITELLM_MODEL' ? { ...item, value: '', rawValueExists: false } : item,
      ),
    };
    getConfig.mockResolvedValueOnce(inferredConfig).mockResolvedValueOnce({
      ...inferredConfig,
      effectivePrimaryModel: 'gemini/next-model',
    });
    const { result } = renderHook(() => useSystemConfig());
    await act(async () => {
      await result.current.load();
    });
    expect(result.current.effectivePrimaryModel).toBe('openai/Doubao-Seed-2.0-lite');
    expect(result.current.hasDirty).toBe(false);
    act(() => result.current.setDraftValue('LLM_TEMPERATURE', '0.5'));
    await act(async () => {
      await result.current.save();
    });
    expect(update.mock.calls[0][0].items).toEqual([{ key: 'LLM_TEMPERATURE', value: '0.5' }]);
    expect(result.current.effectivePrimaryModel).toBe('gemini/next-model');
  });

  it('saves only switch fields and preserves unrelated drafts', async () => {
    update.mockResolvedValue({ reloadTriggered: true, warnings: [] });
    const refreshed = {
      ...sampleLlmConfig,
      configVersion: 'v2',
      effectivePrimaryModel: 'gemini/model',
      effectivePrimaryProvider: 'gemini',
      items: sampleLlmConfig.items.map((item) =>
        item.key === 'LITELLM_MODEL' ? { ...item, value: 'gemini/model' } : item,
      ),
    };
    getConfig.mockResolvedValueOnce(sampleLlmConfig).mockResolvedValueOnce(refreshed);
    const { result } = renderHook(() => useSystemConfig());
    await act(async () => {
      await result.current.load();
    });
    act(() => result.current.setDraftValue('LLM_TEMPERATURE', '0.4'));
    const switchItems = [
      { key: 'LLM_ACTIVE_PROVIDER', value: 'gemini' },
      { key: 'LITELLM_MODEL', value: 'gemini/model' },
    ];
    await act(async () => {
      await result.current.save(switchItems);
    });
    expect(update.mock.calls[0][0].items).toEqual(switchItems);
    expect(result.current.getChangedItems()).toEqual([{ key: 'LLM_TEMPERATURE', value: '0.4' }]);
    expect(result.current.effectivePrimaryProvider).toBe('gemini');
    expect(result.current.configVersion).toBe('v2');
  });

  it('reports a saved switch that did not become active', async () => {
    getConfig.mockResolvedValue(sampleLlmConfig);
    update.mockResolvedValue({ reloadTriggered: false, warnings: [] });
    const { result } = renderHook(() => useSystemConfig());
    await act(async () => {
      await result.current.load();
    });
    let outcome: Awaited<ReturnType<typeof result.current.save>> | undefined;
    await act(async () => {
      outcome = await result.current.save([
        { key: 'LLM_ACTIVE_PROVIDER', value: 'gemini' },
        { key: 'LITELLM_MODEL', value: 'gemini/model' },
      ]);
    });
    expect(outcome).toEqual({ success: false, activationFailed: true });
    expect(result.current.retryAction).toBeNull();
  });

  it('allows a failed switch to be retried without saving unrelated drafts', async () => {
    getConfig.mockResolvedValue(sampleLlmConfig);
    validate
      .mockResolvedValueOnce({ valid: false, issues: [] })
      .mockResolvedValueOnce({ valid: true, issues: [] });
    const { result } = renderHook(() => useSystemConfig());
    await act(async () => {
      await result.current.load();
    });
    act(() => result.current.setDraftValue('LLM_TEMPERATURE', '0.4'));
    const switchItems = [{ key: 'LITELLM_MODEL', value: 'gemini/model' }];
    await act(async () => {
      await result.current.save(switchItems);
    });
    expect(result.current.retryAction).toBeNull();
    await act(async () => {
      await result.current.save(switchItems);
    });
    expect(update.mock.calls[0][0].items).toEqual(switchItems);
    expect(result.current.getChangedItems()).toEqual([{ key: 'LLM_TEMPERATURE', value: '0.4' }]);
  });

  it('keeps legacy LLM provider fields in save payload without hidden-field migration', async () => {
    const savedConfig = {
      ...sampleLlmConfig,
      items: sampleLlmConfig.items.map((item) => {
        if (item.key === 'LITELLM_MODEL') {
          return { ...item, value: 'qwen/qwen2.5' };
        }
        if (item.key === 'OPENAI_BASE_URL') {
          return { ...item, value: 'https://api.example.org/v1' };
        }
        if (item.key === 'OPENAI_MODEL') {
          return { ...item, value: 'gpt-4o-mini' };
        }
        return item;
      }),
    };

    getConfig.mockResolvedValueOnce(sampleLlmConfig);
    getConfig.mockResolvedValueOnce(savedConfig);

    const { result } = renderHook(() => useSystemConfig());

    await act(async () => {
      await result.current.load();
    });

    await waitFor(() => {
      expect(result.current.isLoading).toBe(false);
    });

    act(() => {
      result.current.setDraftValue('LITELLM_MODEL', 'qwen/qwen2.5');
      result.current.setDraftValue('OPENAI_BASE_URL', 'https://api.example.org/v1');
      result.current.setDraftValue('OPENAI_MODEL', 'gpt-4o-mini');
    });

    expect(result.current.hasDirty).toBe(true);

    await act(async () => {
      await result.current.save();
    });

    expect(validate).toHaveBeenCalledTimes(1);
    expect(validate).toHaveBeenCalledWith({
      items: [
        { key: 'LITELLM_MODEL', value: 'qwen/qwen2.5' },
        { key: 'OPENAI_BASE_URL', value: 'https://api.example.org/v1' },
        { key: 'OPENAI_MODEL', value: 'gpt-4o-mini' },
      ],
    });
    expect(update).toHaveBeenCalledTimes(1);
    expect(update).toHaveBeenCalledWith({
      configVersion: 'v1',
      maskToken: '******',
      reloadNow: true,
      items: [
        { key: 'LITELLM_MODEL', value: 'qwen/qwen2.5' },
        { key: 'OPENAI_BASE_URL', value: 'https://api.example.org/v1' },
        { key: 'OPENAI_MODEL', value: 'gpt-4o-mini' },
      ],
    });
    expect(result.current.serverItems.find((item) => item.key === 'OPENAI_BASE_URL')?.value).toBe(
      'https://api.example.org/v1',
    );
    expect(result.current.serverItems.find((item) => item.key === 'OPENAI_MODEL')?.value).toBe(
      'gpt-4o-mini',
    );
    expect(result.current.hasDirty).toBe(false);
    expect(result.current.dirtyCount).toBe(0);
  });

  it('only resets local draft edits without mutating server values for LLM fields', async () => {
    const current = sampleLlmConfig;
    getConfig.mockResolvedValueOnce(current);

    const { result } = renderHook(() => useSystemConfig());

    await act(async () => {
      await result.current.load();
    });

    act(() => {
      result.current.setDraftValue('LITELLM_MODEL', 'qwen/qwen2.5');
      result.current.setDraftValue('OPENAI_BASE_URL', 'https://api.example.org/v1');
    });

    expect(result.current.hasDirty).toBe(true);
    expect(result.current.dirtyCount).toBe(2);

    act(() => {
      result.current.resetDraft();
    });

    expect(result.current.hasDirty).toBe(false);
    expect(result.current.dirtyCount).toBe(0);

    await act(async () => {
      await result.current.save();
    });

    expect(validate).not.toHaveBeenCalled();
    expect(update).not.toHaveBeenCalled();
  });

  it('preserves unrelated runtime model fields when saving non-runtime config keys', async () => {
    const updatedConfig = {
      ...sampleLlmConfig,
      items: sampleLlmConfig.items.map((item) => {
        if (item.key === 'LOG_LEVEL') {
          return { ...item, value: 'DEBUG' };
        }
        return item;
      }),
    };

    getConfig.mockResolvedValueOnce(sampleLlmConfig);
    getConfig.mockResolvedValueOnce(updatedConfig);

    const { result } = renderHook(() => useSystemConfig());

    await act(async () => {
      await result.current.load();
    });

    await waitFor(() => {
      expect(result.current.isLoading).toBe(false);
    });

    act(() => {
      result.current.setDraftValue('LOG_LEVEL', 'DEBUG');
    });

    expect(result.current.hasDirty).toBe(true);
    expect(result.current.dirtyCount).toBe(1);

    await act(async () => {
      await result.current.save();
    });

    expect(validate).toHaveBeenCalledTimes(1);
    expect(validate).toHaveBeenCalledWith({
      items: [{ key: 'LOG_LEVEL', value: 'DEBUG' }],
    });
    expect(update).toHaveBeenCalledTimes(1);
    expect(update).toHaveBeenCalledWith({
      configVersion: 'v1',
      maskToken: '******',
      reloadNow: true,
      items: [{ key: 'LOG_LEVEL', value: 'DEBUG' }],
    });

    expect(result.current.serverItems.find((item) => item.key === 'LITELLM_MODEL')?.value).toBe(
      'gpt-5.0',
    );
    expect(result.current.serverItems.find((item) => item.key === 'OPENAI_BASE_URL')?.value).toBe(
      'https://api.openai.com/v1',
    );
    expect(result.current.serverItems.find((item) => item.key === 'OPENAI_MODEL')?.value).toBe(
      'gpt-4o',
    );
    expect(result.current.hasDirty).toBe(false);
    expect(result.current.dirtyCount).toBe(0);
  });
});
