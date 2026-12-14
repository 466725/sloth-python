import type React from 'react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Activity, BarChart3, RefreshCw } from 'lucide-react';
import { decisionSignalsApi } from '../api/decision-signals';
import { systemConfigApi } from '../api/system-config';
import { getParsedApiError, type ParsedApiError } from '../api/error';
import {
  ApiErrorAlert,
  AppPage,
  Card,
  ConfirmDialog,
  Drawer,
  EmptyState,
  InlineAlert,
  PageHeader,
  Pagination,
} from '../components/common';
import {
  DecisionSignalCard,
  DecisionSignalDetails,
} from '../components/decision-signals/decision-signal-display';
import { useUiLanguage } from '../contexts/ui-language-context';
import type { UiTextKey } from '../i18n/ui-text';
import type { DecisionAction, MarketPhaseValue } from '../types/analysis';
import type {
  DecisionSignalItem,
  DecisionSignalFeedbackItem,
  DecisionSignalFeedbackValue,
  DecisionSignalListParams,
  DecisionSignalMarket,
  DecisionSignalOutcomeItem,
  DecisionSignalOutcomeStatsResponse,
  DecisionSignalSourceType,
  DecisionSignalStatus,
} from '../types/decision-signals';
import { cn } from '../utils/cn';
import { buildDecisionActionLabelMap } from '../utils/decision-action';
import {
  getDecisionSignalMarketLabel,
  getDecisionSignalMarketPhaseLabel,
  getDecisionSignalSourceTypeLabel,
  getOutcomeUnableReasonLabel,
} from '../utils/decision-signal-labels';

const PAGE_SIZE = 20;
const WATCHLIST_LIMIT = 6;

type ListFilters = {
  market: '' | DecisionSignalMarket;
  stockCode: string;
  action: '' | DecisionAction;
  marketPhase: '' | MarketPhaseValue;
  sourceType: '' | DecisionSignalSourceType;
  status: '' | DecisionSignalStatus;
};

const DEFAULT_FILTERS: ListFilters = {
  market: '',
  stockCode: '',
  action: '',
  marketPhase: '',
  sourceType: '',
  status: 'active',
};

type PendingStatusChange = {
  item: DecisionSignalItem;
  status: Extract<DecisionSignalStatus, 'closed' | 'invalidated' | 'archived'>;
  message: string;
};

type SelectedSignal = { item: DecisionSignalItem };

const MARKET_OPTIONS: DecisionSignalMarket[] = ['cn', 'us'];
const ACTION_OPTIONS: DecisionAction[] = [
  'buy',
  'add',
  'hold',
  'reduce',
  'sell',
  'watch',
  'avoid',
  'alert',
];
const PHASE_OPTIONS: MarketPhaseValue[] = [
  'premarket',
  'intraday',
  'lunch_break',
  'closing_auction',
  'postmarket',
  'non_trading',
  'unknown',
];
const SOURCE_OPTIONS: DecisionSignalSourceType[] = [
  'analysis',
  'agent',
  'alert',
  'market_review',
  'manual',
];
const STATUS_OPTIONS: DecisionSignalStatus[] = [
  'active',
  'expired',
  'invalidated',
  'closed',
  'archived',
];

const STATUS_ACTIONS: Array<PendingStatusChange['status']> = ['closed', 'invalidated', 'archived'];

const STATUS_LABEL_KEYS: Record<DecisionSignalStatus, UiTextKey> = {
  active: 'decisionSignals.active',
  expired: 'decisionSignals.expired',
  invalidated: 'decisionSignals.invalidated',
  closed: 'decisionSignals.closed',
  archived: 'decisionSignals.archived',
};

const STATUS_ACTION_LABEL_KEYS: Record<PendingStatusChange['status'], UiTextKey> = {
  closed: 'decisionSignals.close',
  invalidated: 'decisionSignals.invalidate',
  archived: 'decisionSignals.archive',
};

const STATUS_ACTION_CONFIRM_KEYS: Record<PendingStatusChange['status'], UiTextKey> = {
  closed: 'decisionSignals.closeConfirm',
  invalidated: 'decisionSignals.invalidateConfirm',
  archived: 'decisionSignals.archiveConfirm',
};

