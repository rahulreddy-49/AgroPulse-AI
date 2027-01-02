import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  BarChart3,
  Calculator,
  Coins,
  Copy,
  Layers,
  Lock,
  Plus,
  RefreshCw,
  Save,
  Scale,
  Trash2,
  TrendingUp,
  Wallet,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  calculateFarmEconomics,
  compareFarmScenariosApi,
  computeScenarioPreview,
  createBlankScenario,
  createSavedEconomicsScenario,
  CULTIVATION_CATEGORIES,
  deleteSavedEconomicsScenario,
  duplicateSavedEconomicsScenario,
  fetchEconomicsCrossMandiPreview,
  listSavedEconomicsScenarios,
  SELLING_CATEGORIES,
  updateSavedEconomicsScenario,
  validateScenarioInputs,
} from '../../api/farmEconomicsService';
import {
  fetchComparableCommodities,
  fetchCrossMandiComparison,
} from '../../api/marketComparisonService';
import { useAuth } from '../../context/AuthContext';
import type {
  CostLineItemInput,
  CrossMandiEconomicsPreviewResponse,
  FarmEconomicsEvaluation,
  FarmEconomicsScenarioInput,
  SavedEconomicsScenario,
  ScenarioComparisonResponse,
} from '../../types/farmEconomics';
import type { ComparableCommodityItem, ComparableMarketEntry } from '../../types/marketComparison';
import { formatInrCurrency } from '../../utils/formatters';
import { isRequestCancellation } from '../../utils/geoRequestLifecycle';
import {
  AgriVisualAsset,
  Badge,
  Button,
  Card,
  ChartContainer,
  ConfirmDialog,
  DataStateBanner,
  EmptyState,
  ErrorState,
  FormField,
  KpiCard,
  LoadingState,
  PageHeader,
  ResponsiveTable,
  SelectControl,
  TabBar,
} from '../ui';

const EXPENSE_DONUT_COLORS = [
  '#14B8A6',
  '#0EA5E9',
  '#F59E0B',
  '#F43F5E',
  '#8B5CF6',
  '#10B981',
  '#EC4899',
  '#64748B',
];

const SEASONS = [
  { value: 'Kharif', label: 'Kharif' },
  { value: 'Rabi', label: 'Rabi' },
  { value: 'Zaid', label: 'Zaid' },
  { value: 'Perennial', label: 'Perennial / Annual' },
];

const SOURCE_OPTIONS = [
  { value: 'USER_INPUT', label: 'User Input' },
  { value: 'ASSUMPTION', label: 'User Assumption' },
  { value: 'EXTERNAL_REFERENCE', label: 'External Reference' },
];

function formatAmount(val: number | null | undefined, currency: string): string {
  if (val == null || !Number.isFinite(val)) return 'Incomplete / Unavailable';
  if (currency === 'INR') return formatInrCurrency(val);
  return `${currency} ${val.toLocaleString('en-US', { maximumFractionDigits: 2 })}`;
}

