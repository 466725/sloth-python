import { describe, expect, it } from 'vitest';
import { getSettingsHelpContent } from '../src/locales/settings-help';
import {
  getFieldDescriptionZh,
  getFieldOptionLabelZh,
  getFieldTitleZh,
} from '../src/utils/system-configI-18n';

const requiredLocalizedKeys = [
  'ENABLE_REALTIME_QUOTE',
  'ENABLE_CHIP_DISTRIBUTION',
  'BIAS_THRESHOLD',
  'LLM_USAGE_HMAC_SECRET',
  'LLM_USAGE_HMAC_KEY_VERSION',
  'EMAIL_SENDER',
  'EMAIL_PASSWORD',
  'EMAIL_RECEIVERS',
  'EMAIL_SENDER_NAME',
  'MARKDOWN_TO_IMAGE_CHANNELS',
  'MARKDOWN_TO_IMAGE_MAX_CHARS',
  'MD2IMG_ENGINE',
  'REPORT_INTEGRITY_ENABLED',
  'REPORT_INTEGRITY_RETRY',
  'REPORT_HISTORY_COMPARE_N',
  'NOTIFICATION_DEDUP_TTL_SECONDS',
  'NOTIFICATION_COOLDOWN_SECONDS',
  'NOTIFICATION_TIMEZONE',
  'NOTIFICATION_MIN_SEVERITY',
  'WEBUI_HOST',
  'LOG_DIR',
  'WEBUI_AUTO_BUILD',
  'MARKET_REVIEW_ENABLED',
  'DAILY_MARKET_CONTEXT_ENABLED',
  'MARKET_REVIEW_REGION',
  'AGENT_DEEP_RESEARCH_BUDGET',
  'AGENT_DEEP_RESEARCH_TIMEOUT',
  'AGENT_EVENT_MONITOR_INTERVAL_MINUTES',
] as const;