function toListParams(
  filters: ListFilters,
  page: number,
  stockCodes: string[],
): DecisionSignalListParams {
  return {
    market: filters.market || undefined,
    stockCodes,
    action: filters.action || undefined,
    marketPhase: filters.marketPhase || undefined,
    sourceType: filters.sourceType || undefined,
    status: filters.status || undefined,
    page,
    pageSize: PAGE_SIZE,
  };
}

function formatStatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '-';
  return Number(value)
    .toFixed(2)
    .replace(/\.?0+$/, '');
}

function formatStatPercent(value: number | null | undefined): string {
  const formatted = formatStatNumber(value);
  return formatted === '-' ? formatted : `${formatted}%`;
}

const DecisionSignalsPage: React.FC = () => {
  const { t } = useUiLanguage();
  const actionLabels = useMemo(() => buildDecisionActionLabelMap(t), [t]);
  const [filters, setFilters] = useState<ListFilters>(DEFAULT_FILTERS);
  const [watchlist, setWatchlist] = useState<string[] | null>(null);
  const [watchlistLoading, setWatchlistLoading] = useState(true);
  const [watchlistError, setWatchlistError] = useState<ParsedApiError | null>(null);
  const [dataRevision, setDataRevision] = useState(0);
  const [page, setPage] = useState(1);
  const [items, setItems] = useState<DecisionSignalItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ParsedApiError | null>(null);
  const [selected, setSelected] = useState<SelectedSignal | null>(null);
  const [pendingStatus, setPendingStatus] = useState<PendingStatusChange | null>(null);
  const [statusUpdating, setStatusUpdating] = useState(false);
  const [outcomeStats, setOutcomeStats] = useState<DecisionSignalOutcomeStatsResponse | null>(null);
  const [statsLoading, setStatsLoading] = useState(true);
  const [statsError, setStatsError] = useState<ParsedApiError | null>(null);
  const [selectedOutcomes, setSelectedOutcomes] = useState<DecisionSignalOutcomeItem[]>([]);
  const [selectedOutcomesLoading, setSelectedOutcomesLoading] = useState(false);
  const [selectedOutcomesError, setSelectedOutcomesError] = useState<ParsedApiError | null>(null);
  const [selectedFeedback, setSelectedFeedback] = useState<DecisionSignalFeedbackItem | null>(null);
  const [selectedFeedbackLoading, setSelectedFeedbackLoading] = useState(false);
  const [selectedFeedbackError, setSelectedFeedbackError] = useState<ParsedApiError | null>(null);
  const [feedbackSaving, setFeedbackSaving] = useState(false);
  const requestIdRef = useRef(0);
  const statsRequestIdRef = useRef(0);
  const detailRequestIdRef = useRef(0);
  const selectedSignalIdRef = useRef<number | null>(null);
  const statusUpdateInFlightRef = useRef(false);
  const filterRevisionRef = useRef(0);
  const watchlistRequestIdRef = useRef(0);
  const watchlistRef = useRef<string[] | null>(null);
  const scopedCodes = useMemo(
    () =>
      watchlist && filters.stockCode && watchlist.includes(filters.stockCode)
        ? [filters.stockCode]
        : watchlist,
    [watchlist, filters.stockCode],
  );

  useEffect(() => {
    document.title = t('decisionSignals.pageTitle');
  }, [t]);

  const loadWatchlist = useCallback(async () => {
    const requestId = ++watchlistRequestIdRef.current;
    filterRevisionRef.current += 1;
    requestIdRef.current += 1;
    statsRequestIdRef.current += 1;
    watchlistRef.current = null;
    setWatchlist(null);
    setWatchlistLoading(true);
    setWatchlistError(null);
    setLoading(true);
    setStatsLoading(true);
    setItems([]);
    setTotal(0);
    setOutcomeStats(null);
    setError(null);
    setStatsError(null);
    setSelected(null);
    setPendingStatus(null);
    setPage(1);
    try {
      const codes = Array.from(
        new Set((await systemConfigApi.getWatchlist()).slice(0, WATCHLIST_LIMIT)),
      );
      if (watchlistRequestIdRef.current !== requestId) return;
      watchlistRef.current = codes;
      setFilters((current) =>
        current.stockCode && !codes.includes(current.stockCode)
          ? { ...current, stockCode: '' }
          : current,
      );
      setWatchlist(codes);
    } catch (err) {
      if (watchlistRequestIdRef.current !== requestId) return;
      setWatchlistError(getParsedApiError(err));
    } finally {
      if (watchlistRequestIdRef.current === requestId) setWatchlistLoading(false);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadWatchlist();
    return () => {
      watchlistRequestIdRef.current += 1;
      watchlistRef.current = null;
    };
  }, [loadWatchlist]);

  const loadSignalsForPage = useCallback(
    async (nextPage: number) => {
      if (!watchlist || watchlistRef.current !== watchlist || !scopedCodes?.length) return;
      const requestId = requestIdRef.current + 1;
      requestIdRef.current = requestId;
      setLoading(true);
      try {
        const response = await decisionSignalsApi.list(
          toListParams(filters, nextPage, scopedCodes),
        );
        if (requestIdRef.current !== requestId) return;
        const lastPage = Math.max(1, Math.ceil(response.total / PAGE_SIZE));
        if (response.total > 0 && nextPage > lastPage) {
          setPage(lastPage);
          return;
        }
        setItems(response.items);
        setTotal(response.total);
        setError(null);
        setSelected((current) => {
          if (!current) return current;
          const refreshed = response.items.find((item) => item.id === current.item.id);
          return refreshed ? { item: refreshed } : null;
        });
      } catch (err) {
        if (requestIdRef.current !== requestId) return;
        setError(getParsedApiError(err));
        setItems([]);
        setTotal(0);
        setSelected(null);
      } finally {
        if (requestIdRef.current === requestId) {
          setLoading(false);
        }
      }
    },
    [filters, scopedCodes, watchlist],
  );

  const loadSignals = useCallback(async () => {
    await loadSignalsForPage(page);
  }, [loadSignalsForPage, page]);

  const loadOutcomeStats = useCallback(
    async (showLoading = true) => {
      if (!watchlist || watchlistRef.current !== watchlist || !scopedCodes?.length) return;
      const requestId = statsRequestIdRef.current + 1;
      statsRequestIdRef.current = requestId;
      if (showLoading) setStatsLoading(true);
      try {
        const response = await decisionSignalsApi.getOutcomeStats({ stockCodes: scopedCodes });
        if (statsRequestIdRef.current !== requestId) return;
        setOutcomeStats(response);
        setStatsError(null);
      } catch (err) {
        if (statsRequestIdRef.current !== requestId) return;
        setOutcomeStats(null);
        setError(null);
        setStatsError(null);
        setStatsError(getParsedApiError(err));
      } finally {
        if (statsRequestIdRef.current === requestId) {
          setStatsLoading(false);
        }
      }
    },
    [scopedCodes, watchlist],
  );

  useEffect(() => {
    // Synchronize the list with the current server-side filters and page.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadSignals();
    return () => {
      requestIdRef.current += 1;
    };
  }, [loadSignals, dataRevision]);

  useEffect(() => {
    // Fetch aggregate statistics when the page mounts.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadOutcomeStats();
    return () => {
      statsRequestIdRef.current += 1;
    };
  }, [loadOutcomeStats, dataRevision]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      if (!document.hidden) void loadOutcomeStats(false);
    }, 60_000);
    return () => window.clearInterval(timer);
  }, [loadOutcomeStats]);

  useEffect(() => {
    selectedSignalIdRef.current = selected?.item.id ?? null;
    if (!selected) {
      detailRequestIdRef.current += 1;
      // Clear detail state when the selected server record is removed.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setSelectedOutcomes([]);
      setSelectedOutcomesError(null);
      setSelectedFeedback(null);
      setSelectedFeedbackError(null);
      setSelectedOutcomesLoading(false);
      setSelectedFeedbackLoading(false);
      return;
    }

    const requestId = detailRequestIdRef.current + 1;
    detailRequestIdRef.current = requestId;
    setSelectedOutcomesLoading(true);
    setSelectedFeedbackLoading(true);
    setSelectedOutcomesError(null);
    setSelectedFeedbackError(null);

    void decisionSignalsApi
      .getSignalOutcomes(selected.item.id)
      .then((response) => {
        if (detailRequestIdRef.current !== requestId) return;
        setSelectedOutcomes(response.items);
      })
      .catch((err) => {
        if (detailRequestIdRef.current !== requestId) return;
        setSelectedOutcomes([]);
        setSelectedOutcomesError(getParsedApiError(err));
      })
      .finally(() => {
        if (detailRequestIdRef.current === requestId) {
          setSelectedOutcomesLoading(false);
        }
      });

    void decisionSignalsApi
      .getFeedback(selected.item.id)
      .then((response) => {
        if (detailRequestIdRef.current !== requestId) return;
        setSelectedFeedback(response);
      })
      .catch((err) => {
        if (detailRequestIdRef.current !== requestId) return;
        setSelectedFeedback(null);
        setSelectedFeedbackError(getParsedApiError(err));
      })
      .finally(() => {
        if (detailRequestIdRef.current === requestId) {
          setSelectedFeedbackLoading(false);
        }
      });
  }, [selected]);

  const handleFilterChange = (nextFilters: ListFilters) => {
    if (nextFilters === filters && page === 1) return;
    filterRevisionRef.current += 1;
    if (nextFilters.stockCode !== filters.stockCode) {
      requestIdRef.current += 1;
      statsRequestIdRef.current += 1;
      setItems([]);
      setTotal(0);
      setOutcomeStats(null);
      setSelected(null);
      setPendingStatus(null);
      setLoading(true);
      setStatsLoading(true);
    }
    setFilters(nextFilters);
    setPage(1);
  };

  const handleStatusUpdate = async () => {
    if (!pendingStatus || statusUpdateInFlightRef.current) return;
    const filterRevision = filterRevisionRef.current;
    statusUpdateInFlightRef.current = true;
    setStatusUpdating(true);
    try {
      const updated = await decisionSignalsApi.updateStatus(pendingStatus.item.id, {
        status: pendingStatus.status,
      });
      setPendingStatus(null);
      if (filterRevisionRef.current !== filterRevision) {
        setDataRevision((revision) => revision + 1);
        return;
      }
      setSelected((current) => {
        if (!current || current.item.id !== updated.id) return current;
        if (filters.status && updated.status !== filters.status) return null;
        return { item: updated };
      });
      setError(null);
      await loadSignalsForPage(page);
      await loadOutcomeStats();
    } catch (err) {
      setError(getParsedApiError(err));
      setPendingStatus(null);
    } finally {
      setStatusUpdating(false);
      statusUpdateInFlightRef.current = false;
    }
  };

  const handleFeedbackSubmit = useCallback(
    async (feedbackValue: DecisionSignalFeedbackValue) => {
      if (!selected || feedbackSaving) return;
      const signalId = selected.item.id;
      setFeedbackSaving(true);
      try {
        const updated = await decisionSignalsApi.putFeedback(signalId, {
          feedbackValue,
          source: 'web',
        });
        if (selectedSignalIdRef.current !== signalId) return;
        setSelectedFeedback(updated);
        setSelectedFeedbackError(null);
      } catch (err) {
        if (selectedSignalIdRef.current !== signalId) return;
        setSelectedFeedbackError(getParsedApiError(err));
      } finally {
        setFeedbackSaving(false);
      }
    },
    [feedbackSaving, selected],
  );

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <AppPage className="max-w-6xl">
      <div className="space-y-5">
        <PageHeader
          eyebrow={t('decisionSignals.activeOnly')}
          title={t('decisionSignals.title')}
          description={t('decisionSignals.description')}
          actions={
            <button
              type="button"
              className="btn-secondary inline-flex items-center gap-2"
              onClick={() => {
                void loadWatchlist();
              }}
              disabled={watchlistLoading}
            >
              <RefreshCw className={cn('h-4 w-4', watchlistLoading ? 'animate-spin' : '')} />
              {t('decisionSignals.refresh')}
            </button>
          }
        />

        <Card padding="md">
          <p className="mb-3 text-sm text-secondary-text">
            {t('decisionSignals.scopeDescription')}
          </p>
          <p className="mb-3 text-xs text-secondary-text">
            {t('decisionSignals.filtersImmediate')}
          </p>
          <div className="grid gap-3 md:grid-cols-3">
            <label className="grid gap-1 text-sm">
              <span>{t('decisionSignals.stockCode')}</span>
              <select
                className="input-surface input-focus-glow h-11 rounded-xl border bg-transparent px-3 text-sm"
                value={watchlist?.includes(filters.stockCode) ? filters.stockCode : ''}
                onChange={(event) =>
                  handleFilterChange({ ...filters, stockCode: event.target.value })
                }
                disabled={!watchlist?.length}
              >
                <option value="">{t('decisionSignals.allWatchlistStocks')}</option>
                {watchlist?.map((code) => (
                  <option key={code} value={code}>
                    {code}
                  </option>
                ))}
              </select>
            </label>
            <label className="grid gap-1 text-sm">
              <span>{t('decisionSignals.action')}</span>
              <select
                className="input-surface input-focus-glow h-11 rounded-xl border bg-transparent px-3 text-sm"
                value={filters.action}
                onChange={(event) =>
                  handleFilterChange({
                    ...filters,
                    action: event.target.value as ListFilters['action'],
                  })
                }
              >
                <option value="">{t('decisionSignals.allActions')}</option>
                {ACTION_OPTIONS.map((action) => (
                  <option key={action} value={action}>
                    {actionLabels[action]}
                  </option>
                ))}
              </select>
            </label>
            <label className="grid gap-1 text-sm">
              <span>{t('decisionSignals.status')}</span>
              <select
                className="input-surface input-focus-glow h-11 rounded-xl border bg-transparent px-3 text-sm"
                value={filters.status}
                onChange={(event) =>
                  handleFilterChange({
                    ...filters,
                    status: event.target.value as ListFilters['status'],
                  })
                }
              >
                <option value="">{t('decisionSignals.allStatuses')}</option>
                {STATUS_OPTIONS.map((status) => (
                  <option key={status} value={status}>
                    {t(STATUS_LABEL_KEYS[status])}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <details className="mt-4">
            <summary className="cursor-pointer text-sm font-medium">
              {t('decisionSignals.advancedFilters')}
            </summary>
            <div className="mt-3 grid gap-3 md:grid-cols-3">
              <label className="grid gap-1 text-sm">
                <span>{t('decisionSignals.market')}</span>
                <select
                  className="input-surface input-focus-glow h-11 rounded-xl border bg-transparent px-3 text-sm"
                  value={filters.market}
                  onChange={(event) =>
                    handleFilterChange({
                      ...filters,
                      market: event.target.value as ListFilters['market'],
                    })
                  }
                  aria-label={t('decisionSignals.market')}
                >
                  <option value="">{t('decisionSignals.allMarkets')}</option>
                  {MARKET_OPTIONS.map((market) => (
                    <option key={market} value={market}>
                      {getDecisionSignalMarketLabel(market, t)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="grid gap-1 text-sm">
                <span>{t('decisionSignals.marketPhase')}</span>
                <select
                  className="input-surface input-focus-glow h-11 rounded-xl border bg-transparent px-3 text-sm"
                  value={filters.marketPhase}
                  onChange={(event) =>
                    handleFilterChange({
                      ...filters,
                      marketPhase: event.target.value as ListFilters['marketPhase'],
                    })
                  }
                  aria-label={t('decisionSignals.marketPhase')}
                >
                  <option value="">{t('decisionSignals.allPhases')}</option>
                  {PHASE_OPTIONS.map((phase) => (
                    <option key={phase} value={phase}>
                      {getDecisionSignalMarketPhaseLabel(phase, t)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="grid gap-1 text-sm">
                <span>{t('decisionSignals.source')}</span>
                <select
                  className="input-surface input-focus-glow h-11 rounded-xl border bg-transparent px-3 text-sm"
                  value={filters.sourceType}
                  onChange={(event) =>
                    handleFilterChange({
                      ...filters,
                      sourceType: event.target.value as ListFilters['sourceType'],
                    })
                  }
                  aria-label={t('decisionSignals.source')}
                >
                  <option value="">{t('decisionSignals.allSources')}</option>
                  {SOURCE_OPTIONS.map((source) => (
                    <option key={source} value={source}>
                      {getDecisionSignalSourceTypeLabel(source, t)}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </details>
          <button
            type="button"
            className="btn-secondary mt-4"
            onClick={() => handleFilterChange(DEFAULT_FILTERS)}
          >
            {t('decisionSignals.resetFilters')}
          </button>
        </Card>

        {watchlistError ? (
          <ApiErrorAlert
            error={{ ...watchlistError, title: t('decisionSignals.watchlistError') }}
            actionLabel={t('common.retry')}
            onAction={() => void loadWatchlist()}
          />
        ) : watchlistLoading ? (
          <p className="text-sm text-secondary-text">{t('common.loading')}...</p>
        ) : watchlist?.length === 0 ? (
          <EmptyState
            title={t('decisionSignals.watchlistEmpty')}
            description={t('decisionSignals.watchlistEmptyDescription')}
          />
        ) : null}

        {watchlist && watchlist.length > 0 ? (
          <>
            <Card
              title={t('decisionSignals.statsTitle')}
              subtitle={t('decisionSignals.statsDescription')}
              padding="md"
            >
              <p className="mb-3 text-sm text-secondary-text">
                {t('decisionSignals.statsAutomatic')}
              </p>
              {statsError ? (
                <ApiErrorAlert
                  error={{ ...statsError, title: t('decisionSignals.statsErrorTitle') }}
                  actionLabel={t('common.retry')}
                  onAction={() => void loadOutcomeStats()}
                />
              ) : statsLoading ? (
                <p className="text-sm text-secondary-text">{t('common.loading')}...</p>
              ) : outcomeStats && outcomeStats.total > 0 ? (
                <>
                  <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-6">
                    <div className="rounded-xl border border-border/60 bg-elevated/40 px-3 py-3">
                      <p className="text-xs text-secondary-text">
                        {t('decisionSignals.statsTotal')}
                      </p>
                      <p className="mt-1 text-2xl font-semibold text-foreground">
                        {outcomeStats.total}
                      </p>
                    </div>
                    <div className="rounded-xl border border-border/60 bg-elevated/40 px-3 py-3">
                      <p className="text-xs text-secondary-text">
                        {t('decisionSignals.statsHitRate')}
                      </p>
                      <p className="mt-1 text-2xl font-semibold text-success">
                        {formatStatPercent(outcomeStats.hitRatePct)}
                      </p>
                    </div>
                    <div className="rounded-xl border border-border/60 bg-elevated/40 px-3 py-3">
                      <p className="text-xs text-secondary-text">
                        {t('decisionSignals.outcome.hit')}
                      </p>
                      <p className="mt-1 text-2xl font-semibold text-success">{outcomeStats.hit}</p>
                    </div>
                    <div className="rounded-xl border border-border/60 bg-elevated/40 px-3 py-3">
                      <p className="text-xs text-secondary-text">
                        {t('decisionSignals.outcome.miss')}
                      </p>
                      <p className="mt-1 text-2xl font-semibold text-danger">{outcomeStats.miss}</p>
                    </div>
                    <div className="rounded-xl border border-border/60 bg-elevated/40 px-3 py-3">
                      <p className="text-xs text-secondary-text">
                        {t('decisionSignals.outcome.neutral')}
                      </p>
                      <p className="mt-1 text-2xl font-semibold text-foreground">
                        {outcomeStats.neutral}
                      </p>
                    </div>
                    <div className="rounded-xl border border-border/60 bg-elevated/40 px-3 py-3">
                      <p className="text-xs text-secondary-text">
                        {t('decisionSignals.outcome.unable')}
                      </p>
                      <p className="mt-1 text-2xl font-semibold text-warning">
                        {outcomeStats.unable}
                      </p>
                    </div>
                  </div>
                  <p className="mt-3 text-xs text-secondary-text">
                    {t('decisionSignals.statsRateHelp')}
                  </p>
                  {outcomeStats.unable > 0 ? (
                    <div className="mt-3 text-sm text-secondary-text">
                      <p className="font-medium text-foreground">
                        {t('decisionSignals.statsReasons')}
                      </p>
                      <ul className="mt-1 list-inside list-disc">
                        {Object.entries(outcomeStats.unableReasons).map(([reason, count]) => (
                          <li key={reason}>
                            {getOutcomeUnableReasonLabel(reason, t)}: {count}
                          </li>
                        ))}
                      </ul>
                      <p className="mt-1">{t('decisionSignals.statsRetryHelp')}</p>
                    </div>
                  ) : null}
                </>
              ) : (
                <EmptyState
                  className="border-none bg-transparent py-6 shadow-none"
                  title={t('decisionSignals.noStatsTitle')}
                  description={t('decisionSignals.noStatsDescription')}
                  icon={<BarChart3 className="h-6 w-6" />}
                />
              )}
              <details className="mt-4 text-sm">
                <summary className="cursor-pointer font-medium">
                  {t('decisionSignals.statsRulesTitle')}
                </summary>
                <p className="mt-2 text-secondary-text">{t('decisionSignals.statsRules')}</p>
              </details>
            </Card>

            {error ? (
              <ApiErrorAlert
                error={{ ...error, title: t('decisionSignals.errorTitle') }}
                actionLabel={t('common.retry')}
                onAction={() => void loadSignals()}
              />
            ) : null}

            <div className="flex items-center justify-between gap-3">
              <p className="text-sm text-secondary-text">{t('decisionSignals.total', { total })}</p>
              {loading ? (
                <span className="text-xs text-secondary-text">{t('common.loading')}...</span>
              ) : null}
            </div>

            {!loading && items.length === 0 ? (
              <EmptyState
                title={t('decisionSignals.emptyTitle')}
                description={t('decisionSignals.emptyDescription')}
                icon={<Activity className="h-7 w-7" />}
              />
            ) : (
              <div className="grid gap-3 xl:grid-cols-2">
                {items.map((item) => (
                  <DecisionSignalCard
                    key={item.id}
                    item={item}
                    onSelect={(selectedItem) => setSelected({ item: selectedItem })}
                    selected={selected?.item.id === item.id}
                  />
                ))}
              </div>
            )}

            <Pagination currentPage={page} totalPages={totalPages} onPageChange={setPage} />
          </>
        ) : null}
      </div>

      <Drawer
        isOpen={Boolean(selected)}
        onClose={() => setSelected(null)}
        title={t('decisionSignals.detailTitle')}
        width="max-w-3xl"
      >
        {selected ? (
          <DecisionSignalDetails
            item={selected.item}
            outcomes={selectedOutcomes}
            outcomesLoading={selectedOutcomesLoading}
            outcomesError={selectedOutcomesError?.message ?? null}
            feedback={selectedFeedback}
            feedbackLoading={selectedFeedbackLoading}
            feedbackSaving={feedbackSaving}
            feedbackError={selectedFeedbackError?.message ?? null}
            onFeedbackSubmit={handleFeedbackSubmit}
            actions={STATUS_ACTIONS.map((status) => (
              <button
                key={status}
                type="button"
                className="btn-secondary !px-3 !py-1.5 !text-xs"
                onClick={() =>
                  setPendingStatus({
                    item: selected.item,
                    status,
                    message: t(STATUS_ACTION_CONFIRM_KEYS[status]),
                  })
                }
                disabled={statusUpdating || selected.item.status === status}
              >
                {t(STATUS_ACTION_LABEL_KEYS[status])}
              </button>
            ))}
          />
        ) : null}
      </Drawer>

      {statusUpdating ? (
        <InlineAlert
          className="fixed bottom-5 right-5 z-[60] max-w-sm"
          variant="info"
          title={t('common.processing')}
          message={t('decisionSignals.confirmStatusTitle')}
        />
      ) : null}

      <ConfirmDialog
        isOpen={Boolean(pendingStatus)}
        title={t('decisionSignals.confirmStatusTitle')}
        message={pendingStatus?.message ?? ''}
        confirmText={t('common.confirm')}
        confirmDisabled={statusUpdating}
        cancelDisabled={statusUpdating}
        onConfirm={() => void handleStatusUpdate()}
        onCancel={() => setPendingStatus(null)}
      />
    </AppPage>
  );
};

export default DecisionSignalsPage;
