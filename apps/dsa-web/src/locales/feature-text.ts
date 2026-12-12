import type { BacktestPhaseFilter } from '../types/backtest';
import type { AlertTargetScope, AlertType } from '../types/alerts';
import type { UiLanguage } from '../i18n/ui-text';

type Option<T extends string = string> = { value: T; label: string };
const alertTypes: AlertType[] = ['price_change_percent'];

export const BACKTEST_TEXT = {
  zh: {
    documentTitle: '策略回测 - DSA',
    codePlaceholder: '按股票代码筛选（留空表示全部）',
    filter: '筛选',
    evalWindow: '评估窗口',
    phase: '阶段',
    startDate: '开始日期',
    startDateAria: '分析开始日期',
    endDate: '结束日期',
    endDateAria: '分析结束日期',
    oneDayValidation: '1 日验证',
    forceRerun: '强制重跑',
    running: '回测中...',
    runBacktest: '运行回测',
    oneDayModeDescription: '1 日验证模式会用下一个交易日收盘表现校验 AI 预测。',
    windowModeDescription: '将评估窗口设为 1，可查看 AI 预测与下一个交易日收盘表现的匹配情况。',
    overallPerformance: '整体表现',
    noMetricsTitle: '暂无指标',
    noMetricsDescription: '运行回测后会生成组合级表现指标。',
    loadingResults: '正在加载结果...',
    noResultsTitle: '暂无结果',
    noResultsDescription: '运行回测后可评估历史分析准确性。',
    nextDayValidation: '次日验证',
    resultSet: '结果集',
    allStocks: '全部股票',
    filteredStock: '筛选 {code}',
    dayWindow: '{days} 日窗口',
    fromDate: '自 {date}',
    toDate: '至 {date}',
    scrollHint: '小屏幕可横向滚动',
    stock: '股票',
    analysisDate: '分析日期',
    aiPrediction: 'AI 预测',
    actualPerformance: '实际表现',
    windowReturn: '窗口收益',
    accuracy: '准确性',
    directionMatch: '方向匹配',
    result: '结果',
    status: '状态',
    totalPage: '共 {total} 条结果 · 第 {page} / {pages} 页',
    directionAccuracy: '方向准确率',
    winRate: '胜率',
    avgSimulatedReturn: '平均模拟收益',
    avgStockReturn: '平均个股收益',
    stopLossTriggerRate: '止损触发率',
    takeProfitTriggerRate: '止盈触发率',
    avgDaysToFirstHit: '平均命中天数',
    evaluationCount: '评估数',
    outcomeSummary: '盈 / 亏 / 中',
    phaseDistribution: '阶段分布：{text}',
    processed: '已处理:',
    saved: '已保存:',
    completed: '已完成:',
    insufficient: '数据不足:',
    errors: '错误:',
    yes: '是',
    no: '否',
    unknown: '未知',
  },
  en: {
    documentTitle: 'Strategy Backtest - DSA',
    codePlaceholder: 'Filter by stock code (leave empty for all)',
    filter: 'Filter',
    evalWindow: 'Evaluation window',
    phase: 'Phase',
    startDate: 'Start date',
    startDateAria: 'Analysis start date',
    endDate: 'End date',
    endDateAria: 'Analysis end date',
    oneDayValidation: '1D validation',
    forceRerun: 'Force rerun',
    running: 'Backtesting...',
    runBacktest: 'Run backtest',
    oneDayModeDescription:
      '1D validation checks AI predictions against the next trading day close.',
    windowModeDescription:
      'Set the evaluation window to 1 to compare AI predictions with the next trading day close.',
    overallPerformance: 'Overall performance',
    noMetricsTitle: 'No metrics',
    noMetricsDescription: 'Portfolio-level performance metrics appear after a backtest runs.',
    loadingResults: 'Loading results...',
    noResultsTitle: 'No results',
    noResultsDescription: 'Run a backtest to evaluate historical analysis accuracy.',
    nextDayValidation: 'Next-day validation',
    resultSet: 'Result set',
    allStocks: 'All stocks',
    filteredStock: 'Filtered {code}',
    dayWindow: '{days}-day window',
    fromDate: 'from {date}',
    toDate: 'to {date}',
    scrollHint: 'Scroll horizontally on small screens',
    stock: 'Stock',
    analysisDate: 'Analysis date',
    aiPrediction: 'AI prediction',
    actualPerformance: 'Actual performance',
    windowReturn: 'Window return',
    accuracy: 'Accuracy',
    directionMatch: 'Direction match',
    result: 'Result',
    status: 'Status',
    totalPage: '{total} results · Page {page} / {pages}',
    directionAccuracy: 'Direction accuracy',
    winRate: 'Win rate',
    avgSimulatedReturn: 'Avg simulated return',
    avgStockReturn: 'Avg stock return',
    stopLossTriggerRate: 'Stop-loss trigger rate',
    takeProfitTriggerRate: 'Take-profit trigger rate',
    avgDaysToFirstHit: 'Avg days to first hit',
    evaluationCount: 'Evaluations',
    outcomeSummary: 'Win / Loss / Neutral',
    phaseDistribution: 'Phase breakdown: {text}',
    processed: 'Processed:',
    saved: 'Saved:',
    completed: 'Completed:',
    insufficient: 'Insufficient:',
    errors: 'Errors:',
    yes: 'Yes',
    no: 'No',
    unknown: 'Unknown',
  },
} as const;

