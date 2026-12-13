import type React from 'react';
import { useEffect, useState } from 'react';
import { useSystemConfig } from '../hooks';
import { useUiLanguage } from '../contexts/ui-language-context';
import { ApiErrorAlert, Button, EmptyState } from '../components/common';
import {
  SettingsCategoryNav,
  SettingsAlert,
  SettingsField,
  SettingsLoading,
  SettingsPanelErrorBoundary,
  SettingsSectionCard,
} from '../components/settings';
import { getCategoryDescription } from '../utils/system-configI-18n';
import { DataSourceSettings } from '../components/settings/data-source-settings';
import type { SystemConfigCategory, SystemConfigItem } from '../types/system-config';
import type { UiTextKey } from '../i18n/ui-text';

const contextSettings: Record<string, { title: UiTextKey; helpKey: string }> = {
  AGENT_CONTEXT_COMPRESSION_ENABLED: {
    title: 'settings.chatHistorySwitch',
    helpKey: 'settings.agent.context_compression',
  },
  AGENT_CONTEXT_COMPRESSION_PROFILE: {
    title: 'settings.chatHistoryProfile',
    helpKey: 'settings.agent.context_compression_profile',
  },
  AGENT_CONTEXT_COMPRESSION_TRIGGER_TOKENS: {
    title: 'settings.chatHistoryTrigger',
    helpKey: 'settings.agent.context_compression_trigger',
  },
  AGENT_CONTEXT_PROTECTED_TURNS: {
    title: 'settings.chatHistoryProtected',
    helpKey: 'settings.agent.context_protected_turns',
  },
};

