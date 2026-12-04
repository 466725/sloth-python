import { useCallback, useMemo, useRef, useState } from 'react';
import { createParsedApiError, getParsedApiError, type ParsedApiError } from '../api/error';
import {
  systemConfigApi,
  SystemConfigConflictError,
  SystemConfigValidationError,
} from '../api/system-config';
import type {
  ConfigValidationIssue,
  SystemConfigCategorySchema,
  SystemConfigItem,
  SystemConfigUpdateItem,
} from '../types/system-config';

type ToastState =
  | {
      type: 'success';
      message: string;
    }
  | {
      type: 'error';
      error: ParsedApiError;
    }
  | null;

type RetryAction = 'load' | 'save' | null;

type SaveResult = {
  success: boolean;
  message?: string;
  issues?: ConfigValidationIssue[];
  activationFailed?: boolean;
};

const CATEGORY_DISPLAY_ORDER: Record<string, number> = {
  base: 10,
  ai_model: 20,
  data_source: 30,
  notification: 40,
  system: 50,
  agent: 55,
  backtest: 60,
  uncategorized: 99,
};

const HIDDEN_UI_CONFIG_KEYS = new Set([
  'EMAIL_SENDER_NAME',
  'MARKDOWN_TO_IMAGE_CHANNELS',
  'MARKDOWN_TO_IMAGE_MAX_CHARS',
  'MD2IMG_ENGINE',
  'SINGLE_STOCK_NOTIFY',
]);

function sortItemsByOrder(items: SystemConfigItem[]): SystemConfigItem[] {
  return [...items].sort((a, b) => {
    const left = a.schema?.displayOrder ?? 9999;
    const right = b.schema?.displayOrder ?? 9999;
    if (left !== right) {
      return left - right;
    }
    return a.key.localeCompare(b.key);
  });
}

function isMultiValueSchema(schema: SystemConfigItem['schema'] | undefined): boolean {
  const validation = (schema?.validation ?? {}) as Record<string, unknown>;
  return Boolean(validation.multiValue ?? validation.multi_value);
}

function normalizeFieldValue(
  value: string,
  schema: SystemConfigItem['schema'] | undefined,
): string {
  if (!isMultiValueSchema(schema)) {
    return value;
  }

  return value
    .split(',')
    .map((entry) => entry.trim())
    .filter((entry) => entry.length > 0)
    .join(',');
}