export const BACKTEST_PHASE_FILTER_OPTIONS: Record<
  UiLanguage,
  Array<Option<BacktestPhaseFilter>>
> = {
  zh: [
    { value: 'all', label: '全部阶段' },
    { value: 'premarket', label: '盘前' },
    { value: 'intraday', label: '盘中' },
    { value: 'postmarket', label: '盘后' },
    { value: 'unknown', label: '未知' },
  ],
  en: [
    { value: 'all', label: 'All phases' },
    { value: 'premarket', label: 'Pre-market' },
    { value: 'intraday', label: 'Intraday' },
    { value: 'postmarket', label: 'Post-market' },
    { value: 'unknown', label: 'Unknown' },
  ],
};
export const BACKTEST_PHASE_LABELS: Record<UiLanguage, Record<string, string>> = {
  zh: { premarket: '盘前', intraday: '盘中', postmarket: '盘后', unknown: '未知' },
  en: {
    premarket: 'Pre-market',
    intraday: 'Intraday',
    postmarket: 'Post-market',
    unknown: 'Unknown',
  },
};
export const BACKTEST_OUTCOME_LABELS: Record<UiLanguage, Record<string, string>> = {
  zh: { win: '盈利', loss: '亏损', neutral: '中性' },
  en: { win: 'Win', loss: 'Loss', neutral: 'Neutral' },
};
export const BACKTEST_STATUS_LABELS: Record<UiLanguage, Record<string, string>> = {
  zh: {
    completed: '已完成',
    insufficient: '数据不足',
    insufficient_data: '数据不足',
    error: '错误',
  },
  en: {
    completed: 'Completed',
    insufficient: 'Insufficient data',
    insufficient_data: 'Insufficient data',
    error: 'Error',
  },
};
export const BACKTEST_MOVEMENT_LABELS: Record<UiLanguage, Record<string, string>> = {
  zh: { up: '上涨', down: '下跌', flat: '持平' },
  en: { up: 'Up', down: 'Down', flat: 'Flat' },
};
export const BACKTEST_DIRECTION_EXPECTED_LABELS: Record<UiLanguage, Record<string, string>> = {
  zh: { long: '做多', cash: '空仓', up: '看涨', down: '看跌', not_down: '不看跌', flat: '持平' },
  en: {
    long: 'Long',
    cash: 'Cash',
    up: 'Bullish',
    down: 'Bearish',
    not_down: 'Not bearish',
    flat: 'Flat',
  },
};

