import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  Calendar,
  CheckCircle2,
  Compass,
  Filter,
  Info,
  MapPin,
  RefreshCw,
  Scale,
  TrendingUp,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  fetchComparableCommodities,
  fetchCrossMandiComparison,
} from '../../api/marketComparisonService';
import type {
  ComparableCommodityItem,
  CrossMandiComparisonResponse,
} from '../../types/marketComparison';
import { formatInrCurrency, formatIndianNumber } from '../../utils/formatters';
import { isRequestCancellation } from '../../utils/geoRequestLifecycle';
import {
  AgriVisualAsset,
  Badge,
  Button,
  Card,
  DataStateBanner,
  EmptyState,
  ErrorState,
  FormField,
  LoadingState,
  ResponsiveTable,
  SelectControl,
} from '../ui';

const TREND_COLORS = ['#0d9488', '#d97706', '#2563eb', '#9333ea', '#e11d48', '#16a34a'];

const FRESHNESS_OPTIONS = [
  { value: '7', label: 'Last 7 days from anchor' },
  { value: '14', label: 'Last 14 days from anchor' },
  { value: '30', label: 'Last 30 days from anchor' },
  { value: '90', label: 'Last 90 days from anchor' },
  { value: '365', label: 'Last 365 days from anchor' },
  { value: '1095', label: 'All verified history (up to 3 yrs)' },
];

function confidenceBadgeTone(level: CrossMandiComparisonResponse['comparison_confidence']) {
  if (level === 'HIGH') return 'verified' as const;
  if (level === 'MODERATE') return 'live' as const;
  if (level === 'LOW') return 'warning' as const;
  return 'error' as const;
}

function freshnessBadgeTone(status: 'FRESH' | 'RECENT' | 'STALE') {
  if (status === 'FRESH') return 'verified' as const;
  if (status === 'RECENT') return 'info' as const;
  return 'warning' as const;
}

export interface CrossMandiIntelligenceViewProps {
  initialCrop?: string;
  onCropChange?: (crop: string) => void;
}