const SettingsPage: React.FC = () => {
  const { language: uiLanguage, t } = useUiLanguage();
  const [anspireKeyError, setAnspireKeyError] = useState(false);
  const [anspireSingleKeyError, setAnspireSingleKeyError] = useState(false);
  const [providerKeyError, setProviderKeyError] = useState('');
  const [providerActivationError, setProviderActivationError] = useState('');
  const [contextAdvancedOpen, setContextAdvancedOpen] = useState(false);
  // Set page title
  useEffect(() => {
    document.title = t('settings.pageTitleDocument');
  }, [t]);

  const {
    categories,
    itemsByCategory,
    issueByKey,
    activeCategory,
    setActiveCategory,
    hasDirty,
    dirtyCount,
    toast,
    clearToast,
    isLoading,
    isSaving,
    loadError,
    saveError,
    retryAction,
    load,
    retry,
    save,
    resetDraft,
    setDraftValue,
    configVersion,
    effectivePrimaryModel,
    effectivePrimaryProvider,
    isPrimaryModelDirty,
    getChangedItems,
  } = useSystemConfig();

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!toast) {
      return;
    }

    const timer = window.setTimeout(() => {
      clearToast();
    }, 3200);

    return () => {
      window.clearTimeout(timer);
    };
  }, [clearToast, toast]);

  const activeItems = itemsByCategory[activeCategory] || [];
  const agentArchitecture = activeItems.find((item) => item.key === 'AGENT_ARCH');
  const orchestratorMode = activeItems.find((item) => item.key === 'AGENT_ORCHESTRATOR_MODE');
  const architectureValue = (
    agentArchitecture?.value ||
    agentArchitecture?.schema?.defaultValue ||
    ''
  )
    .trim()
    .toLowerCase();
  const orchestratorValue = (
    orchestratorMode?.value ||
    orchestratorMode?.schema?.defaultValue ||
    ''
  )
    .trim()
    .toLowerCase();
  const strategyRoutingHint =
    architectureValue && orchestratorValue
      ? t(
          architectureValue === 'multi' &&
            ['specialist', 'strategy', 'skill'].includes(orchestratorValue)
            ? 'settings.strategyRoutingReady'
            : 'settings.strategyRoutingUnavailable',
        )
      : undefined;
  const contextItems =
    activeCategory === 'agent' ? activeItems.filter((item) => item.key in contextSettings) : [];
  const contextSwitch = contextItems.find(
    (item) => item.key === 'AGENT_CONTEXT_COMPRESSION_ENABLED',
  );
  const contextAdvanced = contextItems.filter(
    (item) => item.key !== 'AGENT_CONTEXT_COMPRESSION_ENABLED',
  );
  const contextHasIssues = contextAdvanced.some((item) => (issueByKey[item.key] || []).length > 0);
  const contextHasErrors = contextAdvanced.some((item) =>
    (issueByKey[item.key] || []).some((issue) => issue.severity === 'error'),
  );
  const contextAdvancedVisible = contextAdvancedOpen || contextHasErrors;
  const contextProfile = contextItems.find(
    (item) => item.key === 'AGENT_CONTEXT_COMPRESSION_PROFILE',
  );
  const selectedContextProfile = (
    contextProfile?.value ||
    contextProfile?.schema?.defaultValue ||
    ''
  )
    .trim()
    .toLowerCase();

  const renderContextField = (item: SystemConfigItem) => (
    <SettingsField
      key={item.key}
      item={{
        ...item,
        schema: item.schema
          ? { ...item.schema, helpKey: contextSettings[item.key].helpKey }
          : undefined,
      }}
      titleOverride={t(contextSettings[item.key].title)}
      value={item.value}
      disabled={isSaving}
      onChange={setDraftValue}
      issues={issueByKey[item.key] || []}
      inheritedDefault={
        (
          item.schema?.profileDefaults?.find((entry) => entry.profile === selectedContextProfile) ??
          item.schema?.profileDefaults?.find(
            (entry) => entry.profile === contextProfile?.schema?.defaultValue,
          )
        )?.value
      }
      compact
      showDescription
    />
  );
  const aiItems = itemsByCategory.ai_model || [];
  const aiByKey = new Map(aiItems.map((item) => [item.key, item]));
  const anspireKey = (itemsByCategory.data_source || []).find(
    (item) => item.key === 'ANSPIRE_API_KEYS',
  );
  const anspireValues = (anspireKey?.value || '').split(',');
  const firstAnspireKey = anspireValues[0] || '';
  const otherAnspireKeys = anspireValues.slice(1);
  const selectedModel = aiByKey.get('LITELLM_MODEL')?.value.trim() || effectivePrimaryModel || '';
  const openaiKey = aiByKey.get('OPENAI_API_KEY')?.value.trim() || '';
  const valueOrDefault = (key: string, fallback: string) => {
    const item = aiByKey.get(key);
    return item?.value.trim() || item?.schema?.defaultValue || fallback;
  };
  const openaiSelected =
    selectedModel && (!selectedModel.includes('/') || selectedModel.startsWith('openai/'));
  const anspireSelected = Boolean(openaiSelected && effectivePrimaryProvider === 'anspire');
  const providerGroups = [
    {
      title: 'Anspire',
      keyItem: anspireKey,
      baseUrl: valueOrDefault('ANSPIRE_LLM_BASE_URL', 'https://open-gateway.anspire.cn/v6'),
      model: anspireSelected
        ? selectedModel
        : aiByKey.get('ANSPIRE_LLM_MODEL')?.value.trim() ||
          (!openaiKey ? aiByKey.get('OPENAI_MODEL')?.value.trim() : '') ||
          valueOrDefault('ANSPIRE_LLM_MODEL', 'Doubao-Seed-2.0-lite'),
    },
    {
      title: 'DeepSeek',
      keyItem: aiByKey.get('DEEPSEEK_API_KEY'),
      baseUrl: valueOrDefault('DEEPSEEK_API_BASE', 'https://api.deepseek.com/beta'),
      model: selectedModel.startsWith('deepseek/') ? selectedModel : 'deepseek/deepseek-chat',
    },
    {
      title: 'Gemini',
      keyItem: aiByKey.get('GEMINI_API_KEY'),
      baseUrl: valueOrDefault('GEMINI_API_BASE', 'https://generativelanguage.googleapis.com'),
      model: selectedModel.startsWith('gemini/')
        ? selectedModel
        : valueOrDefault('GEMINI_MODEL', 'gemini-3.1-pro-preview'),
    },
    {
      title: 'OpenAI',
      keyItem: aiByKey.get('OPENAI_API_KEY'),
      baseUrl: valueOrDefault('OPENAI_BASE_URL', 'https://api.openai.com/v1'),
      model:
        openaiSelected && !anspireSelected
          ? selectedModel
          : valueOrDefault('OPENAI_MODEL', 'gpt-5.5'),
    },
  ];
  const enableProvider = async (group: (typeof providerGroups)[number]) => {
    const keyValue = group.title === 'Anspire' ? firstAnspireKey : group.keyItem?.value;
    if (!keyValue?.trim()) {
      setProviderKeyError(group.title);
      return;
    }
    setProviderKeyError('');
    setProviderActivationError('');
    const provider = group.title.toLowerCase();
    const prefix = provider === 'anspire' ? 'openai' : provider;
    const model = group.model.includes('/') ? group.model : `${prefix}/${group.model}`;
    const updates = [
      { key: 'LLM_ACTIVE_PROVIDER', value: provider },
      { key: 'LITELLM_MODEL', value: model },
    ];
    const changedKey = getChangedItems().find((item) => item.key === group.keyItem?.key);
    if (changedKey) updates.push(changedKey);
    if (provider === 'anspire') updates.push({ key: 'ANSPIRE_LLM_ENABLED', value: 'true' });
    const result = await save(updates);
    if (result.activationFailed) setProviderActivationError(group.title);
  };
  const handleSaveConfig = async () => {
    if (!firstAnspireKey.trim() && otherAnspireKeys.some((key) => key.trim())) {
      setAnspireKeyError(true);
      return;
    }
    setAnspireKeyError(false);
    const result = await save();
    if (!result.success) {
      return;
    }
  };

  const shouldGuardActiveConfigPanel =
    activeCategory === 'notification' || activeCategory === 'agent';
  const activeConfigPanelErrorTitle =
    activeCategory === 'agent' ? t('settings.agentSettings') : t('settings.notificationSettings');
  const settingsPanelDiagnosticHint = t('settings.diagnosticHintWeb');
  const activeConfigPanel = activeItems.length ? (
    <SettingsSectionCard
      title={t('settings.activePanelTitle')}
      description={
        getCategoryDescription(activeCategory as SystemConfigCategory, '', uiLanguage) ||
        t('settings.activePanelDescription')
      }
    >
      {activeCategory === 'ai_model' ? (
        <>
          {(() => {
            const items = activeItems.filter(
              (item) =>
                item.key !== 'LLM_ACTIVE_PROVIDER' &&
                !['ANSPIRE_', 'DEEPSEEK_', 'GEMINI_', 'OPENAI_'].some((prefix) =>
                  item.key.startsWith(prefix),
                ),
            );
            return items.length ? (
              <section
                aria-labelledby="ai-settings-current"
                className="space-y-4 rounded-[1.15rem] border border-[var(--settings-border)] bg-[var(--settings-surface)] p-4 shadow-soft-card"
              >
                <h3 id="ai-settings-current" className="text-sm font-semibold text-foreground">
                  {t('settings.aiModelCurrentGroup')}
                </h3>
                {items.map((item) => (
                  <SettingsField
                    key={item.key}
                    item={item}
                    value={item.value}
                    effectivePrimaryModel={
                      item.key === 'LITELLM_MODEL' ? effectivePrimaryModel : undefined
                    }
                    primaryModelDirty={item.key === 'LITELLM_MODEL' && isPrimaryModelDirty}
                    disabled={isSaving}
                    onChange={setDraftValue}
                    issues={issueByKey[item.key] || []}
                    compact
                  />
                ))}
              </section>
            ) : null;
          })()}
          {providerGroups.map((group) => {
            const item = group.keyItem;
            if (!item?.schema) return null;
            const isAnspire = group.title === 'Anspire';
            const keyItem = isAnspire
              ? { ...item, schema: { ...item.schema, validation: {} } }
              : item;
            return (
              <section
                key={group.title}
                aria-labelledby={`ai-settings-${group.title}`}
                className="space-y-4 rounded-[1.15rem] border border-[var(--settings-border)] bg-[var(--settings-surface)] p-4 shadow-soft-card"
              >
                <div className="flex items-center justify-between gap-3">
                  <h3
                    id={`ai-settings-${group.title}`}
                    className="text-sm font-semibold text-foreground"
                  >
                    {group.title}
                  </h3>
                  <Button
                    variant={
                      effectivePrimaryProvider === group.title.toLowerCase()
                        ? 'settings-secondary'
                        : 'settings-primary'
                    }
                    size="sm"
                    className={
                      effectivePrimaryProvider === group.title.toLowerCase()
                        ? '!border-gray-500 !bg-gray-500 !text-white'
                        : undefined
                    }
                    disabled={
                      isSaving ||
                      isLoading ||
                      effectivePrimaryProvider === group.title.toLowerCase()
                    }
                    aria-label={t(
                      effectivePrimaryProvider === group.title.toLowerCase()
                        ? 'settings.providerEnabledLabel'
                        : 'settings.providerEnableLabel',
                      { provider: group.title },
                    )}
                    onClick={() => void enableProvider(group)}
                  >
                    {t(
                      effectivePrimaryProvider === group.title.toLowerCase()
                        ? 'settings.providerEnabled'
                        : 'settings.providerEnable',
                    )}
                  </Button>
                </div>
                {[
                  { label: 'Base URL', value: group.baseUrl },
                  { label: uiLanguage === 'zh' ? '模型' : 'Model', value: group.model },
                ].map(({ label, value }) => (
                  <label key={label} className="block space-y-2">
                    <span className="text-sm font-semibold text-foreground">{label}</span>
                    <input
                      className="input-surface h-11 w-full rounded-xl border bg-transparent px-4 text-sm"
                      value={value}
                      readOnly
                    />
                  </label>
                ))}
                <SettingsField
                  item={keyItem}
                  value={isAnspire ? firstAnspireKey : item.value}
                  onChange={(key, value) => {
                    setProviderKeyError('');
                    if (isAnspire) {
                      if (value.includes(',')) {
                        setAnspireSingleKeyError(true);
                        return;
                      }
                      setAnspireSingleKeyError(false);
                      setAnspireKeyError(false);
                      setDraftValue(key, [value, ...otherAnspireKeys].join(','));
                    } else {
                      setDraftValue(key, value);
                    }
                  }}
                  disabled={isSaving}
                  issues={issueByKey[item.key] || []}
                  compact
                  labelPrefix={group.title}
                  titleOverride={`${group.title} API Key`}
                  maskOnBlur
                />
                {isAnspire && anspireSingleKeyError ? (
                  <p role="alert" className="text-xs text-danger">
                    {t('settings.anspireSingleKey')}
                  </p>
                ) : null}
                {providerKeyError === group.title ? (
                  <p role="alert" className="text-xs text-danger">
                    {t('settings.providerKeyRequired', { provider: group.title })}
                  </p>
                ) : null}
                {providerActivationError === group.title ? (
                  <p role="alert" className="text-xs text-danger">
                    {t('settings.providerActivationFailed', { provider: group.title })}
                  </p>
                ) : null}
              </section>
            );
          })}
        </>
      ) : activeCategory === 'data_source' ? (
        <DataSourceSettings
          items={activeItems}
          issues={issueByKey}
          disabled={isSaving}
          onChange={setDraftValue}
        />
      ) : (
        activeItems.map((item) => {
          if (contextItems.some((contextItem) => contextItem.key === item.key)) {
            if (contextItems[0].key !== item.key) return null;
            return (
              <section
                key="context-compression"
                className="space-y-4 rounded-[1.15rem] border border-[var(--settings-border)] bg-[var(--settings-surface)] p-4 shadow-soft-card"
              >
                {contextSwitch ? renderContextField(contextSwitch) : null}
                {contextAdvanced.length ? (
                  <div className="border-t border-[var(--settings-border)] pt-3">
                    <button
                      type="button"
                      className="text-sm font-semibold text-foreground"
                      aria-expanded={contextAdvancedVisible}
                      aria-controls="context-compression-advanced"
                      disabled={contextHasErrors}
                      onClick={() => setContextAdvancedOpen((open) => !open)}
                    >
                      {t('settings.chatHistoryAdvanced')} {contextAdvancedVisible ? '−' : '+'}
                    </button>
                    {contextHasIssues ? (
                      <p role="status" className="mt-2 text-xs text-warning">
                        {t('settings.chatHistoryAdvancedIssues')}
                      </p>
                    ) : null}
                    <div
                      id="context-compression-advanced"
                      hidden={!contextAdvancedVisible}
                      className="mt-4 space-y-5"
                    >
                      {contextAdvanced.map(renderContextField)}
                    </div>
                  </div>
                ) : null}
              </section>
            );
          }
          return (
            <SettingsField
              key={item.key}
              item={item}
              value={item.value}
              disabled={isSaving}
              onChange={setDraftValue}
              issues={issueByKey[item.key] || []}
              hint={
                item.key === 'AGENT_MODE'
                  ? t('settings.agentModeHint')
                  : item.key === 'AGENT_SKILL_ROUTING'
                    ? strategyRoutingHint
                    : undefined
              }
            />
          );
        })
      )}
    </SettingsSectionCard>
  ) : (
    <EmptyState
      title={t('settings.currentCategoryEmptyTitle')}
      description={t('settings.currentCategoryEmptyDescription')}
      className="settings-surface-panel settings-border-strong border-none bg-transparent shadow-none"
    />
  );

  return (
    <div className="settings-page mx-auto min-h-full w-full max-w-6xl px-4 pb-6 md:px-6">
      <div className="mb-5 rounded-[1.5rem] border settings-border bg-card/94 px-5 py-5 shadow-soft-card-strong backdrop-blur-sm">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-foreground">
              {t('settings.pageTitle')}
            </h1>
            <p className="text-xs leading-6 text-muted-text">{t('settings.pageDescription')}</p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="settings-secondary"
              onClick={() => {
                setAnspireKeyError(false);
                setAnspireSingleKeyError(false);
                resetDraft();
              }}
              disabled={isLoading || isSaving}
            >
              {t('settings.reset')}
            </Button>
            <Button
              type="button"
              variant="settings-primary"
              onClick={() => void handleSaveConfig()}
              disabled={!hasDirty || isSaving || isLoading}
              isLoading={isSaving}
              loadingText={t('settings.saving')}
            >
              {isSaving
                ? t('settings.saving')
                : dirtyCount
                  ? t('settings.saveConfigWithCount', { count: dirtyCount })
                  : t('settings.saveConfig')}
            </Button>
          </div>
        </div>

        {anspireKeyError ? (
          <p role="alert" className="mt-3 text-xs text-danger">
            {t('settings.anspireKeyRequired')}
          </p>
        ) : null}
        {saveError ? (
          <ApiErrorAlert
            className="mt-3"
            error={saveError}
            actionLabel={retryAction === 'save' ? t('settings.saveRetry') : undefined}
            onAction={retryAction === 'save' ? () => void retry() : undefined}
          />
        ) : null}
      </div>

      {loadError ? (
        <ApiErrorAlert
          error={loadError}
          actionLabel={retryAction === 'load' ? t('common.retry') : t('settings.reload')}
          onAction={() => void retry()}
          className="mb-4"
        />
      ) : null}

      {isLoading ? (
        <SettingsLoading />
      ) : (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-[280px_1fr]">
          <aside className="lg:sticky lg:top-4 lg:self-start">
            <SettingsCategoryNav
              categories={categories}
              itemsByCategory={itemsByCategory}
              activeCategory={activeCategory}
              onSelect={setActiveCategory}
            />
          </aside>

          <section className="space-y-4">
            {shouldGuardActiveConfigPanel && activeItems.length ? (
              <SettingsPanelErrorBoundary
                title={activeConfigPanelErrorTitle}
                resetKey={`${activeCategory}:${configVersion}`}
                diagnosticHint={settingsPanelDiagnosticHint}
              >
                {activeConfigPanel}
              </SettingsPanelErrorBoundary>
            ) : (
              activeConfigPanel
            )}
          </section>
        </div>
      )}

      {toast ? (
        <div className="fixed bottom-5 right-5 z-50 w-[320px] max-w-[calc(100vw-24px)]">
          {toast.type === 'success' ? (
            <SettingsAlert
              title={t('settings.actionSuccess')}
              message={toast.message}
              variant="success"
              presentation="toast"
            />
          ) : (
            <ApiErrorAlert error={toast.error} />
          )}
        </div>
      ) : null}
    </div>
  );
};

export default SettingsPage;