export const ALERT_TYPE_LABELS: Record<UiLanguage, Record<AlertType, string>> = {
  zh: { price_change_percent: '涨跌幅' },
  en: { price_change_percent: 'Price change' },
};
export const ALERT_SEVERITY_LABELS: Record<UiLanguage, Record<string, string>> = {
  zh: { info: '提示', warning: '警告', critical: '严重' },
  en: { info: 'Info', warning: 'Warning', critical: 'Critical' },
};
export const ALERT_SCOPE_LABELS: Record<UiLanguage, Record<AlertTargetScope, string>> = {
  zh: { single_symbol: '单标的' },
  en: { single_symbol: 'Single symbol' },
};
export const ALERT_DIRECTION_LABELS = {
  zh: { upChange: '上涨', downChange: '下跌' },
  en: { upChange: 'up', downChange: 'down' },
} as const;
export const ALERT_LIST_TEXT = {
  zh: {
    title: '告警规则',
    enabledFilter: '启停状态',
    alertTypeFilter: '规则类型',
    loadingRules: '正在加载规则',
    emptyTitle: '暂无告警规则',
    emptyDescription: '创建规则后，后台评估任务会按轮询周期处理已启用的告警。',
    rule: '规则',
    target: '目标',
    type: '类型',
    severity: '严重级别',
    parameters: '参数',
    status: '状态',
    cooldown: '冷却',
    updatedAt: '更新时间',
    action: '操作',
    enabled: '已启用',
    disabled: '已停用',
    coolingDown: '冷却中',
    notCoolingDown: '未冷却',
    test: '测试',
    testing: '测试中',
    disabling: '停用中',
    enabling: '启用中',
    disable: '停用',
    enable: '启用',
    delete: '删除',
    cancel: '取消',
    deleteAria: '删除 {name}',
    deleteTitle: '删除告警规则',
    deleteMessage: '确认删除「{name}」吗？该操作不会删除已有触发历史。',
  },
  en: {
    title: 'Alert rules',
    enabledFilter: 'Status',
    alertTypeFilter: 'Rule type',
    loadingRules: 'Loading rules',
    emptyTitle: 'No alert rules',
    emptyDescription:
      'After rules are created, background evaluation processes enabled alerts on the polling schedule.',
    rule: 'Rule',
    target: 'Target',
    type: 'Type',
    severity: 'Severity',
    parameters: 'Parameters',
    status: 'Status',
    cooldown: 'Cooldown',
    updatedAt: 'Updated',
    action: 'Actions',
    enabled: 'Enabled',
    disabled: 'Disabled',
    coolingDown: 'Cooling down',
    notCoolingDown: 'Not cooling down',
    test: 'Test',
    testing: 'Testing',
    disabling: 'Disabling',
    enabling: 'Enabling',
    disable: 'Disable',
    enable: 'Enable',
    delete: 'Delete',
    cancel: 'Cancel',
    deleteAria: 'Delete {name}',
    deleteTitle: 'Delete alert rule',
    deleteMessage: 'Delete "{name}"? Existing trigger history will be kept.',
  },
} as const;
export const ALERT_ENABLED_FILTER_OPTIONS: Record<
  UiLanguage,
  Array<Option<'all' | 'enabled' | 'disabled'>>
