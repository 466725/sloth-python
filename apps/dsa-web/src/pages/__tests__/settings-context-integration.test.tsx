import { fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { UiLanguageProvider } from '../../contexts/ui-language-context';
import type { SystemConfigItem, SystemConfigUIControl } from '../../types/system-config';
import { UI_LANGUAGE_STORAGE_KEY } from '../../utils/ui-language';
import SettingsPage from '../settings-page';

const { useSystemConfigMock, setDraftValue } = vi.hoisted(() => ({
  useSystemConfigMock: vi.fn(),
  setDraftValue: vi.fn(),
}));

vi.mock('../../hooks', () => ({
  useSystemConfig: () => useSystemConfigMock(),
}));

function item(key: string, value: string, control: SystemConfigUIControl): SystemConfigItem {
  return {
    key,
    value,
    rawValueExists: true,
    isMasked: false,
    schema: {
      key,
      category: 'agent',
      dataType: control === 'switch' ? 'boolean' : control === 'number' ? 'integer' : 'string',
      uiControl: control,
      isSensitive: false,
      isRequired: false,
      isEditable: true,
      defaultValue: control === 'switch' ? 'true' : control === 'select' ? 'balanced' : '',
      options:
        control === 'select'
          ? [
              { label: '成本优先', value: 'cost' },
              { label: '均衡推荐', value: 'balanced' },
              { label: '长上下文原文优先', value: 'long_context_raw_first' },
            ]
          : [],
      validation: {},
      profileDefaults:
        key === 'AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS'
          ? [
              { profile: 'cost', value: '6000' },
              { profile: 'balanced', value: '12000' },
              { profile: 'long_context_raw_first', value: '24000' },
            ]
          : key === 'AGENT_CONTEXT_PROTECTED_TURNS'
            ? [
                { profile: 'cost', value: '2' },
                { profile: 'balanced', value: '5' },
                { profile: 'long_context_raw_first', value: '6' },
              ]
            : [],
      displayOrder: 1,
      helpKey: 'settings.agent.context_compression',
    },
  };
}

describe('Ask history settings', () => {
  afterEach(() => {
    localStorage.removeItem(UI_LANGUAGE_STORAGE_KEY);
    vi.clearAllMocks();
  });

  it.each([
    [
      'en',
      'Summarize older Ask history',
      'Advanced options',
      'Summary style',
      'Balanced (recommended)',
      'When to summarize (tokens)',
    ],
    [
      'zh',
      '自动摘要较早的问股对话',
      '高级选项',
      '摘要方式',
      '均衡（推荐）',
      '何时开始摘要（tokens）',
    ],
  ])(
    'groups working controls with localized guidance in %s',
    (language, switchLabel, advancedLabel, styleLabel, balancedLabel, triggerLabel) => {
      localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, language);
      useSystemConfigMock.mockReturnValue({
        categories: [],
        itemsByCategory: {
          agent: [
            item('AGENT_CONTEXT_COMPRESSION_ENABLED', 'false', 'switch'),
            item('AGENT_CONTEXT_COMPRESSION_PROFILE', 'balanced', 'select'),
            item('AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS', '8000', 'number'),
            item('AGENT_CONTEXT_PROTECTED_TURNS', '5', 'number'),
          ],
        },
        issueByKey: {},
        activeCategory: 'agent',
        hasDirty: false,
        dirtyCount: 0,
        isLoading: false,
        isSaving: false,
        load: vi.fn(),
        clearToast: vi.fn(),
        resetDraft: vi.fn(),
        save: vi.fn(),
        setDraftValue,
        getChangedItems: () => [],
        configVersion: '1',
      });

      render(
        <UiLanguageProvider>
          <SettingsPage />
        </UiLanguageProvider>,
      );

      const toggle = screen.getByRole('checkbox', { name: new RegExp(switchLabel) });
      expect(toggle).not.toBeChecked();
      expect(screen.queryByRole('combobox', { name: styleLabel })).not.toBeInTheDocument();
      const advanced = screen.getByRole('button', { name: new RegExp(advancedLabel) });
      fireEvent.click(advanced);
      const style = screen.getByRole('combobox', { name: styleLabel });
      expect(style).toHaveValue('balanced');
      expect(within(style).getByRole('option', { name: balancedLabel })).toBeInTheDocument();
      expect(screen.getByRole('spinbutton', { name: triggerLabel })).toHaveValue(8000);
      expect(setDraftValue).not.toHaveBeenCalled();
      fireEvent.click(toggle);
      expect(setDraftValue).toHaveBeenCalledWith('AGENT_CONTEXT_COMPRESSION_ENABLED', 'true');
      fireEvent.change(screen.getByRole('spinbutton', { name: triggerLabel }), {
        target: { value: '9000' },
      });
      expect(setDraftValue).toHaveBeenCalledWith(
        'AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS',
        '9000',
      );
      fireEvent.click(advanced);
      fireEvent.click(advanced);
      expect(screen.getByRole('spinbutton', { name: triggerLabel })).toHaveValue(8000);
    },
  );

  it('displays profile defaults without saving and preserves editable overrides', () => {
    localStorage.setItem(UI_LANGUAGE_STORAGE_KEY, 'en');
    let items = [
      item('AGENT_CONTEXT_COMPRESSION_ENABLED', 'true', 'switch'),
      item('AGENT_CONTEXT_COMPRESSION_PROFILE', '', 'select'),
      item('AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS', '', 'number'),
      item('AGENT_CONTEXT_PROTECTED_TURNS', '', 'number'),
    ];
    const state = {
      categories: [],
      itemsByCategory: { agent: items },
      issueByKey: {},
      activeCategory: 'agent',
      hasDirty: false,
      dirtyCount: 0,
      isLoading: false,
      isSaving: false,
      load: vi.fn(),
      clearToast: vi.fn(),
      resetDraft: vi.fn(),
      save: vi.fn(),
      setDraftValue,
      getChangedItems: () => [],
      configVersion: '1',
    };
    useSystemConfigMock.mockReturnValue(state);
    const { rerender } = render(
      <UiLanguageProvider>
        <SettingsPage />
      </UiLanguageProvider>,
    );
    const update = (key: string, value: string) => {
      items = items.map((entry) => (entry.key === key ? { ...entry, value } : entry));
      useSystemConfigMock.mockReturnValue({ ...state, itemsByCategory: { agent: items } });
      rerender(
        <UiLanguageProvider>
          <SettingsPage />
        </UiLanguageProvider>,
      );
    };
    fireEvent.click(screen.getByRole('button', { name: /Advanced options/ }));
    const trigger = screen.getByRole('spinbutton', { name: 'When to summarize (tokens)' });
    const turns = screen.getByRole('spinbutton', { name: 'Recent turns to keep in full' });
    expect(trigger).toHaveValue(12000);
    expect(turns).toHaveValue(5);
    expect(screen.getByText('Default: 12,000')).toBeVisible();
    expect(screen.getByText('Default: 5')).toBeVisible();
    expect(setDraftValue).not.toHaveBeenCalled();

    update('AGENT_CONTEXT_COMPRESSION_PROFILE', 'cost');
    expect(trigger).toHaveValue(6000);
    expect(turns).toHaveValue(2);
    expect(screen.getByText('Default: 6,000')).toBeVisible();
    update('AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS', '8000');
    update('AGENT_CONTEXT_COMPRESSION_PROFILE', 'long_context_raw_first');
    expect(trigger).toHaveValue(8000);
    expect(turns).toHaveValue(6);
    expect(screen.getByText('Default: 24,000')).toBeVisible();

    fireEvent.focus(trigger);
    fireEvent.change(trigger, { target: { value: '' } });
    expect(setDraftValue).toHaveBeenCalledWith('AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS', '');
    update('AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS', '');
    expect(trigger).toHaveValue(null);
    fireEvent.blur(trigger);
    expect(trigger).toHaveValue(24000);

    update('AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS', '0');
    expect(trigger).toHaveValue(0);
  });
});
