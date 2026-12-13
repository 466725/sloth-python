import { useUiLanguage } from '../../contexts/ui-language-context';
import type { UiTextKey } from '../../i18n/ui-text';
import type { ConfigValidationIssue, SystemConfigItem } from '../../types/system-config';
import { SettingsField } from './settings-field';

const stockSources: Array<{ name: string; description: UiTextKey; envKey?: string }> = [
  { name: 'efinance', description: 'settings.stockSourceEfinance' },
  { name: 'Tencent', description: 'settings.stockSourceTencent' },
  { name: 'AKShare', description: 'settings.stockSourceAkshare' },
  { name: 'Yahoo Finance', description: 'settings.stockSourceYahoo' },
  { name: 'Finnhub', description: 'settings.stockSourceUs', envKey: 'FINNHUB_API_KEY' },
  { name: 'Alpha Vantage', description: 'settings.stockSourceUs', envKey: 'ALPHAVANTAGE_API_KEY' },
];

const searchSources = [
  { name: 'Anspire Search', key: 'ANSPIRE_API_KEYS' },
  { name: 'Bocha', key: 'BOCHA_API_KEYS' },
  { name: 'Tavily', key: 'TAVILY_API_KEYS' },
  { name: 'Brave Search', key: 'BRAVE_API_KEYS' },
  { name: 'SerpAPI', key: 'SERPAPI_API_KEYS' },
];

interface DataSourceSettingsProps {
  items: SystemConfigItem[];
  issues: Record<string, ConfigValidationIssue[]>;
  disabled: boolean;
  onChange: (key: string, value: string) => void;
}

export function DataSourceSettings({ items, issues, disabled, onChange }: DataSourceSettingsProps) {
  const { t } = useUiLanguage();
  const searchKeys = new Set(searchSources.map((source) => source.key));
  const otherItems = items.filter((item) => !searchKeys.has(item.key));
  const itemByKey = new Map(items.map((item) => [item.key, item]));

  const renderField = (item: SystemConfigItem) => (
    <SettingsField
      key={item.key}
      item={item}
      value={item.value}
      disabled={disabled}
      onChange={onChange}
      issues={issues[item.key] || []}
    />
  );

  return (
    <>
      <section aria-labelledby="stock-data-heading" className="space-y-4">
        <div>
          <h3 id="stock-data-heading" className="text-sm font-semibold text-foreground">
            {t('settings.stockSources')}
          </h3>
          <p className="mt-1 text-xs leading-5 text-muted-text">
            {t('settings.stockSourcesIntro')}
          </p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          {stockSources.map((source) => (
            <div
              key={source.name}
              className="rounded-xl border border-[var(--settings-border)] bg-[var(--settings-surface)] p-4"
            >
              <h4 className="text-sm font-semibold text-foreground">{source.name}</h4>
              <p className="mt-1 text-xs leading-5 text-muted-text">{t(source.description)}</p>
              <p className="mt-2 text-xs leading-5 text-muted-text">
                {source.envKey ? (
                  <>
                    {t('settings.stockSourceOptional')} <code>{source.envKey}</code>
                  </>
                ) : (
                  t('settings.stockSourceDefault')
                )}
              </p>
            </div>
          ))}
        </div>
        <p className="text-xs leading-5 text-muted-text">{t('settings.stockSourceEnvNote')}</p>
      </section>

      <section aria-labelledby="web-search-heading" className="space-y-4">
        <div>
          <h3 id="web-search-heading" className="text-sm font-semibold text-foreground">
            {t('settings.webSearchSources')}
          </h3>
          <p className="mt-1 text-xs leading-5 text-muted-text">{t('settings.webSearchIntro')}</p>
        </div>
        {searchSources.map((source) => {
          const item = itemByKey.get(source.key);
          return (
            <div key={source.key} className="space-y-2">
              <h4 className="text-sm font-semibold text-foreground">{source.name}</h4>
              {item ? (
                renderField(item)
              ) : (
                <p className="text-xs text-muted-text">{t('settings.sourceSettingUnavailable')}</p>
              )}
            </div>
          );
        })}
        <div className="rounded-xl border border-[var(--settings-border)] bg-[var(--settings-surface)] p-4">
          <h4 className="text-sm font-semibold text-foreground">SearXNG</h4>
          <p className="mt-1 text-xs leading-5 text-muted-text">{t('settings.searxngInfo')}</p>
        </div>
        <p className="text-xs leading-5 text-muted-text">{t('settings.searchProviderNote')}</p>
      </section>

      {otherItems.length ? (
        <section aria-labelledby="data-options-heading" className="space-y-4">
          <h3 id="data-options-heading" className="text-sm font-semibold text-foreground">
            {t('settings.dataSourceOptions')}
          </h3>
          {otherItems.map(renderField)}
        </section>
      ) : null}
    </>
  );
}