> = {
  zh: [
    { value: 'all', label: '全部状态' },
    { value: 'enabled', label: '已启用' },
    { value: 'disabled', label: '已停用' },
  ],
  en: [
    { value: 'all', label: 'All statuses' },
    { value: 'enabled', label: 'Enabled' },
    { value: 'disabled', label: 'Disabled' },
  ],
};
export const ALERT_TYPE_FILTER_OPTIONS: Record<UiLanguage, Array<Option<'all' | AlertType>>> = {
  zh: [
    { value: 'all', label: '全部类型' },
    ...alertTypes.map((value) => ({ value, label: ALERT_TYPE_LABELS.zh[value] })),
  ],
  en: [
    { value: 'all', label: 'All types' },
    ...alertTypes.map((value) => ({ value, label: ALERT_TYPE_LABELS.en[value] })),
  ],
};
export const ALERT_FORM_TEXT = {
  zh: {
    cardTitle: '创建告警规则',
    targetScope: '目标范围',
    targetCode: '标的代码',
    ruleType: '规则类型',
    severity: '严重级别',
    direction: '方向',
    changePctThreshold: '涨跌幅阈值（%）',
    enableAfterCreate: '创建后立即启用',
    creating: '创建中...',
    create: '创建规则',
    positiveNumber: '{label}必须是大于 0 的数字',
    invalidStockCode: '股票代码格式不正确',
    loadingStocks: '正在加载股票列表...',
    noStocksConfigured: '股票列表为空，请先在 .env 的 STOCK_LIST 中配置股票代码。',
  },
  en: {
    cardTitle: 'Create alert rule',
    targetScope: 'Target scope',
    targetCode: 'Symbol',
    ruleType: 'Rule type',
    severity: 'Severity',
    direction: 'Direction',
    changePctThreshold: 'Change threshold (%)',
    enableAfterCreate: 'Enable immediately',
    creating: 'Creating...',
    create: 'Create rule',
    positiveNumber: '{label} must be a number greater than 0',
    invalidStockCode: 'Invalid stock code format',
    loadingStocks: 'Loading configured stock list...',
    noStocksConfigured: 'The stock list is empty. Configure stock codes in .env under STOCK_LIST.',
  },
} as const;
export const ALERT_SEVERITY_OPTIONS: Record<
  UiLanguage,
  Array<Option<'info' | 'warning' | 'critical'>>
> = {
  zh: Object.entries(ALERT_SEVERITY_LABELS.zh).map(([value, label]) => ({
    value: value as 'info' | 'warning' | 'critical',
    label,
  })),
  en: Object.entries(ALERT_SEVERITY_LABELS.en).map(([value, label]) => ({
    value: value as 'info' | 'warning' | 'critical',
    label,
  })),
};
export const ALERT_CHANGE_DIRECTION_OPTIONS: Record<UiLanguage, Array<Option<'up' | 'down'>>> = {
  zh: [
    { value: 'up', label: '上涨达到' },
    { value: 'down', label: '下跌达到' },
  ],
  en: [
    { value: 'up', label: 'Rises by' },
    { value: 'down', label: 'Falls by' },
  ],
};

export const ALERT_PAGE_TEXT = {
  zh: {
    documentTitle: '告警中心 - DSA',
    title: '告警中心',
    description:
      '管理单标的涨跌幅告警，执行一次性测试，并查看后台评估任务记录的触发历史与邮件通知诊断。',
    monitoringTitle: '后台监控',
    monitoringDescription:
      'Web 服务运行时默认自动评估已启用的规则，并在触发后通过已配置的邮箱发送通知，无需单独启动定时任务。关闭事件监控会暂停自动评估；测试按钮仅执行一次性评估，不发送邮件。',
    createdTitle: '创建成功',
    createdMessage: '已创建告警规则「{name}」',
    close: '关闭',
    testResult: '测试结果',
    status: '状态',
    triggered: '触发',
    observedValue: '观察值',
    yes: '是',
    no: '否',
    batchSummary: '评估 {evaluated} · 触发 {triggered} · 降级 {degraded} · 跳过 {skipped}',
    notificationTitle: '通知尝试记录',
    notificationSubtitle: '通知结果',
    loadingNotifications: '正在加载通知尝试记录',
    noNotifications: '暂无通知尝试记录',
    noNotificationsDescription: '当前没有可展示的通知尝试明细；告警触发仍会按已配置通知渠道发送。',
    channel: '渠道',
    errorCode: '错误码',
    latency: '耗时',
    time: '时间',
    diagnostics: '诊断',
  },
  en: {
    documentTitle: 'Alert Center - DSA',
    title: 'Alert Center',
    description:
      'Manage price-change alerts for individual symbols, run one-time tests, and review trigger history and notification diagnostics from background evaluations.',
    monitoringTitle: 'Background monitoring',
    monitoringDescription:
      'While the Web server is running, enabled rules are monitored automatically and triggered alerts use the configured email. No separate scheduled process is needed. Turning off Event Monitor pauses monitoring; Test only evaluates a rule once and does not send email.',
    createdTitle: 'Rule created',
    createdMessage: 'Created alert rule "{name}"',
    close: 'Close',
    testResult: 'Test result',
    status: 'Status',
    triggered: 'Triggered',
    observedValue: 'Observed value',
    yes: 'Yes',
    no: 'No',
    batchSummary:
      'Evaluated {evaluated} · Triggered {triggered} · Degraded {degraded} · Skipped {skipped}',
    notificationTitle: 'Notification attempts',
    notificationSubtitle: 'Notification results',
    loadingNotifications: 'Loading notification attempts',
    noNotifications: 'No notification attempts',
    noNotificationsDescription:
      'No notification attempt details are available yet. Triggered alerts still use the configured notification channels.',
    channel: 'Channel',
    errorCode: 'Error code',
    latency: 'Latency',
    time: 'Time',
    diagnostics: 'Diagnostics',
  },
} as const;

