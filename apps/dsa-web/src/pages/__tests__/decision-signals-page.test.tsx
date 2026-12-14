import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { decisionSignalsApi } from '../../api/decision-signals';
import { systemConfigApi } from '../../api/system-config';
import { UiLanguageProvider } from '../../contexts/ui-language-context';
import type {
  DecisionSignalFeedbackItem,
  DecisionSignalItem,
  DecisionSignalListResponse,
  DecisionSignalOutcomeListResponse,
  DecisionSignalOutcomeStatsResponse,
} from '../../types/decision-signals';
import DecisionSignalsPage from '../decision-signals-page';

vi.mock('../../api/decision-signals', () => ({
  decisionSignalsApi: {
    list: vi.fn(),
    getOutcomeStats: vi.fn(),
    getSignalOutcomes: vi.fn(),
    getFeedback: vi.fn(),
    putFeedback: vi.fn(),
    updateStatus: vi.fn(),
  },
}));

vi.mock('../../api/system-config', () => ({
  systemConfigApi: { getWatchlist: vi.fn() },
}));

const signal: DecisionSignalItem = {
  id: 7,
  stockCode: '600519',
  stockName: '贵州茅台',
  market: 'cn',
  sourceType: 'analysis',
  sourceReportId: 3001,
  marketPhase: 'intraday',
  triggerSource: 'web',
  action: 'hold',
  actionLabel: null,
  confidence: 0.72,
  score: 82,
  horizon: '3d',
  entryLow: 1600,
  entryHigh: 1620,
  stopLoss: 1550,
  targetPrice: 1700,
  invalidation: '跌破 1550',
  watchConditions: '观察成交量',
  reason: '趋势保持',
  riskSummary: '放量下跌风险',
  catalystSummary: '业绩窗口',
  evidence: { technical: 'ma' },
  dataQualitySummary: { freshness: 'ok' },
  planQuality: 'complete',
  status: 'active',
  expiresAt: '2026-06-18T09:30:00',
  createdAt: '2026-06-17T09:30:00',
  updatedAt: '2026-06-17T09:30:00',
  metadata: { source: 'test' },
};

function makeSignal(overrides: Partial<DecisionSignalItem> = {}): DecisionSignalItem {
  return {
    ...signal,
    ...overrides,
  };
}

const formattedCreatedAt = new Intl.DateTimeFormat('zh-CN', {
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
}).format(new Date('2026-06-17T09:30:00Z'));

function listResponse(
  items: DecisionSignalItem[] = [signal],
  total = items.length,
): DecisionSignalListResponse {
  return {
    items,
    total,
    page: 1,
    pageSize: 20,
  };
}

const outcomeStats: DecisionSignalOutcomeStatsResponse = {
  engineVersion: 'decision-signal-v1',
  horizons: null,
  statuses: ['active', 'expired', 'invalidated', 'closed'],
  total: 3,
  completed: 2,
  unable: 1,
  hit: 1,
  miss: 1,
  neutral: 0,
  hitRatePct: 50,
  avgStockReturnPct: 2.5,
  unableReasons: { missing_anchor_price: 1 },
  breakdowns: {},
};

const outcomeList: DecisionSignalOutcomeListResponse = {
  items: [
    {
      id: 31,
      signalId: 7,
      horizon: '3d',
      engineVersion: 'decision-signal-v1',
      evalStatus: 'completed',
      outcome: 'hit',
      directionExpected: 'not_down',
      directionCorrect: true,
      anchorDate: '2024-01-02',
      evalWindowDays: 3,
      startPrice: 100,
      endClose: 105,
      stockReturnPct: 5,
      action: 'hold',
      market: 'cn',
      planQuality: 'complete',
      dataQualityLevel: 'good',
    },
  ],
  total: 1,
  page: 1,
  pageSize: 100,
};

const emptyFeedback: DecisionSignalFeedbackItem = {
  signalId: 7,
  feedbackValue: null,
  reasonCode: null,
  note: null,
  source: null,
};

function renderPage() {
  return render(
    <UiLanguageProvider>
      <DecisionSignalsPage />
    </UiLanguageProvider>,
  );
}

function deferredPromise<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

