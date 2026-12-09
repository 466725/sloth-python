import type React from 'react';
import { useEffect, useRef, useState } from 'react';
import { useSystemConfig } from '../hooks';
import { useUiLanguage } from '../contexts/ui-language-context';
import { createParsedApiError, getParsedApiError, type ParsedApiError } from '../api/error';
import { systemConfigApi } from '../api/system-config';
import { ApiErrorAlert, Button, ConfirmDialog, EmptyState } from '../components/common';
import {
  SettingsCategoryNav,
  SettingsAlert,
  SettingsField,
  SettingsLoading,
  SettingsPanelErrorBoundary,
  SettingsSectionCard,
} from '../components/settings';
import { getCategoryDescription } from '../utils/system-configI-18n';
import type { SystemConfigCategory } from '../types/system-config';

type DesktopWindow = Window & {
  dsaDesktop?: unknown;
};

function getDesktopRuntimeApi() {
  if (typeof window === 'undefined') {
    return undefined;
  }

  return (window as DesktopWindow).dsaDesktop;
}

function formatEnvBackupFilename(isDesktopRuntime: boolean) {
  const now = new Date();
  const pad = (value: number) => value.toString().padStart(2, '0');
  const date = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}`;
  const time = `${pad(now.getHours())}${pad(now.getMinutes())}`;
  return `${isDesktopRuntime ? 'dsa-desktop-env' : 'dsa-env'}_${date}_${time}.env`;
}

const SettingsPage: React.FC = () => {
  const { language: uiLanguage, t } = useUiLanguage();
  const [envBackupActionError, setEnvBackupActionError] = useState<ParsedApiError | null>(null);
  const [envBackupActionSuccess, setEnvBackupActionSuccess] = useState<string>('');
  const [isExportingEnv, setIsExportingEnv] = useState(false);
  const [isImportingEnv, setIsImportingEnv] = useState(false);
  const [showImportConfirm, setShowImportConfirm] = useState(false);
  const [anspireKeyError, setAnspireKeyError] = useState(false);
  const [anspireSingleKeyError, setAnspireSingleKeyError] = useState(false);
  const [providerKeyError, setProviderKeyError] = useState('');
  const [providerActivationError, setProviderActivationError] = useState('');
  const envBackupImportRef = useRef<HTMLInputElement | null>(null);
  const desktopRuntimeApi = getDesktopRuntimeApi();
  const isDesktopRuntime = Boolean(desktopRuntimeApi);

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
  const isEnvBackupAllowed = isDesktopRuntime;
  const envBackupActionDisabled =
    isLoading || isSaving || isExportingEnv || isImportingEnv || !isEnvBackupAllowed;

  const downloadEnvBackup = async () => {
    setEnvBackupActionError(null);
    setEnvBackupActionSuccess('');
    setIsExportingEnv(true);
    try {
      const payload = await systemConfigApi.exportEnv();
      const blob = new Blob([payload.content], {
        type: 'text/plain;charset=utf-8',
      });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = formatEnvBackupFilename(isDesktopRuntime);
      document.body.appendChild(anchor);
      anchor.click();
      document.body.removeChild(anchor);
      URL.revokeObjectURL(url);
      setEnvBackupActionSuccess(t('settings.envExported'));
    } catch (error: unknown) {
      setEnvBackupActionError(getParsedApiError(error));
    } finally {
      setIsExportingEnv(false);
    }
  };

  const beginEnvBackupImport = () => {
    setEnvBackupActionError(null);
    setEnvBackupActionSuccess('');
    if (hasDirty) {
      setShowImportConfirm(true);
      return;
    }
    envBackupImportRef.current?.click();
  };

  const handleEnvBackupImportFile = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    setShowImportConfirm(false);
    if (!file) {
      return;
    }

    setEnvBackupActionError(null);
    setEnvBackupActionSuccess('');
    setIsImportingEnv(true);
    try {
      const content = await file.text();
      await systemConfigApi.importEnv({
        configVersion,
        content,
        reloadNow: true,
      });
      const reloaded = await load();
      if (!reloaded) {
        setEnvBackupActionError(
          createParsedApiError({
            title: t('settings.envImportedRefreshFailedTitle'),
            message: t('settings.envImportedRefreshFailedMessage'),
            rawMessage: t('settings.envImportedRefreshFailedRaw'),
            category: 'http_error',
          }),
        );
        return;
      }
      setEnvBackupActionSuccess(t('settings.envImported'));
    } catch (error: unknown) {
      setEnvBackupActionError(getParsedApiError(error));
    } finally {
      setIsImportingEnv(false);
    }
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
  const settingsPanelDiagnosticHint = isDesktopRuntime ? (
    uiLanguage === 'en' ? (
      <>
        Check and provide the desktop log <code>desktop.log</code>, plus the release version,
        Windows version, and trigger path.
      </>
    ) : (
      <>
        请查看并提供桌面端日志 <code>desktop.log</code>，同时补充 release 版本、Windows
        版本和触发入口。
      </>
    )
  ) : (
    t('settings.diagnosticHintWeb')
  );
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
      ) : (
        activeItems.map((item) => (
          <SettingsField
            key={item.key}
            item={item}
            value={item.value}
            disabled={isSaving}
            onChange={setDraftValue}
            issues={issueByKey[item.key] || []}
          />
        ))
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
            {activeCategory === 'system' ? (
              <SettingsSectionCard
                title={t('settings.configBackup')}
                description={t('settings.configBackupDescription')}
              >
                <div className="space-y-4">
                  {!isEnvBackupAllowed ? (
                    <p className="text-xs leading-6 text-amber-700 dark:text-amber-300">
                      {t('settings.webEnvBackupUnavailable')}
                    </p>
                  ) : null}
                  <div className="flex flex-wrap items-center gap-3">
                    <Button
                      type="button"
                      variant="settings-secondary"
                      onClick={() => void downloadEnvBackup()}
                      disabled={envBackupActionDisabled}
                      isLoading={isExportingEnv}
                      loadingText={t('settings.exportingEnv')}
                    >
                      {t('settings.exportEnv')}
                    </Button>
                    <Button
                      type="button"
                      variant="settings-primary"
                      onClick={beginEnvBackupImport}
                      disabled={envBackupActionDisabled}
                      isLoading={isImportingEnv}
                      loadingText={t('settings.importingEnv')}
                    >
                      {t('settings.importEnv')}
                    </Button>
                    <input
                      ref={envBackupImportRef}
                      type="file"
                      accept=".env,.txt"
                      className="hidden"
                      onChange={(event) => {
                        void handleEnvBackupImportFile(event);
                      }}
                    />
                  </div>
                  <p className="text-xs leading-6 text-muted-text">{t('settings.envExportNote')}</p>
                  <p className="text-xs leading-6 text-muted-text">{t('settings.envDockerNote')}</p>
                  {envBackupActionError ? (
                    <ApiErrorAlert
                      error={envBackupActionError}
                      actionLabel={
                        envBackupActionError.status === 409 ? t('settings.reload') : undefined
                      }
                      onAction={envBackupActionError.status === 409 ? () => void load() : undefined}
                    />
                  ) : null}
                  {!envBackupActionError && envBackupActionSuccess ? (
                    <SettingsAlert
                      title={t('settings.actionSuccess')}
                      message={envBackupActionSuccess}
                      variant="success"
                    />
                  ) : null}
                </div>
              </SettingsSectionCard>
            ) : null}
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
      <ConfirmDialog
        isOpen={showImportConfirm}
        title={t('settings.importConfirmTitle')}
        message={t('settings.importConfirmMessage')}
        confirmText={t('settings.importConfirmContinue')}
        cancelText={t('common.cancel')}
        onConfirm={() => {
          setShowImportConfirm(false);
          envBackupImportRef.current?.click();
        }}
        onCancel={() => {
          setShowImportConfirm(false);
        }}
      />
    </div>
  );
};

export default SettingsPage;