describe('systemConfigI18n required key coverage', () => {
  it('does not provide help or translations for removed Pytdx settings', () => {
    for (const language of ['zh-CN', 'en']) {
      expect(getSettingsHelpContent('settings.data_source.pytdx', undefined, language)).toBeNull();
    }
    for (const key of ['PYTDX_HOST', 'PYTDX_PORT', 'PYTDX_SERVERS']) {
      expect(getFieldTitleZh(key, key)).toBe(key);
      expect(getFieldDescriptionZh(key, 'fallback')).toBe('fallback');
    }
  });

  it('does not provide help or translations for retired CLI settings', () => {
    const removed = [
      ['system', 'ANALYSIS_DELAY'],
      ['system', 'RUN_IMMEDIATELY'],
      ['system', 'WEBUI_ENABLED'],
      ['system', 'TRADING_DAY_CHECK_ENABLED'],
      ['backtest', 'BACKTEST_ENABLED'],
      ['report', 'MERGE_EMAIL_NOTIFICATION'],
      ['report', 'SINGLE_STOCK_NOTIFY'],
      ['notification', 'REPORT_TYPE'],
      ['system', 'schedule'],
      ['agent', 'EVENT_ALERT_RULES_JSON'],
      ['data_source', 'TICKFLOW_API_KEY'],
    ];
    for (const [category, key] of removed) {
      for (const language of ['zh-CN', 'en']) {
        expect(
          getSettingsHelpContent(`settings.${category}.${key}`, undefined, language),
        ).toBeNull();
      }
      const fieldKey = key === 'EVENT_ALERT_RULES_JSON' ? `AGENT_${key}` : key;
      expect(getFieldTitleZh(fieldKey, fieldKey)).toBe(fieldKey);
      expect(getFieldDescriptionZh(fieldKey, 'fallback')).toBe('fallback');
    }
    expect(getFieldTitleZh('AGENT_EVENT_MONITOR_ENABLED', 'fallback')).toBe('fallback');
    expect(getFieldDescriptionZh('AGENT_EVENT_MONITOR_ENABLED', 'fallback')).toBe('fallback');
  });

  it('does not provide help for removed notification transports', () => {
    for (const language of ['zh-CN', 'en']) {
      expect(
        getSettingsHelpContent('settings.notification.telegram', undefined, language),
      ).toBeNull();
      expect(
        getSettingsHelpContent('settings.notification.webhooks', undefined, language),
      ).toBeNull();
    }
  });
  it('removes quiet-hours help while retaining notification timezone help', () => {
    for (const language of ['zh-CN', 'en']) {
      expect(
        getSettingsHelpContent('settings.notification.quiet_hours', undefined, language),
      ).toBeNull();
      expect(
        getSettingsHelpContent('settings.notification.timezone', undefined, language),
      ).not.toBeNull();
    }
  });
  it('does not provide help for the removed daily digest setting', () => {
    for (const language of ['zh-CN', 'en']) {
      expect(
        getSettingsHelpContent('settings.notification.DAILY_DIGEST_ENABLED', undefined, language),
      ).toBeNull();
    }
  });
  it('provides zh title and description mapping for known missing keys', () => {
    requiredLocalizedKeys.forEach((key) => {
      expect(getFieldTitleZh(key, key)).not.toBe(key);
      expect(getFieldDescriptionZh(key, 'schema fallback description')).not.toBe(
        'schema fallback description',
      );
    });
  });

  it('does not provide help for removed SearXNG settings', () => {
    for (const language of ['zh-CN', 'en']) {
      expect(
        getSettingsHelpContent('settings.data_source.SEARXNG_BASE_URLS', undefined, language),
      ).toBeNull();
    }
  });

  it('does not provide help for removed report template settings', () => {
    for (const language of ['zh-CN', 'en']) {
      for (const key of ['REPORT_TEMPLATES_DIR', 'REPORT_RENDERER_ENABLED']) {
        expect(getSettingsHelpContent(`settings.report.${key}`, undefined, language)).toBeNull();
      }
    }
  });

  it('does not provide help for the removed proxy setting', () => {
    expect(getSettingsHelpContent('settings.system.HTTP_PROXY', undefined, 'zh-CN')).toBeNull();
    expect(getSettingsHelpContent('settings.system.HTTP_PROXY', undefined, 'en')).toBeNull();
  });

  it('does not expose the removed debug mode setting', () => {
    for (const language of ['zh-CN', 'en']) {
      expect(getSettingsHelpContent('settings.system.DEBUG', undefined, language)).toBeNull();
      expect(
        getSettingsHelpContent('settings.system.LOG_LEVEL', undefined, language),
      ).not.toBeNull();
    }
    expect(getFieldTitleZh('DEBUG', 'DEBUG')).toBe('DEBUG');
    expect(getFieldDescriptionZh('DEBUG', 'fallback')).toBe('fallback');
  });

  it('does not expose the strategy auto-weight setting', () => {
    for (const language of ['zh-CN', 'en']) {
      expect(
        getSettingsHelpContent('settings.agent.AGENT_SKILL_AUTOWEIGHT', undefined, language),
      ).toBeNull();
    }
    expect(getFieldTitleZh('AGENT_SKILL_AUTOWEIGHT', 'AGENT_SKILL_AUTOWEIGHT')).toBe(
      'AGENT_SKILL_AUTOWEIGHT',
    );
    expect(getFieldDescriptionZh('AGENT_SKILL_AUTOWEIGHT', 'fallback')).toBe('fallback');
  });

  it('does not expose the agent memory setting', () => {
    for (const language of ['zh-CN', 'en']) {
      expect(
        getSettingsHelpContent('settings.agent.AGENT_MEMORY_ENABLED', undefined, language),
      ).toBeNull();
    }
    expect(getFieldTitleZh('AGENT_MEMORY_ENABLED', 'AGENT_MEMORY_ENABLED')).toBe(
      'AGENT_MEMORY_ENABLED',
    );
    expect(getFieldDescriptionZh('AGENT_MEMORY_ENABLED', 'fallback')).toBe('fallback');
  });

  it('does not expose the removed custom strategy directory setting', () => {
    for (const language of ['zh-CN', 'en']) {
      expect(
        getSettingsHelpContent('settings.agent.AGENT_SKILL_DIR', undefined, language),
      ).toBeNull();
    }
    expect(getFieldTitleZh('AGENT_SKILL_DIR', 'AGENT_SKILL_DIR')).toBe('AGENT_SKILL_DIR');
    expect(getFieldDescriptionZh('AGENT_SKILL_DIR', 'fallback')).toBe('fallback');
  });

  it('documents LLM usage HMAC privacy boundaries', () => {
    const zh = getSettingsHelpContent(
      'settings.ai_model.LLM_USAGE_HMAC_SECRET',
      undefined,
      'zh-CN',
    );
    const en = getSettingsHelpContent('settings.ai_model.LLM_USAGE_HMAC_SECRET', undefined, 'en');

    expect(zh?.summary).toContain('HMAC');
    expect(zh?.notes?.join(' ')).toContain('不要');
    expect(en?.summary).toContain('HMAC');
    expect(en?.notes?.join(' ')).toContain('Do not');
  });
});

