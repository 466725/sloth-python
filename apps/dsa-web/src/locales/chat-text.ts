import type { SkillInfo } from '../api/agent';
import type { UiLanguage } from '../i18n/ui-text';

const zh = {
  documentTitle: '问股 - DSA',
  title: '问股',
  description: '向 AI 询问个股分析，获取基于技能视角的交易建议与实时决策报告。',
  history: '历史对话',
  loadingSessions: '加载对话中...',
  noSessions: '暂无历史对话',
  noSessionsHint: '开始提问后，这里会保留会话记录。',
  switchSession: '切换到对话 {title}',
  deleteSession: '删除对话 {title}',
  messageCount: '{count} 条对话',
  deleteTitle: '删除对话',
  deleteMessage: '删除后，该对话将不可恢复，确认删除吗？',
  delete: '删除',
  cancel: '取消',
  exportSession: '导出会话',
  exportSessionHint: '导出会话为 Markdown 文件',
  sendHint: '发送到已配置的通知机器人/邮箱',
  send: '发送',
  sending: '发送中...',
  sent: '已发送到通知渠道',
  sendSuccess: '发送成功',
  sendFailed: '发送失败',
  start: '开始问股',
  startHint: '选择股票和策略，AI 将调用实时数据工具为您生成决策报告。',
  strategy: '策略',
  general: '通用',
  strategiesLoading: '正在加载策略...',
  strategiesLoadFailed: '无法加载策略，请重试后再发送。',
  strategiesEmpty: '没有可用策略，请重试后再发送。',
  retryStrategies: '重试',
  stocks: '股票',
  stocksLoading: '正在加载股票...',
  stocksLoadFailed: '无法加载股票，请重试后再发送。',
  stocksEmpty: 'STOCK_LIST 中没有股票，请先配置股票列表。',
  quickStockQuestion: '使用{strategy}分析 {stock}',
  generatedPrompt: '使用策略 {strategy} 分析股票 {stock}',
  skillLabel: '技能 {skills}',
  expandStrategies: '展开策略选择',
  collapseStrategies: '收起策略选择',
  copy: '复制',
  copied: '已复制',
  aiModel: 'AI 模型',
  temperature: '温度',
  providerDefault: '未记录或服务商默认',
  exportMessage: '导出此条消息为 Markdown',
  export: '导出',
  userMessage: '# 用户消息',
  aiReply: '# AI 回复',
  connecting: '正在连接...',
  thinking: 'AI 正在思考...',
  generating: '正在生成最终分析...',
  generatingAnalysis: '生成分析',
  processing: '处理中...',
  toolDone: '{tool} 完成',
  thinkingProcess: '思考过程',
  toolSummary: '{count} 个工具调用 · {duration}s',
  thinkingStep: '第 {step} 步：思考',
  latestMessage: '查看最新消息',
  newMessages: '有新消息',
  loadingFollowUp: '追问上下文加载中',
  loadingFollowUpHint: '正在加载历史分析上下文；现在可直接发送追问。',
  promptLabel: '自动生成的分析提示',
  placeholder: '选择股票和策略后自动生成分析提示。',
  sessionHeading: '# 问股会话',
  generatedAt: '生成时间',
  userHeading: '## 用户',
  sessionFilename: '问股会话',
};

const en: Record<keyof typeof zh, string> = {
  documentTitle: 'Ask - DSA',
  title: 'Ask',
  description:
    'Ask AI about individual stocks for strategy-based trading insights and real-time decision reports.',
  history: 'History',
  loadingSessions: 'Loading conversations...',
  noSessions: 'No conversation history',
  noSessionsHint: 'Your conversations will appear here after you start asking questions.',
  switchSession: 'Switch to conversation {title}',
  deleteSession: 'Delete conversation {title}',
  messageCount: '{count} messages',
  deleteTitle: 'Delete conversation',
  deleteMessage: 'This conversation cannot be recovered after deletion. Delete it?',
  delete: 'Delete',
  cancel: 'Cancel',
  exportSession: 'Export conversation',
  exportSessionHint: 'Export conversation as Markdown',
  sendHint: 'Send to configured notification bots/email',
  send: 'Send',
  sending: 'Sending...',
  sent: 'Sent to notification channels',
  sendSuccess: 'Sent successfully',
  sendFailed: 'Send failed',
  start: 'Start asking',
  startHint:
    'Select a stock and strategy and AI will use real-time data tools to generate a decision report.',
  strategy: 'Strategies',
  general: 'General',
  strategiesLoading: 'Loading strategies...',
  strategiesLoadFailed: 'Unable to load strategies. Retry before sending.',
  strategiesEmpty: 'No strategies are available. Retry before sending.',
  retryStrategies: 'Retry',
  stocks: 'Stocks',
  stocksLoading: 'Loading stocks...',
  stocksLoadFailed: 'Unable to load stocks. Retry before sending.',
  stocksEmpty: 'No stocks in STOCK_LIST. Configure the stock list before sending.',
  quickStockQuestion: 'Analyze {stock} using {strategy}',
  generatedPrompt: 'Use strategy {strategy} to analyze stock {stock}',
  skillLabel: 'Skills {skills}',
  expandStrategies: 'Expand strategy selection',
  collapseStrategies: 'Collapse strategy selection',
  copy: 'Copy',
  copied: 'Copied!',
  aiModel: 'AI model',
  temperature: 'Temperature',
  providerDefault: 'Not recorded or provider default',
  exportMessage: 'Export this message as Markdown',
  export: 'Export',
  userMessage: '# User message',
  aiReply: '# AI reply',
  connecting: 'Connecting...',
  thinking: 'AI is thinking...',
  generating: 'Generating final analysis...',
  generatingAnalysis: 'Generate analysis',
  processing: 'Processing...',
  toolDone: '{tool} complete',
  thinkingProcess: 'Thinking process',
  toolSummary: '{count} tool calls · {duration}s',
  thinkingStep: 'Step {step}: thinking',
  latestMessage: 'View latest message',
  newMessages: 'New messages',
  loadingFollowUp: 'Loading follow-up context',
  loadingFollowUpHint: 'Loading historical analysis context. You can send your follow-up now.',
  promptLabel: 'Generated analysis prompt',
  placeholder: 'Select a stock and strategy to generate an analysis prompt.',
  sessionHeading: '# Ask conversation',
  generatedAt: 'Generated at',
  userHeading: '## User',
  sessionFilename: 'ask-conversation',
};

