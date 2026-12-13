import { useState } from 'react';
import type React from 'react';
import { Badge, Button, Select, Input } from '../common';
import type {
  ConfigValidationIssue,
  SystemConfigFieldSchema,
  SystemConfigItem,
} from '../../types/system-config';
import { useUiLanguage } from '../../contexts/ui-language-context';
import { getSettingsHelpContent } from '../../locales/settings-help';
import {
  getFieldDescriptionZh,
  getFieldOptionLabel,
  getFieldTitleZh,
} from '../../utils/system-configI-18n';
import type { UiLanguage, UiTextKey } from '../../i18n/ui-text';
import { cn } from '../../utils/cn';
import { SettingsHelpButton } from './settings-help-button';

function normalizeSelectOptions(
  key: string,
  options: SystemConfigFieldSchema['options'] = [],
  locale: UiLanguage,
) {
  return options.map((option) => {
    if (typeof option === 'string') {
      return { value: option, label: getFieldOptionLabel(key, option, undefined, locale) };
    }

    return {
      ...option,
      label: getFieldOptionLabel(key, option.value, option.label, locale),
    };
  });
}

function isMultiValueField(item: SystemConfigItem): boolean {
  const validation = (item.schema?.validation ?? {}) as Record<string, unknown>;
  return Boolean(validation.multiValue ?? validation.multi_value);
}

function parseMultiValues(value: string): string[] {
  if (!value) {
    return [''];
  }

  const values = value.split(',').map((entry) => entry.trim());
  return values.length ? values : [''];
}

function serializeMultiValues(values: string[]): string {
  return values.map((entry) => entry.trim()).join(',');
}

function inferPasswordIconType(key: string): 'password' | 'key' {
  return key.toUpperCase().includes('PASSWORD') ? 'password' : 'key';
}

interface SettingsFieldProps {
  item: SystemConfigItem;
  value: string;
  disabled?: boolean;
  onChange: (key: string, value: string) => void;
  issues?: ConfigValidationIssue[];
  compact?: boolean;
  showDescription?: boolean;
  labelPrefix?: string;
  maskOnBlur?: boolean;
  titleOverride?: string;
  effectivePrimaryModel?: string;
  primaryModelDirty?: boolean;
  inheritedDefault?: string;
  hint?: string;
}