describe('systemConfigI18n option label localization', () => {
  const realSelectOptionCases = [
    ['NEWS_STRATEGY_PROFILE', 'ultra_short', undefined, '超短线（1天）'],
    ['NEWS_STRATEGY_PROFILE', 'short', undefined, '短期（3天）'],
    ['NEWS_STRATEGY_PROFILE', 'medium', undefined, '中期（7天）'],
    ['NEWS_STRATEGY_PROFILE', 'long', undefined, '长期（30天）'],
    ['NOTIFICATION_MIN_SEVERITY', '', 'Not set', '未设置'],
    ['NOTIFICATION_MIN_SEVERITY', 'info', 'info', '信息'],
    ['NOTIFICATION_MIN_SEVERITY', 'warning', 'warning', '警告'],
    ['NOTIFICATION_MIN_SEVERITY', 'error', 'error', '错误'],
    ['NOTIFICATION_MIN_SEVERITY', 'critical', 'critical', '严重'],
    ['LOG_LEVEL', 'DEBUG', undefined, '调试'],
    ['LOG_LEVEL', 'INFO', undefined, '信息'],
    ['LOG_LEVEL', 'WARNING', undefined, '警告'],
    ['LOG_LEVEL', 'ERROR', undefined, '错误'],
    ['LOG_LEVEL', 'CRITICAL', undefined, '严重'],
    ['MARKET_REVIEW_REGION', 'cn', undefined, 'A 股'],
    ['MARKET_REVIEW_REGION', 'us', undefined, '美股'],
    ['MARKET_REVIEW_REGION', 'both', undefined, '全部市场'],
    ['MARKET_REVIEW_COLOR_SCHEME', 'green_up', 'Green Up / Red Down', '绿涨红跌'],
    ['MARKET_REVIEW_COLOR_SCHEME', 'red_up', 'Red Up / Green Down', '红涨绿跌'],
    ['AGENT_ARCH', 'single', 'Single Agent', '单 Agent'],
    ['AGENT_ARCH', 'multi', 'Multi Agent (Orchestrator)', '多 Agent（编排）'],
    ['AGENT_ORCHESTRATOR_MODE', 'quick', 'Quick', '快速'],
    ['AGENT_ORCHESTRATOR_MODE', 'standard', 'Standard', '标准'],
    ['AGENT_ORCHESTRATOR_MODE', 'full', 'Full', '完整'],
    ['AGENT_ORCHESTRATOR_MODE', 'specialist', 'Specialist', '专家'],
    ['AGENT_SKILL_ROUTING', 'auto', 'Automatic (market conditions)', '自动（根据市场状况）'],
    ['AGENT_SKILL_ROUTING', 'manual', 'Use configured strategies', '使用已配置的策略'],
  ] as const;

  it('localizes all select options currently exposed by system config schema', () => {
    realSelectOptionCases.forEach(([key, value, fallbackLabel, expectedLabel]) => {
      const label = getFieldOptionLabelZh(key, value, fallbackLabel);

      expect(label).toBe(expectedLabel);
      expect(label).not.toBe(value);
      if (fallbackLabel) {
        expect(label).not.toBe(fallbackLabel);
      }
    });
  });
});

describe('SAVE_CONTEXT_SNAPSHOT settings removal', () => {
  it('does not expose the retired setting', () => {
    for (const language of ['zh-CN', 'en']) {
      expect(
        getSettingsHelpContent('settings.system.SAVE_CONTEXT_SNAPSHOT', undefined, language),
      ).toBeNull();
    }
    expect(getFieldTitleZh('SAVE_CONTEXT_SNAPSHOT', 'fallback')).toBe('fallback');
    expect(getFieldDescriptionZh('SAVE_CONTEXT_SNAPSHOT', 'fallback')).toBe('fallback');
  });
});

describe('decision signal settings guard', () => {
  it('does not add placeholder DecisionSignal setting translations without a real schema field', () => {
    const placeholderKeys = [
      'DECISION_SIGNAL_ENABLED',
      'DECISION_SIGNALS_ENABLED',
      'DECISION_SIGNAL_WRITE_ENABLED',
      'DECISION_SIGNAL_EXTRACT_ENABLED',
    ];

    placeholderKeys.forEach((key) => {
      expect(getFieldTitleZh(key, key)).toBe(key);
      expect(getFieldDescriptionZh(key, 'schema fallback description')).toBe(
        'schema fallback description',
      );
    });
  });
});
