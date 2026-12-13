import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { ReactNode } from 'react';
import { UiLanguageProvider, useUiLanguage } from '../../../contexts/ui-language-context';
import { UI_LANGUAGE_STORAGE_KEY } from '../../../utils/ui-language';
import type { SystemConfigItem } from '../../../types/system-config';
import { SettingsField } from '../settings-field';

describe('SettingsField', () => {
  it('displays the returned notification timezone and allows edits', () => {
    const onChange = vi.fn();
    const item: SystemConfigItem = {
      key: 'NOTIFICATION_TIMEZONE',
      value: 'Asia/Shanghai',
      rawValueExists: false,
      isMasked: false,
      schema: {
        key: 'NOTIFICATION_TIMEZONE',
        title: 'Notification Timezone',
        category: 'notification',
        dataType: 'string',
        uiControl: 'text',
        isSensitive: false,
        isRequired: false,
        isEditable: true,
        defaultValue: 'Asia/Shanghai',
        options: [],
        validation: {},
        displayOrder: 1,
      },
    };
    const { rerender } = render(
      <SettingsField item={item} value={item.value} onChange={onChange} />,
    );
    const input = screen.getByRole('textbox');
    expect(input).toHaveValue('Asia/Shanghai');
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.change(input, { target: { value: 'America/New_York' } });
    expect(onChange).toHaveBeenCalledWith('NOTIFICATION_TIMEZONE', 'America/New_York');
    rerender(<SettingsField item={item} value="" onChange={onChange} />);
    expect(input).toHaveValue('');
  });

  it('shows the bias default without changing the saved or edited value', () => {
    const onChange = vi.fn();
    const item: SystemConfigItem = {
      key: 'BIAS_THRESHOLD',
      value: '',
      rawValueExists: false,
      isMasked: false,
      schema: {
        key: 'BIAS_THRESHOLD',
        title: 'Bias Threshold (%)',
        category: 'data_source',
        dataType: 'number',
        uiControl: 'number',
        isSensitive: false,
        isRequired: false,
        isEditable: true,
        defaultValue: '5.0',
        options: [],
        validation: {},
        displayOrder: 1,
      },
    };
    const { rerender } = render(<SettingsField item={item} value="" onChange={onChange} />);
    const input = screen.getByRole('spinbutton');
    expect(input).toHaveValue(null);
    expect(input).toHaveAttribute('placeholder', '5.0');
    expect(screen.getByText('默认值：5.0')).toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();

    rerender(<SettingsField item={item} value="8" onChange={onChange} />);
    expect(input).toHaveValue(8);
    fireEvent.change(input, { target: { value: '' } });
    expect(onChange).toHaveBeenCalledWith('BIAS_THRESHOLD', '');
    rerender(
      <SettingsField item={{ ...item, rawValueExists: true }} value="" onChange={onChange} />,
    );
    expect(input).toHaveValue(null);
  });

  it.each([
    {
      key: 'MARKET_REVIEW_REGION',
      defaultValue: 'cn',
      defaultLabel: 'A-shares',
      options: ['us', 'cn', 'both'],
      editedValue: 'us',
    },
    {
      key: 'MARKET_REVIEW_COLOR_SCHEME',
      defaultValue: 'green_up',
      defaultLabel: 'Green up / red down',
      options: [
        { value: 'red_up', label: 'Red Up / Green Down' },
        { value: 'green_up', label: 'Green Up / Red Down' },
      ],
      editedValue: 'red_up',
    },
    {
      key: 'NOTIFICATION_MIN_SEVERITY',
      defaultValue: '',
      defaultLabel: '',
      options: [
        { value: '', label: 'Not set' },
        { value: 'warning', label: 'Warning' },
      ],
      editedValue: 'warning',
    },
  ])(
    'selects the meaningful default for $key without saving an override',
    ({ key, defaultValue, defaultLabel, options, editedValue }) => {
      const onChange = vi.fn();
      const item: SystemConfigItem = {
        key,
        value: '',
        rawValueExists: false,
        isMasked: false,
        schema: {
          key,
          title: 'Test select',
          category: 'system',
          dataType: 'string',
          uiControl: 'select',
          isSensitive: false,
          isRequired: false,
          isEditable: true,
          defaultValue,
          options,
          validation: {},
          displayOrder: 1,
        },
      };
      const previousLanguage = localStorage.getItem(UI_LANGUAGE_STORAGE_KEY);
      localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, 'en');
      try {
        const { rerender } = render(
          <UiLanguageProvider>
            <SettingsField item={item} value="" onChange={onChange} />
          </UiLanguageProvider>,
        );
        if (defaultLabel) {
          expect(screen.getByText(`Default: ${defaultLabel}`)).toBeInTheDocument();
        }
        const select = screen.getByRole('combobox');
        expect(select).toHaveValue(defaultValue);
        expect(screen.getAllByRole('option')).toHaveLength(options.length);
        expect(screen.queryByRole('option', { name: 'Select' })).not.toBeInTheDocument();
        expect(onChange).not.toHaveBeenCalled();

        fireEvent.change(select, { target: { value: editedValue } });
        expect(onChange).toHaveBeenCalledWith(key, editedValue);
        rerender(
          <UiLanguageProvider>
            <SettingsField item={item} value={editedValue} onChange={onChange} />
          </UiLanguageProvider>,
        );
        expect(select).toHaveValue(editedValue);
      } finally {
        if (previousLanguage === null) localStorage.removeItem(UI_LANGUAGE_STORAGE_KEY);
        else localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, previousLanguage);
      }
    },
  );

  it('does not expose defaults for sensitive controls', () => {
    const item: SystemConfigItem = {
      key: 'TEST_SECRET',
      value: '',
      rawValueExists: false,
      isMasked: false,
      schema: {
        key: 'TEST_SECRET',
        category: 'system',
        dataType: 'string',
        uiControl: 'password',
        isSensitive: true,
        isRequired: false,
        isEditable: true,
        defaultValue: 'example-secret',
        options: [],
        validation: {},
        displayOrder: 1,
      },
    };
    render(<SettingsField item={item} value="" onChange={vi.fn()} />);
    expect(screen.queryByText(/example-secret/)).not.toBeInTheDocument();
    expect(screen.queryByPlaceholderText('example-secret')).not.toBeInTheDocument();
  });

  it('shows the active inferred primary model without setting an override', () => {
    const onChange = vi.fn();
    const item = {
      key: 'LITELLM_MODEL',
      value: '',
      rawValueExists: false,
      isMasked: false,
      schema: {
        key: 'LITELLM_MODEL',
        category: 'ai_model' as const,
        dataType: 'string' as const,
        uiControl: 'text' as const,
        isSensitive: false,
        isRequired: false,
        isEditable: true,
        options: [],
        validation: {},
        displayOrder: 1,
      },
    };
    const { rerender } = render(
      <SettingsField
        item={item}
        value=""
        onChange={onChange}
        effectivePrimaryModel="openai/Doubao-Seed-2.0-lite"
      />,
    );
    const input = screen.getByLabelText('主模型');
    expect(input).toHaveValue('openai/Doubao-Seed-2.0-lite');
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.focus(input);
    expect(input).toHaveValue('');
    expect(input).toHaveAttribute('placeholder', 'openai/Doubao-Seed-2.0-lite');
    fireEvent.blur(input);
    expect(input).toHaveValue('openai/Doubao-Seed-2.0-lite');
    expect(onChange).not.toHaveBeenCalled();
    rerender(
      <SettingsField
        item={item}
        value=""
        onChange={onChange}
        effectivePrimaryModel="gemini/new-model"
      />,
    );
    expect(input).toHaveValue('gemini/new-model');
    fireEvent.focus(input);
    fireEvent.change(input, { target: { value: 'deepseek/custom' } });
    expect(onChange).toHaveBeenCalledWith('LITELLM_MODEL', 'deepseek/custom');
    fireEvent.blur(input);
    rerender(
      <SettingsField
        item={item}
        value="gemini/pending"
        onChange={onChange}
        effectivePrimaryModel="openai/active"
      />,
    );
    expect(input).toHaveValue('openai/active');
    fireEvent.focus(input);
    expect(input).toHaveValue('gemini/pending');
    rerender(
      <SettingsField
        item={item}
        value="gemini/edited"
        onChange={onChange}
        effectivePrimaryModel="openai/active"
        primaryModelDirty
      />,
    );
    fireEvent.blur(input);
    expect(input).toHaveValue('gemini/edited');
  });

  it('displays and updates the unified temperature slider', () => {
    const onChange = vi.fn();
    render(
      <SettingsField
        item={{
          key: 'LLM_TEMPERATURE',
          value: '0.25',
          rawValueExists: true,
          isMasked: false,
          schema: {
            key: 'LLM_TEMPERATURE',
            title: 'Temperature',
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
        }}
        value="0.25"
        onChange={onChange}
      />,
    );
    const slider = screen.getByRole('slider');
    expect(slider).toHaveValue('0.25');
    fireEvent.change(slider, { target: { value: '0.3' } });
    expect(onChange).toHaveBeenCalledWith('LLM_TEMPERATURE', '0.3');
  });

  it.each([
    ['en', 'Gemini Model', 'Model', 'View Gemini Model configuration help'],
    ['zh', 'Gemini 模型', '模型', '查看 Gemini 模型 配置说明'],
  ])(
    'renders compact provider fields accessibly in %s',
    (language, title, shortTitle, helpLabel) => {
      const previousLanguage = localStorage.getItem(UI_LANGUAGE_STORAGE_KEY);
      localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, language);
      const onChange = vi.fn();

      try {
        render(
          <UiLanguageProvider>
            <SettingsField
              item={{
                key: 'GEMINI_MODEL',
                value: 'gemini/example',
                rawValueExists: true,
                isMasked: false,
                schema: {
                  key: 'GEMINI_MODEL',
                  title: 'Gemini Model',
                  description: 'Gemini model description',
                  category: 'ai_model',
                  dataType: 'string',
                  uiControl: 'text',
                  isSensitive: false,
                  isRequired: false,
                  isEditable: true,
                  options: [],
                  validation: {},
                  displayOrder: 1,
                  helpKey: 'settings.ai_model.legacy_provider_params',
                },
              }}
              value="gemini/example"
              onChange={onChange}
              compact
              labelPrefix="Gemini"
              issues={[
                {
                  key: 'GEMINI_MODEL',
                  code: 'invalid',
                  message: 'Invalid model',
                  severity: 'error',
                },
              ]}
            />
          </UiLanguageProvider>,
        );

        const input = screen.getByLabelText(title);
        const label = input.ownerDocument.querySelector(`label[for="${input.id}"]`);
        expect(input.parentElement?.parentElement).not.toHaveClass('border');
        expect(label).toHaveTextContent(title);
        expect(label?.querySelector('.sr-only')).toHaveTextContent('Gemini');
        expect(label?.lastChild?.textContent).toBe(shortTitle);
        expect(screen.queryByText('Gemini model description')).not.toBeInTheDocument();
        expect(screen.getByText('Invalid model')).toBeInTheDocument();
        fireEvent.change(input, { target: { value: 'gemini/updated' } });
        expect(onChange).toHaveBeenCalledWith('GEMINI_MODEL', 'gemini/updated');
        fireEvent.click(screen.getByRole('button', { name: helpLabel }));
        expect(screen.getByRole('dialog')).toHaveTextContent('GEMINI_MODEL');
      } finally {
        if (previousLanguage === null) {
          localStorage.removeItem(UI_LANGUAGE_STORAGE_KEY);
        } else {
          localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, previousLanguage);
        }
      }
    },
  );

  it('prefers localized Chinese field titles over backend schema titles', () => {
    render(
      <SettingsField
        item={{
          key: 'LITELLM_MODEL',
          value: 'openai/gpt-4o',
          rawValueExists: true,
          isMasked: false,
          schema: {
            key: 'LITELLM_MODEL',
            title: 'Primary Model',
            category: 'ai_model',
            dataType: 'string',
            uiControl: 'text',
            isSensitive: false,
            isRequired: false,
            isEditable: true,
            options: [],
            validation: {},
            displayOrder: 1,
          },
        }}
        value="openai/gpt-4o"
        onChange={vi.fn()}
      />,
    );

    expect(screen.getByLabelText('主模型')).toBeInTheDocument();
    expect(screen.queryByLabelText('Primary Model')).not.toBeInTheDocument();
  });

  it('renders sensitive field metadata and validation errors', () => {
    const onChange = vi.fn();

    render(
      <SettingsField
        item={{
          key: 'OPENAI_API_KEY',
          value: 'secret',
          rawValueExists: true,
          isMasked: false,
          schema: {
            key: 'OPENAI_API_KEY',
            category: 'ai_model',
            dataType: 'string',
            uiControl: 'password',
            isSensitive: true,
            isRequired: true,
            isEditable: true,
            options: [],
            validation: {},
            displayOrder: 1,
          },
        }}
        value="secret"
        onChange={onChange}
        issues={[
          {
            key: 'OPENAI_API_KEY',
            code: 'required',
            message: 'API Key 必填',
            severity: 'error',
          },
        ]}
      />,
    );

    expect(screen.getByText('敏感')).toBeInTheDocument();
    expect(screen.getByText('API Key 必填')).toBeInTheDocument();

    const input = screen.getByLabelText('OpenAI API Key');
    fireEvent.focus(input);
    fireEvent.change(input, {
      target: { value: 'updated-secret' },
    });

    expect(onChange).toHaveBeenCalledWith('OPENAI_API_KEY', 'updated-secret');
  });

  it('masks a revealed provider key when focus leaves the control', () => {
    render(
      <SettingsField
        item={{
          key: 'OPENAI_API_KEY',
          value: 'example-key',
          rawValueExists: true,
          isMasked: false,
          schema: {
            key: 'OPENAI_API_KEY',
            category: 'ai_model',
            dataType: 'string',
            uiControl: 'password',
            isSensitive: true,
            isRequired: false,
            isEditable: true,
            options: [],
            validation: {},
            displayOrder: 1,
          },
        }}
        value="example-key"
        onChange={vi.fn()}
        maskOnBlur
      />,
    );
    const input = screen.getByLabelText('OpenAI API Key');
    fireEvent.focus(input);
    const toggle = screen.getByRole('button', { name: '显示内容' });
    fireEvent.blur(input, { relatedTarget: toggle });
    fireEvent.focus(toggle, { relatedTarget: input });
    fireEvent.click(toggle);
    expect(input).toHaveAttribute('type', 'text');
    fireEvent.blur(toggle);
    expect(input).toHaveAttribute('type', 'password');
  });

  it('renders multi-value sensitive fields with external delete actions', () => {
    const onChange = vi.fn();

    render(
      <SettingsField
        item={{
          key: 'ANSPIRE_API_KEYS',
          value: 'secret-a,secret-b',
          rawValueExists: true,
          isMasked: false,
          schema: {
            key: 'ANSPIRE_API_KEYS',
            category: 'data_source',
            dataType: 'string',
            uiControl: 'password',
            isSensitive: true,
            isRequired: false,
            isEditable: true,
            options: [],
            validation: { multiValue: true },
            displayOrder: 1,
          },
        }}
        value="secret-a,secret-b"
        onChange={onChange}
      />,
    );

    expect(screen.getAllByRole('button', { name: '显示内容' })).toHaveLength(2);
    expect(screen.getAllByRole('button', { name: '删除' })).toHaveLength(2);
  });

  it('allows optional select fields to be cleared when schema provides an empty option', () => {
    const onChange = vi.fn();

    render(
      <SettingsField
        item={{
          key: 'NOTIFICATION_MIN_SEVERITY',
          value: 'warning',
          rawValueExists: true,
          isMasked: false,
          schema: {
            key: 'NOTIFICATION_MIN_SEVERITY',
            title: 'Notification Minimum Severity',
            category: 'notification',
            dataType: 'string',
            uiControl: 'select',
            isSensitive: false,
            isRequired: false,
            isEditable: true,
            options: [
              { label: 'Not set', value: '' },
              { label: 'info', value: 'info' },
              { label: 'warning', value: 'warning' },
              { label: 'error', value: 'error' },
              { label: 'critical', value: 'critical' },
            ],
            validation: { enum: ['', 'info', 'warning', 'error', 'critical'] },
            displayOrder: 69,
          },
        }}
        value="warning"
        onChange={onChange}
      />,
    );

    const select = screen.getByLabelText('最小通知级别');
    expect(screen.getByRole('option', { name: '未设置' })).not.toBeDisabled();
    expect(screen.queryByRole('option', { name: '请选择' })).not.toBeInTheDocument();

    fireEvent.change(select, { target: { value: '' } });

    expect(onChange).toHaveBeenCalledWith('NOTIFICATION_MIN_SEVERITY', '');
  });

  it('renders localized labels for real system config select options', () => {
    const selectCases = [
      {
        key: 'NEWS_STRATEGY_PROFILE',
        category: 'data_source',
        options: ['ultra_short', 'short', 'medium', 'long'],
        expectedLabels: ['超短线（1天）', '短期（3天）', '中期（7天）', '长期（30天）'],
      },
      {
        key: 'LOG_LEVEL',
        category: 'system',
        options: ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'],
        expectedLabels: ['调试', '信息', '警告', '错误', '严重'],
      },
      {
        key: 'MARKET_REVIEW_REGION',
        category: 'system',
        options: ['cn', 'us', 'both'],
        expectedLabels: ['A 股', '美股', '全部市场'],
      },
    ] as const;

    selectCases.forEach(({ key, category, options, expectedLabels }) => {
      const { unmount } = render(
        <SettingsField
          item={{
            key,
            value: options[0],
            rawValueExists: true,
            isMasked: false,
            schema: {
              key,
              title: key,
              category,
              dataType: 'string',
              uiControl: 'select',
              isSensitive: false,
              isRequired: false,
              isEditable: true,
              options: [...options],
              validation: {},
              displayOrder: 1,
            },
          }}
          value={options[0]}
          onChange={() => undefined}
        />,
      );

      expectedLabels.forEach((label) => {
        expect(screen.getByRole('option', { name: label })).toBeInTheDocument();
      });

      options.forEach((rawOption) => {
        expect(screen.queryByRole('option', { name: rawOption })).not.toBeInTheDocument();
      });

      unmount();
    });
  });

  it('renders context compression profile options with Chinese labels', () => {
    const onChange = vi.fn();

    render(
      <SettingsField
        item={{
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
        }}
        value="balanced"
        onChange={onChange}
      />,
    );

    expect(screen.getByLabelText('上下文压缩策略')).toBeInTheDocument();
    expect(screen.getByRole('option', { name: '节省 token' })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: '均衡（推荐）' })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: '保留更多原文' })).toBeInTheDocument();
  });

  it('renders English summary style labels and field-specific guidance', () => {
    const previousLanguage = localStorage.getItem(UI_LANGUAGE_STORAGE_KEY);
    localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, 'en');
    try {
      render(
        <UiLanguageProvider>
          <SettingsField
            item={{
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
                validation: {},
                displayOrder: 73,
                helpKey: 'settings.agent.context_compression_profile',
              },
            }}
            titleOverride="Summary style"
            value="balanced"
            onChange={vi.fn()}
            compact
            showDescription
          />
        </UiLanguageProvider>,
      );
      expect(screen.getByLabelText('Summary style')).toHaveValue('balanced');
      expect(screen.getByRole('option', { name: 'Balanced (recommended)' })).toBeInTheDocument();
      expect(screen.getByText(/Choose when to summarize/)).toBeVisible();
    } finally {
      if (previousLanguage === null) localStorage.removeItem(UI_LANGUAGE_STORAGE_KEY);
      else localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, previousLanguage);
    }
  });

  it.each([
    [
      'en',
      'Context Protected Turns',
      'View Context Protected Turns configuration help',
      'Number of recent user turns',
      '5 for balanced',
    ],
    ['zh', '原文保护轮次', '查看 原文保护轮次 配置说明', '压缩较早的问股历史时', 'balanced 为 5'],
  ])('shows protected-turn help in %s', (language, title, helpLabel, summary, defaultText) => {
    const previousLanguage = localStorage.getItem(UI_LANGUAGE_STORAGE_KEY);
    localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, language);
    try {
      render(
        <UiLanguageProvider>
          <SettingsField
            item={{
              key: 'AGENT_CONTEXT_PROTECTED_TURNS',
              value: '',
              rawValueExists: false,
              isMasked: false,
              schema: {
                key: 'AGENT_CONTEXT_PROTECTED_TURNS',
                title: 'Context Protected Turns',
                category: 'agent',
                dataType: 'integer',
                uiControl: 'number',
                isSensitive: false,
                isRequired: false,
                isEditable: true,
                options: [],
                validation: { min: 1, max: 20 },
                displayOrder: 75,
                helpKey: 'settings.agent.context_protected_turns',
              },
            }}
            value=""
            onChange={vi.fn()}
          />
        </UiLanguageProvider>,
      );
      expect(screen.getByLabelText(title)).toBeInTheDocument();
      expect(screen.getByText(new RegExp(defaultText))).toBeInTheDocument();
      fireEvent.click(screen.getByRole('button', { name: helpLabel }));
      expect(screen.getByRole('dialog')).toHaveTextContent(summary);
      expect(screen.getByRole('dialog')).toHaveTextContent(defaultText);
    } finally {
      if (previousLanguage === null) localStorage.removeItem(UI_LANGUAGE_STORAGE_KEY);
      else localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, previousLanguage);
    }
  });

  it('renders blank-value preset guidance for context compression numeric fields', () => {
    const onChange = vi.fn();

    render(
      <>
        <SettingsField
          item={{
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
            },
          }}
          value=""
          onChange={onChange}
        />
        <SettingsField
          item={{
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
            },
          }}
          value=""
          onChange={onChange}
        />
      </>,
    );

    expect(screen.getByLabelText('压缩触发阈值（tokens）')).toBeInTheDocument();
    expect(screen.getByLabelText('原文保护轮次')).toBeInTheDocument();
    expect(screen.getByText(/估算历史 token 超过该值时触发摘要/)).toHaveTextContent(
      '使用所选策略默认值',
    );
    expect(screen.getByText(/压缩时最近 N 个用户轮次及其后的回复保持原文/)).toHaveTextContent(
      '使用所选策略默认值',
    );
  });

  it('renders localized email sender name guidance', () => {
    const onChange = vi.fn();

    render(
      <SettingsField
        item={{
          key: 'EMAIL_SENDER_NAME',
          value: '',
          rawValueExists: false,
          isMasked: false,
          schema: {
            key: 'EMAIL_SENDER_NAME',
            category: 'notification',
            dataType: 'string',
            uiControl: 'text',
            isSensitive: false,
            isRequired: false,
            isEditable: true,
            options: [],
            validation: {},
            displayOrder: 52,
          },
        }}
        value=""
        onChange={onChange}
      />,
    );

    expect(screen.getByLabelText('邮件发件人名称')).toBeInTheDocument();
    expect(screen.getByText(/不改变 SMTP 登录邮箱/)).toBeInTheDocument();
  });

  it('opens detailed field help when help metadata is available', () => {
    render(
      <SettingsField
        item={{
          key: 'LITELLM_MODEL',
          value: 'openai/gpt-4o',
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
            displayOrder: 1,
            helpKey: 'settings.ai_model.LITELLM_MODEL',
            examples: ['LITELLM_MODEL=openai/gpt-4o'],
            docs: [
              {
                label: '完整指南',
                href: 'https://example.com/full-guide',
              },
            ],
            warningCodes: [],
          },
        }}
        value="openai/gpt-4o"
        onChange={() => undefined}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: '查看 主模型 配置说明' }));

    expect(screen.getByRole('dialog', { name: '主模型' })).toBeInTheDocument();
    expect(screen.getByText('LITELLM_MODEL=openai/gpt-4o')).toBeInTheDocument();
    const docLink = screen.getByRole('link', { name: /完整指南/ });
    expect(docLink).toHaveAttribute('href', 'https://example.com/full-guide');

    const closeButtons = screen.getAllByRole('button', { name: '关闭配置说明' });
    expect(closeButtons[0].tabIndex).toBe(-1);
    const closeButton = closeButtons.find((button) => button.tabIndex !== -1);
    expect(closeButton).toBeDefined();

    closeButton?.focus();
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true });
    expect(docLink).toHaveFocus();

    fireEvent.keyDown(document, { key: 'Tab' });
    expect(closeButton).toHaveFocus();

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: '自选股列表' })).not.toBeInTheDocument();
  });

  it('uses per-field schema titles even when helpKey is shared by multiple fields', () => {
    const restoreLanguage = localStorage.getItem(UI_LANGUAGE_STORAGE_KEY);
    localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, 'en');

    try {
      const SchemaTitleSwitcher = ({ children }: { children: ReactNode }) => {
        const { setLanguage } = useUiLanguage();
        return (
          <div>
            <button type="button" onClick={() => setLanguage('en')}>
              switch-en
            </button>
            {children}
          </div>
        );
      };

      render(
        <UiLanguageProvider>
          <SchemaTitleSwitcher>
            <SettingsField
              item={{
                key: 'OPENAI_MODEL',
                value: 'gemini/gemini-3.1-pro-preview',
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
                  displayOrder: 10,
                  title: 'Primary model',
                  helpKey: 'settings.ai_model.LITELLM_MODEL',
                  description: 'Primary model description',
                },
              }}
              value="gemini/gemini-3.1-pro-preview"
              onChange={vi.fn()}
            />
            <SettingsField
              item={{
                key: 'VISION_MODEL',
                value: 'gemini/gemini-2.0-flash',
                rawValueExists: true,
                isMasked: false,
                schema: {
                  key: 'VISION_MODEL',
                  category: 'ai_model',
                  dataType: 'string',
                  uiControl: 'text',
                  isSensitive: false,
                  isRequired: false,
                  isEditable: true,
                  options: [],
                  validation: {},
                  displayOrder: 11,
                  title: 'Vision model',
                  helpKey: 'settings.ai_model.LITELLM_MODEL',
                  description: 'Vision model description',
                },
              }}
              value="gemini/gemini-2.0-flash"
              onChange={vi.fn()}
            />
          </SchemaTitleSwitcher>
        </UiLanguageProvider>,
      );

      fireEvent.click(screen.getByRole('button', { name: 'switch-en' }));

      expect(screen.getByLabelText('Primary model')).toBeInTheDocument();
      expect(screen.getByLabelText('Vision model')).toBeInTheDocument();
    } finally {
      if (restoreLanguage) {
        localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, restoreLanguage);
      } else {
        localStorage.removeItem(UI_LANGUAGE_STORAGE_KEY);
      }
    }
  });
});