beforeEach(() => {
  window.localStorage.clear();
  window.localStorage.setItem('dsa.uiLanguage', 'zh');
  vi.clearAllMocks();
  vi.mocked(systemConfigApi.getWatchlist).mockResolvedValue(['600519', 'AAPL']);
  vi.mocked(decisionSignalsApi.list).mockResolvedValue(listResponse());
  vi.mocked(decisionSignalsApi.getOutcomeStats).mockResolvedValue(outcomeStats);
  vi.mocked(decisionSignalsApi.getSignalOutcomes).mockResolvedValue(outcomeList);
  vi.mocked(decisionSignalsApi.getFeedback).mockResolvedValue(emptyFeedback);
  vi.mocked(decisionSignalsApi.putFeedback).mockResolvedValue({
    ...emptyFeedback,
    feedbackValue: 'useful',
    source: 'web',
  });
  vi.mocked(decisionSignalsApi.updateStatus).mockResolvedValue({
    ...signal,
    status: 'invalidated',
  });
});

describe('DecisionSignalsPage', () => {
  it('explains automatic evaluation when there are no outcome records', async () => {
    vi.mocked(decisionSignalsApi.getOutcomeStats).mockResolvedValueOnce({
      ...outcomeStats,
      total: 0,
      completed: 0,
      unable: 0,
      hit: 0,
      miss: 0,
      hitRatePct: null,
      unableReasons: {},
    });
    renderPage();
    expect(await screen.findByText('暂无后验统计')).toBeInTheDocument();
    expect(screen.getByText(/每 6 小时自动评估/)).toBeInTheDocument();
    expect(screen.getByText(/观察类信号不判断涨跌/)).toBeInTheDocument();
    fireEvent.click(screen.getByText('如何判断？'));
    expect(screen.getByText(/不代表交易收益/)).toBeInTheDocument();
  });

  it('explains unscorable outcomes and includes neutral results', async () => {
    renderPage();
    expect(await screen.findByText('无法评分的原因')).toBeInTheDocument();
    expect(screen.getByText('缺少信号日期的收盘价: 1')).toBeInTheDocument();
    expect(screen.getByText('中性')).toBeInTheDocument();
    expect(screen.getByText(/缺少行情或后续交易日的数据会自动重试/)).toBeInTheDocument();
    expect(screen.getByText(/命中率 = 命中/)).toBeInTheDocument();
  });

  it('refreshes performance automatically while the page is visible', async () => {
    const interval = vi.spyOn(window, 'setInterval');
    const visibility = vi.spyOn(document, 'hidden', 'get').mockReturnValue(false);
    try {
      renderPage();
      await screen.findByText('贵州茅台');
      const callback = interval.mock.calls.filter((call) => call[1] === 60_000).at(-1)?.[0];
      expect(typeof callback).toBe('function');
      const before = vi.mocked(decisionSignalsApi.getOutcomeStats).mock.calls.length;
      await act(async () => {
        if (typeof callback === 'function') callback();
      });
      expect(decisionSignalsApi.getOutcomeStats).toHaveBeenCalledTimes(before + 1);
      expect(decisionSignalsApi.getOutcomeStats).toHaveBeenLastCalledWith({
        stockCodes: ['600519', 'AAPL'],
      });
    } finally {
      interval.mockRestore();
      visibility.mockRestore();
    }
  });

  it('scopes list and statistics to the first six watchlist stocks and resets filters', async () => {
    vi.mocked(systemConfigApi.getWatchlist).mockResolvedValueOnce([
      '600519',
      'AAPL',
      'MSFT',
      'TSLA',
      'NVDA',
      'GOOG',
      'AMZN',
    ]);
    renderPage();
    await screen.findByText('贵州茅台');
    const firstSix = ['600519', 'AAPL', 'MSFT', 'TSLA', 'NVDA', 'GOOG'];
    expect(decisionSignalsApi.list).toHaveBeenLastCalledWith(
      expect.objectContaining({ stockCodes: firstSix, status: 'active' }),
    );
    expect(decisionSignalsApi.getOutcomeStats).toHaveBeenLastCalledWith({ stockCodes: firstSix });
    expect(
      within(screen.getByLabelText('股票代码')).queryByRole('option', { name: 'AMZN' }),
    ).toBeNull();

    fireEvent.change(screen.getByLabelText('股票代码'), { target: { value: 'AAPL' } });
    await waitFor(() => {
      expect(decisionSignalsApi.list).toHaveBeenLastCalledWith(
        expect.objectContaining({ stockCodes: ['AAPL'] }),
      );
      expect(decisionSignalsApi.getOutcomeStats).toHaveBeenLastCalledWith({ stockCodes: ['AAPL'] });
    });
    fireEvent.change(screen.getByLabelText('状态'), { target: { value: 'closed' } });
    fireEvent.click(screen.getByRole('button', { name: '重置筛选' }));
    await waitFor(() => {
      expect(decisionSignalsApi.list).toHaveBeenLastCalledWith(
        expect.objectContaining({ stockCodes: firstSix, status: 'active', page: 1 }),
      );
    });
  });

  it('does not request unscoped data while the watchlist is loading, empty, or unavailable', async () => {
    const pending = deferredPromise<string[]>();
    vi.mocked(systemConfigApi.getWatchlist).mockReturnValueOnce(pending.promise);
    renderPage();
    expect(decisionSignalsApi.list).not.toHaveBeenCalled();
    expect(decisionSignalsApi.getOutcomeStats).not.toHaveBeenCalled();
    await act(async () => pending.resolve([]));
    expect(await screen.findByText('自选列表为空')).toBeInTheDocument();
    expect(decisionSignalsApi.list).not.toHaveBeenCalled();
    expect(decisionSignalsApi.getOutcomeStats).not.toHaveBeenCalled();

    vi.mocked(systemConfigApi.getWatchlist).mockRejectedValueOnce(new Error('watchlist failed'));
    fireEvent.click(screen.getByRole('button', { name: '刷新' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('watchlist failed');
    expect(decisionSignalsApi.list).not.toHaveBeenCalled();
    expect(decisionSignalsApi.getOutcomeStats).not.toHaveBeenCalled();
  });

  it('reloads the watchlist on refresh and ignores old scoped responses', async () => {
    const oldList = deferredPromise<DecisionSignalListResponse>();
    vi.mocked(decisionSignalsApi.list).mockReturnValueOnce(oldList.promise);
    vi.mocked(systemConfigApi.getWatchlist)
      .mockResolvedValueOnce(['600519'])
      .mockResolvedValueOnce(['AAPL']);
    renderPage();
    await waitFor(() => expect(decisionSignalsApi.list).toHaveBeenCalled());
    fireEvent.click(screen.getByRole('button', { name: '刷新' }));
    await waitFor(() =>
      expect(decisionSignalsApi.list).toHaveBeenLastCalledWith(
        expect.objectContaining({ stockCodes: ['AAPL'] }),
      ),
    );
    await act(async () => oldList.resolve(listResponse([makeSignal({ stockName: 'stale' })])));
    expect(screen.queryByText('stale')).not.toBeInTheDocument();
    expect(screen.queryByRole('option', { name: '600519' })).not.toBeInTheDocument();
  });

  it('clears a selected stock when it leaves the watchlist after refresh', async () => {
    vi.mocked(systemConfigApi.getWatchlist)
      .mockResolvedValueOnce(['600519', 'AAPL'])
      .mockResolvedValueOnce(['MSFT']);
    renderPage();
    await screen.findByText('贵州茅台');
    fireEvent.change(screen.getByLabelText('股票代码'), { target: { value: 'AAPL' } });
    await waitFor(() =>
      expect(decisionSignalsApi.list).toHaveBeenLastCalledWith(
        expect.objectContaining({ stockCodes: ['AAPL'] }),
      ),
    );
    fireEvent.click(screen.getByRole('button', { name: '刷新' }));
    await waitFor(() =>
      expect(decisionSignalsApi.list).toHaveBeenLastCalledWith(
        expect.objectContaining({ stockCodes: ['MSFT'] }),
      ),
    );
    expect(screen.getByLabelText('股票代码')).toHaveValue('');
    expect(screen.queryByRole('option', { name: 'AAPL' })).not.toBeInTheDocument();
  });

  it('hides previously loaded data when refreshing the watchlist fails', async () => {
    vi.mocked(systemConfigApi.getWatchlist)
      .mockResolvedValueOnce(['600519'])
      .mockRejectedValueOnce(new Error('watchlist failed'));
    renderPage();
    await screen.findByText('贵州茅台');
    fireEvent.click(screen.getByRole('button', { name: '刷新' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('watchlist failed');
    expect(screen.queryByText('贵州茅台')).not.toBeInTheDocument();
    expect(screen.queryByText('信号表现统计')).not.toBeInTheDocument();
    expect(decisionSignalsApi.list).toHaveBeenCalledTimes(1);
    expect(decisionSignalsApi.getOutcomeStats).toHaveBeenCalledTimes(1);
  });

  it('uses the Home page content width', async () => {
    renderPage();

    await screen.findByRole('heading', { name: 'AI 建议' });
    expect(screen.getByRole('main')).toHaveClass('max-w-6xl');
  });

  it('loads active signals by default', async () => {
    renderPage();

    expect(await screen.findByRole('heading', { name: 'AI 建议' })).toBeInTheDocument();
    expect(screen.queryByLabelText('最新股票代码')).not.toBeInTheDocument();
    await waitFor(() => {
      expect(decisionSignalsApi.list).toHaveBeenCalledWith(
        expect.objectContaining({
          status: 'active',
          page: 1,
          pageSize: 20,
        }),
      );
    });
    expect(screen.getByText('贵州茅台')).toBeInTheDocument();
    expect(await screen.findByText('信号表现统计')).toBeInTheDocument();
    expect(screen.getByText('50%')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '查看 贵州茅台 AI 建议详情' })).toBeInTheDocument();
    expect(screen.getByText('贵州茅台').closest('button')).toBeNull();
    expect(screen.getByText('放量下跌风险')).toBeInTheDocument();
    expect(screen.getByText(formattedCreatedAt)).toBeInTheDocument();
  });

  it('renders decision signal enum filter labels in Chinese', async () => {
    renderPage();
    await screen.findByText('贵州茅台');
    fireEvent.click(screen.getByText('更多筛选条件'));

    expect(within(screen.getByLabelText('市场')).getByRole('option', { name: 'A 股' })).toHaveValue(
      'cn',
    );
    expect(within(screen.getByLabelText('市场')).getByRole('option', { name: '美股' })).toHaveValue(
      'us',
    );
    expect(
      within(screen.getByLabelText('阶段')).getByRole('option', { name: '午间休市' }),
    ).toHaveValue('lunch_break');
    expect(
      within(screen.getByLabelText('阶段')).getByRole('option', { name: '集合竞价' }),
    ).toHaveValue('closing_auction');
    expect(
      within(screen.getByLabelText('来源')).getByRole('option', { name: '大盘复盘' }),
    ).toHaveValue('market_review');
  });

  it('renders decision signal filters and card value labels in English', async () => {
    window.localStorage.setItem('dsa.uiLanguage', 'en');
    vi.mocked(decisionSignalsApi.list).mockResolvedValueOnce(
      listResponse([
        makeSignal({
          market: 'us',
          marketPhase: 'closing_auction',
          horizon: '10d',
          planQuality: 'partial',
        }),
      ]),
    );

    renderPage();

    expect(await screen.findByRole('heading', { name: 'AI signals' })).toBeInTheDocument();
    await screen.findByText('贵州茅台');
    fireEvent.click(screen.getByText('More filters'));
    expect(
      within(screen.getByLabelText('Market')).getByRole('option', { name: 'A-shares' }),
    ).toHaveValue('cn');
    expect(within(screen.getByLabelText('Market')).getByRole('option', { name: 'US' })).toHaveValue(
      'us',
    );
    expect(
      within(screen.getByLabelText('Phase')).getByRole('option', { name: 'Closing auction' }),
    ).toHaveValue('closing_auction');
    expect(
      within(screen.getByLabelText('Source')).getByRole('option', { name: 'Market review' }),
    ).toHaveValue('market_review');
    expect(screen.getAllByText('US').length).toBeGreaterThan(1);
    // Horizon is rendered as a boxed metric (separate label/value elements), unlike the inline "key: value" spans below.
    expect(screen.getByText('Horizon')).toBeInTheDocument();
    expect(screen.getByText('10 days')).toBeInTheDocument();
    expect(screen.getByText('Plan quality: Partial')).toBeInTheDocument();
    expect(screen.getByText('Phase: Closing auction')).toBeInTheDocument();
    expect(screen.queryByText('10d')).not.toBeInTheDocument();
    expect(screen.queryByText('closing_auction')).not.toBeInTheDocument();
  });

  it('applies dropdown filters immediately without a filter button', async () => {
    renderPage();
    await screen.findByText('贵州茅台');

    expect(screen.queryByRole('button', { name: '筛选' })).not.toBeInTheDocument();

    fireEvent.click(screen.getByText('更多筛选条件'));
    fireEvent.change(screen.getByLabelText('股票代码'), { target: { value: '600519' } });
    fireEvent.change(screen.getByLabelText('市场'), { target: { value: 'cn' } });
    fireEvent.change(screen.getByLabelText('动作'), { target: { value: 'hold' } });
    fireEvent.change(screen.getByLabelText('阶段'), { target: { value: 'intraday' } });
    fireEvent.change(screen.getByLabelText('来源'), { target: { value: 'analysis' } });
    fireEvent.change(screen.getByLabelText('状态'), { target: { value: 'closed' } });

    await waitFor(() => {
      expect(decisionSignalsApi.list).toHaveBeenLastCalledWith(
        expect.objectContaining({
          market: 'cn',
          stockCodes: ['600519'],
          action: 'hold',
          marketPhase: 'intraday',
          sourceType: 'analysis',
          status: 'closed',
          page: 1,
          pageSize: 20,
        }),
      );
    });
  });

  it('renders empty and error states', async () => {
    vi.mocked(decisionSignalsApi.list).mockResolvedValueOnce(listResponse([], 0));

    renderPage();

    expect(await screen.findByText('暂无决策信号')).toBeInTheDocument();
    vi.mocked(decisionSignalsApi.list).mockRejectedValueOnce(new Error('boom'));
    fireEvent.click(screen.getByRole('button', { name: '刷新' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('boom');
  });

  it('clears stale list data and closes a list drawer when refresh fails', async () => {
    vi.mocked(decisionSignalsApi.list)
      .mockResolvedValueOnce(listResponse())
      .mockRejectedValueOnce(new Error('filter failed'));
    renderPage();

    fireEvent.click(await screen.findByRole('button', { name: '查看 贵州茅台 AI 建议详情' }));
    expect(await screen.findByRole('dialog')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('股票代码'), { target: { value: 'AAPL' } });

    expect(await screen.findByRole('alert')).toHaveTextContent('filter failed');
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(
      screen.queryByRole('button', { name: '查看 贵州茅台 AI 建议详情' }),
    ).not.toBeInTheDocument();
    expect(screen.getByText('共 0 条信号')).toBeInTheDocument();
  });

  it('opens details and confirms terminal status updates', async () => {
    vi.mocked(decisionSignalsApi.list)
      .mockResolvedValueOnce(listResponse())
      .mockResolvedValueOnce(listResponse([], 0));
    renderPage();

    fireEvent.click(await screen.findByRole('button', { name: '查看 贵州茅台 AI 建议详情' }));
    const dialog = await screen.findByRole('dialog');
    expect(screen.getAllByText('贵州茅台')).toHaveLength(2);
    expect(within(dialog).getByText('趋势保持')).toBeInTheDocument();
    expect(within(dialog).getByText('#3001')).toBeInTheDocument();
    expect(await within(dialog).findByText('命中')).toBeInTheDocument();
    expect(within(dialog).getByText('暂无反馈')).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole('button', { name: '标记失效' }));
    expect(await screen.findByRole('heading', { name: '更新信号状态' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '确定' }));

    await waitFor(() => {
      expect(decisionSignalsApi.updateStatus).toHaveBeenCalledWith(7, { status: 'invalidated' });
    });
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(screen.getByText('共 0 条信号')).toBeInTheDocument();
    expect(screen.getByText('暂无决策信号')).toBeInTheDocument();
  });

  it('reloads the current stock after an in-flight status update completes', async () => {
    const update = deferredPromise<DecisionSignalItem>();
    vi.mocked(decisionSignalsApi.updateStatus).mockReturnValueOnce(update.promise);
    renderPage();
    fireEvent.click(await screen.findByRole('button', { name: '查看 贵州茅台 AI 建议详情' }));
    fireEvent.click(
      within(await screen.findByRole('dialog')).getByRole('button', { name: '标记失效' }),
    );
    fireEvent.click(screen.getByRole('button', { name: '确定' }));
    fireEvent.change(screen.getByLabelText('股票代码'), { target: { value: 'AAPL' } });
    await waitFor(() =>
      expect(decisionSignalsApi.list).toHaveBeenLastCalledWith(
        expect.objectContaining({ stockCodes: ['AAPL'] }),
      ),
    );
    const callsBeforeUpdate = vi.mocked(decisionSignalsApi.list).mock.calls.length;
    await act(async () => update.resolve({ ...signal, status: 'invalidated' }));
    await waitFor(() => {
      expect(vi.mocked(decisionSignalsApi.list).mock.calls.length).toBeGreaterThan(
        callsBeforeUpdate,
      );
      expect(decisionSignalsApi.list).toHaveBeenLastCalledWith(
        expect.objectContaining({ stockCodes: ['AAPL'] }),
      );
    });
  });

  it('submits useful feedback from the details drawer', async () => {
    renderPage();

    fireEvent.click(await screen.findByRole('button', { name: '查看 贵州茅台 AI 建议详情' }));
    const dialog = await screen.findByRole('dialog');
    fireEvent.click(await within(dialog).findByRole('button', { name: '有用' }));

    await waitFor(() => {
      expect(decisionSignalsApi.putFeedback).toHaveBeenCalledWith(7, {
        feedbackValue: 'useful',
        source: 'web',
      });
    });
    await waitFor(() => {
      expect(within(dialog).getAllByText('有用').length).toBeGreaterThan(1);
    });
  });

  it('ignores stale feedback submit responses after selecting another signal', async () => {
    const feedbackSave = deferredPromise<DecisionSignalFeedbackItem>();
    const nextSignal = makeSignal({
      id: 8,
      stockCode: 'AAPL',
      stockName: 'Apple',
      market: 'us',
      reason: 'Second signal reason',
    });
    vi.mocked(decisionSignalsApi.list).mockResolvedValueOnce(listResponse([signal, nextSignal], 2));
    vi.mocked(decisionSignalsApi.getFeedback).mockImplementation(async (signalId: number) => ({
      ...emptyFeedback,
      signalId,
    }));
    vi.mocked(decisionSignalsApi.putFeedback).mockReturnValueOnce(feedbackSave.promise);
    renderPage();

    fireEvent.click(await screen.findByRole('button', { name: '查看 贵州茅台 AI 建议详情' }));
    let dialog = await screen.findByRole('dialog');
    fireEvent.click(await within(dialog).findByRole('button', { name: '有用' }));
    fireEvent.click(screen.getByRole('button', { name: '查看 Apple AI 建议详情' }));
    dialog = await screen.findByRole('dialog');
    expect(await within(dialog).findByText('Second signal reason')).toBeInTheDocument();

    await act(async () => {
      feedbackSave.resolve({
        ...emptyFeedback,
        feedbackValue: 'useful',
        source: 'web',
      });
      await feedbackSave.promise;
    });

    await waitFor(() => {
      expect(within(dialog).getByText('暂无反馈')).toBeInTheDocument();
      expect(within(dialog).getAllByText('有用')).toHaveLength(1);
    });
  });

  it('closes a list-sourced drawer when filters remove the selected signal', async () => {
    vi.mocked(decisionSignalsApi.list)
      .mockResolvedValueOnce(listResponse())
      .mockResolvedValueOnce(listResponse([], 0));
    renderPage();

    fireEvent.click(await screen.findByRole('button', { name: '查看 贵州茅台 AI 建议详情' }));
    expect(await screen.findByRole('dialog')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('股票代码'), { target: { value: 'AAPL' } });

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(screen.getByText('暂无决策信号')).toBeInTheDocument();
  });

  it('ignores duplicate status confirmation clicks and disables confirmation controls', async () => {
    const statusUpdate = deferredPromise<DecisionSignalItem>();
    vi.mocked(decisionSignalsApi.updateStatus).mockReturnValueOnce(statusUpdate.promise);
    renderPage();

    fireEvent.click(await screen.findByRole('button', { name: '查看 贵州茅台 AI 建议详情' }));
    const dialog = await screen.findByRole('dialog');
    fireEvent.click(within(dialog).getByRole('button', { name: '标记失效' }));
    const confirmButton = await screen.findByRole('button', { name: '确定' });

    fireEvent.click(confirmButton);
    fireEvent.click(confirmButton);

    expect(decisionSignalsApi.updateStatus).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(confirmButton).toBeDisabled());

    await act(async () => {
      statusUpdate.resolve({ ...signal, status: 'invalidated' });
      await statusUpdate.promise;
    });
  });

  it('clamps to a valid page after status update removes the only item on the last page', async () => {
    const pageTwoSignal = makeSignal({
      id: 8,
      stockCode: 'AAPL',
      stockName: 'Apple',
      market: 'us',
    });
    vi.mocked(decisionSignalsApi.list)
      .mockResolvedValueOnce(listResponse([signal], 21))
      .mockResolvedValueOnce(listResponse([pageTwoSignal], 21))
      .mockResolvedValueOnce(listResponse([], 20))
      .mockResolvedValueOnce(listResponse([signal], 20));
    vi.mocked(decisionSignalsApi.updateStatus).mockResolvedValueOnce({
      ...pageTwoSignal,
      status: 'invalidated',
    });
    renderPage();

    await screen.findByText('贵州茅台');
    fireEvent.click(screen.getByRole('button', { name: '2' }));
    fireEvent.click(await screen.findByRole('button', { name: '查看 Apple AI 建议详情' }));
    const dialog = await screen.findByRole('dialog');
    fireEvent.click(within(dialog).getByRole('button', { name: '标记失效' }));
    fireEvent.click(await screen.findByRole('button', { name: '确定' }));

    await waitFor(() => {
      expect(decisionSignalsApi.list).toHaveBeenLastCalledWith(
        expect.objectContaining({
          page: 1,
          pageSize: 20,
        }),
      );
    });
    expect(screen.getByText('共 20 条信号')).toBeInTheDocument();
    expect(screen.queryByText('暂无决策信号')).not.toBeInTheDocument();
  });

  it('closes the status confirmation dialog and shows an error when status update fails', async () => {
    vi.mocked(decisionSignalsApi.updateStatus).mockRejectedValueOnce(
      new Error('status update failed'),
    );
    renderPage();

    fireEvent.click(await screen.findByRole('button', { name: '查看 贵州茅台 AI 建议详情' }));
    const dialog = await screen.findByRole('dialog');
    fireEvent.click(within(dialog).getByRole('button', { name: '标记失效' }));
    expect(await screen.findByRole('heading', { name: '更新信号状态' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '确定' }));

    const errorMessage = await screen.findByText('status update failed');
    expect(errorMessage.closest('[role="alert"]')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole('heading', { name: '更新信号状态' })).not.toBeInTheDocument();
    });
    expect(within(dialog).getByText('有效')).toBeInTheDocument();
  });

  it.each([
    ['关闭信号', 'closed'],
    ['归档', 'archived'],
  ] as const)('confirms %s without exposing active recovery', async (buttonName, status) => {
    vi.mocked(decisionSignalsApi.updateStatus).mockResolvedValueOnce({ ...signal, status });
    renderPage();

    fireEvent.click(await screen.findByRole('button', { name: '查看 贵州茅台 AI 建议详情' }));
    const dialog = await screen.findByRole('dialog');

    expect(within(dialog).getByRole('button', { name: '关闭信号' })).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: '标记失效' })).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: '归档' })).toBeInTheDocument();
    expect(within(dialog).queryByRole('button', { name: '有效' })).not.toBeInTheDocument();
    expect(within(dialog).queryByRole('button', { name: '已过期' })).not.toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole('button', { name: buttonName }));
    fireEvent.click(await screen.findByRole('button', { name: '确定' }));

    await waitFor(() => {
      expect(decisionSignalsApi.updateStatus).toHaveBeenCalledWith(7, { status });
    });
  });
});