export const CrossMandiIntelligenceView: React.FC<CrossMandiIntelligenceViewProps> = ({
  initialCrop = 'wheat',
  onCropChange,
}) => {
  const [commodities, setCommodities] = useState<ComparableCommodityItem[]>([]);
  const [commoditiesLoading, setCommoditiesLoading] = useState(true);
  const [commoditiesError, setCommoditiesError] = useState<string | null>(null);

  const [selectedCrop, setSelectedCrop] = useState(initialCrop || 'wheat');
  const [selectedVariety, setSelectedVariety] = useState<string>('');
  const [selectedGrade, setSelectedGrade] = useState<string>('');
  const [stateFilter, setStateFilter] = useState('');
  const [districtFilter, setDistrictFilter] = useState('');
  const [marketFilter, setMarketFilter] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [freshnessDays, setFreshnessDays] = useState('30');

  const [comparison, setComparison] = useState<CrossMandiComparisonResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const requestSeqRef = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    setCommoditiesLoading(true);
    setCommoditiesError(null);
    fetchComparableCommodities({ min_markets: 2, limit: 80 }, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        setCommodities(res.items || []);
        if (res.items?.length) {
          const q = selectedCrop.trim().toLowerCase();
          const match = res.items.find(
            (c) =>
              c.canonical_crop_id.toLowerCase() === q ||
              c.display_name.toLowerCase() === q ||
              c.display_name.toLowerCase().startsWith(`${q} `) ||
              c.display_name.toLowerCase().startsWith(`${q}(`)
          );
          if (match) {
            setSelectedCrop(match.canonical_crop_id);
          } else if (!selectedCrop.trim()) {
            setSelectedCrop(res.items[0].canonical_crop_id);
          }
        }
      })
      .catch((err) => {
        if (isRequestCancellation(err, controller.signal)) return;
        setCommoditiesError('Unable to load verified comparable commodities from backend.');
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setCommoditiesLoading(false);
        }
      });

    return () => controller.abort();
  }, []);

  const loadComparison = useCallback(() => {
    if (!selectedCrop.trim()) return;
    const reqId = ++requestSeqRef.current;
    const controller = new AbortController();
    setLoading(true);
    setError(null);

    fetchCrossMandiComparison(
      {
        crop: selectedCrop,
        variety: selectedVariety || undefined,
        grade: selectedGrade || undefined,
        state: stateFilter || undefined,
        district: districtFilter || undefined,
        market: marketFilter || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        freshness_days: Number(freshnessDays) || 30,
        limit_markets: 40,
      },
      controller.signal
    )
      .then((res) => {
        if (requestSeqRef.current !== reqId || controller.signal.aborted) return;
        setComparison(res);
      })
      .catch((err) => {
        if (requestSeqRef.current !== reqId || isRequestCancellation(err, controller.signal)) return;
        const msg =
          (err as { response?: { data?: { detail?: string } }; message?: string })?.response?.data?.detail ||
          (err as { message?: string })?.message ||
          'Unable to load cross-mandi comparison data.';
        setError(msg);
      })
      .finally(() => {
        if (requestSeqRef.current === reqId && !controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => controller.abort();
  }, [
    selectedCrop,
    selectedVariety,
    selectedGrade,
    stateFilter,
    districtFilter,
    marketFilter,
    dateFrom,
    dateTo,
    freshnessDays,
  ]);

  useEffect(() => {
    const cancel = loadComparison();
    return () => {
      requestSeqRef.current += 1;
      cancel?.();
    };
  }, [loadComparison]);

  const commodityOptions = useMemo(() => {
    if (commodities.length === 0) {
      return [{ value: selectedCrop, label: selectedCrop }];
    }
    const opts = commodities.map((c) => ({
      value: c.canonical_crop_id,
      label: `${c.display_name} (${c.distinct_markets} mandis · ${formatIndianNumber(c.observation_count)} obs)`,
    }));
    const hasCurrent = commodities.some(
      (c) =>
        c.canonical_crop_id.toLowerCase() === selectedCrop.toLowerCase() ||
        c.display_name.toLowerCase() === selectedCrop.toLowerCase()
    );
    if (!hasCurrent && selectedCrop) {
      opts.unshift({ value: selectedCrop, label: `${selectedCrop} (Query)` });
    }
    return opts;
  }, [commodities, selectedCrop]);

  const spreadChartData = useMemo(() => {
    if (!comparison || !comparison.markets?.length) return [];
    const sorted = [...comparison.markets].sort((a, b) => b.latest_modal_price - a.latest_modal_price);
    const picked =
      sorted.length <= 10 ? sorted : [...sorted.slice(0, 5), ...sorted.slice(-5)];
    return picked.map((m) => ({
      label: `${m.market_name.replace(/^APMC\s+/i, '')} (${m.state.slice(0, 2).toUpperCase()})`,
      fullMarket: `${m.market_name}, ${m.state}`,
      modalPrice: m.latest_modal_price,
      minPrice: m.latest_min_price,
      maxPrice: m.latest_max_price,
      date: m.latest_arrival_date,
    }));
  }, [comparison]);

  const trendChartData = useMemo(() => {
    if (!comparison || !comparison.historical_trends?.length) return [];
    const byDate = new Map<string, Record<string, string | number>>();
    comparison.historical_trends.forEach((series) => {
      series.points.forEach((pt) => {
        const existing = byDate.get(pt.arrival_date) || { date: pt.arrival_date };
        existing[series.market_key] = pt.modal_price;
        byDate.set(pt.arrival_date, existing);
      });
    });
    return Array.from(byDate.values()).sort((a, b) => String(a.date).localeCompare(String(b.date)));
  }, [comparison]);

  const handleResetFilters = () => {
    setSelectedVariety('');
    setSelectedGrade('');
    setStateFilter('');
    setDistrictFilter('');
    setMarketFilter('');
    setDateFrom('');
    setDateTo('');
    setFreshnessDays('30');
  };

  return (
    <div className="space-y-4 sm:space-y-5 min-w-0 w-full max-w-full">
      {/* Scope & Provenance Disclosure */}
      <DataStateBanner
        tone="info"
        title="Verified AGMARKNET Cross-Mandi Comparison (India Wholesale Scope)"
        detail="Compares only observed wholesale observations matching identical commodity, variety, grade, and normalized units (INR/quintal). Observed price differences are NOT net profit and exclude unverified transport, commission, and handling costs."
      />

      {/* Filter Controls Card */}
      <Card
        title="Commodity & Market Filters"
        subtitle="Filter verified wholesale observations conservatively without mixing varieties or units"
        badge={
          <Badge tone="verified">
            <Scale size={12} /> Strict Variety &amp; Unit Match
          </Badge>
        }
        headerActions={
          <div className="flex items-center gap-2">
            {selectedCrop ? (
              <AgriVisualAsset variant="crop" commodity={selectedCrop} size="sm" photo />
            ) : null}
            <Button
              variant="secondary"
              size="sm"
              iconLeft={<RefreshCw size={14} className={loading ? 'animate-spin' : ''} />}
              onClick={() => loadComparison()}
            >
              Refresh
            </Button>
          </div>
        }
      >
        {commoditiesError ? (
          <DataStateBanner tone="warning" title="Commodity list unavailable" detail={commoditiesError} className="mb-3" />
        ) : null}

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 min-w-0">
          <SelectControl
            id="cross-mandi-crop"
            label="Comparable Commodity"
            value={selectedCrop}
            disabled={commoditiesLoading && commodities.length === 0}
            options={commodityOptions}
            onChange={(e) => {
              const next = e.target.value;
              setSelectedCrop(next);
              setSelectedVariety('');
              setSelectedGrade('');
              onCropChange?.(next);
            }}
          />

          <SelectControl
            id="cross-mandi-freshness"
            label="Observation Freshness Window"
            value={freshnessDays}
            options={FRESHNESS_OPTIONS}
            onChange={(e) => setFreshnessDays(e.target.value)}
          />

          <FormField
            id="cross-mandi-state"
            label="State Filter (Optional)"
            inputProps={{
              type: 'text',
              value: stateFilter,
              onChange: (e) => setStateFilter(e.target.value),
              placeholder: 'e.g. Maharashtra, Telangana',
            }}
          />

          <FormField
            id="cross-mandi-market"
            label="Mandi / District Search"
            inputProps={{
              type: 'text',
              value: marketFilter,
              onChange: (e) => setMarketFilter(e.target.value),
              placeholder: 'e.g. Sangli, Nizamabad',
            }}
          />
        </div>

        <div className="mt-3 grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-4 gap-3 items-end min-w-0">
          <FormField
            id="cross-mandi-district"
            label="District Filter (Optional)"
            inputProps={{
              type: 'text',
              value: districtFilter,
              onChange: (e) => setDistrictFilter(e.target.value),
              placeholder: 'Exact district name',
            }}
          />

          <FormField
            id="cross-mandi-date-from"
            label="From Date (Optional)"
            inputProps={{
              type: 'date',
              value: dateFrom,
              onChange: (e) => setDateFrom(e.target.value),
            }}
          />

          <FormField
            id="cross-mandi-date-to"
            label="To Date (Optional)"
            inputProps={{
              type: 'date',
              value: dateTo,
              onChange: (e) => setDateTo(e.target.value),
            }}
          />

          <Button variant="subtle" onClick={handleResetFilters} iconLeft={<Filter size={14} />}>
            Reset Filters
          </Button>
        </div>

        {/* Variety / Grade Cohort Switcher */}
        {comparison && comparison.available_variety_groups.length > 0 ? (
          <div className="mt-4 pt-3 border-t border-[var(--ap-border-subtle)] space-y-2 min-w-0">
            <div className="flex flex-wrap items-center gap-2 text-xs font-semibold text-[var(--ap-text-secondary)]">
              <span>Comparable Variety / Grade Cohorts (strictly separated):</span>
            </div>
            <div className="flex flex-wrap gap-2 min-w-0">
              {comparison.available_variety_groups.map((grp) => (
                <button
                  key={`${grp.variety}-${grp.grade}-${grp.price_unit}`}
                  type="button"
                  onClick={() => {
                    setSelectedVariety(grp.variety);
                    setSelectedGrade(grp.grade);
                  }}
                  aria-pressed={grp.is_selected}
                  className={`min-h-[38px] px-3 py-1.5 rounded-[var(--ap-radius-sm)] border text-xs font-semibold transition-colors cursor-pointer max-w-full text-left ${
                    grp.is_selected
                      ? 'bg-[var(--ap-accent-teal-soft)] border-[var(--ap-accent-teal)] text-[var(--ap-accent-teal)]'
                      : 'bg-[var(--ap-bg-subtle)] border-[var(--ap-border-subtle)] text-[var(--ap-text-secondary)] hover:border-[var(--ap-border-strong)]'
                  }`}
                >
                  <span className="break-words">
                    {grp.variety} / {grp.grade} ({grp.market_count} mandis · {grp.observation_count} obs ·{' '}
                    {grp.latest_date})
                  </span>
                </button>
              ))}
            </div>
          </div>
        ) : null}
      </Card>

      {/* Main Loading / Error / Empty / Data Views */}
      {loading && !comparison ? (
        <LoadingState label="Querying verified SQLite market observations across mandis..." rows={4} />
      ) : error ? (
        <ErrorState title="Cross-mandi comparison failed" message={error} onRetry={() => loadComparison()} />
      ) : comparison && comparison.status !== 'AVAILABLE' ? (
        <div className="space-y-4">
          <EmptyState
            title={
              comparison.status === 'NO_MATCH'
                ? 'No matching market observations'
                : 'Insufficient comparable observations'
            }
            description={comparison.status_reason}
            action={
              <div className="flex flex-wrap items-center justify-center gap-2">
                <Button variant="primary" onClick={() => setFreshnessDays('1095')}>
                  Expand Window to All Verified History
                </Button>
                <Button variant="secondary" onClick={handleResetFilters}>
                  Reset All Filters
                </Button>
              </div>
            }
          />
          {comparison.exclusions.length > 0 ? (
            <DataStateBanner
              tone="warning"
              title="Applied Data Quality & Compatibility Exclusions"
              detail={comparison.exclusions.join(' ')}
            />
          ) : null}
        </div>
      ) : comparison && comparison.spread_summary ? (
        <>
          {/* KPI Summary Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 sm:gap-4 min-w-0">
            <Card
              title="Highest Observed Mandi"
              badge={<Badge tone="verified">{comparison.spread_summary.highest_arrival_date}</Badge>}
            >
              <p className="text-2xl font-black text-[var(--ap-text-primary)]">
                {formatInrCurrency(comparison.spread_summary.highest_price)}
              </p>
              <p className="text-xs font-semibold text-[var(--ap-text-secondary)] mt-1 break-words">
                {comparison.spread_summary.highest_market_name}, {comparison.spread_summary.highest_market_state}
              </p>
              <p className="text-[11px] text-[var(--ap-text-muted)] mt-1">
                {comparison.spread_summary.price_unit} · Historical Observation
              </p>
            </Card>

            <Card
              title="Lowest Observed Mandi"
              badge={<Badge tone="info">{comparison.spread_summary.lowest_arrival_date}</Badge>}
            >
              <p className="text-2xl font-black text-[var(--ap-text-primary)]">
                {formatInrCurrency(comparison.spread_summary.lowest_price)}
              </p>
              <p className="text-xs font-semibold text-[var(--ap-text-secondary)] mt-1 break-words">
                {comparison.spread_summary.lowest_market_name}, {comparison.spread_summary.lowest_market_state}
              </p>
              <p className="text-[11px] text-[var(--ap-text-muted)] mt-1">
                {comparison.spread_summary.price_unit} · Historical Observation
              </p>
            </Card>

            <Card
              title="Observed Price Spread"
              badge={<Badge tone="warning">Not Net Profit</Badge>}
            >
              <p className="text-2xl font-black text-[var(--ap-accent-teal)]">
                {formatInrCurrency(comparison.spread_summary.absolute_spread)}{' '}
                <span className="text-sm font-bold">({comparison.spread_summary.percentage_spread}%)</span>
              </p>
              <p className="text-xs text-[var(--ap-text-secondary)] mt-1">
                Mean {formatInrCurrency(comparison.spread_summary.mean_price)} · Median{' '}
                {formatInrCurrency(comparison.spread_summary.median_price)}
              </p>
              <p className="text-[11px] text-[var(--ap-text-muted)] mt-1">
                Across {comparison.spread_summary.comparable_market_count} mandis (
                {comparison.spread_summary.total_observations} obs)
              </p>
            </Card>

            <Card
              title="Comparison Confidence"
              badge={
                <Badge tone={confidenceBadgeTone(comparison.comparison_confidence)}>
                  {comparison.comparison_confidence}
                </Badge>
              }
            >
              <p className="text-sm font-bold text-[var(--ap-text-primary)]">
                Anchor Date: {comparison.spread_summary.anchor_latest_date}
              </p>
              <p className="text-xs text-[var(--ap-text-secondary)] mt-1">
                Cross-market date spread: {comparison.spread_summary.date_spread_days} day(s)
              </p>
              <p className="text-[11px] text-[var(--ap-text-muted)] mt-1 break-words">
                {comparison.confidence_reasons[0]}
              </p>
            </Card>
          </div>

          {/* Spread & Historical Trend Charts */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 min-w-0">
            <Card
              title="Cross-Mandi Modal Price Comparison"
              subtitle={`Latest observed modal price per mandi (${comparison.query_context.variety}/${comparison.query_context.grade}, ${comparison.spread_summary.price_unit})`}
              badge={<Badge tone="verified">Observed Prices</Badge>}
            >
              <div className="h-72 w-full min-w-0">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={spreadChartData} margin={{ top: 10, right: 12, left: 4, bottom: 28 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.22)" />
                    <XAxis
                      dataKey="label"
                      tick={{ fontSize: 10 }}
                      angle={-20}
                      textAnchor="end"
                      interval={0}
                      height={54}
                    />
                    <YAxis tick={{ fontSize: 11 }} width={58} />
                    <Tooltip
                      formatter={(val: unknown) => [formatInrCurrency(Number(val)), 'Modal Price']}
                      labelFormatter={(_label, payload) => {
                        const row = payload?.[0]?.payload as { fullMarket?: string; date?: string } | undefined;
                        return row ? `${row.fullMarket} (${row.date})` : '';
                      }}
                    />
                    <ReferenceLine
                      y={comparison.spread_summary.median_price}
                      stroke="#d97706"
                      strokeDasharray="4 4"
                      label={{ value: 'Median', position: 'insideTopRight', fontSize: 10, fill: '#d97706' }}
                    />
                    <Bar dataKey="modalPrice" fill="#0d9488" radius={[6, 6, 0, 0]} maxBarSize={36} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card
              title="Historical Price Trends Across Mandis"
              subtitle="True arrival-date observations (connectNulls disabled; no interpolated gaps)"
              badge={<Badge tone="live">{comparison.historical_trends.length} Mandis</Badge>}
            >
              {trendChartData.length === 0 ? (
                <EmptyState
                  title="No multi-point trend curve available"
                  description="Selected mandis have single-date snapshots in this window."
                />
              ) : (
                <div className="h-72 w-full min-w-0">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={trendChartData} margin={{ top: 10, right: 12, left: 4, bottom: 12 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.22)" />
                      <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 11 }} width={58} />
                      <Tooltip formatter={(val: unknown) => formatInrCurrency(Number(val))} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      {comparison.historical_trends.map((series, idx) => (
                        <Line
                          key={series.market_key}
                          type="monotone"
                          dataKey={series.market_key}
                          name={series.market_name.replace(/^APMC\s+/i, '')}
                          stroke={TREND_COLORS[idx % TREND_COLORS.length]}
                          strokeWidth={2}
                          dot={{ r: 3 }}
                          connectNulls={false}
                          isAnimationActive={false}
                        />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>
          </div>

          {/* Evidence-Backed Opportunity Analysis */}
          <Card
            title="Potential Price Opportunities (Observed Spreads)"
            subtitle="Ranked by observed price difference within date-alignment limits. Not guaranteed profit."
            badge={<Badge tone="warning">Cost Verification Required</Badge>}
          >
            <DataStateBanner
              tone="warning"
              title="Observed Price Difference != Net Profit"
              detail="These pairs highlight higher observed wholesale prices relative to lower-priced mandis on comparable dates. Transport, mandi commission, loading, grading, and moisture deductions are NOT deducted."
              className="mb-4"
            />

            {comparison.opportunities.length === 0 ? (
              <EmptyState
                title="No qualifying cross-mandi pairs"
                description="No positive price-difference pairs matched within the 14-day pair date alignment limit."
              />
            ) : (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 min-w-0">
                {comparison.opportunities.slice(0, 8).map((opp) => (
                  <div
                    key={`${opp.origin_market_name}-${opp.destination_market_name}-${opp.origin_date}`}
                    className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3.5 space-y-2.5 min-w-0"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <Badge tone="info">{opp.opportunity_label}</Badge>
                      <Badge
                        tone={
                          opp.geographic_confidence === 'VERIFIED_BOTH'
                            ? 'verified'
                            : opp.geographic_confidence === 'VERIFIED_ONE'
                              ? 'info'
                              : 'warning'
                        }
                      >
                        {opp.distance_km != null
                          ? `~${opp.distance_km} km (Verified Coords)`
                          : 'Distance Omitted (Coords Unverified)'}
                      </Badge>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 text-xs sm:text-sm font-bold text-[var(--ap-text-primary)] min-w-0">
                      <span className="break-words">
                        {opp.origin_market_name} ({opp.origin_state})
                      </span>
                      <ArrowRight size={14} className="text-[var(--ap-accent-teal)] shrink-0" />
                      <span className="break-words">
                        {opp.destination_market_name} ({opp.destination_state})
                      </span>
                    </div>

                    <div className="grid grid-cols-3 gap-2 text-xs">
                      <div>
                        <span className="block text-[10px] uppercase text-[var(--ap-text-muted)]">Origin Modal</span>
                        <strong className="text-[var(--ap-text-primary)]">
                          {formatInrCurrency(opp.origin_modal_price)}
                        </strong>
                        <span className="block text-[10px] text-[var(--ap-text-muted)]">
                          {opp.origin_date} · {opp.origin_obs_count} obs
                        </span>
                      </div>
                      <div>
                        <span className="block text-[10px] uppercase text-[var(--ap-text-muted)]">Dest Modal</span>
                        <strong className="text-[var(--ap-text-primary)]">
                          {formatInrCurrency(opp.destination_modal_price)}
                        </strong>
                        <span className="block text-[10px] text-[var(--ap-text-muted)]">
                          {opp.destination_date} · {opp.destination_obs_count} obs
                        </span>
                      </div>
                      <div>
                        <span className="block text-[10px] uppercase text-[var(--ap-text-muted)]">
                          Observed Diff
                        </span>
                        <strong className="text-[var(--ap-accent-teal)]">
                          +{formatInrCurrency(opp.observed_price_difference)} ({opp.percentage_difference}%)
                        </strong>
                        <span className="block text-[10px] text-[var(--ap-text-muted)]">
                          Gap: {opp.observation_date_gap_days}d · {opp.freshness_status}
                        </span>
                      </div>
                    </div>

                    <p className="text-[11px] text-[var(--ap-text-muted)] leading-snug break-words">
                      {opp.profit_disclaimer}
                      {opp.exclusions.length > 0 ? ` (${opp.exclusions.join(' ')})` : ''}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </Card>

          {/* Comparable Markets Mobile Cards (< md) + Desktop ResponsiveTable (md+) */}
          <Card
            title="Verified Market Price Table"
            subtitle={`Showing ${comparison.markets.length} comparable mandis for ${comparison.query_context.display_crop} (${comparison.query_context.variety}/${comparison.query_context.grade})`}
            badge={<Badge tone="verified">{comparison.spread_summary.price_unit}</Badge>}
          >
            <div className="md:hidden space-y-2.5 mb-1">
              {comparison.markets.map((m) => (
                <div
                  key={`mobile-${m.market_key}`}
                  className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1.5"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-bold text-xs text-[var(--ap-text-primary)] truncate">
                        {m.market_name}
                      </div>
                      <div className="text-[11px] text-[var(--ap-text-muted)] truncate">
                        {m.district}, {m.state}
                      </div>
                    </div>
                    <Badge tone={freshnessBadgeTone(m.freshness_status)}>
                      {m.freshness_status}
                    </Badge>
                  </div>
                  <div className="flex items-baseline justify-between gap-2 text-xs">
                    <strong className="ap-font-mono text-sm text-[var(--ap-accent-teal)]">
                      {formatInrCurrency(m.latest_modal_price)}
                    </strong>
                    <span className="text-[11px] text-[var(--ap-text-secondary)]">
                      Range: {formatInrCurrency(m.latest_min_price)} – {formatInrCurrency(m.latest_max_price)}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-[var(--ap-text-muted)]">
                    <span>
                      {m.observation_count} obs · {m.latest_arrival_date}
                    </span>
                    <Badge tone={m.coordinates_verified ? 'verified' : 'neutral'}>
                      {m.coordinates_verified ? 'Coords Verified' : 'Admin Area Only'}
                    </Badge>
                  </div>
                </div>
              ))}
            </div>

            <div className="hidden md:block">
              <ResponsiveTable caption="Verified cross-mandi wholesale prices and freshness coverage">
              <thead>
                <tr className="border-b border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] text-[11px] uppercase tracking-wider text-[var(--ap-text-muted)]">
                  <th className="py-2.5 px-3">Market</th>
                  <th className="py-2.5 px-3">Location</th>
                  <th className="py-2.5 px-3">Latest Modal</th>
                  <th className="py-2.5 px-3">Min / Max</th>
                  <th className="py-2.5 px-3">Period Mean / Med</th>
                  <th className="py-2.5 px-3">Volatility</th>
                  <th className="py-2.5 px-3">Obs / Freshness</th>
                  <th className="py-2.5 px-3">Geo Coords</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--ap-border-subtle)]">
                {comparison.markets.map((m) => (
                  <tr key={m.market_key} className="hover:bg-[var(--ap-bg-subtle)]/60">
                    <td className="py-2.5 px-3 font-bold text-[var(--ap-text-primary)]">{m.market_name}</td>
                    <td className="py-2.5 px-3 text-[var(--ap-text-secondary)]">
                      {m.district}, {m.state}
                    </td>
                    <td className="py-2.5 px-3 font-bold text-[var(--ap-accent-teal)]">
                      {formatInrCurrency(m.latest_modal_price)}
                    </td>
                    <td className="py-2.5 px-3 text-[var(--ap-text-secondary)]">
                      {formatInrCurrency(m.latest_min_price)} – {formatInrCurrency(m.latest_max_price)}
                    </td>
                    <td className="py-2.5 px-3 text-[var(--ap-text-secondary)]">
                      {formatInrCurrency(m.period_mean_modal_price)} /{' '}
                      {formatInrCurrency(m.period_median_modal_price)}
                    </td>
                    <td className="py-2.5 px-3 text-[var(--ap-text-secondary)]">
                      {m.volatility_pct != null ? `${m.volatility_pct}%` : '1-day obs'}
                    </td>
                    <td className="py-2.5 px-3">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-[var(--ap-text-primary)] font-semibold">{m.observation_count}</span>
                        <Badge tone={freshnessBadgeTone(m.freshness_status)}>
                          {m.latest_arrival_date} ({m.freshness_status})
                        </Badge>
                      </div>
                    </td>
                    <td className="py-2.5 px-3">
                      {m.coordinates_verified ? (
                        <Badge tone="verified">
                          <MapPin size={11} /> Verified
                        </Badge>
                      ) : (
                        <Badge tone="neutral">Unverified</Badge>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </ResponsiveTable>
            </div>
          </Card>

          {/* Exclusions & Provenance Footer */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 min-w-0">
            <Card
              title="Data Exclusions & Matching Audit"
              badge={<Badge tone="info">{comparison.exclusions.length} Notes</Badge>}
            >
              {comparison.exclusions.length === 0 ? (
                <p className="text-xs text-[var(--ap-text-secondary)] flex items-center gap-1.5">
                  <CheckCircle2 size={14} className="text-[var(--ap-accent-teal)] shrink-0" />
                  <span>All observations in this cohort met price, unit, and date checks.</span>
                </p>
              ) : (
                <ul className="space-y-2 text-xs text-[var(--ap-text-secondary)]">
                  {comparison.exclusions.map((note) => (
                    <li key={note} className="flex items-start gap-2">
                      <AlertTriangle size={14} className="text-[var(--ap-accent-gold)] mt-0.5 shrink-0" />
                      <span className="break-words">{note}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <Card
              title="Source Provenance & Coverage Scope"
              badge={<Badge tone="verified">{comparison.provenance.data_classification}</Badge>}
            >
              <div className="space-y-2 text-xs text-[var(--ap-text-secondary)]">
                <p className="flex items-start gap-2">
                  <Compass size={14} className="text-[var(--ap-accent-teal)] mt-0.5 shrink-0" />
                  <span>
                    <strong>Coverage:</strong> {comparison.provenance.coverage_scope}
                  </span>
                </p>
                <p className="flex items-start gap-2">
                  <Calendar size={14} className="text-[var(--ap-accent-blue)] mt-0.5 shrink-0" />
                  <span>
                    <strong>Sources:</strong> {comparison.provenance.source_names.join(', ') || 'AGMARKNET'} (
                    {comparison.provenance.source_datasets.join(', ')})
                  </span>
                </p>
                <p className="flex items-start gap-2">
                  <Info size={14} className="text-[var(--ap-text-muted)] mt-0.5 shrink-0" />
                  <span className="break-words">
                    <strong>Matching &amp; Units:</strong> {comparison.provenance.commodity_matching_rule}{' '}
                    {comparison.provenance.unit_normalization_rule}
                  </span>
                </p>
                <p className="flex items-start gap-2">
                  <TrendingUp size={14} className="text-[var(--ap-accent-gold)] mt-0.5 shrink-0" />
                  <span className="break-words">{comparison.provenance.disclaimer}</span>
                </p>
                <p className="pt-1">
                  <Link to="/explorer" className="font-bold text-[var(--ap-accent-teal)] underline">
                    Inspect Verified Market Coordinates &amp; Geospatial Coverage Audit
                  </Link>
                </p>
              </div>
            </Card>
          </div>
        </>
      ) : null}
    </div>
  );
};

export default CrossMandiIntelligenceView;