export const FarmEconomicsView: React.FC = () => {
  const { isAuthenticated, user } = useAuth();

  const [scenario, setScenario] = useState<FarmEconomicsScenarioInput>(() => createBlankScenario('wheat', 'Wheat'));
  const [editingScenarioId, setEditingScenarioId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<'calculator' | 'sensitivity' | 'comparison' | 'crossMandi' | 'saved'>('calculator');

  const [serverEvaluation, setServerEvaluation] = useState<FarmEconomicsEvaluation | null>(null);
  const [evalLoading, setEvalLoading] = useState(false);
  const [evalError, setEvalError] = useState<string | null>(null);

  // Market reference integration (verified AGMARKNET observations via P1.1)
  const [commodities, setCommodities] = useState<ComparableCommodityItem[]>([]);
  const [marketPoints, setMarketPoints] = useState<ComparableMarketEntry[]>([]);
  const [marketLoading, setMarketLoading] = useState(false);
  const [marketError, setMarketError] = useState<string | null>(null);

  // Scenario comparison list
  const [comparisonDrafts, setComparisonDrafts] = useState<FarmEconomicsScenarioInput[]>([]);
  const [comparisonResult, setComparisonResult] = useState<ScenarioComparisonResponse | null>(null);
  const [comparisonLoading, setComparisonLoading] = useState(false);
  const [comparisonError, setComparisonError] = useState<string | null>(null);

  // Cross-mandi economics preview
  const [crossMandiPreview, setCrossMandiPreview] = useState<CrossMandiEconomicsPreviewResponse | null>(null);
  const [transportOverrides, setTransportOverrides] = useState<Record<string, string>>({});
  const [crossMandiLoading, setCrossMandiLoading] = useState(false);
  const [crossMandiError, setCrossMandiError] = useState<string | null>(null);

  // Saved scenarios
  const [savedScenarios, setSavedScenarios] = useState<SavedEconomicsScenario[]>([]);
  const [savedLoading, setSavedLoading] = useState(false);
  const [savedError, setSavedError] = useState<string | null>(null);
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<SavedEconomicsScenario | null>(null);

  const localValidationError = useMemo(() => validateScenarioInputs(scenario), [scenario]);
  const localPreview = useMemo(() => computeScenarioPreview(scenario), [scenario]);
  const activeEvaluation = serverEvaluation ?? localPreview;

  // Load canonical comparable commodities for verified market observation lookup
  useEffect(() => {
    const controller = new AbortController();
    fetchComparableCommodities({ min_markets: 1, limit: 100 }, controller.signal)
      .then((res) => setCommodities(res.items ?? []))
      .catch((err) => {
        if (!isRequestCancellation(err, controller.signal)) {
          setMarketError('Unable to load verified crop catalog.');
        }
      });
    return () => controller.abort();
  }, []);

  // Load verified cross-mandi observations when crop changes
  const refreshObservedMarkets = useCallback(async (cropId: string, signal?: AbortSignal) => {
    if (!cropId.trim()) return;
    setMarketLoading(true);
    setMarketError(null);
    try {
      const res = await fetchCrossMandiComparison({ crop: cropId, freshness_days: 365, limit_markets: 15 }, signal);
      setMarketPoints(res.markets ?? []);
    } catch (err) {
      if (!isRequestCancellation(err, signal)) {
        setMarketPoints([]);
        setMarketError('No verified cross-mandi observations loaded for this crop filter.');
      }
    } finally {
      setMarketLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    refreshObservedMarkets(scenario.farm_details.crop_id, controller.signal);
    return () => controller.abort();
  }, [scenario.farm_details.crop_id, refreshObservedMarkets]);

  // Load user-owned saved scenarios when signed in
  const loadSavedScenarios = useCallback(async (signal?: AbortSignal) => {
    if (!isAuthenticated) {
      setSavedScenarios([]);
      return;
    }
    setSavedLoading(true);
    setSavedError(null);
    try {
      const items = await listSavedEconomicsScenarios(signal);
      setSavedScenarios(items);
    } catch (err) {
      if (!isRequestCancellation(err, signal)) {
        setSavedError('Unable to load saved farm economics scenarios.');
      }
    } finally {
      setSavedLoading(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    const controller = new AbortController();
    loadSavedScenarios(controller.signal);
    return () => controller.abort();
  }, [loadSavedScenarios]);

  // Sync backend calculation whenever scenario is valid & authenticated
  const runServerCalculation = useCallback(async () => {
    if (localValidationError) {
      setEvalError(localValidationError);
      return;
    }
    if (!isAuthenticated) {
      setServerEvaluation(null);
      setEvalError(null);
      return;
    }
    setEvalLoading(true);
    setEvalError(null);
    try {
      const res = await calculateFarmEconomics(scenario);
      setServerEvaluation(res);
    } catch (err: any) {
      setEvalError(err?.response?.data?.detail || 'Unable to compute scenario on backend.');
    } finally {
      setEvalLoading(false);
    }
  }, [isAuthenticated, localValidationError, scenario]);

  const addCostLine = (section: 'cultivation' | 'selling') => {
    const blank: CostLineItemInput = {
      category: section === 'cultivation' ? 'seeds' : 'transportation',
      description: '',
      quantity: null,
      quantity_unit: '',
      unit_cost: null,
      total_cost: 0,
      currency: scenario.currency,
      expense_type: 'cash',
      source_classification: 'USER_INPUT',
      applicable: true,
    };
    setServerEvaluation(null);
    setScenario((prev) =>
      section === 'cultivation'
        ? { ...prev, cultivation_costs: [...prev.cultivation_costs, blank] }
        : { ...prev, selling_expenses: [...prev.selling_expenses, blank] }
    );
  };

  const updateCostLine = (
    section: 'cultivation' | 'selling',
    idx: number,
    patch: Partial<CostLineItemInput>
  ) => {
    setServerEvaluation(null);
    setScenario((prev) => {
      const list = section === 'cultivation' ? [...prev.cultivation_costs] : [...prev.selling_expenses];
      const next = { ...list[idx], ...patch };
      if (
        ('quantity' in patch || 'unit_cost' in patch) &&
        typeof next.quantity === 'number' &&
        Number.isFinite(next.quantity) &&
        typeof next.unit_cost === 'number' &&
        Number.isFinite(next.unit_cost)
      ) {
        next.total_cost = Math.round(next.quantity * next.unit_cost * 100) / 100;
      }
      list[idx] = next;
      return section === 'cultivation'
        ? { ...prev, cultivation_costs: list }
        : { ...prev, selling_expenses: list };
    });
  };

  const removeCostLine = (section: 'cultivation' | 'selling', idx: number) => {
    setServerEvaluation(null);
    setScenario((prev) => {
      const list = section === 'cultivation' ? [...prev.cultivation_costs] : [...prev.selling_expenses];
      list.splice(idx, 1);
      return section === 'cultivation'
        ? { ...prev, cultivation_costs: list }
        : { ...prev, selling_expenses: list };
    });
  };

  const loadIllustrativeExample = () => {
    setServerEvaluation(null);
    setEditingScenarioId(null);
    setSaveNotice('Loaded illustrative arithmetic example (user-triggered, non-official numbers).');
    setScenario({
      title: 'Illustrative Wheat Profit Check (Sample)',
      notes: 'Illustrative arithmetic check: ₹1,00,000 gross revenue − ₹40,000 cultivation − ₹10,000 selling = ₹50,000 net return.',
      currency: 'INR',
      farm_details: {
        country: 'India',
        state: 'Telangana',
        district: 'Nizamabad',
        village: '',
        farm_area: 2,
        area_unit: 'acre',
        crop_id: 'wheat',
        crop_name: 'Wheat',
        variety: 'Lokwan',
        cultivation_season: 'Rabi',
        cultivation_method: 'Irrigated',
      },
      cultivation_costs: [
        { category: 'land_preparation', description: 'Illustrative ploughing', total_cost: 8000, currency: 'INR', expense_type: 'cash', source_classification: 'ASSUMPTION', applicable: true },
        { category: 'seeds', description: 'Illustrative seed cost', total_cost: 7000, currency: 'INR', expense_type: 'cash', source_classification: 'ASSUMPTION', applicable: true },
        { category: 'fertilizers', description: 'Illustrative nutrients', total_cost: 10000, currency: 'INR', expense_type: 'cash', source_classification: 'ASSUMPTION', applicable: true },
        { category: 'labour', description: 'Illustrative labour', total_cost: 15000, currency: 'INR', expense_type: 'cash', source_classification: 'ASSUMPTION', applicable: true },
      ],
      yield_production: {
        expected_yield: 20,
        yield_unit: 'quintal/acre',
        harvested_quantity: null,
        quantity_unit: 'quintal',
        loss_percentage: 0,
        is_actual_harvest: false,
      },
      selling_expenses: [
        { category: 'transportation', description: 'Illustrative tractor freight', total_cost: 6000, currency: 'INR', expense_type: 'cash', source_classification: 'ASSUMPTION', applicable: true },
        { category: 'loading', description: 'Illustrative loading & mandi weighing', total_cost: 4000, currency: 'INR', expense_type: 'cash', source_classification: 'ASSUMPTION', applicable: true },
      ],
      revenue_assumptions: {
        expected_selling_price: 2500,
        price_unit: 'INR/quintal',
        currency: 'INR',
        selected_market_id: null,
        selected_market_name: null,
        source_observation_date: null,
        price_source_classification: 'ASSUMPTION',
        quantity_expected_to_sell: 40,
        sell_quantity_unit: 'quintal',
      },
      include_non_cash_in_total_cost: true,
    });
  };

  const handleSaveScenario = async () => {
    if (!isAuthenticated) {
      setSavedError('Please sign in to save farm economics scenarios.');
      return;
    }
    if (localValidationError) {
      setSavedError(localValidationError);
      return;
    }
    setSavedLoading(true);
    setSavedError(null);
    setSaveNotice(null);
    try {
      const saved = editingScenarioId
        ? await updateSavedEconomicsScenario(editingScenarioId, scenario)
        : await createSavedEconomicsScenario(scenario);
      setEditingScenarioId(saved.id);
      setServerEvaluation(saved.evaluation);
      setSaveNotice(`Scenario "${saved.title}" saved cleanly.`);
      await loadSavedScenarios();
    } catch (err: any) {
      setSavedError(err?.response?.data?.detail || 'Failed to save scenario.');
    } finally {
      setSavedLoading(false);
    }
  };

  const handleDuplicateScenario = async (item: SavedEconomicsScenario) => {
    setSavedLoading(true);
    setSavedError(null);
    try {
      const dup = await duplicateSavedEconomicsScenario(item.id);
      setSaveNotice(`Created copy "${dup.title}".`);
      await loadSavedScenarios();
    } catch (err: any) {
      setSavedError(err?.response?.data?.detail || 'Failed to duplicate scenario.');
    } finally {
      setSavedLoading(false);
    }
  };

  const handleDeleteScenario = async () => {
    if (!deleteTarget) return;
    setSavedLoading(true);
    setSavedError(null);
    try {
      await deleteSavedEconomicsScenario(deleteTarget.id);
      if (editingScenarioId === deleteTarget.id) setEditingScenarioId(null);
      setSaveNotice(`Deleted "${deleteTarget.title}".`);
      setDeleteTarget(null);
      await loadSavedScenarios();
    } catch (err: any) {
      setSavedError(err?.response?.data?.detail || 'Failed to delete scenario.');
    } finally {
      setSavedLoading(false);
    }
  };

  const handleAddToComparison = () => {
    setComparisonDrafts((prev) => {
      if (prev.length >= 6) return prev;
      return [...prev, structuredClone(scenario)];
    });
    setActiveTab('comparison');
  };

  const runScenarioComparison = async () => {
    if (comparisonDrafts.length < 2) {
      setComparisonError('Add at least 2 scenarios to compare.');
      return;
    }
    if (!isAuthenticated) {
      setComparisonError('Sign in to run server-validated scenario comparison.');
      return;
    }
    setComparisonLoading(true);
    setComparisonError(null);
    try {
      const res = await compareFarmScenariosApi(comparisonDrafts);
      setComparisonResult(res);
    } catch (err: any) {
      setComparisonError(err?.response?.data?.detail || 'Scenario comparison failed.');
    } finally {
      setComparisonLoading(false);
    }
  };

  const runCrossMandiPreview = async () => {
    if (!isAuthenticated) {
      setCrossMandiError('Sign in to evaluate cross-mandi scenarios on verified platform observations.');
      return;
    }
    setCrossMandiLoading(true);
    setCrossMandiError(null);
    try {
      const overrides: Record<string, number> = {};
      for (const [k, raw] of Object.entries(transportOverrides)) {
        const val = Number(raw);
        if (raw.trim() !== '' && Number.isFinite(val) && val >= 0) overrides[k] = val;
      }
      const res = await fetchEconomicsCrossMandiPreview({
        scenario,
        crop: scenario.farm_details.crop_id,
        market_transport_overrides_inr: overrides,
      });
      setCrossMandiPreview(res);
    } catch (err: any) {
      setCrossMandiError(err?.response?.data?.detail || 'Cross-mandi economics preview failed.');
    } finally {
      setCrossMandiLoading(false);
    }
  };

  const applyObservedMarketPrice = (pt: ComparableMarketEntry) => {
    if (pt.latest_modal_price == null) return;
    setServerEvaluation(null);
    setScenario((prev) => ({
      ...prev,
      revenue_assumptions: {
        ...prev.revenue_assumptions,
        expected_selling_price: pt.latest_modal_price,
        price_unit: 'INR/quintal',
        currency: 'INR',
        selected_market_id: pt.market_key,
        selected_market_name: `${pt.market_name}, ${pt.state}`,
        source_observation_date: pt.latest_arrival_date,
        price_source_classification: 'PLATFORM_OBSERVATION',
      },
    }));
  };

  // Real chart datasets strictly derived from calculated outputs
  const costBreakdownChartData = useMemo(() => {
    const out: Array<{ label: string; cost: number; group: string }> = [];
    for (const [cat, val] of Object.entries(activeEvaluation.cost_breakdown.cultivation_by_category)) {
      out.push({ label: cat.replace(/_/g, ' '), cost: val, group: 'Cultivation' });
    }
    for (const [cat, val] of Object.entries(activeEvaluation.cost_breakdown.selling_by_category)) {
      out.push({ label: `${cat.replace(/_/g, ' ')} (Sell)`, cost: val, group: 'Selling' });
    }
    return out;
  }, [activeEvaluation.cost_breakdown]);

  const revenueVsCostChartData = useMemo(() => {
    const m = activeEvaluation.metrics;
    return [
      { metric: 'Gross Revenue', amount: m.gross_revenue ?? 0 },
      { metric: 'Cultivation', amount: m.total_cultivation_cost },
      { metric: 'Selling', amount: m.total_selling_cost },
      { metric: 'Net Return', amount: m.net_estimated_return ?? 0 },
    ];
  }, [activeEvaluation.metrics]);

  const breakEvenChartData = useMemo(() => {
    const sellQty = activeEvaluation.normalized_units.quantity_expected_to_sell_quintals;
    const basePrice = activeEvaluation.normalized_units.expected_price_per_quintal;
    const totalCost = activeEvaluation.metrics.total_cost;
    if (!sellQty || sellQty <= 0 || basePrice == null) return [];
    const anchor = Math.max(basePrice, activeEvaluation.metrics.break_even_price_per_quintal ?? basePrice);
    const ratios = [0.6, 0.8, 0.9, 1.0, 1.1, 1.2, 1.4];
    return ratios.map((r) => {
      const p = Math.round(anchor * r);
      const net = Math.round((p * sellQty - totalCost) * 100) / 100;
      return { priceLabel: `₹${p}`, price: p, netReturn: net };
    });
  }, [activeEvaluation]);

  const expenseShareTotal = useMemo(
    () => costBreakdownChartData.reduce((acc, row) => acc + (Number.isFinite(row.cost) ? row.cost : 0), 0),
    [costBreakdownChartData],
  );

  const m = activeEvaluation.metrics;
  const calculationComplete = m.calculation_status === 'COMPLETE';
  const netReturnPositive = (m.net_estimated_return ?? 0) >= 0;

  return (
    <div className="space-y-5 min-w-0">
      <PageHeader
        title={scenario.title?.trim() || 'Farm Economics & Financial Planner'}
        subtitle={`Scenario budgeting for ${scenario.farm_details.crop_id || 'crop'} (${scenario.farm_details.cultivation_season || 'Season'}) • User-entered costs separated cleanly from observed mandi prices.`}
        heroScene="farm-panorama"
        statusBadge={{
          label: calculationComplete ? 'Illustrative Scenario Ready' : 'Incomplete Inputs',
          tone: calculationComplete ? 'illustrative' : 'warning',
        }}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <AgriVisualAsset
              variant="crop"
              commodity={scenario.farm_details.crop_id || 'wheat'}
              size="sm"
              photo
            />
            <Link to="/markets">
              <Button size="sm" variant="secondary">
                Market Intelligence
              </Button>
            </Link>
            <Link to="/markets/compare">
              <Button size="sm" variant="subtle">
                Multi-Mandi Compare
              </Button>
            </Link>
          </div>
        }
      />

      <DataStateBanner
        tone="warning"
        title="Transparent Cost & Return Estimator (No Invented Costs or Profit Guarantees)"
        detail="AgroPulse does not prefill official government cost-of-cultivation benchmarks because verified district cultivation cost datasets are unavailable. Every cost item is user-entered, and observed AGMARKNET prices carry their historical observation date."
      />

      {/* Action & Navigation Strip (Reference 02 clean tab row above toolbar) */}
      <Card>
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <TabBar
              activeId={activeTab}
              onChange={(id) => setActiveTab(id as typeof activeTab)}
              items={[
                { id: 'calculator', label: 'Cost & Profit Planner' },
                { id: 'sensitivity', label: 'Sensitivity' },
                { id: 'comparison', label: 'Compare', count: comparisonDrafts.length },
                { id: 'crossMandi', label: 'Cross-Mandi Preview' },
                { id: 'saved', label: 'Saved', count: savedScenarios.length },
              ]}
            />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[var(--ap-border-subtle)]">
            <span className="text-[11px] font-medium text-[var(--ap-text-muted)]">
              Transparent user-entered cost arithmetic — verified market rates apply strictly on demand.
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <Button size="sm" variant="subtle" onClick={loadIllustrativeExample}>
                Load ₹1L / ₹40k / ₹10k Example
              </Button>
              <Button size="sm" variant="secondary" iconLeft={<Layers size={14} />} onClick={handleAddToComparison}>
                Add to Compare
              </Button>
              <Button
                size="sm"
                variant="primary"
                iconLeft={<Save size={14} />}
                onClick={handleSaveScenario}
                disabled={savedLoading}
              >
                {editingScenarioId ? 'Update Saved' : 'Save Scenario'}
              </Button>
            </div>
          </div>
        </div>
        {saveNotice ? (
          <p className="mt-2 text-xs font-medium text-[var(--ap-status-success)]">{saveNotice}</p>
        ) : null}
        {localValidationError ? (
          <p role="alert" className="mt-2 text-xs font-semibold text-[var(--ap-status-error)]">
            {localValidationError}
          </p>
        ) : null}
        {!isAuthenticated ? (
          <div className="mt-3 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="inline-flex items-center gap-1.5 text-[var(--ap-text-secondary)]">
              <Lock size={14} /> Sign in to save, edit, duplicate scenarios, or run server-persisted comparisons.
            </span>
            <Link to="/login" className="font-bold text-[var(--ap-accent-teal)] underline">
              Sign In
            </Link>
          </div>
        ) : null}
      </Card>

      {/* Reference 02 3x2 Financial Summary Grid */}
      <section aria-label="Financial KPI Summary" className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3.5">
        <KpiCard
          title="Gross Revenue (Expected)"
          value={calculationComplete ? formatAmount(m.gross_revenue, scenario.currency) : 'Withheld / Incomplete'}
          caption={
            activeEvaluation.normalized_units.quantity_expected_to_sell_quintals != null
              ? `${activeEvaluation.normalized_units.quantity_expected_to_sell_quintals} qtl sellable output`
              : 'Enter expected yield & price'
          }
          provenance={{
            label:
              activeEvaluation.provenance.price_source_classification === 'PLATFORM_OBSERVATION'
                ? 'Observed Mandi Price'
                : 'User Assumption',
            tone: activeEvaluation.provenance.price_source_classification === 'PLATFORM_OBSERVATION' ? 'verified' : 'illustrative',
          }}
          icon={<TrendingUp size={16} />}
          tone="teal"
        />
        <KpiCard
          title="Cultivation Cost"
          value={formatAmount(m.total_cultivation_cost, scenario.currency)}
          caption={`Cash ${formatAmount(m.cultivation_cash_cost, scenario.currency)}`}
          provenance={{ label: 'User-Entered', tone: 'neutral' }}
          icon={<Wallet size={16} />}
          tone="orange"
        />
        <KpiCard
          title="Selling & Mandi Expenses"
          value={formatAmount(m.total_selling_cost, scenario.currency)}
          caption="Transport, mandi fee, weighing & storage"
          provenance={{ label: 'User-Entered', tone: 'neutral' }}
          icon={<Coins size={16} />}
          tone="coral"
        />
        <KpiCard
          title="Estimated Net Return"
          value={calculationComplete ? formatAmount(m.net_estimated_return, scenario.currency) : 'Withheld / Incomplete'}
          caption="Before financing & taxes"
          delta={{
            label: m.profit_margin_pct != null ? `${m.profit_margin_pct}% margin` : 'Margin incomplete',
            tone: !calculationComplete ? 'warning' : netReturnPositive ? 'verified' : 'error',
          }}
          provenance={{ label: 'Illustrative', tone: 'illustrative' }}
          icon={<Scale size={16} />}
          tone="blue"
        />
        <KpiCard
          title="Break-Even Price"
          value={
            m.break_even_price_per_quintal != null
              ? `${formatAmount(m.break_even_price_per_quintal, scenario.currency)}/qtl`
              : 'Withheld / Incomplete'
          }
          caption="Minimum selling price to cover total costs"
          provenance={{ label: 'Derived', tone: 'neutral' }}
          icon={<BarChart3 size={16} />}
          tone="gold"
        />
        <KpiCard
          title="Cost Per Quintal & Acre"
          value={
            m.cost_per_quintal != null
              ? `${formatAmount(m.cost_per_quintal, scenario.currency)}/qtl`
              : 'Withheld / Incomplete'
          }
          caption={`Net / acre: ${calculationComplete ? formatAmount(m.net_return_per_acre, scenario.currency) : 'Incomplete'}`}
          provenance={{ label: 'Derived', tone: 'neutral' }}
          icon={<Calculator size={16} />}
          tone="violet"
        />
      </section>

      {activeTab === 'calculator' ? (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
          {/* Left Column: 5 Input Sections */}
          <div className="xl:col-span-7 space-y-5 min-w-0">
            {/* A. Farm Details */}
            <Card
              title="A. Farm Details & Crop Context"
              badge={<Badge tone="neutral">User Input</Badge>}
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                <FormField
                  id="econ-title"
                  label="Scenario Title"
                  inputProps={{
                    value: scenario.title,
                    onChange: (e) => setScenario((p) => ({ ...p, title: e.target.value })),
                    maxLength: 120,
                  }}
                />
                <FormField
                  id="econ-country"
                  label="Country"
                  inputProps={{
                    value: scenario.farm_details.country,
                    onChange: (e) =>
                      setScenario((p) => ({ ...p, farm_details: { ...p.farm_details, country: e.target.value } })),
                  }}
                />
                <FormField
                  id="econ-state"
                  label="State"
                  inputProps={{
                    value: scenario.farm_details.state,
                    placeholder: 'e.g. Telangana',
                    onChange: (e) =>
                      setScenario((p) => ({ ...p, farm_details: { ...p.farm_details, state: e.target.value } })),
                  }}
                />
                <FormField
                  id="econ-district"
                  label="District"
                  inputProps={{
                    value: scenario.farm_details.district,
                    placeholder: 'e.g. Nizamabad',
                    onChange: (e) =>
                      setScenario((p) => ({ ...p, farm_details: { ...p.farm_details, district: e.target.value } })),
                  }}
                />
                <FormField
                  id="econ-village"
                  label="Village (Optional)"
                  inputProps={{
                    value: scenario.farm_details.village,
                    onChange: (e) =>
                      setScenario((p) => ({ ...p, farm_details: { ...p.farm_details, village: e.target.value } })),
                  }}
                />
                <SelectControl
                  id="econ-crop"
                  label="Crop"
                  value={scenario.farm_details.crop_id}
                  options={
                    commodities.length > 0
                      ? commodities.map((c) => ({ value: c.canonical_crop_id, label: c.display_name }))
                      : [
                          { value: 'wheat', label: 'Wheat' },
                          { value: 'turmeric', label: 'Turmeric' },
                          { value: 'rice', label: 'Rice' },
                          { value: 'maize', label: 'Maize' },
                          { value: 'onion', label: 'Onion' },
                        ]
                  }
                  onChange={(e) => {
                    const val = e.target.value;
                    const match = commodities.find((c) => c.canonical_crop_id === val);
                    setScenario((p) => ({
                      ...p,
                      farm_details: {
                        ...p.farm_details,
                        crop_id: val,
                        crop_name: match?.display_name ?? val,
                      },
                    }));
                  }}
                />
                <FormField
                  id="econ-area"
                  label="Farm Area"
                  inputProps={{
                    type: 'number',
                    min: 0.01,
                    step: '0.1',
                    value: scenario.farm_details.farm_area,
                    onChange: (e) =>
                      setScenario((p) => ({
                        ...p,
                        farm_details: { ...p.farm_details, farm_area: Number(e.target.value) || 0 },
                      })),
                  }}
                />
                <SelectControl
                  id="econ-area-unit"
                  label="Area Unit"
                  value={scenario.farm_details.area_unit}
                  options={[
                    { value: 'acre', label: 'Acre (Universal)' },
                    { value: 'hectare', label: 'Hectare (2.471 Acres)' },
                  ]}
                  onChange={(e) =>
                    setScenario((p) => ({
                      ...p,
                      farm_details: { ...p.farm_details, area_unit: e.target.value as 'acre' | 'hectare' },
                    }))
                  }
                />
                <SelectControl
                  id="econ-season"
                  label="Cultivation Season"
                  value={scenario.farm_details.cultivation_season}
                  options={SEASONS}
                  onChange={(e) =>
                    setScenario((p) => ({
                      ...p,
                      farm_details: { ...p.farm_details, cultivation_season: e.target.value },
                    }))
                  }
                />
                <FormField
                  id="econ-variety"
                  label="Variety (Optional)"
                  inputProps={{
                    value: scenario.farm_details.variety ?? '',
                    placeholder: 'e.g. Lokwan',
                    onChange: (e) =>
                      setScenario((p) => ({
                        ...p,
                        farm_details: { ...p.farm_details, variety: e.target.value || null },
                      })),
                  }}
                />
                <FormField
                  id="econ-method"
                  label="Cultivation Method (Optional)"
                  inputProps={{
                    value: scenario.farm_details.cultivation_method ?? '',
                    placeholder: 'e.g. Irrigated / Rainfed',
                    onChange: (e) =>
                      setScenario((p) => ({
                        ...p,
                        farm_details: { ...p.farm_details, cultivation_method: e.target.value || null },
                      })),
                  }}
                />
              </div>
            </Card>

            {/* B. Cultivation Costs */}
            <Card
              title="B. Cultivation Costs (Itemized)"
              subtitle="Separate cash outlays from non-cash/allocated family labour or owned machinery."
              badge={<Badge tone="neutral">No Prefilled Reference</Badge>}
              headerActions={
                <Button size="sm" variant="secondary" iconLeft={<Plus size={14} />} onClick={() => addCostLine('cultivation')}>
                  Add Cultivation Item
                </Button>
              }
            >
              {scenario.cultivation_costs.length === 0 ? (
                <EmptyState
                  title="No cultivation expenses entered"
                  description="Add only expenses applicable to your crop and season. Unentered expenses count as ₹0 and are flagged in the calculation summary."
                  action={
                    <Button size="sm" variant="primary" iconLeft={<Plus size={14} />} onClick={() => addCostLine('cultivation')}>
                      Add First Cultivation Expense
                    </Button>
                  }
                />
              ) : (
                <div className="space-y-3">
                  {scenario.cultivation_costs.map((item, idx) => (
                    <div
                      key={`cult-${idx}`}
                      className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 grid grid-cols-1 sm:grid-cols-12 gap-2.5 items-end"
                    >
                      <div className="sm:col-span-4">
                        <SelectControl
                          id={`cult-cat-${idx}`}
                          label="Category"
                          value={item.category}
                          options={CULTIVATION_CATEGORIES.map((c) => ({ value: c.value, label: c.label }))}
                          onChange={(e) => updateCostLine('cultivation', idx, { category: e.target.value })}
                        />
                      </div>
                      <div className="sm:col-span-4">
                        <FormField
                          id={`cult-desc-${idx}`}
                          label="Description"
                          inputProps={{
                            value: item.description,
                            placeholder: 'Details',
                            onChange: (e) => updateCostLine('cultivation', idx, { description: e.target.value }),
                          }}
                        />
                      </div>
                      <div className="sm:col-span-3">
                        <FormField
                          id={`cult-total-${idx}`}
                          label={`Total (${scenario.currency})`}
                          inputProps={{
                            type: 'number',
                            min: 0,
                            step: '10',
                            value: item.total_cost,
                            onChange: (e) =>
                              updateCostLine('cultivation', idx, { total_cost: Math.max(0, Number(e.target.value) || 0) }),
                          }}
                        />
                      </div>
                      <div className="sm:col-span-1 flex justify-end">
                        <Button
                          size="sm"
                          variant="subtle"
                          aria-label={`Remove cultivation item ${idx + 1}`}
                          onClick={() => removeCostLine('cultivation', idx)}
                        >
                          <Trash2 size={15} />
                        </Button>
                      </div>
                      <div className="sm:col-span-2">
                        <FormField
                          id={`cult-qty-${idx}`}
                          label="Qty"
                          inputProps={{
                            type: 'number',
                            min: 0,
                            placeholder: 'Opt',
                            value: item.quantity ?? '',
                            onChange: (e) =>
                              updateCostLine('cultivation', idx, {
                                quantity: e.target.value === '' ? null : Math.max(0, Number(e.target.value)),
                              }),
                          }}
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <FormField
                          id={`cult-qty-unit-${idx}`}
                          label="Qty Unit"
                          inputProps={{
                            value: item.quantity_unit ?? '',
                            placeholder: 'kg / hrs',
                            onChange: (e) => updateCostLine('cultivation', idx, { quantity_unit: e.target.value }),
                          }}
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <FormField
                          id={`cult-ucost-${idx}`}
                          label="Unit Cost"
                          inputProps={{
                            type: 'number',
                            min: 0,
                            placeholder: 'Opt',
                            value: item.unit_cost ?? '',
                            onChange: (e) =>
                              updateCostLine('cultivation', idx, {
                                unit_cost: e.target.value === '' ? null : Math.max(0, Number(e.target.value)),
                              }),
                          }}
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <SelectControl
                          id={`cult-type-${idx}`}
                          label="Basis"
                          value={item.expense_type}
                          options={[
                            { value: 'cash', label: 'Cash' },
                            { value: 'non_cash', label: 'Non-cash' },
                          ]}
                          onChange={(e) =>
                            updateCostLine('cultivation', idx, { expense_type: e.target.value as 'cash' | 'non_cash' })
                          }
                        />
                      </div>
                      <div className="sm:col-span-4">
                        <SelectControl
                          id={`cult-src-${idx}`}
                          label="Source"
                          value={item.source_classification}
                          options={SOURCE_OPTIONS}
                          onChange={(e) =>
                            updateCostLine('cultivation', idx, { source_classification: e.target.value as any })
                          }
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            {/* C. Yield & Production */}
            <Card title="C. Yield & Harvested Production" badge={<Badge tone="neutral">Unit Validated</Badge>}>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                <FormField
                  id="econ-expected-yield"
                  label="Expected Yield / Unit Area"
                  inputProps={{
                    type: 'number',
                    min: 0,
                    step: '0.5',
                    placeholder: 'Enter yield',
                    value: scenario.yield_production.expected_yield ?? '',
                    onChange: (e) =>
                      setScenario((p) => ({
                        ...p,
                        yield_production: {
                          ...p.yield_production,
                          expected_yield: e.target.value === '' ? null : Number(e.target.value),
                        },
                      })),
                  }}
                />
                <SelectControl
                  id="econ-yield-unit"
                  label="Yield Unit"
                  value={scenario.yield_production.yield_unit}
                  options={[
                    { value: 'quintal/acre', label: 'Quintal / Acre' },
                    { value: 'kg/acre', label: 'Kg / Acre' },
                    { value: 'tonne/acre', label: 'Metric Tonne / Acre' },
                    { value: 'quintal/hectare', label: 'Quintal / Hectare' },
                    { value: 'tonne/hectare', label: 'Metric Tonne / Hectare' },
                  ]}
                  onChange={(e) =>
                    setScenario((p) => ({
                      ...p,
                      yield_production: { ...p.yield_production, yield_unit: e.target.value },
                    }))
                  }
                />
                <FormField
                  id="econ-harvested-qty"
                  label="Or Actual Harvested Qty"
                  inputProps={{
                    type: 'number',
                    min: 0,
                    step: '0.5',
                    placeholder: 'Optional override',
                    value: scenario.yield_production.harvested_quantity ?? '',
                    onChange: (e) =>
                      setScenario((p) => ({
                        ...p,
                        yield_production: {
                          ...p.yield_production,
                          harvested_quantity: e.target.value === '' ? null : Number(e.target.value),
                          is_actual_harvest: e.target.value !== '',
                        },
                      })),
                  }}
                />
                <SelectControl
                  id="econ-harvest-unit"
                  label="Harvest Qty Unit"
                  value={scenario.yield_production.quantity_unit}
                  options={[
                    { value: 'quintal', label: 'Quintal' },
                    { value: 'kg', label: 'Kilogram (kg)' },
                    { value: 'tonne', label: 'Metric Tonne' },
                  ]}
                  onChange={(e) =>
                    setScenario((p) => ({
                      ...p,
                      yield_production: { ...p.yield_production, quantity_unit: e.target.value as 'quintal' | 'kg' | 'tonne' },
                    }))
                  }
                />
                <FormField
                  id="econ-loss-pct"
                  label="Crop Loss / Wastage (%)"
                  inputProps={{
                    type: 'number',
                    min: 0,
                    max: 100,
                    step: '0.5',
                    value: scenario.yield_production.loss_percentage,
                    onChange: (e) =>
                      setScenario((p) => ({
                        ...p,
                        yield_production: {
                          ...p.yield_production,
                          loss_percentage: Math.max(0, Math.min(100, Number(e.target.value) || 0)),
                        },
                      })),
                  }}
                />
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-[var(--ap-text-secondary)]">
                <input
                  id="econ-include-noncash"
                  name="include_non_cash_in_total_cost"
                  type="checkbox"
                  checked={scenario.include_non_cash_in_total_cost}
                  onChange={(e) => {
                    setServerEvaluation(null);
                    setScenario((p) => ({ ...p, include_non_cash_in_total_cost: e.target.checked }));
                  }}
                  className="h-4 w-4 accent-[var(--ap-accent-teal)]"
                />
                <label htmlFor="econ-include-noncash" className="cursor-pointer font-medium">
                  Include non-cash / allocated costs (e.g., family labour, owned equipment) in total cost & break-even
                </label>
              </div>
            </Card>

            {/* D. Selling Expenses */}
            <Card
              title="D. Selling & Post-Harvest Expenses"
              subtitle="Separate transport, loading, commission, handling, and storage from cultivation expenses."
              headerActions={
                <Button size="sm" variant="secondary" iconLeft={<Plus size={14} />} onClick={() => addCostLine('selling')}>
                  Add Selling Expense
                </Button>
              }
            >
              {scenario.selling_expenses.length === 0 ? (
                <EmptyState
                  title="No selling expenses entered"
                  description="Add freight, mandi commission, weighing, loading/unloading, or storage outlays separately from cultivation costs."
                  action={
                    <Button size="sm" variant="primary" iconLeft={<Plus size={14} />} onClick={() => addCostLine('selling')}>
                      Add Selling Expense
                    </Button>
                  }
                />
              ) : (
                <div className="space-y-3">
                  {scenario.selling_expenses.map((item, idx) => (
                    <div
                      key={`sell-${idx}`}
                      className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 grid grid-cols-1 sm:grid-cols-12 gap-2.5 items-end"
                    >
                      <div className="sm:col-span-4">
                        <SelectControl
                          id={`sell-cat-${idx}`}
                          label="Category"
                          value={item.category}
                          options={SELLING_CATEGORIES.map((c) => ({ value: c.value, label: c.label }))}
                          onChange={(e) => updateCostLine('selling', idx, { category: e.target.value })}
                        />
                      </div>
                      <div className="sm:col-span-4">
                        <FormField
                          id={`sell-desc-${idx}`}
                          label="Description"
                          inputProps={{
                            value: item.description,
                            placeholder: 'Details',
                            onChange: (e) => updateCostLine('selling', idx, { description: e.target.value }),
                          }}
                        />
                      </div>
                      <div className="sm:col-span-3">
                        <FormField
                          id={`sell-total-${idx}`}
                          label={`Total (${scenario.currency})`}
                          inputProps={{
                            type: 'number',
                            min: 0,
                            step: '10',
                            value: item.total_cost,
                            onChange: (e) =>
                              updateCostLine('selling', idx, { total_cost: Math.max(0, Number(e.target.value) || 0) }),
                          }}
                        />
                      </div>
                      <div className="sm:col-span-1 flex justify-end">
                        <Button
                          size="sm"
                          variant="subtle"
                          aria-label={`Remove selling expense ${idx + 1}`}
                          onClick={() => removeCostLine('selling', idx)}
                        >
                          <Trash2 size={15} />
                        </Button>
                      </div>
                      <div className="sm:col-span-2">
                        <FormField
                          id={`sell-qty-${idx}`}
                          label="Qty"
                          inputProps={{
                            type: 'number',
                            min: 0,
                            placeholder: 'Opt',
                            value: item.quantity ?? '',
                            onChange: (e) =>
                              updateCostLine('selling', idx, {
                                quantity: e.target.value === '' ? null : Math.max(0, Number(e.target.value)),
                              }),
                          }}
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <FormField
                          id={`sell-qty-unit-${idx}`}
                          label="Qty Unit"
                          inputProps={{
                            value: item.quantity_unit ?? '',
                            placeholder: 'bags / km',
                            onChange: (e) => updateCostLine('selling', idx, { quantity_unit: e.target.value }),
                          }}
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <FormField
                          id={`sell-ucost-${idx}`}
                          label="Unit Cost"
                          inputProps={{
                            type: 'number',
                            min: 0,
                            placeholder: 'Opt',
                            value: item.unit_cost ?? '',
                            onChange: (e) =>
                              updateCostLine('selling', idx, {
                                unit_cost: e.target.value === '' ? null : Math.max(0, Number(e.target.value)),
                              }),
                          }}
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <SelectControl
                          id={`sell-type-${idx}`}
                          label="Basis"
                          value={item.expense_type}
                          options={[
                            { value: 'cash', label: 'Cash' },
                            { value: 'non_cash', label: 'Non-cash' },
                          ]}
                          onChange={(e) =>
                            updateCostLine('selling', idx, { expense_type: e.target.value as 'cash' | 'non_cash' })
                          }
                        />
                      </div>
                      <div className="sm:col-span-4">
                        <SelectControl
                          id={`sell-src-${idx}`}
                          label="Source"
                          value={item.source_classification}
                          options={SOURCE_OPTIONS}
                          onChange={(e) =>
                            updateCostLine('selling', idx, { source_classification: e.target.value as any })
                          }
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            {/* E. Revenue & Market Selection */}
            <Card
              title="E. Expected Selling Price & Market Provenance"
              subtitle="Optional observed AGMARKNET prices show their exact observation date and are never guaranteed future prices."
            >
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-4">
                <FormField
                  id="econ-sell-price"
                  label="Expected Selling Price"
                  inputProps={{
                    type: 'number',
                    min: 0,
                    step: '10',
                    placeholder: 'Enter expected price',
                    value: scenario.revenue_assumptions.expected_selling_price ?? '',
                    onChange: (e) =>
                      setScenario((p) => ({
                        ...p,
                        revenue_assumptions: {
                          ...p.revenue_assumptions,
                          expected_selling_price: e.target.value === '' ? null : Number(e.target.value),
                          price_source_classification: 'USER_INPUT',
                        },
                      })),
                  }}
                />
                <SelectControl
                  id="econ-price-unit"
                  label="Price Unit"
                  value={scenario.revenue_assumptions.price_unit}
                  options={[
                    { value: 'INR/quintal', label: 'INR / Quintal' },
                    { value: 'INR/kg', label: 'INR / Kg' },
                    { value: 'INR/tonne', label: 'INR / Metric Tonne' },
                  ]}
                  onChange={(e) =>
                    setScenario((p) => ({
                      ...p,
                      revenue_assumptions: { ...p.revenue_assumptions, price_unit: e.target.value },
                    }))
                  }
                />
                <FormField
                  id="econ-sell-qty"
                  label="Qty Expected to Sell (Qtl)"
                  hint="Defaults to net marketable harvest after loss if left blank"
                  inputProps={{
                    type: 'number',
                    min: 0,
                    step: '0.5',
                    placeholder: 'Auto from harvest',
                    value: scenario.revenue_assumptions.quantity_expected_to_sell ?? '',
                    onChange: (e) =>
                      setScenario((p) => ({
                        ...p,
                        revenue_assumptions: {
                          ...p.revenue_assumptions,
                          quantity_expected_to_sell: e.target.value === '' ? null : Number(e.target.value),
                        },
                      })),
                  }}
                />
              </div>

              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-[var(--ap-text-secondary)]">
                    Verified Observed Mandi Prices ({scenario.farm_details.crop_id})
                  </span>
                  <Button
                    size="sm"
                    variant="subtle"
                    iconLeft={<RefreshCw size={13} />}
                    onClick={() => refreshObservedMarkets(scenario.farm_details.crop_id)}
                  >
                    Refresh Mandis
                  </Button>
                </div>
                {marketLoading ? (
                  <LoadingState rows={2} label="Loading verified AGMARKNET market observations..." />
                ) : marketError ? (
                  <DataStateBanner tone="warning" title="No observed reference selected" detail={marketError} />
                ) : marketPoints.length > 0 ? (
                  <div className="flex flex-wrap gap-2 min-w-0">
                    {marketPoints.slice(0, 6).map((pt) => (
                      <Button
                        key={pt.market_key}
                        size="sm"
                        wrap
                        className="w-full sm:w-auto justify-start"
                        variant={scenario.revenue_assumptions.selected_market_id === pt.market_key ? 'primary' : 'secondary'}
                        onClick={() => applyObservedMarketPrice(pt)}
                      >
                        {pt.market_name} ({formatInrCurrency(pt.latest_modal_price ?? 0)} · {pt.latest_arrival_date})
                      </Button>
                    ))}
                  </div>
                ) : null}
              </div>
            </Card>
          </div>

          {/* Right Column: Transparent Calculation & Charts */}
          <div className="xl:col-span-5 space-y-5 min-w-0">
            <Card
              title="Farm Return Summary"
              badge={
                <Badge tone={m.calculation_status === 'COMPLETE' ? 'illustrative' : 'warning'}>
                  {m.calculation_status === 'COMPLETE' ? 'Illustrative Calculation Only' : 'Incomplete Inputs'}
                </Badge>
              }
              headerActions={
                isAuthenticated ? (
                  <Button size="sm" variant="secondary" iconLeft={<Calculator size={14} />} onClick={runServerCalculation} disabled={evalLoading}>
                    {evalLoading ? 'Calculating...' : 'Verify on Server'}
                  </Button>
                ) : null
              }
            >
              {evalError ? <ErrorState message={evalError} /> : null}
              <div className="space-y-2.5 text-sm">
                <div className="flex justify-between gap-2 py-1 border-b border-[var(--ap-border-subtle)]">
                  <span className="text-[var(--ap-text-secondary)]">Gross revenue</span>
                  <span className="font-bold text-[var(--ap-text-primary)]">{formatAmount(m.gross_revenue, scenario.currency)}</span>
                </div>
                <div className="flex justify-between gap-2 py-1 border-b border-[var(--ap-border-subtle)]">
                  <span className="text-[var(--ap-text-secondary)]">Cultivation costs (cash {formatAmount(m.cultivation_cash_cost, scenario.currency)})</span>
                  <span className="font-semibold text-[var(--ap-status-error)]">
                    -{formatAmount(m.total_cultivation_cost, scenario.currency)}
                  </span>
                </div>
                <div className="flex justify-between gap-2 py-1 border-b border-[var(--ap-border-subtle)]">
                  <span className="text-[var(--ap-text-secondary)]">Selling expenses</span>
                  <span className="font-semibold text-[var(--ap-status-error)]">
                    -{formatAmount(m.total_selling_cost, scenario.currency)}
                  </span>
                </div>
                <div className="rounded-[var(--ap-radius-sm)] bg-[var(--ap-bg-subtle)] p-3 border border-[var(--ap-border-strong)]">
                  <div className="text-xs font-semibold uppercase tracking-wider text-[var(--ap-text-muted)]">
                    Estimated net return (before financing & taxes)
                  </div>
                  <div className="text-2xl font-black text-[var(--ap-text-primary)] mt-1">
                    {formatAmount(m.net_estimated_return, scenario.currency)}
                  </div>
                  <p className="text-[11px] text-[var(--ap-text-muted)] mt-1">
                    Only valid if all applicable costs and quantities have been included.
                  </p>
                </div>

                <div className="grid grid-cols-2 gap-2.5 pt-2 text-xs">
                  <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] p-2.5">
                    <div className="text-[var(--ap-text-muted)]">Break-even price</div>
                    <div className="font-bold text-[var(--ap-text-primary)] mt-0.5">
                      {m.break_even_price_per_quintal != null ? `${formatAmount(m.break_even_price_per_quintal, scenario.currency)}/qtl` : 'Incomplete'}
                    </div>
                  </div>
                  <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] p-2.5">
                    <div className="text-[var(--ap-text-muted)]">Cost per quintal</div>
                    <div className="font-bold text-[var(--ap-text-primary)] mt-0.5">
                      {m.cost_per_quintal != null ? `${formatAmount(m.cost_per_quintal, scenario.currency)}/qtl` : 'Incomplete'}
                    </div>
                  </div>
                  <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] p-2.5">
                    <div className="text-[var(--ap-text-muted)]">Net return / acre</div>
                    <div className="font-bold text-[var(--ap-text-primary)] mt-0.5">
                      {formatAmount(m.net_return_per_acre, scenario.currency)}
                    </div>
                  </div>
                  <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] p-2.5">
                    <div className="text-[var(--ap-text-muted)]">Profit margin</div>
                    <div className="font-bold text-[var(--ap-text-primary)] mt-0.5">
                      {m.profit_margin_pct != null ? `${m.profit_margin_pct}%` : 'Incomplete'}
                    </div>
                  </div>
                </div>

                {activeEvaluation.provenance.selected_market_name ? (
                  <p className="text-xs text-[var(--ap-accent-blue)] pt-1">
                    Price Source: {activeEvaluation.provenance.price_source_classification} — {activeEvaluation.provenance.selected_market_name} (observed {activeEvaluation.provenance.source_observation_date})
                  </p>
                ) : null}
              </div>
            </Card>

            {/* Charts: Revenue vs Expense + Expense Breakdown Donut + Break-even */}
            <ChartContainer
              title="Revenue vs Expense Comparison"
              subtitle="User-entered costs compared against gross scenario revenue"
              badge={{ label: 'Actual Scenario', tone: 'neutral' }}
              footnote="Positive net return bars appear in ocean blue when expected revenue exceeds combined cultivation and selling expenses."
            >
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={revenueVsCostChartData}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                    <XAxis dataKey="metric" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="amount" radius={[6, 6, 0, 0]}>
                      {revenueVsCostChartData.map((entry) => {
                        const fill =
                          entry.metric === 'Gross Revenue'
                            ? '#14B8A6'
                            : entry.metric === 'Net Return'
                              ? entry.amount >= 0
                                ? '#0EA5E9'
                                : '#F43F5E'
                              : '#F59E0B';
                        return <Cell key={entry.metric} fill={fill} />;
                      })}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartContainer>

            <ChartContainer
              title="Expense Category Breakdown"
              subtitle="Proportional distribution across cultivation and selling expenses"
              badge={{ label: `${costBreakdownChartData.length} Categories`, tone: 'neutral' }}
              empty={
                costBreakdownChartData.length === 0
                  ? {
                      title: 'No expenses to chart',
                      description: 'Add cultivation or selling items to view cost composition.',
                    }
                  : null
              }
              footnote="Shares reflect only line items entered in this scenario; unentered cost categories are never estimated automatically."
            >
              <div className="grid grid-cols-1 sm:grid-cols-12 gap-3 items-center">
                <div className="sm:col-span-6 h-52 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={costBreakdownChartData}
                        dataKey="cost"
                        nameKey="label"
                        cx="50%"
                        cy="50%"
                        innerRadius={48}
                        outerRadius={76}
                        paddingAngle={2}
                      >
                        {costBreakdownChartData.map((entry, idx) => (
                          <Cell
                            key={`${entry.label}-${entry.group}`}
                            fill={EXPENSE_DONUT_COLORS[idx % EXPENSE_DONUT_COLORS.length]}
                          />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
                <div className="sm:col-span-6 space-y-1.5 max-h-52 overflow-y-auto pr-1">
                  {costBreakdownChartData.map((entry, idx) => {
                    const pct = expenseShareTotal > 0 ? Math.round((entry.cost / expenseShareTotal) * 100) : 0;
                    const dotColor = EXPENSE_DONUT_COLORS[idx % EXPENSE_DONUT_COLORS.length];
                    return (
                      <div
                        key={`${entry.label}-${entry.group}`}
                        className="flex items-center justify-between gap-2 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] px-2.5 py-1.5 text-xs"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <span
                            className="h-2.5 w-2.5 shrink-0 rounded-full"
                            style={{ backgroundColor: dotColor }}
                            aria-hidden="true"
                          />
                          <span className="truncate font-medium text-[var(--ap-text-primary)] capitalize">
                            {entry.label}
                          </span>
                        </div>
                        <span className="ap-font-mono shrink-0 font-semibold text-[var(--ap-text-secondary)]">
                          {pct}% ({formatAmount(entry.cost, scenario.currency)})
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            </ChartContainer>

            <ChartContainer
              title="Break-Even Price Curve"
              subtitle="Net estimated return across sensitivity price steps"
              badge={{ label: 'Illustrative', tone: 'illustrative' }}
              empty={
                breakEvenChartData.length === 0
                  ? {
                      title: 'Break-even curve unavailable',
                      description: 'Enter yield/quantity and expected selling price to plot the break-even curve.',
                    }
                  : null
              }
            >
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={breakEvenChartData}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                    <XAxis dataKey="priceLabel" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <ReferenceLine y={0} stroke="#dc2626" strokeDasharray="4 4" />
                    <Line type="monotone" dataKey="netReturn" stroke="#2563eb" strokeWidth={2.5} dot={{ r: 3 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </ChartContainer>
          </div>
        </div>
      ) : null}

      {activeTab === 'sensitivity' ? (
        <div className="space-y-5">
          <Card title="Sensitivity Analysis (User-Adjustable Assumptions)" badge={<Badge tone="illustrative">Illustrative</Badge>}>
            <p className="text-xs text-[var(--ap-text-secondary)] mb-3">
              {activeEvaluation.sensitivity.disclaimer}
            </p>
            <ResponsiveTable caption="Selling price sensitivity table">
              <thead>
                <tr className="border-b border-[var(--ap-border-subtle)] text-[var(--ap-text-muted)]">
                  <th className="p-2">Price Change</th>
                  <th className="p-2">Adjusted Price</th>
                  <th className="p-2">Gross Revenue</th>
                  <th className="p-2">Total Cost</th>
                  <th className="p-2">Estimated Net Return</th>
                </tr>
              </thead>
              <tbody>
                {activeEvaluation.sensitivity.selling_price_sensitivity.map((pt) => (
                  <tr key={pt.delta_pct} className="border-b border-[var(--ap-border-subtle)]">
                    <td className="p-2 font-semibold">{pt.delta_pct >= 0 ? `+${pt.delta_pct}%` : `${pt.delta_pct}%`}</td>
                    <td className="p-2">{formatAmount(pt.adjusted_price_per_quintal, scenario.currency)}/qtl</td>
                    <td className="p-2">{formatAmount(pt.gross_revenue, scenario.currency)}</td>
                    <td className="p-2">{formatAmount(pt.total_cost, scenario.currency)}</td>
                    <td className="p-2 font-bold">{formatAmount(pt.net_estimated_return, scenario.currency)}</td>
                  </tr>
                ))}
              </tbody>
            </ResponsiveTable>
          </Card>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <Card title="Yield Sensitivity">
              {activeEvaluation.sensitivity.yield_sensitivity.length === 0 ? (
                <p className="text-xs text-[var(--ap-text-muted)]">Click &quot;Verify on Server&quot; while signed in to view multi-factor yield sensitivity.</p>
              ) : (
                <ul className="space-y-1.5 text-xs">
                  {activeEvaluation.sensitivity.yield_sensitivity.map((pt) => (
                    <li key={pt.delta_pct} className="flex justify-between gap-2 border-b border-[var(--ap-border-subtle)] py-1">
                      <span>{pt.delta_pct >= 0 ? `+${pt.delta_pct}%` : `${pt.delta_pct}%`} yield</span>
                      <span className="font-bold">{formatAmount(pt.net_estimated_return, scenario.currency)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            <Card title="Transport Sensitivity">
              {activeEvaluation.sensitivity.transportation_cost_sensitivity.length === 0 ? (
                <p className="text-xs text-[var(--ap-text-muted)]">Click &quot;Verify on Server&quot; while signed in to view transport cost sensitivity.</p>
              ) : (
                <ul className="space-y-1.5 text-xs">
                  {activeEvaluation.sensitivity.transportation_cost_sensitivity.map((pt) => (
                    <li key={pt.delta_pct} className="flex justify-between gap-2 border-b border-[var(--ap-border-subtle)] py-1">
                      <span>{pt.delta_pct >= 0 ? `+${pt.delta_pct}%` : `${pt.delta_pct}%`} transport</span>
                      <span className="font-bold">{formatAmount(pt.net_estimated_return, scenario.currency)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            <Card title="Cultivation Cost Sensitivity">
              {activeEvaluation.sensitivity.cultivation_cost_sensitivity.length === 0 ? (
                <p className="text-xs text-[var(--ap-text-muted)]">Click &quot;Verify on Server&quot; while signed in to view cultivation expense sensitivity.</p>
              ) : (
                <ul className="space-y-1.5 text-xs">
                  {activeEvaluation.sensitivity.cultivation_cost_sensitivity.map((pt) => (
                    <li key={pt.delta_pct} className="flex justify-between gap-2 border-b border-[var(--ap-border-subtle)] py-1">
                      <span>{pt.delta_pct >= 0 ? `+${pt.delta_pct}%` : `${pt.delta_pct}%`} cult cost</span>
                      <span className="font-bold">{formatAmount(pt.net_estimated_return, scenario.currency)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
        </div>
      ) : null}

      {activeTab === 'comparison' ? (
        <Card
          title="Side-by-Side Scenario Comparison"
          headerActions={
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" onClick={handleAddToComparison}>
                Add Current Scenario
              </Button>
              <Button size="sm" variant="primary" onClick={runScenarioComparison} disabled={comparisonLoading}>
                {comparisonLoading ? 'Comparing...' : 'Run Comparison'}
              </Button>
            </div>
          }
        >
          {comparisonError ? <ErrorState message={comparisonError} /> : null}
          {comparisonDrafts.length === 0 ? (
            <EmptyState
              title="No scenarios queued for comparison"
              description="Build a scenario in the planner and click 'Add to Compare' to evaluate different prices, transport costs, or markets side-by-side."
            />
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap gap-2">
                {comparisonDrafts.map((d, i) => (
                  <Badge key={i} tone="neutral">
                    {d.title}
                  </Badge>
                ))}
              </div>
              {comparisonResult ? (
                <>
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={comparisonResult.scenarios}>
                        <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                        <XAxis dataKey="title" tick={{ fontSize: 11 }} />
                        <YAxis tick={{ fontSize: 11 }} />
                        <Tooltip />
                        <Legend />
                        <Bar dataKey="gross_revenue" name="Gross Revenue" fill="#0d9488" />
                        <Bar dataKey="total_cost" name="Total Cost" fill="#d97706" />
                        <Bar dataKey="net_estimated_return" name="Net Return" fill="#2563eb" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <ResponsiveTable caption="Scenario comparison summary">
                    <thead>
                      <tr className="border-b border-[var(--ap-border-subtle)] text-[var(--ap-text-muted)]">
                        <th className="p-2">Scenario</th>
                        <th className="p-2">Gross Revenue</th>
                        <th className="p-2">Cultivation</th>
                        <th className="p-2">Selling</th>
                        <th className="p-2">Net Return</th>
                        <th className="p-2">Break-Even</th>
                      </tr>
                    </thead>
                    <tbody>
                      {comparisonResult.scenarios.map((row) => (
                        <tr key={row.index} className="border-b border-[var(--ap-border-subtle)]">
                          <td className="p-2 font-semibold">{row.title}</td>
                          <td className="p-2">{formatAmount(row.gross_revenue, comparisonResult.currency)}</td>
                          <td className="p-2">{formatAmount(row.total_cultivation_cost, comparisonResult.currency)}</td>
                          <td className="p-2">{formatAmount(row.total_selling_cost, comparisonResult.currency)}</td>
                          <td className="p-2 font-bold">{formatAmount(row.net_estimated_return, comparisonResult.currency)}</td>
                          <td className="p-2">{formatAmount(row.break_even_price_per_quintal, comparisonResult.currency)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </ResponsiveTable>
                </>
              ) : null}
            </div>
          )}
        </Card>
      ) : null}

      {activeTab === 'crossMandi' ? (
        <Card
          title="Cross-Mandi Illustrative Net Return Check"
          badge={<Badge tone="warning">Transport Required</Badge>}
          headerActions={
            <Button size="sm" variant="primary" iconLeft={<Scale size={14} />} onClick={runCrossMandiPreview} disabled={crossMandiLoading}>
              {crossMandiLoading ? 'Loading...' : 'Evaluate Observed Mandis'}
            </Button>
          }
        >
          <DataStateBanner
            tone="warning"
            title="A higher observed market price does not necessarily produce a higher net farm return."
            detail="AgroPulse never invents freight or mandi commissions and withholds net-profit market rankings unless per-market transport costs are supplied by the user."
          />
          {crossMandiError ? <ErrorState message={crossMandiError} /> : null}
          {crossMandiPreview ? (
            <div className="mt-4">
              <ResponsiveTable caption="Observed mandis paired with scenario economics">
                <thead>
                  <tr className="border-b border-[var(--ap-border-subtle)] text-[var(--ap-text-muted)]">
                    <th className="p-2">Market</th>
                    <th className="p-2">Observed Price</th>
                    <th className="p-2">Date</th>
                    <th className="p-2">Added Transport (INR)</th>
                    <th className="p-2">Illustrative Net Return</th>
                  </tr>
                </thead>
                <tbody>
                  {crossMandiPreview.markets.map((mk) => (
                    <tr key={mk.market_key} className="border-b border-[var(--ap-border-subtle)]">
                      <td className="p-2 font-semibold">{mk.market_name}, {mk.state}</td>
                      <td className="p-2">{formatInrCurrency(mk.observed_modal_price_inr_quintal ?? 0)}/qtl</td>
                      <td className="p-2">{mk.observation_date}</td>
                      <td className="p-2">
                        <input
                          id={`tr-${mk.market_key}`}
                          name={`tr-${mk.market_key}`}
                          aria-label={`Additional transport INR for ${mk.market_name}`}
                          type="number"
                          min={0}
                          placeholder="Enter transport"
                          value={transportOverrides[mk.market_key] ?? ''}
                          onChange={(e) => setTransportOverrides((p) => ({ ...p, [mk.market_key]: e.target.value }))}
                          className="w-32 min-h-[38px] rounded border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] px-2 text-xs"
                        />
                      </td>
                      <td className="p-2 font-bold">
                        {mk.illustrative_net_return_inr != null
                          ? formatInrCurrency(mk.illustrative_net_return_inr)
                          : 'Supply transport cost'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </ResponsiveTable>
            </div>
          ) : null}
        </Card>
      ) : null}

      {activeTab === 'saved' ? (
        <Card
          title="Saved Farm Economics Scenarios"
          subtitle={user ? `Signed in as ${user.display_name} (${user.role})` : 'Sign in required for personal scenario persistence'}
          headerActions={
            isAuthenticated ? (
              <Button size="sm" variant="secondary" iconLeft={<RefreshCw size={14} />} onClick={() => loadSavedScenarios()}>
                Refresh
              </Button>
            ) : null
          }
        >
          {savedError ? <ErrorState message={savedError} /> : null}
          {!isAuthenticated ? (
            <EmptyState
              title="Authentication required"
              description="Saved farm budgets are strictly private and user-owned. Sign in to save, reopen, edit, duplicate, or delete your scenarios."
              action={
                <Link to="/login" className="text-xs font-bold text-[var(--ap-accent-teal)] underline">
                  Go to Sign In
                </Link>
              }
            />
          ) : savedLoading ? (
            <LoadingState rows={3} label="Loading saved scenarios..." />
          ) : savedScenarios.length === 0 ? (
            <EmptyState
              title="No saved scenarios yet"
              description="Click 'Save Scenario' above after entering your farm parameters and expenses."
            />
          ) : (
            <div className="space-y-3">
              {savedScenarios.map((item) => (
                <div
                  key={item.id}
                  className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex flex-wrap items-center justify-between gap-3"
                >
                  <div className="min-w-0">
                    <div className="font-bold text-sm text-[var(--ap-text-primary)]">{item.title}</div>
                    <div className="text-xs text-[var(--ap-text-secondary)]">
                      Crop: {item.crop_id} · Net Return: {formatAmount(item.evaluation.metrics.net_estimated_return, item.scenario.currency)}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="primary"
                      onClick={() => {
                        setScenario(structuredClone(item.scenario));
                        setEditingScenarioId(item.id);
                        setServerEvaluation(item.evaluation);
                        setActiveTab('calculator');
                      }}
                    >
                      Open & Edit
                    </Button>
                    <Button size="sm" variant="secondary" iconLeft={<Copy size={13} />} onClick={() => handleDuplicateScenario(item)}>
                      Duplicate
                    </Button>
                    <Button size="sm" variant="danger" iconLeft={<Trash2 size={13} />} onClick={() => setDeleteTarget(item)}>
                      Delete
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      ) : null}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Saved Scenario"
        description={`Are you sure you want to permanently delete "${deleteTarget?.title ?? ''}"?`}
        confirmLabel="Delete Scenario"
        danger
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleDeleteScenario}
      />
    </div>
  );
};

export default FarmEconomicsView;
