import type { MarketPhaseValue } from '../types/analysis';
import type {
  DecisionSignalHorizon,
  DecisionSignalMarket,
  DecisionSignalPlanQuality,
  DecisionSignalSourceType,
} from '../types/decision-signals';
import type { UiTextKey } from '../i18n/ui-text';

type Translator = (key: UiTextKey) => string;

const MARKET_LABEL_KEYS: Record<DecisionSignalMarket, UiTextKey> = {
  cn: 'decisionSignals.market.cn',
  us: 'decisionSignals.market.us',
};

const MARKET_PHASE_LABEL_KEYS: Record<MarketPhaseValue, UiTextKey> = {
  premarket: 'decisionSignals.marketPhase.premarket',
  intraday: 'decisionSignals.marketPhase.intraday',
  lunch_break: 'decisionSignals.marketPhase.lunch_break',
  closing_auction: 'decisionSignals.marketPhase.closing_auction',
  postmarket: 'decisionSignals.marketPhase.postmarket',
  non_trading: 'decisionSignals.marketPhase.non_trading',
  unknown: 'decisionSignals.marketPhase.unknown',
};

const HORIZON_LABEL_KEYS: Record<DecisionSignalHorizon, UiTextKey> = {
  intraday: 'decisionSignals.horizon.intraday',
  '1d': 'decisionSignals.horizon.1d',
  '3d': 'decisionSignals.horizon.3d',
  '5d': 'decisionSignals.horizon.5d',
  '10d': 'decisionSignals.horizon.10d',
  swing: 'decisionSignals.horizon.swing',
  long: 'decisionSignals.horizon.long',
};

const PLAN_QUALITY_LABEL_KEYS: Record<DecisionSignalPlanQuality, UiTextKey> = {
  complete: 'decisionSignals.planQuality.complete',
  partial: 'decisionSignals.planQuality.partial',
  minimal: 'decisionSignals.planQuality.minimal',
  unknown: 'decisionSignals.planQuality.unknown',
};

const SOURCE_TYPE_LABEL_KEYS: Record<DecisionSignalSourceType, UiTextKey> = {
  analysis: 'decisionSignals.sourceType.analysis',
  agent: 'decisionSignals.sourceType.agent',
  alert: 'decisionSignals.sourceType.alert',
  market_review: 'decisionSignals.sourceType.market_review',
  manual: 'decisionSignals.sourceType.manual',
};

const UNABLE_REASON_KEYS: Record<string, UiTextKey> = {
  non_directional_action: 'decisionSignals.unable.nonDirectional',
  unsupported_horizon: 'decisionSignals.unable.unsupportedHorizon',
  missing_anchor_date: 'decisionSignals.unable.missingAnchorDate',
  missing_anchor_price: 'decisionSignals.unable.missingAnchorPrice',
  invalid_anchor_price: 'decisionSignals.unable.invalidAnchorPrice',
  insufficient_forward_bars: 'decisionSignals.unable.insufficientBars',
  missing_end_close: 'decisionSignals.unable.missingEndClose',
  invalid_end_close: 'decisionSignals.unable.invalidEndClose',
};

const DIRECTION_KEYS: Record<string, UiTextKey> = {
  up: 'decisionSignals.direction.up',
  not_down: 'decisionSignals.direction.notDown',
  not_up: 'decisionSignals.direction.notUp',
};

export function getOutcomeUnableReasonLabel(
  reason: string | null | undefined,
  t: Translator,
): string {
  if (!reason) return '-';
  return UNABLE_REASON_KEYS[reason] ? t(UNABLE_REASON_KEYS[reason]) : reason;
}

export function getOutcomeDirectionLabel(
  direction: string | null | undefined,
  t: Translator,
): string {
  if (!direction) return '-';
  return DIRECTION_KEYS[direction] ? t(DIRECTION_KEYS[direction]) : direction;
}

function translatedKnownValue<Value extends string>(
  value: Value | null | undefined,
  keys: Record<Value, UiTextKey>,
  t: Translator,
): string {
  if (!value) return '-';
  const key = keys[value];
  return key ? t(key) || '-' : '-';
}

export function getDecisionSignalMarketLabel(
  market: string | null | undefined,
  t: Translator,
): string {
  if (market !== 'cn' && market !== 'us') return '-';
  return t(MARKET_LABEL_KEYS[market]) || '-';
}

export function getDecisionSignalMarketPhaseLabel(
  marketPhase: MarketPhaseValue | null | undefined,
  t: Translator,
): string {
  return translatedKnownValue(marketPhase, MARKET_PHASE_LABEL_KEYS, t);
}

export function getDecisionSignalHorizonLabel(
  horizon: DecisionSignalHorizon | null | undefined,
  t: Translator,
): string {
  return translatedKnownValue(horizon, HORIZON_LABEL_KEYS, t);
}

export function getDecisionSignalPlanQualityLabel(
  planQuality: DecisionSignalPlanQuality | null | undefined,
  t: Translator,
): string {
  return translatedKnownValue(planQuality, PLAN_QUALITY_LABEL_KEYS, t);
}

export function getDecisionSignalSourceTypeLabel(
  sourceType: DecisionSignalSourceType | null | undefined,
  t: Translator,
): string {
  return translatedKnownValue(sourceType, SOURCE_TYPE_LABEL_KEYS, t);
}