export const CHAT_TEXT = { zh, en };

export const CHAT_QUICK_QUESTIONS = {
  zh: [
    { label: '用放量突破分析茅台', skill: 'volume_breakout' },
    { label: '波浪理论看宁德时代', skill: 'wave_theory' },
    { label: '分析比亚迪趋势', skill: 'bull_trend' },
    { label: '箱体震荡技能看中芯国际', skill: 'box_oscillation' },
    { label: '分析腾讯 hk00700', skill: 'bull_trend' },
    { label: '用均线金叉分析东方财富', skill: 'ma_golden_cross' },
  ],
  en: [
    { label: 'Analyze Moutai for a volume breakout', skill: 'volume_breakout' },
    { label: 'Analyze CATL with Elliott wave theory', skill: 'wave_theory' },
    { label: 'Analyze the BYD trend', skill: 'bull_trend' },
    { label: 'Analyze SMIC with box range trading', skill: 'box_oscillation' },
    { label: 'Analyze Tencent hk00700', skill: 'bull_trend' },
    { label: 'Analyze East Money for a moving average golden cross', skill: 'ma_golden_cross' },
  ],
};

const EN_SKILLS: Record<string, { name: string; description: string; zhName: string }> = {
  bull_trend: {
    name: 'Bullish trend',
    zhName: '默认多头趋势',
    description:
      'The default stock analysis strategy identifies bullish alignment, trend continuation and pullback entry opportunities.',
  },
  ma_golden_cross: {
    name: 'Moving average golden cross',
    zhName: '均线金叉',
    description:
      'Detect moving average golden crosses confirmed by volume for trend reversal or continuation.',
  },
  shrink_pullback: {
    name: 'Low-volume pullback',
    zhName: '缩量回踩',
    description:
      'Detect low-volume pullbacks to moving average support for trend continuation entries.',
  },
  volume_breakout: {
    name: 'Volume breakout',
    zhName: '放量突破',
    description: 'Detect high-volume breakouts near known resistance levels.',
  },
  box_oscillation: {
    name: 'Box range trading',
    zhName: '箱体震荡',
    description:
      'Identify price ranges to buy near the bottom and reduce positions near the top in sideways markets.',
  },
  growth_quality: {
    name: 'Growth quality',
    zhName: '成长质量',
    description:
      'Assess revenue and profit growth, ROE, cash flow and industry potential to identify quality growth and slowdown risks.',
  },
  wave_theory: {
    name: 'Elliott wave theory',
    zhName: '波浪理论',
    description:
      'Use impulse and corrective wave structures to assess the current wave and potential price targets.',
  },
  dragon_head: {
    name: 'Sector leader',
    zhName: '龙头策略',
    description:
      'Identify leading stocks during sector rotation, sector launches and industry catalysts.',
  },
};

export function getChatSkillText(
  skill: SkillInfo,
  language: UiLanguage,
): Pick<SkillInfo, 'name' | 'description'> {
  if (language === 'zh' || !Object.hasOwn(EN_SKILLS, skill.id)) return skill;
  return EN_SKILLS[skill.id];
}

export function getChatSkillName(nameOrId: string, language: UiLanguage): string {
  if (language === 'zh') return nameOrId;
  if (Object.hasOwn(EN_SKILLS, nameOrId)) return EN_SKILLS[nameOrId].name;
  if (nameOrId === '通用') return en.general;
  return Object.values(EN_SKILLS).find((skill) => skill.zhName === nameOrId)?.name ?? nameOrId;
}