export function useSystemConfig() {
  // Server state
  const [configVersion, setConfigVersion] = useState<string>('');
  const [maskToken, setMaskToken] = useState<string>('******');
  const [serverItems, setServerItems] = useState<SystemConfigItem[]>([]);
  const [effectivePrimaryModel, setEffectivePrimaryModel] = useState('');
  const [effectivePrimaryProvider, setEffectivePrimaryProvider] = useState('');

  // UI state
  const [draftValues, setDraftValues] = useState<Record<string, string>>({});
  const [activeCategory, setActiveCategory] = useState<string>('');
  const [validationIssues, setValidationIssues] = useState<ConfigValidationIssue[]>([]);
  const [toast, setToast] = useState<ToastState>(null);

  // Request state
  const [isLoading, setIsLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [loadError, setLoadError] = useState<ParsedApiError | null>(null);
  const [saveError, setSaveError] = useState<ParsedApiError | null>(null);
  const [retryAction, setRetryAction] = useState<RetryAction>(null);
  const serverItemByKeyRef = useRef<Record<string, SystemConfigItem>>({});

  const mergedItems = useMemo(() => {
    return sortItemsByOrder(
      serverItems.map((item) => ({
        ...item,
        value: draftValues[item.key] ?? item.value,
      })),
    );
  }, [draftValues, serverItems]);

  const visibleItems = useMemo(
    () => mergedItems.filter((item) => !HIDDEN_UI_CONFIG_KEYS.has(item.key)),
    [mergedItems],
  );

  const serverItemByKey = useMemo(() => {
    const map: Record<string, SystemConfigItem> = {};
    for (const item of serverItems) {
      map[item.key] = item;
    }
    return map;
  }, [serverItems]);

  const categories = useMemo<SystemConfigCategorySchema[]>(() => {
    // Infer tabs from loaded config item schema metadata.
    const categoryMap = new Map<string, SystemConfigCategorySchema>();
    for (const item of visibleItems) {
      if (!item.schema) {
        continue;
      }

      const category = item.schema.category;
      if (!categoryMap.has(category)) {
        categoryMap.set(category, {
          category,
          title: category.replace('_', ' ').replace(/\b\w/g, (char) => char.toUpperCase()),
          description: '',
          displayOrder: CATEGORY_DISPLAY_ORDER[category] ?? 999,
          fields: [],
        });
      }
      categoryMap.get(category)?.fields.push(item.schema);
    }

    return [...categoryMap.values()].sort((a, b) => a.displayOrder - b.displayOrder);
  }, [visibleItems]);

  const itemsByCategory = useMemo(() => {
    const map: Record<string, SystemConfigItem[]> = {};
    for (const item of visibleItems) {
      const category = item.schema?.category ?? 'uncategorized';
      if (!map[category]) {
        map[category] = [];
      }
      map[category].push(item);
    }
    return map;
  }, [visibleItems]);

  const dirtyKeys = useMemo(() => {
    const keys: string[] = [];
    for (const item of serverItems) {
      const draftRaw = draftValues[item.key];
      if (draftRaw === undefined) {
        continue;
      }

      const normalizedDraft = normalizeFieldValue(draftRaw, item.schema);
      const normalizedCurrent = normalizeFieldValue(item.value, item.schema);
      if (normalizedDraft !== normalizedCurrent) {
        keys.push(item.key);
      }
    }
    return keys;
  }, [draftValues, serverItems]);

  const hasDirty = dirtyKeys.length > 0;

  const issueByKey = useMemo(() => {
    const map: Record<string, ConfigValidationIssue[]> = {};
    for (const issue of validationIssues) {
      if (!map[issue.key]) {
        map[issue.key] = [];
      }
      map[issue.key].push(issue);
    }
    return map;
  }, [validationIssues]);

  const applyServerPayload = useCallback(
    (
      items: SystemConfigItem[],
      version: string,
      token: string,
      effectiveModel: string,
      effectiveProvider: string,
      options?: { preserveDirty?: boolean; committedKeys?: string[] },
    ) => {
      const sorted = sortItemsByOrder(items);
      const previousServerMap = serverItemByKeyRef.current;
      serverItemByKeyRef.current = Object.fromEntries(sorted.map((item) => [item.key, item]));
      const committedKeys = new Set(options?.committedKeys ?? []);
      const preserveDirty = options?.preserveDirty ?? false;

      setServerItems(sorted);
      setConfigVersion(version);
      setMaskToken(token || '******');
      setEffectivePrimaryModel(effectiveModel);
      setEffectivePrimaryProvider(effectiveProvider);

      setDraftValues((prevDraft) => {
        const nextDraft: Record<string, string> = {};
        for (const item of sorted) {
          if (committedKeys.has(item.key)) {
            nextDraft[item.key] = item.value;
            continue;
          }

          if (preserveDirty) {
            const previousServerValue = previousServerMap[item.key]?.value;
            const hasDraft = prevDraft[item.key] !== undefined;
            const wasDirty = hasDraft && prevDraft[item.key] !== previousServerValue;
            nextDraft[item.key] = wasDirty ? prevDraft[item.key] : item.value;
            continue;
          }

          nextDraft[item.key] = item.value;
        }
        return nextDraft;
      });

      const defaultCategory = sorted[0]?.schema?.category || '';
      setActiveCategory((current) => {
        const exists = sorted.some((item) => item.schema?.category === current);
        return exists ? current : defaultCategory;
      });
      setValidationIssues([]);
    },
    [],
  );

  const load = useCallback(async (): Promise<boolean> => {
    setIsLoading(true);
    setLoadError(null);
    setRetryAction(null);

    try {
      const config = await systemConfigApi.getConfig(true);
      applyServerPayload(
        config.items,
        config.configVersion,
        config.maskToken,
        config.effectivePrimaryModel ?? '',
        config.effectivePrimaryProvider ?? '',
      );
      setToast(null);
      return true;
    } catch (error: unknown) {
      setLoadError(getParsedApiError(error));
      setRetryAction('load');
      return false;
    } finally {
      setIsLoading(false);
    }
  }, [applyServerPayload]);

  const resetDraft = useCallback(() => {
    const next: Record<string, string> = {};
    for (const item of serverItems) {
      next[item.key] = item.value;
    }
    setDraftValues(next);
    setValidationIssues([]);
    setSaveError(null);
  }, [serverItems]);

  const applyPartialUpdate = useCallback((updatedItems: Array<{ key: string; value: string }>) => {
    setDraftValues((prevDraft) => {
      const nextDraft = { ...prevDraft };
      for (const item of updatedItems) {
        nextDraft[item.key] = item.value;
      }
      return nextDraft;
    });
  }, []);

  const refreshAfterExternalSave = useCallback(
    async (committedKeys: string[]) => {
      const config = await systemConfigApi.getConfig(true);
      applyServerPayload(
        config.items,
        config.configVersion,
        config.maskToken,
        config.effectivePrimaryModel ?? '',
        config.effectivePrimaryProvider ?? '',
        {
          preserveDirty: true,
          committedKeys,
        },
      );
    },
    [applyServerPayload],
  );

  const setDraftValue = useCallback((key: string, value: string) => {
    setDraftValues((previous) => ({
      ...previous,
      [key]: value,
    }));
  }, []);

  const getChangedItems = useCallback((): SystemConfigUpdateItem[] => {
    return dirtyKeys
      .map((key) => {
        const serverItem = serverItemByKey[key];
        const normalizedValue = normalizeFieldValue(draftValues[key] ?? '', serverItem?.schema);
        return {
          key,
          value: normalizedValue,
        };
      })
      .filter((item) => {
        const serverItem = serverItemByKey[item.key];
        const normalizedCurrent = normalizeFieldValue(serverItem?.value ?? '', serverItem?.schema);
        return item.value !== normalizedCurrent;
      });
  }, [dirtyKeys, draftValues, serverItemByKey]);

  const save = useCallback(
    async (specificItems?: SystemConfigUpdateItem[]): Promise<SaveResult> => {
      if (!specificItems && !hasDirty) {
        setToast({ type: 'success', message: '当前没有可保存的修改。' });
        return { success: true, message: '当前没有可保存的修改' };
      }

      setIsSaving(true);
      setSaveError(null);
      setToast(null);
      setRetryAction(null);

      const changedItems = specificItems ?? getChangedItems();
      let updateCompleted = false;

      try {
        const validateResult = await systemConfigApi.validate({ items: changedItems });
        setValidationIssues(validateResult.issues || []);

        if (!validateResult.valid) {
          setSaveError(
            createParsedApiError({
              title: '配置校验未通过',
              message: '请先修正表单错误后再保存。',
              rawMessage: '配置校验未通过，请先修正表单错误。',
              category: 'http_error',
            }),
          );
          setRetryAction(specificItems ? null : 'save');
          return {
            success: false,
            message: '配置校验未通过',
            issues: validateResult.issues,
          };
        }

        const updateResult = await systemConfigApi.update({
          configVersion,
          maskToken,
          reloadNow: true,
          items: changedItems,
        });
        updateCompleted = true;

        const refreshed = await systemConfigApi.getConfig(true);
        applyServerPayload(
          refreshed.items,
          refreshed.configVersion,
          refreshed.maskToken,
          refreshed.effectivePrimaryModel ?? '',
          refreshed.effectivePrimaryProvider ?? '',
          specificItems
            ? { preserveDirty: true, committedKeys: changedItems.map((item) => item.key) }
            : undefined,
        );
        const requestedProvider = specificItems?.find(
          (item) => item.key === 'LLM_ACTIVE_PROVIDER',
        )?.value;
        const requestedModel = specificItems?.find((item) => item.key === 'LITELLM_MODEL')?.value;
        if (
          requestedProvider &&
          (!updateResult.reloadTriggered ||
            refreshed.effectivePrimaryProvider !== requestedProvider ||
            refreshed.effectivePrimaryModel !== requestedModel)
        ) {
          return { success: false, activationFailed: true };
        }

        const warningText = updateResult.warnings?.length
          ? `；警告：${updateResult.warnings.join('；')}`
          : '';
        setToast({ type: 'success', message: `配置已更新${warningText}` });
        return { success: true };
      } catch (error: unknown) {
        if (error instanceof SystemConfigValidationError) {
          setValidationIssues(error.issues);
          setSaveError(error.parsedError);
        } else if (error instanceof SystemConfigConflictError) {
          setSaveError(
            createParsedApiError({
              title: '配置版本冲突',
              message: `${error.message}，请先重新加载配置。`,
              rawMessage: error.parsedError.rawMessage,
              status: error.parsedError.status,
              category: error.parsedError.category,
            }),
          );
        } else {
          setSaveError(getParsedApiError(error));
        }

        setToast({ type: 'error', error: getParsedApiError(error) });
        setRetryAction(specificItems ? null : 'save');
        return {
          success: false,
          message: '保存失败',
          activationFailed: Boolean(specificItems && updateCompleted),
        };
      } finally {
        setIsSaving(false);
      }
    },
    [applyServerPayload, configVersion, getChangedItems, hasDirty, maskToken],
  );

  const retry = useCallback(async () => {
    if (retryAction === 'load') {
      await load();
      return;
    }
    if (retryAction === 'save') {
      await save();
    }
  }, [load, retryAction, save]);

  const clearToast = useCallback(() => {
    setToast(null);
  }, []);

  return {
    // Server state
    configVersion,
    maskToken,
    effectivePrimaryModel,
    effectivePrimaryProvider,
    serverItems,
    categories,
    itemsByCategory,
    issueByKey,

    // UI state
    activeCategory,
    setActiveCategory,
    hasDirty,
    dirtyCount: dirtyKeys.length,
    isPrimaryModelDirty: dirtyKeys.includes('LITELLM_MODEL'),
    toast,
    clearToast,

    // Request state
    isLoading,
    isSaving,
    loadError,
    saveError,
    retryAction,

    // Actions
    load,
    retry,
    save,
    resetDraft,
    setDraftValue,
    getChangedItems,
    applyPartialUpdate,
    refreshAfterExternalSave,
  };
}