function renderFieldControl(
  item: SystemConfigItem,
  value: string,
  disabled: boolean,
  onChange: (nextValue: string) => void,
  isPasswordEditable: boolean,
  onPasswordFocus: () => void,
  controlId: string,
  language: UiLanguage,
  t: (key: UiTextKey) => string,
  maskOnBlur: boolean,
  effectivePrimaryModel: string,
  isEditingPrimary: boolean,
  setEditingPrimary: (editing: boolean) => void,
  primaryModelDirty: boolean,
  onInheritedBlur: () => void,
) {
  const schema = item.schema;
  const commonClass =
    'input-surface input-focus-glow h-11 w-full rounded-xl border bg-transparent px-4 text-sm transition-all focus:outline-none disabled:cursor-not-allowed disabled:opacity-60';
  const controlType = schema?.uiControl ?? 'text';
  const isMultiValue = isMultiValueField(item);
  const defaultPlaceholder =
    schema?.isSensitive || controlType === 'password'
      ? undefined
      : schema?.defaultValue || undefined;

  if (item.key === 'LITELLM_MODEL') {
    return (
      <input
        id={controlId}
        type="text"
        className={commonClass}
        value={
          isEditingPrimary
            ? value
            : primaryModelDirty
              ? value || effectivePrimaryModel
              : effectivePrimaryModel || value
        }
        placeholder={isEditingPrimary ? effectivePrimaryModel : undefined}
        disabled={disabled || !schema?.isEditable}
        onFocus={() => setEditingPrimary(true)}
        onBlur={() => setEditingPrimary(false)}
        onChange={(event) => onChange(event.target.value)}
      />
    );
  }

  if (item.key === 'LLM_TEMPERATURE') {
    return (
      <div className="flex items-center gap-3">
        <input
          id={controlId}
          type="range"
          min="0"
          max="2"
          step="any"
          value={value || '0.7'}
          disabled={disabled || !schema?.isEditable}
          onChange={(event) => onChange(event.target.value)}
          className="settings-input-checkbox h-1.5 flex-1 cursor-pointer rounded-full bg-border/60"
        />
        <span className="w-8 text-right text-sm text-secondary-text">{value || '0.7'}</span>
      </div>
    );
  }

  if (controlType === 'textarea') {
    return (
      <textarea
        id={controlId}
        className={`${commonClass} min-h-[92px] resize-y py-3`}
        value={value}
        placeholder={defaultPlaceholder}
        disabled={disabled || !schema?.isEditable}
        onChange={(event) => onChange(event.target.value)}
      />
    );
  }

  if (controlType === 'select' && schema?.options?.length) {
    return (
      <Select
        id={controlId}
        value={value || schema.defaultValue || ''}
        onChange={onChange}
        options={normalizeSelectOptions(item.key, schema.options, language)}
        disabled={disabled || !schema.isEditable}
        placeholder=""
      />
    );
  }

  if (controlType === 'switch') {
    const checked = value.trim().toLowerCase() === 'true';
    return (
      <label className="inline-flex cursor-pointer items-center gap-3">
        <input
          id={controlId}
          type="checkbox"
          checked={checked}
          disabled={disabled || !schema?.isEditable}
          onChange={(event) => onChange(event.target.checked ? 'true' : 'false')}
        />
        <span className="text-sm text-secondary-text">
          {checked ? t('common.enabled') : t('common.disabled')}
        </span>
      </label>
    );
  }

  if (controlType === 'password') {
    const iconType = inferPasswordIconType(item.key);

    if (isMultiValue) {
      const values = parseMultiValues(value);

      return (
        <div className="space-y-2">
          {values.map((entry, index) => (
            <div className="flex items-center gap-2" key={`${item.key}-${index}`}>
              <div className="flex-1">
                <Input
                  type="password"
                  allowTogglePassword
                  maskOnBlur={maskOnBlur}
                  iconType={iconType}
                  id={index === 0 ? controlId : `${controlId}-${index}`}
                  readOnly={!isPasswordEditable}
                  onFocus={onPasswordFocus}
                  value={entry}
                  disabled={disabled || !schema?.isEditable}
                  onChange={(event) => {
                    const nextValues = [...values];
                    nextValues[index] = event.target.value;
                    onChange(serializeMultiValues(nextValues));
                  }}
                />
              </div>
              <Button
                type="button"
                variant="settings-secondary"
                size="lg"
                className="px-3 text-xs text-muted-text shadow-none hover:text-danger"
                disabled={disabled || !schema?.isEditable || values.length <= 1}
                onClick={() => {
                  const nextValues = values.filter((_, rowIndex) => rowIndex !== index);
                  onChange(serializeMultiValues(nextValues.length ? nextValues : ['']));
                }}
              >
                {t('settings.fieldDelete')}
              </Button>
            </div>
          ))}

          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="settings-secondary"
              size="sm"
              className="text-xs shadow-none"
              disabled={disabled || !schema?.isEditable}
              onClick={() => onChange(serializeMultiValues([...values, '']))}
            >
              {t('settings.fieldAddKey')}
            </Button>
          </div>
        </div>
      );
    }

    return (
      <Input
        type="password"
        allowTogglePassword
        maskOnBlur={maskOnBlur}
        iconType={iconType}
        id={controlId}
        readOnly={!isPasswordEditable}
        onFocus={onPasswordFocus}
        value={value}
        disabled={disabled || !schema?.isEditable}
        onChange={(event) => onChange(event.target.value)}
      />
    );
  }

  const inputType = controlType === 'number' ? 'number' : controlType === 'time' ? 'time' : 'text';

  return (
    <input
      id={controlId}
      type={inputType}
      className={commonClass}
      value={value}
      placeholder={defaultPlaceholder}
      disabled={disabled || !schema?.isEditable}
      onChange={(event) => onChange(event.target.value)}
      onBlur={onInheritedBlur}
    />
  );
}