export const ALERT_HISTORY_TEXT = {
  zh: {
    title: '触发历史',
    subtitle: '评估记录',
    loading: '正在加载触发历史',
    emptyTitle: '暂无触发历史',
    emptyDescription:
      '后台评估会记录 triggered、skipped、degraded 和 failed 状态；正常未触发不会写入历史。',
    status: '状态',
    phaseQuality: '阶段 / 质量',
    target: '目标',
    observedValue: '观察值',
    threshold: '阈值',
    dataSource: '数据源',
    dataTime: '数据时间',
    reason: '原因',
    quality: '质量：{quality}',
  },
  en: {
    title: 'Trigger history',
    subtitle: 'Evaluation records',
    loading: 'Loading trigger history',
    emptyTitle: 'No trigger history',
    emptyDescription:
      'Background evaluations record triggered, skipped, degraded and failed statuses. Normal non-triggering evaluations are not recorded.',
    status: 'Status',
    phaseQuality: 'Phase / quality',
    target: 'Target',
    observedValue: 'Observed value',
    threshold: 'Threshold',
    dataSource: 'Data source',
    dataTime: 'Data time',
    reason: 'Reason',
    quality: 'Quality: {quality}',
  },
} as const;

export const ALERT_TRIGGER_STATUS_LABELS: Record<UiLanguage, Record<string, string>> = {
  zh: { triggered: '已触发', skipped: '已跳过', degraded: '降级', failed: '失败' },
  en: { triggered: 'Triggered', skipped: 'Skipped', degraded: 'Degraded', failed: 'Failed' },
};

export const ALERT_NOTIFICATION_CHANNEL_LABELS: Record<UiLanguage, Record<string, string>> = {
  zh: {
    __cooldown__: '业务冷却',
    __cooldown_read_failed__: '冷却读取失败',
    __noise_suppressed__: '通知降噪',
    __no_channel__: '无可用渠道',
    __dispatch__: '通知调度',
    __context__: '会话渠道',
  },
  en: {
    __cooldown__: 'Alert cooldown',
    __cooldown_read_failed__: 'Cooldown read failed',
    __noise_suppressed__: 'Notification noise suppression',
    __no_channel__: 'No available channel',
    __dispatch__: 'Notification dispatch',
    __context__: 'Session channel',
  },
};

export const ALERT_NOTIFICATION_STATUS_LABELS = {
  zh: {
    success: '成功',
    cooldown_active: '冷却抑制',
    cooldown_read_failed: '冷却读取失败',
    noise_suppressed: '降噪抑制',
    no_channel: '无渠道',
    failed: '失败',
  },
  en: {
    success: 'Success',
    cooldown_active: 'Suppressed by cooldown',
    cooldown_read_failed: 'Cooldown read failed',
    noise_suppressed: 'Suppressed as noise',
    no_channel: 'No channel',
    failed: 'Failed',
  },
} as const;