export const SettingsField: React.FC<SettingsFieldProps> = ({
  item,
  value,
  disabled = false,
  onChange,
  issues = [],
  compact = false,
  showDescription = false,
  labelPrefix,
  maskOnBlur = false,
  titleOverride,
  effectivePrimaryModel = '',
  primaryModelDirty = false,
  inheritedDefault,
  hint,
}) => {
  const { language, t } = useUiLanguage();
  const schema = item.schema;
  const isMultiValue = isMultiValueField(item);
  const helpContent = getSettingsHelpContent(schema?.helpKey, schema?.description, language);
  const fallbackTitle = schema?.title ?? item.key;
  const title =
    titleOverride ?? (language === 'zh' ? getFieldTitleZh(item.key, fallbackTitle) : fallbackTitle);
  const redundantPrefix =
    labelPrefix && title.startsWith(`${labelPrefix} `) ? `${labelPrefix} ` : '';
  const description =
    language === 'en'
      ? (helpContent?.summary ?? schema?.description ?? '')
      : getFieldDescriptionZh(item.key, schema?.description);
  const hasError = issues.some((issue) => issue.severity === 'error');
  const [isPasswordEditable, setIsPasswordEditable] = useState(false);
  const [isEditingPrimary, setEditingPrimary] = useState(false);
  const [isEditingInherited, setEditingInherited] = useState(false);
  const controlId = `setting-${item.key}`;
  const defaultValue = inheritedDefault ?? schema?.defaultValue;
  const showDefault =
    Boolean(defaultValue) && !schema?.isSensitive && schema?.uiControl !== 'password';
  const defaultLabel =
    schema?.uiControl === 'select'
      ? normalizeSelectOptions(item.key, schema.options, language).find(
          (option) => option.value === defaultValue,
        )?.label || defaultValue
      : schema?.uiControl === 'switch'
        ? defaultValue?.toLowerCase() === 'true'
          ? t('common.enabled')
          : t('common.disabled')
        : inheritedDefault !== undefined
          ? new Intl.NumberFormat(language === 'zh' ? 'zh-CN' : 'en-US').format(
              Number(inheritedDefault),
            )
          : defaultValue;

  return (
    <div
      className={cn(
        !compact && [
          'rounded-[1.15rem] border bg-[var(--settings-surface)] p-4 shadow-soft-card transition-[background-color,border-color,box-shadow] duration-200',
          hasError
            ? 'border-danger/40 hover:border-danger/55'
            : 'border-[var(--settings-border)] hover:border-[var(--settings-border-strong)]',
          'hover:bg-[var(--settings-surface-hover)]',
        ],
      )}
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <label className="text-sm font-semibold text-foreground" htmlFor={controlId}>
          {redundantPrefix ? <span className="sr-only">{redundantPrefix}</span> : null}
          {title.slice(redundantPrefix.length)}
        </label>
        <SettingsHelpButton
          fieldKey={item.key}
          title={title}
          schema={schema}
          description={description}
        />
        {schema?.isSensitive ? (
          <Badge variant="history" size="sm">
            {t('common.sensitive')}
          </Badge>
        ) : null}
        {!schema?.isEditable ? (
          <Badge variant="default" size="sm">
            {t('common.readOnly')}
          </Badge>
        ) : null}
      </div>

      {(!compact || showDescription) && description ? (
        <p className="mb-3 max-w-full text-xs leading-5 text-muted-text">{description}</p>
      ) : null}

      <div>
        {renderFieldControl(
          item,
          value || (isEditingInherited ? '' : inheritedDefault) || '',
          disabled,
          (nextValue) => {
            if (inheritedDefault !== undefined) setEditingInherited(true);
            onChange(item.key, nextValue);
          },
          isPasswordEditable,
          () => setIsPasswordEditable(true),
          controlId,
          language,
          t,
          maskOnBlur,
          effectivePrimaryModel,
          isEditingPrimary,
          setEditingPrimary,
          primaryModelDirty,
          () => setEditingInherited(false),
        )}
      </div>

      {showDefault ? (
        <p className="mt-2 text-xs text-muted-text">
          {t('settings.fieldDefault', { value: defaultLabel ?? '' })}
        </p>
      ) : null}
      {hint ? (
        <p role="status" className="mt-2 text-xs leading-5 text-muted-text">
          {hint}
        </p>
      ) : null}

      {item.key === 'LITELLM_MODEL' &&
      effectivePrimaryModel &&
      (!value || (!primaryModelDirty && value !== effectivePrimaryModel)) ? (
        <p className="mt-2 text-xs text-muted-text">{t('settings.primaryModelAutomatic')}</p>
      ) : null}

      {!compact && schema?.isSensitive ? (
        <p className="mt-3 text-[11px] leading-5 text-secondary-text">
          {t('settings.fieldSensitiveHint')}
          {isMultiValue ? t('settings.fieldSensitiveMultiHint') : ''}
        </p>
      ) : null}

      {issues.length ? (
        <div className="mt-2 space-y-1">
          {issues.map((issue, index) => (
            <p
              key={`${issue.code}-${issue.key}-${index}`}
              className={
                issue.severity === 'error' ? 'text-xs text-danger' : 'text-xs text-warning'
              }
            >
              {issue.message}
            </p>
          ))}
        </div>
      ) : null}
    </div>
  );
};
