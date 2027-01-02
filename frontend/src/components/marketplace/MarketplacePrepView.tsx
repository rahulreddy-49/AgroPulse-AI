import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Archive,
  ClipboardList,
  PackageCheck,
  Plus,
  Printer,
  RefreshCw,
  Scale,
  Trash2,
  Truck,
  Warehouse,
} from 'lucide-react';
import { fetchComparableCommodities } from '../../api/marketComparisonService';
import {
  createBuyerOffer,
  createDispatchNote,
  createLogisticsPlan,
  createProduceLot,
  createWarehousePlan,
  deleteBuyerOffer,
  deleteDispatchNote,
  deleteLogisticsPlan,
  deleteProduceLot,
  deleteWarehousePlan,
  fetchMarketplacePrepOverview,
  updateProduceLot,
} from '../../api/marketplacePrepService';
import { fetchWorkspaceOverview, searchCanonicalMarkets } from '../../api/workspaceService';
import type { ComparableCommodityItem } from '../../types/marketComparison';
import type {
  DispatchNoteItem,
  LogisticsCostEntry,
  MarketplacePrepOverview,
  OfferDeductionEntry,
  ProduceLotItem,
} from '../../types/marketplacePrep';
import type { CanonicalMarketCatalogItem, WorkspaceOverviewResponse } from '../../types/workspace';
import { formatInrCurrency } from '../../utils/formatters';
import { isRequestCancellation } from '../../utils/geoRequestLifecycle';
import {
  AgriVisualAsset,
  Badge,
  Button,
  Card,
  ConfirmDialog,
  DataStateBanner,
  DetailSheet,
  EmptyState,
  ErrorState,
  FormField,
  KpiCard,
  LoadingState,
  PageHeader,
  ResponsiveTable,
  SelectControl,
} from '../ui';

type PrepTab = 'lots' | 'dispatches' | 'offers' | 'logistics' | 'warehouses';

export const MarketplacePrepView: React.FC = () => {
  const [activeTab, setActiveTab] = useState<PrepTab>('lots');
  const [overview, setOverview] = useState<MarketplacePrepOverview | null>(null);
  const [workspaceOv, setWorkspaceOv] = useState<WorkspaceOverviewResponse | null>(null);
  const [commodities, setCommodities] = useState<ComparableCommodityItem[]>([]);
  const [markets, setMarkets] = useState<CanonicalMarketCatalogItem[]>([]);
  const [includeArchived, setIncludeArchived] = useState(false);

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [lotSearch, setLotSearch] = useState('');

  // Produce Lot form state
  const [lotCropId, setLotCropId] = useState('wheat');
  const [lotVariety, setLotVariety] = useState('');
  const [lotGrade, setLotGrade] = useState('');
  const [lotQty, setLotQty] = useState('10');
  const [lotUnit, setLotUnit] = useState<'quintal' | 'kg' | 'tonne'>('quintal');
  const [lotHarvestDate, setLotHarvestDate] = useState('');
  const [lotMarketId, setLotMarketId] = useState('');
  const [lotLocation, setLotLocation] = useState('');
  const [lotNotes, setLotNotes] = useState('');

  // Dispatch form state
  const [dispLotId, setDispLotId] = useState('');
  const [dispSource, setDispSource] = useState('');
  const [dispDest, setDispDest] = useState('');
  const [dispDestMarketId, setDispDestMarketId] = useState('');
  const [dispQty, setDispQty] = useState('10');
  const [dispUnit, setDispUnit] = useState<'quintal' | 'kg' | 'tonne'>('quintal');
  const [dispDate, setDispDate] = useState('2026-12-28');
  const [dispVehicle, setDispVehicle] = useState('');
  const [dispPackaging, setDispPackaging] = useState('');
  const [dispHandling, setDispHandling] = useState('');
  const [printDispatch, setPrintDispatch] = useState<DispatchNoteItem | null>(null);

  // Offer form state
  const [ofrLotId, setOfrLotId] = useState('');
  const [ofrBuyer, setOfrBuyer] = useState('');
  const [ofrPrice, setOfrPrice] = useState('');
  const [ofrPriceUnit, setOfrPriceUnit] = useState('INR/quintal');
  const [ofrQty, setOfrQty] = useState('10');
  const [ofrQtyUnit, setOfrQtyUnit] = useState<'quintal' | 'kg' | 'tonne'>('quintal');
  const [ofrDate, setOfrDate] = useState('2026-12-26');
  const [ofrMarketId, setOfrMarketId] = useState('');
  const [ofrDeductionLabel, setOfrDeductionLabel] = useState('');
  const [ofrDeductionAmt, setOfrDeductionAmt] = useState('');
  const [ofrDeductions, setOfrDeductions] = useState<OfferDeductionEntry[]>([]);
  const [ofrDedConfirmed, setOfrDedConfirmed] = useState(false);

  // Logistics form state
  const [logLotId, setLogLotId] = useState('');
  const [logTitle, setLogTitle] = useState('Mandi Dispatch Logistics Plan');
  const [logCategory, setLogCategory] = useState('transport');
  const [logAmt, setLogAmt] = useState('');
  const [logDesc, setLogDesc] = useState('');
  const [logCosts, setLogCosts] = useState<LogisticsCostEntry[]>([]);
  const [logComplete, setLogComplete] = useState(false);

  // Warehouse form state
  const [whLotId, setWhLotId] = useState('');
  const [whName, setWhName] = useState('');
  const [whLoc, setWhLoc] = useState('');
  const [whQty, setWhQty] = useState('10');
  const [whUnit, setWhUnit] = useState<'quintal' | 'kg' | 'tonne'>('quintal');
  const [whDays, setWhDays] = useState('30');
  const [whConditions, setWhConditions] = useState('');
  const [whCharge, setWhCharge] = useState('');
  const [whChargeBasis, setWhChargeBasis] = useState('');

  // Confirmation modal state
  const [confirmDelete, setConfirmDelete] = useState<{
    kind: 'lot' | 'dispatch' | 'offer' | 'logistics' | 'warehouse';
    id: string;
    label: string;
  } | null>(null);

  const loadData = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      try {
        const ov = await fetchMarketplacePrepOverview(includeArchived, signal);
        setOverview(ov);
        if (ov.lots.length > 0) {
          const firstId = ov.lots[0].id;
          setDispLotId((p) => p || firstId);
          setOfrLotId((p) => p || firstId);
          setLogLotId((p) => p || firstId);
          setWhLotId((p) => p || firstId);
        }
      } catch (err) {
        if (!isRequestCancellation(err, signal)) {
          setError('Unable to load marketplace preparation records.');
        }
      } finally {
        setLoading(false);
      }
    },
    [includeArchived]
  );

  useEffect(() => {
    const controller = new AbortController();
    loadData(controller.signal);
    fetchWorkspaceOverview(controller.signal)
      .then((w) => {
        setWorkspaceOv(w);
        const defCrop = w.saved_crops.find((c) => c.is_default) ?? w.saved_crops[0];
        if (defCrop) setLotCropId(defCrop.canonical_crop_id);
        if (w.saved_markets[0]) setLotMarketId(w.saved_markets[0].canonical_market_id);
      })
      .catch(() => {});
    fetchComparableCommodities({ min_markets: 1, limit: 100 }, controller.signal)
      .then((r) => setCommodities(r.items ?? []))
      .catch(() => {});
    searchCanonicalMarkets({ limit: 40 }, controller.signal)
      .then((m) => setMarkets(m))
      .catch(() => {});
    return () => controller.abort();
  }, [loadData]);

  const filteredLots = useMemo(() => {
    const list = overview?.lots ?? [];
    const q = lotSearch.trim().toLowerCase();
    if (!q) return list;
    return list.filter(
      (l) =>
        l.crop_display_name.toLowerCase().includes(q) ||
        l.variety.toLowerCase().includes(q) ||
        l.farm_location.toLowerCase().includes(q) ||
        l.status.toLowerCase().includes(q)
    );
  }, [overview?.lots, lotSearch]);

  const lotSelectOptions = useMemo(
    () =>
      (overview?.lots ?? []).map((l) => ({
        value: l.id,
        label: `${l.crop_display_name}${l.variety ? ` (${l.variety})` : ''} — ${l.quantity} ${l.quantity_unit}`,
      })),
    [overview?.lots]
  );

  const handleCreateLot = async () => {
    const q = Number(lotQty);
    if (!Number.isFinite(q) || q <= 0) {
      setError('Lot quantity must be greater than zero.');
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await createProduceLot({
        canonical_crop_id: lotCropId,
        variety: lotVariety.trim(),
        grade: lotGrade.trim(),
        quantity: q,
        quantity_unit: lotUnit,
        harvest_date: lotHarvestDate.trim(),
        quality_notes: lotNotes.trim(),
        canonical_market_id: lotMarketId,
        farm_location: lotLocation.trim(),
      });
      setLotNotes('');
      setNotice('Produce lot draft created.');
      await loadData();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to create produce lot.');
    } finally {
      setBusy(false);
    }
  };

  const handleMarkLotStatus = async (lot: ProduceLotItem, nextStatus: 'READY' | 'ARCHIVED') => {
    setBusy(true);
    setError(null);
    try {
      await updateProduceLot(lot.id, { status: nextStatus });
      setNotice(`Lot updated to ${nextStatus}.`);
      await loadData();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to update lot status.');
    } finally {
      setBusy(false);
    }
  };

  const handleCreateDispatch = async () => {
    if (!dispLotId || !dispSource.trim() || !dispDest.trim()) {
      setError('Select a lot and enter both source and destination locations.');
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await createDispatchNote({
        lot_id: dispLotId,
        source_location: dispSource.trim(),
        destination_location: dispDest.trim(),
        destination_market_id: dispDestMarketId,
        dispatch_quantity: Number(dispQty) || 0,
        quantity_unit: dispUnit,
        planned_dispatch_date: dispDate,
        vehicle_details: dispVehicle.trim(),
        packaging_notes: dispPackaging.trim(),
        handling_notes: dispHandling.trim(),
      });
      setDispVehicle('');
      setDispPackaging('');
      setNotice('Internal dispatch preparation note saved.');
      await loadData();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to create dispatch note.');
    } finally {
      setBusy(false);
    }
  };

  const handleAddOfferDeduction = () => {
    const amt = Number(ofrDeductionAmt);
    if (!ofrDeductionLabel.trim() || !Number.isFinite(amt) || amt < 0) {
      setError('Enter a deduction label and non-negative amount.');
      return;
    }
    setOfrDeductions((prev) => [...prev, { label: ofrDeductionLabel.trim(), amount: amt, currency: 'INR' }]);
    setOfrDeductionLabel('');
    setOfrDeductionAmt('');
  };

  const handleCreateOffer = async () => {
    const price = Number(ofrPrice);
    const qty = Number(ofrQty);
    if (!ofrLotId || !ofrBuyer.trim() || !Number.isFinite(price) || price <= 0 || !Number.isFinite(qty) || qty <= 0) {
      setError('Enter lot, buyer reference, positive offered price, and positive quantity.');
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await createBuyerOffer({
        lot_id: ofrLotId,
        buyer_reference: ofrBuyer.trim(),
        offered_price: price,
        price_unit: ofrPriceUnit,
        currency: 'INR',
        offered_quantity: qty,
        quantity_unit: ofrQtyUnit,
        offer_date: ofrDate,
        deductions: ofrDeductions,
        deductions_confirmed: ofrDedConfirmed,
        reference_market_id: ofrMarketId,
      });
      setOfrBuyer('');
      setOfrPrice('');
      setOfrDeductions([]);
      setOfrDedConfirmed(false);
      setNotice('Manual buyer offer recorded cleanly.');
      await loadData();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to save buyer offer.');
    } finally {
      setBusy(false);
    }
  };

  const handleAddLogisticsLine = () => {
    const amt = Number(logAmt);
    if (!Number.isFinite(amt) || amt < 0) {
      setError('Enter a non-negative logistics cost amount.');
      return;
    }
    setLogCosts((prev) => [...prev, { category: logCategory, description: logDesc.trim(), amount: amt, currency: 'INR' }]);
    setLogAmt('');
    setLogDesc('');
  };

  const handleCreateLogistics = async () => {
    if (!logLotId || !logTitle.trim()) {
      setError('Select a lot and enter a logistics plan title.');
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await createLogisticsPlan({
        lot_id: logLotId,
        title: logTitle.trim(),
        currency: 'INR',
        costs: logCosts,
        costs_complete: logComplete,
      });
      setLogCosts([]);
      setLogComplete(false);
      setNotice('Logistics cost plan saved.');
      await loadData();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to save logistics plan.');
    } finally {
      setBusy(false);
    }
  };

  const handleCreateWarehouse = async () => {
    const q = Number(whQty);
    const d = Number(whDays);
    if (!whLotId || !whName.trim() || !Number.isFinite(q) || q <= 0 || !Number.isFinite(d) || d <= 0) {
      setError('Enter lot, warehouse name, positive quantity, and duration days.');
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await createWarehousePlan({
        lot_id: whLotId,
        warehouse_name: whName.trim(),
        warehouse_location: whLoc.trim(),
        planned_quantity: q,
        quantity_unit: whUnit,
        duration_days: d,
        storage_conditions: whConditions.trim(),
        estimated_charge: whCharge.trim() !== '' ? Number(whCharge) : null,
        currency: 'INR',
        charge_basis: whChargeBasis.trim(),
      });
      setWhName('');
      setWhCharge('');
      setNotice('User-entered warehouse preparation plan saved.');
      await loadData();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to save warehouse plan.');
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!confirmDelete) return;
    setBusy(true);
    setError(null);
    try {
      if (confirmDelete.kind === 'lot') await deleteProduceLot(confirmDelete.id);
      else if (confirmDelete.kind === 'dispatch') await deleteDispatchNote(confirmDelete.id);
      else if (confirmDelete.kind === 'offer') await deleteBuyerOffer(confirmDelete.id);
      else if (confirmDelete.kind === 'logistics') await deleteLogisticsPlan(confirmDelete.id);
      else await deleteWarehousePlan(confirmDelete.id);
      setNotice(`Deleted ${confirmDelete.label}.`);
      setConfirmDelete(null);
      await loadData();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Delete failed.');
    } finally {
      setBusy(false);
    }
  };

  if (loading && !overview) {
    return <LoadingState rows={5} label="Loading marketplace preparation workspace..." />;
  }

  return (
    <div className="space-y-5 min-w-0">
      <PageHeader
        title="Produce Lots, Trade Prep & Buyer Offers"
        subtitle="Image-led commodity preparation, internal dispatch checklists, manual buyer offer evaluation, and user-entered logistics & storage plans."
        heroScene="mandi-market"
        statusBadge={{
          label: overview ? `${overview.lots.length} Recorded Lots` : 'Preparation Hub',
          tone: 'verified',
        }}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <AgriVisualAsset variant="crop" commodity={lotCropId} size="sm" photo />
            <Button size="sm" variant="secondary" iconLeft={<RefreshCw size={13} />} onClick={() => loadData()}>
              Refresh Prep Data
            </Button>
          </div>
        }
      />

      <DataStateBanner
        tone="warning"
        title="Internal Pre-Mandi Preparation Workspace (Not an Authorized e-NAM / Payment Platform)"
        detail="All produce lots, dispatch notes, manual buyer offers, logistics estimates, and warehouse plans remain user-entered internal preparation records. AgroPulse does not execute live bids, escrow clearing, e-NAM transit permits, or WDRA storage certifications."
        action={
          <Button size="sm" variant="secondary" iconLeft={<RefreshCw size={13} />} onClick={() => loadData()}>
            Refresh
          </Button>
        }
      />

      {/* Reference 04 Live Preparation Summary KPIs (Strict Real Counts Only) */}
      <section aria-label="Marketplace preparation metrics" className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3.5">
        <KpiCard
          title="Produce Lots Drafted"
          value={overview ? String(overview.lots.length) : null}
          unitLabel="lots"
          caption={
            overview
              ? `${overview.lots.filter((l) => l.status === 'READY').length} Ready for dispatch`
              : 'Loading saved lots'
          }
          provenance={{ label: 'User Workspace DB', tone: 'verified' }}
          icon={<PackageCheck size={16} />}
          tone="teal"
        />
        <KpiCard
          title="Dispatch Prep Notes"
          value={overview ? String(overview.dispatches.length) : null}
          unitLabel="notes"
          caption="Printable internal dispatch sheets"
          provenance={{ label: 'Internal Prep Only', tone: 'info' }}
          icon={<ClipboardList size={16} />}
          tone="blue"
        />
        <KpiCard
          title="Manual Buyer Offers"
          value={overview ? String(overview.offers.length) : null}
          unitLabel="quotes"
          caption="Compared vs historical AGMARKNET"
          provenance={{ label: 'Manual User Quotes', tone: 'illustrative' }}
          icon={<Scale size={16} />}
          tone="gold"
        />
        <KpiCard
          title="Logistics & Storage Plans"
          value={
            overview
              ? String(overview.logistics_plans.length + overview.warehouse_plans.length)
              : null
          }
          unitLabel="plans"
          caption={
            overview
              ? `${overview.logistics_plans.length} transport · ${overview.warehouse_plans.length} warehouse`
              : 'Loading plans'
          }
          provenance={{ label: 'User Estimates', tone: 'neutral' }}
          icon={<Warehouse size={16} />}
          tone="violet"
        />
      </section>

      {error ? <ErrorState message={error} onRetry={() => loadData()} /> : null}
      {notice ? (
        <div role="status" className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-success-border)] bg-[var(--ap-status-success-bg)] px-3.5 py-2.5 text-xs font-semibold text-[var(--ap-status-success)]">
          {notice}
        </div>
      ) : null}

      {/* Navigation Strip & Cross-Module Links */}
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex flex-wrap gap-2">
            {(
              [
                ['lots', `Produce Lots (${overview?.lots.length ?? 0})`],
                ['dispatches', `Dispatch Prep (${overview?.dispatches.length ?? 0})`],
                ['offers', `Buyer Offers (${overview?.offers.length ?? 0})`],
                ['logistics', `Logistics (${overview?.logistics_plans.length ?? 0})`],
                ['warehouses', `Warehouse Prep (${overview?.warehouse_plans.length ?? 0})`],
              ] as const
            ).map(([k, lbl]) => (
              <Button key={k} size="sm" variant={activeTab === k ? 'primary' : 'secondary'} onClick={() => setActiveTab(k)}>
                {lbl}
              </Button>
            ))}
          </div>
          <div className="flex flex-wrap gap-3 text-xs font-bold">
            <Link to="/workspace" className="text-[var(--ap-accent-teal)] underline">My Workspace</Link>
            <Link to="/farm-economics" className="text-[var(--ap-accent-blue)] underline">Farm Economics</Link>
            <Link to="/markets/compare" className="text-[var(--ap-accent-teal)] underline">Compare Mandis</Link>
          </div>
        </div>
      </Card>

      {/* TAB 1: PRODUCE LOTS */}
      {activeTab === 'lots' ? (
        <div className="space-y-5">
          <Card
            title="Register Produce Lot Draft"
            subtitle="Validated against canonical crops and verified varieties/grades."
            badge={<Badge tone="neutral">User Entered</Badge>}
            headerActions={
              <div className="flex items-center gap-2">
                <AgriVisualAsset variant="crop" commodity={lotCropId} size="sm" photo />
                <span className="text-xs font-semibold text-[var(--ap-text-secondary)] capitalize">{lotCropId}</span>
              </div>
            }
          >
            {/* Reference 04 Quick Visual Commodity Tile Selector */}
            <div className="mb-4 space-y-2">
              <span className="block text-[11px] font-bold uppercase tracking-wider text-[var(--ap-text-muted)]">
                Quick Visual Commodity Picker
              </span>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
                {(commodities.length > 0
                  ? commodities.slice(0, 6).map((c) => ({ id: c.canonical_crop_id, label: c.display_name }))
                  : [
                      { id: 'wheat', label: 'Wheat' },
                      { id: 'turmeric', label: 'Turmeric' },
                      { id: 'tomato', label: 'Tomato' },
                      { id: 'cotton', label: 'Cotton' },
                      { id: 'rice', label: 'Rice' },
                      { id: 'onion', label: 'Onion' },
                    ]
                ).map((item) => {
                  const selected = lotCropId === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setLotCropId(item.id)}
                      className={`min-h-[48px] rounded-[var(--ap-radius-md)] border p-2 flex items-center gap-2.5 text-left transition-colors cursor-pointer ${
                        selected
                          ? 'bg-[var(--ap-nav-active-bg)] border-[var(--ap-accent-teal)] text-[var(--ap-nav-active-text)]'
                          : 'bg-[var(--ap-bg-subtle)] border-[var(--ap-border-subtle)] text-[var(--ap-text-primary)] hover:border-[var(--ap-border-strong)]'
                      }`}
                    >
                      <AgriVisualAsset variant="crop" commodity={item.label} size="sm" photo />
                      <span className="text-xs font-bold truncate">{item.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {workspaceOv && workspaceOv.saved_crops.length > 0 ? (
              <div className="mb-3 flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] font-semibold text-[var(--ap-text-muted)]">From My Crops:</span>
                {workspaceOv.saved_crops.slice(0, 5).map((sc) => (
                  <Button
                    key={sc.id}
                    size="sm"
                    variant="subtle"
                    onClick={() => {
                      setLotCropId(sc.canonical_crop_id);
                      setLotVariety(sc.preferred_variety);
                      setLotGrade(sc.preferred_grade);
                    }}
                  >
                    {sc.display_name}{sc.preferred_variety ? ` (${sc.preferred_variety})` : ''}
                  </Button>
                ))}
              </div>
            ) : null}

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <SelectControl
                id="lot-crop"
                label="Canonical Crop"
                value={lotCropId}
                options={
                  commodities.length > 0
                    ? commodities.map((c) => ({ value: c.canonical_crop_id, label: c.display_name }))
                    : [{ value: 'wheat', label: 'Wheat' }, { value: 'turmeric', label: 'Turmeric' }, { value: 'rice', label: 'Rice' }]
                }
                onChange={(e) => setLotCropId(e.target.value)}
              />
              <FormField id="lot-variety" label="Variety (Verified / Opt)" inputProps={{ value: lotVariety, placeholder: 'e.g. Dara', onChange: (e) => setLotVariety(e.target.value) }} />
              <FormField id="lot-grade" label="Grade (Verified / Opt)" inputProps={{ value: lotGrade, placeholder: 'e.g. FAQ', onChange: (e) => setLotGrade(e.target.value) }} />
              <FormField id="lot-qty" label="Quantity" inputProps={{ type: 'number', min: 0.01, step: '0.5', value: lotQty, onChange: (e) => setLotQty(e.target.value) }} />
              <SelectControl
                id="lot-unit"
                label="Unit"
                value={lotUnit}
                options={[{ value: 'quintal', label: 'Quintal (100 kg)' }, { value: 'kg', label: 'Kilogram (kg)' }, { value: 'tonne', label: 'Metric Tonne' }]}
                onChange={(e) => setLotUnit(e.target.value as 'quintal' | 'kg' | 'tonne')}
              />
              <FormField id="lot-harvest-date" label="Harvest Date" inputProps={{ type: 'date', value: lotHarvestDate, onChange: (e) => setLotHarvestDate(e.target.value) }} />
              <SelectControl
                id="lot-market"
                label="Target Market (Optional)"
                value={lotMarketId}
                options={[{ value: '', label: 'None specified' }, ...markets.map((m) => ({ value: m.canonical_market_id, label: `${m.market_name} (${m.state})` }))]}
                onChange={(e) => setLotMarketId(e.target.value)}
              />
              <FormField id="lot-location" label="Farm Location" inputProps={{ value: lotLocation, placeholder: 'Village / District', onChange: (e) => setLotLocation(e.target.value) }} />
            </div>
            <div className="mt-3 grid grid-cols-1 sm:grid-cols-12 gap-3 items-end">
              <div className="sm:col-span-9">
                <FormField id="lot-notes" label="Quality / Moisture Notes" inputProps={{ value: lotNotes, placeholder: 'Moisture, bagging or grading remarks', onChange: (e) => setLotNotes(e.target.value) }} />
              </div>
              <div className="sm:col-span-3">
                <Button fullWidth size="md" variant="primary" iconLeft={<Plus size={14} />} onClick={handleCreateLot} disabled={busy}>
                  Create Produce Lot
                </Button>
              </div>
            </div>
          </Card>

          <Card
            title="Saved Produce Lots"
            headerActions={
              <div className="flex flex-wrap items-center gap-2">
                <label className="inline-flex items-center gap-1.5 text-xs cursor-pointer">
                  <input id="lot-show-arch" name="show_archived" type="checkbox" checked={includeArchived} onChange={(e) => setIncludeArchived(e.target.checked)} />
                  Show Archived
                </label>
              </div>
            }
          >
            <div className="mb-3 max-w-sm">
              <FormField id="lot-search" label="Filter Lots" inputProps={{ value: lotSearch, placeholder: 'Filter crop, variety, status...', onChange: (e) => setLotSearch(e.target.value) }} />
            </div>
            {filteredLots.length === 0 ? (
              <EmptyState title="No produce lots recorded" description="Create a produce lot draft above to start dispatch, offer comparison, logistics, or warehouse preparation." />
            ) : (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                {filteredLots.map((lot) => (
                  <div
                    key={lot.id}
                    className="rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3.5 flex flex-wrap items-center justify-between gap-3"
                  >
                    <div className="flex items-start gap-3 min-w-0 flex-1">
                      <AgriVisualAsset variant="crop" commodity={lot.crop_display_name} size="md" photo />
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-bold text-sm text-[var(--ap-text-primary)]">{lot.crop_display_name}</span>
                          {lot.variety ? <Badge tone="neutral">{lot.variety} / {lot.grade || 'Std'}</Badge> : null}
                          <Badge tone={lot.status === 'READY' ? 'verified' : lot.status === 'ARCHIVED' ? 'warning' : 'info'}>{lot.status}</Badge>
                        </div>
                        <p className="text-xs text-[var(--ap-text-secondary)] mt-1">
                          {lot.quantity} {lot.quantity_unit} ({lot.normalized_quintals} qtl)
                          {lot.farm_location ? ` · ${lot.farm_location}` : ''}
                          {lot.harvest_date ? ` · Harvested ${lot.harvest_date}` : ''}
                        </p>
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {lot.status === 'DRAFT' ? (
                        <Button size="sm" variant="secondary" onClick={() => handleMarkLotStatus(lot, 'READY')} disabled={busy}>
                          Mark Ready
                        </Button>
                      ) : null}
                      {lot.status !== 'ARCHIVED' ? (
                        <Button size="sm" variant="subtle" iconLeft={<Archive size={13} />} onClick={() => handleMarkLotStatus(lot, 'ARCHIVED')} disabled={busy}>
                          Archive
                        </Button>
                      ) : null}
                      <Button size="sm" variant="danger" aria-label={`Delete lot ${lot.crop_display_name}`} onClick={() => setConfirmDelete({ kind: 'lot', id: lot.id, label: lot.crop_display_name })} disabled={busy}>
                        <Trash2 size={13} />
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      ) : null}

      {/* TAB 2: DISPATCH PREPARATION */}
      {activeTab === 'dispatches' ? (
        <div className="space-y-5 min-w-0">
          <Card title="Internal Dispatch Preparation Note" subtitle="Internal preparation notes only — NOT an official e-NAM permit or government transit receipt." badge={<Badge tone="warning">Internal Prep Doc</Badge>}>
            {lotSelectOptions.length === 0 ? (
              <EmptyState title="Create a produce lot first" description="Link dispatch notes to one of your saved produce lots." />
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end min-w-0">
                <SelectControl id="disp-lot" label="Produce Lot" value={dispLotId} options={lotSelectOptions} onChange={(e) => setDispLotId(e.target.value)} />
                <FormField id="disp-source" label="Source Location" inputProps={{ value: dispSource, placeholder: 'Farm / Godown', onChange: (e) => setDispSource(e.target.value) }} />
                <FormField id="disp-dest" label="Destination" inputProps={{ value: dispDest, placeholder: 'Mandi / Buyer Yard', onChange: (e) => setDispDest(e.target.value) }} />
                <SelectControl
                  id="disp-mkt"
                  label="Destination Mandi (Opt)"
                  value={dispDestMarketId}
                  options={[{ value: '', label: 'None specified' }, ...markets.map((m) => ({ value: m.canonical_market_id, label: `${m.market_name} (${m.state})` }))]}
                  onChange={(e) => setDispDestMarketId(e.target.value)}
                />
                <FormField id="disp-qty" label="Dispatch Quantity" inputProps={{ type: 'number', min: 0.01, value: dispQty, onChange: (e) => setDispQty(e.target.value) }} />
                <SelectControl id="disp-unit" label="Unit" value={dispUnit} options={[{ value: 'quintal', label: 'Quintal' }, { value: 'kg', label: 'Kg' }, { value: 'tonne', label: 'Tonne' }]} onChange={(e) => setDispUnit(e.target.value as 'quintal' | 'kg' | 'tonne')} />
                <FormField id="disp-date" label="Planned Date" inputProps={{ type: 'date', value: dispDate, onChange: (e) => setDispDate(e.target.value) }} />
                <FormField id="disp-vehicle" label="Vehicle & Driver Notes" inputProps={{ value: dispVehicle, placeholder: 'Tractor / Mini Truck', onChange: (e) => setDispVehicle(e.target.value) }} />
                <FormField id="disp-pack" label="Packaging Notes" inputProps={{ value: dispPackaging, placeholder: '50 kg gunny bags', onChange: (e) => setDispPackaging(e.target.value) }} />
                <FormField id="disp-hand" label="Handling Instructions" inputProps={{ value: dispHandling, placeholder: 'Keep dry / weighbridge', onChange: (e) => setDispHandling(e.target.value) }} />
                <div className="sm:col-span-2">
                  <Button fullWidth variant="primary" iconLeft={<ClipboardList size={14} />} onClick={handleCreateDispatch} disabled={busy}>
                    Save Internal Dispatch Note
                  </Button>
                </div>
              </div>
            )}
          </Card>

          <Card title="Prepared Dispatch Notes">
            {(overview?.dispatches.length ?? 0) === 0 ? (
              <EmptyState title="No dispatch preparation notes" description="Prepared internal dispatch records and printable summaries appear here." />
            ) : (
              <div className="space-y-2.5">
                {overview?.dispatches.map((d) => (
                  <div key={d.id} className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex flex-wrap items-center justify-between gap-2.5">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-bold text-sm">{d.source_location} → {d.destination_location}</span>
                        <Badge tone="warning">Internal Prep Only</Badge>
                      </div>
                      <p className="text-xs text-[var(--ap-text-secondary)] mt-0.5">
                        Qty: {d.dispatch_quantity} {d.quantity_unit} · Planned: {d.planned_dispatch_date}
                        {d.vehicle_details ? ` · ${d.vehicle_details}` : ''}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      <Button size="sm" variant="secondary" iconLeft={<Printer size={13} />} onClick={() => setPrintDispatch(d)}>
                        Print Summary
                      </Button>
                      <Button size="sm" variant="danger" aria-label={`Delete dispatch ${d.id}`} onClick={() => setConfirmDelete({ kind: 'dispatch', id: d.id, label: 'dispatch note' })} disabled={busy}>
                        <Trash2 size={13} />
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      ) : null}

      {/* TAB 3: BUYER OFFER EVALUATION */}
      {activeTab === 'offers' ? (
        <div className="space-y-5">
          <Card title="Record Manual Buyer Offer" subtitle="Manual offers are unverified user inputs. Net realization stays withheld unless deductions and logistics costs are confirmed." badge={<Badge tone="illustrative">Manual Offer Input</Badge>}>
            {lotSelectOptions.length === 0 ? (
              <EmptyState title="Create a produce lot first" description="Link buyer offers to one of your saved produce lots." />
            ) : (
              <div className="space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                  <SelectControl id="ofr-lot" label="Produce Lot" value={ofrLotId} options={lotSelectOptions} onChange={(e) => setOfrLotId(e.target.value)} />
                  <FormField id="ofr-buyer" label="Buyer Name / Ref" inputProps={{ value: ofrBuyer, placeholder: 'e.g. Local Trader #1', onChange: (e) => setOfrBuyer(e.target.value) }} />
                  <FormField id="ofr-price" label="Offered Price" inputProps={{ type: 'number', min: 1, value: ofrPrice, placeholder: 'e.g. 2600', onChange: (e) => setOfrPrice(e.target.value) }} />
                  <SelectControl id="ofr-punit" label="Price Unit" value={ofrPriceUnit} options={[{ value: 'INR/quintal', label: 'INR / Quintal' }, { value: 'INR/kg', label: 'INR / Kg' }, { value: 'INR/tonne', label: 'INR / Tonne' }]} onChange={(e) => setOfrPriceUnit(e.target.value)} />
                  <FormField id="ofr-qty" label="Offered Quantity" inputProps={{ type: 'number', min: 0.01, value: ofrQty, onChange: (e) => setOfrQty(e.target.value) }} />
                  <SelectControl id="ofr-qunit" label="Qty Unit" value={ofrQtyUnit} options={[{ value: 'quintal', label: 'Quintal' }, { value: 'kg', label: 'Kg' }, { value: 'tonne', label: 'Tonne' }]} onChange={(e) => setOfrQtyUnit(e.target.value as 'quintal' | 'kg' | 'tonne')} />
                  <FormField id="ofr-date" label="Offer Date" inputProps={{ type: 'date', value: ofrDate, onChange: (e) => setOfrDate(e.target.value) }} />
                  <SelectControl
                    id="ofr-mkt"
                    label="Compare vs Observed Mandi (Opt)"
                    value={ofrMarketId}
                    options={[{ value: '', label: 'Use lot default market' }, ...markets.map((m) => ({ value: m.canonical_market_id, label: `${m.market_name} (${m.state})` }))]}
                    onChange={(e) => setOfrMarketId(e.target.value)}
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-12 gap-2 items-end">
                  <div className="sm:col-span-5">
                    <FormField id="ofr-ded-label" label="Deduction Label (Commission, Hamali, Moisture Cut)" inputProps={{ value: ofrDeductionLabel, placeholder: 'e.g. Weighing & Hamali', onChange: (e) => setOfrDeductionLabel(e.target.value) }} />
                  </div>
                  <div className="sm:col-span-4">
                    <FormField id="ofr-ded-amt" label="Amount (INR)" inputProps={{ type: 'number', min: 0, value: ofrDeductionAmt, placeholder: '0', onChange: (e) => setOfrDeductionAmt(e.target.value) }} />
                  </div>
                  <div className="sm:col-span-3">
                    <Button fullWidth variant="secondary" onClick={handleAddOfferDeduction}>Add Deduction</Button>
                  </div>
                </div>

                {ofrDeductions.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {ofrDeductions.map((d, i) => (
                      <Badge key={i} tone="neutral">{d.label}: {formatInrCurrency(d.amount)}</Badge>
                    ))}
                  </div>
                ) : null}

                <div className="flex flex-wrap items-center justify-between gap-3">
                  <label htmlFor="ofr-ded-confirmed" className="inline-flex items-center gap-2 text-xs font-medium cursor-pointer">
                    <input id="ofr-ded-confirmed" name="deductions_confirmed" type="checkbox" checked={ofrDedConfirmed} onChange={(e) => setOfrDedConfirmed(e.target.checked)} />
                    Confirm all expected buyer deductions for this offer have been entered above
                  </label>
                  <Button variant="primary" iconLeft={<Scale size={14} />} onClick={handleCreateOffer} disabled={busy}>
                    Save Manual Offer
                  </Button>
                </div>
              </div>
            )}
          </Card>

          <Card title="Buyer Offer Comparison vs Verified Market Observations">
            {(overview?.offers.length ?? 0) === 0 ? (
              <EmptyState title="No buyer offers recorded" description="Enter manual buyer offers above to evaluate gross value, deductions, and historical mandi spread." />
            ) : (
              <ResponsiveTable caption="Buyer offer comparison">
                <thead>
                  <tr className="border-b border-[var(--ap-border-subtle)] text-[var(--ap-text-muted)]">
                    <th className="p-2">Buyer (Manual)</th>
                    <th className="p-2">Price / Qtl</th>
                    <th className="p-2">Verified Benchmark</th>
                    <th className="p-2">Gross Value</th>
                    <th className="p-2">Deductions</th>
                    <th className="p-2">Net Realization</th>
                    <th className="p-2">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {overview?.offers.map((o) => (
                    <tr key={o.id} className="border-b border-[var(--ap-border-subtle)]">
                      <td className="p-2">
                        <div className="font-bold">{o.buyer_reference}</div>
                        <div className="text-[11px] text-[var(--ap-text-muted)]">Offer {o.offer_date} · Unverified Input</div>
                      </td>
                      <td className="p-2 font-semibold">{formatInrCurrency(o.normalized_price_per_quintal)}/qtl</td>
                      <td className="p-2 text-xs">
                        {o.observed_market_benchmark ? (
                          <div>
                            <span className="font-semibold">{formatInrCurrency(o.observed_market_benchmark.modal_price)}/qtl</span>
                            <div className="text-[11px] text-[var(--ap-text-muted)]">Observed {o.observed_market_benchmark.arrival_date}</div>
                          </div>
                        ) : 'No exact benchmark'}
                      </td>
                      <td className="p-2 font-semibold">{formatInrCurrency(o.gross_offer_value)}</td>
                      <td className="p-2">-{formatInrCurrency(o.total_deductions)}</td>
                      <td className="p-2">
                        {o.estimated_net_realization != null ? (
                          <span className="font-bold text-[var(--ap-status-success)]">{formatInrCurrency(o.estimated_net_realization)}</span>
                        ) : (
                          <span className="text-xs font-semibold text-[var(--ap-status-warning)]">
                            Withheld ({o.missing_cost_requirements.join(', ')})
                          </span>
                        )}
                      </td>
                      <td className="p-2">
                        <Button size="sm" variant="danger" aria-label={`Delete offer ${o.buyer_reference}`} onClick={() => setConfirmDelete({ kind: 'offer', id: o.id, label: o.buyer_reference })}>
                          <Trash2 size={13} />
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </ResponsiveTable>
            )}
          </Card>
        </div>
      ) : null}

      {/* TAB 4: LOGISTICS COST PLANNER */}
      {activeTab === 'logistics' ? (
        <div className="space-y-5">
          <Card title="Logistics Cost Planner (User-Entered Estimates)" subtitle="No transport rates or distances are invented. Marking a plan complete enables net-realization estimates on linked buyer offers." badge={<Badge tone="neutral">Estimate Only</Badge>}>
            {lotSelectOptions.length === 0 ? (
              <EmptyState title="Create a produce lot first" description="Attach user-entered transport, loading, packaging, and storage costs to a produce lot." />
            ) : (
              <div className="space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <SelectControl id="log-lot" label="Produce Lot" value={logLotId} options={lotSelectOptions} onChange={(e) => setLogLotId(e.target.value)} />
                  <FormField id="log-title" label="Plan Title" inputProps={{ value: logTitle, onChange: (e) => setLogTitle(e.target.value) }} />
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-12 gap-2 items-end">
                  <div className="sm:col-span-3">
                    <SelectControl
                      id="log-cat"
                      label="Category"
                      value={logCategory}
                      options={[
                        { value: 'transport', label: 'Transport' },
                        { value: 'loading', label: 'Loading' },
                        { value: 'unloading', label: 'Unloading' },
                        { value: 'packaging', label: 'Packaging' },
                        { value: 'handling', label: 'Handling' },
                        { value: 'storage', label: 'Storage' },
                        { value: 'other', label: 'Other' },
                      ]}
                      onChange={(e) => setLogCategory(e.target.value)}
                    />
                  </div>
                  <div className="sm:col-span-4">
                    <FormField id="log-desc" label="Description" inputProps={{ value: logDesc, placeholder: 'Optional note', onChange: (e) => setLogDesc(e.target.value) }} />
                  </div>
                  <div className="sm:col-span-3">
                    <FormField id="log-amt" label="Amount (INR)" inputProps={{ type: 'number', min: 0, value: logAmt, placeholder: '0', onChange: (e) => setLogAmt(e.target.value) }} />
                  </div>
                  <div className="sm:col-span-2">
                    <Button fullWidth variant="secondary" onClick={handleAddLogisticsLine}>Add Line</Button>
                  </div>
                </div>
                {logCosts.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {logCosts.map((c, i) => (
                      <Badge key={i} tone="neutral">{c.category}: {formatInrCurrency(c.amount)}</Badge>
                    ))}
                  </div>
                ) : null}
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label htmlFor="log-complete" className="inline-flex items-center gap-2 text-xs font-medium cursor-pointer">
                    <input id="log-complete" name="costs_complete" type="checkbox" checked={logComplete} onChange={(e) => setLogComplete(e.target.checked)} />
                    All expected logistics costs for this dispatch route are included
                  </label>
                  <Button variant="primary" iconLeft={<Truck size={14} />} onClick={handleCreateLogistics} disabled={busy}>
                    Save Logistics Plan
                  </Button>
                </div>
              </div>
            )}
          </Card>

          <Card title="Saved Logistics Cost Plans">
            {(overview?.logistics_plans.length ?? 0) === 0 ? (
              <EmptyState title="No logistics plans saved" description="Saved transport and handling cost estimates appear here." />
            ) : (
              <div className="space-y-2.5">
                {overview?.logistics_plans.map((lp) => (
                  <div key={lp.id} className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-bold text-sm">{lp.title}</span>
                        <Badge tone={lp.costs_complete ? 'verified' : 'warning'}>{lp.costs_complete ? 'Costs Complete' : 'Incomplete Draft'}</Badge>
                      </div>
                      <p className="text-xs text-[var(--ap-text-secondary)]">Total Logistics Estimate: {formatInrCurrency(lp.total_logistics_cost)} ({lp.costs.length} items)</p>
                    </div>
                    <Button size="sm" variant="danger" aria-label={`Delete logistics ${lp.title}`} onClick={() => setConfirmDelete({ kind: 'logistics', id: lp.id, label: lp.title })}>
                      <Trash2 size={13} />
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      ) : null}

      {/* TAB 5: WAREHOUSE PREPARATION */}
      {activeTab === 'warehouses' ? (
        <div className="space-y-5">
          <Card title="Warehouse Preparation Record" subtitle="User-entered storage plans only. AgroPulse does not verify WDRA certification, live capacity, or storage quotations." badge={<Badge tone="warning">Unverified User Input</Badge>}>
            {lotSelectOptions.length === 0 ? (
              <EmptyState title="Create a produce lot first" description="Attach warehouse storage plans to one of your saved produce lots." />
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
                <SelectControl id="wh-lot" label="Produce Lot" value={whLotId} options={lotSelectOptions} onChange={(e) => setWhLotId(e.target.value)} />
                <FormField id="wh-name" label="Warehouse Name" inputProps={{ value: whName, placeholder: 'e.g. Local FPO Godown', onChange: (e) => setWhName(e.target.value) }} />
                <FormField id="wh-loc" label="Location / Town" inputProps={{ value: whLoc, placeholder: 'District / Town', onChange: (e) => setWhLoc(e.target.value) }} />
                <FormField id="wh-qty" label="Planned Quantity" inputProps={{ type: 'number', min: 0.01, value: whQty, onChange: (e) => setWhQty(e.target.value) }} />
                <SelectControl id="wh-unit" label="Unit" value={whUnit} options={[{ value: 'quintal', label: 'Quintal' }, { value: 'kg', label: 'Kg' }, { value: 'tonne', label: 'Tonne' }]} onChange={(e) => setWhUnit(e.target.value as 'quintal' | 'kg' | 'tonne')} />
                <FormField id="wh-days" label="Duration (Days)" inputProps={{ type: 'number', min: 1, max: 1825, value: whDays, onChange: (e) => setWhDays(e.target.value) }} />
                <FormField id="wh-charge" label="User-Entered Charge (INR / Opt)" inputProps={{ type: 'number', min: 0, value: whCharge, placeholder: 'Leave blank if unquoted', onChange: (e) => setWhCharge(e.target.value) }} />
                <FormField id="wh-basis" label="Charge Basis (Opt)" inputProps={{ value: whChargeBasis, placeholder: 'e.g. INR/bag/month', onChange: (e) => setWhChargeBasis(e.target.value) }} />
                <div className="sm:col-span-3">
                  <FormField id="wh-cond" label="Storage Conditions & Assaying Notes" inputProps={{ value: whConditions, placeholder: 'Dry pallet stacking / moisture check required', onChange: (e) => setWhConditions(e.target.value) }} />
                </div>
                <Button fullWidth variant="primary" iconLeft={<Warehouse size={14} />} onClick={handleCreateWarehouse} disabled={busy}>
                  Save Warehouse Plan
                </Button>
              </div>
            )}
          </Card>

          <Card title="Prepared Warehouse Storage Plans">
            {(overview?.warehouse_plans.length ?? 0) === 0 ? (
              <EmptyState title="No warehouse plans saved" description="Recorded warehouse preparation plans appear here." />
            ) : (
              <div className="space-y-2.5">
                {overview?.warehouse_plans.map((wp) => (
                  <div key={wp.id} className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-bold text-sm">{wp.warehouse_name}</span>
                        <Badge tone="warning">Not WDRA Verified</Badge>
                      </div>
                      <p className="text-xs text-[var(--ap-text-secondary)]">
                        {wp.planned_quantity} {wp.quantity_unit} · {wp.duration_days} days
                        {wp.estimated_charge != null ? ` · User charge: ${formatInrCurrency(wp.estimated_charge)}` : ' · Charge not quoted'}
                      </p>
                    </div>
                    <Button size="sm" variant="danger" aria-label={`Delete warehouse ${wp.warehouse_name}`} onClick={() => setConfirmDelete({ kind: 'warehouse', id: wp.id, label: wp.warehouse_name })}>
                      <Trash2 size={13} />
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      ) : null}

      {/* Print-Friendly Internal Dispatch Summary Modal */}
      <DetailSheet
        open={Boolean(printDispatch)}
        title="Internal Dispatch Preparation Summary"
        subtitle="Non-official internal checklist — NOT an e-NAM receipt, invoice, or transit permit"
        onClose={() => setPrintDispatch(null)}
      >
        {printDispatch ? (
          <div className="min-w-0 w-full max-w-full space-y-3 text-xs sm:text-sm">
            <DataStateBanner tone="warning" title="INTERNAL PREPARATION DOCUMENT ONLY" detail={printDispatch.disclaimer} />
            <div className="min-w-0 rounded border border-[var(--ap-border-subtle)] p-3 space-y-1.5 break-words [overflow-wrap:anywhere]">
              <div><strong>Reference ID:</strong> <span className="break-all">{printDispatch.id}</span></div>
              <div><strong>Source:</strong> {printDispatch.source_location}</div>
              <div><strong>Destination:</strong> {printDispatch.destination_location}</div>
              <div><strong>Quantity:</strong> {printDispatch.dispatch_quantity} {printDispatch.quantity_unit} ({printDispatch.normalized_quintals} qtl)</div>
              <div><strong>Planned Date:</strong> {printDispatch.planned_dispatch_date}</div>
              {printDispatch.vehicle_details ? <div><strong>Vehicle Notes:</strong> {printDispatch.vehicle_details}</div> : null}
              {printDispatch.packaging_notes ? <div><strong>Packaging:</strong> {printDispatch.packaging_notes}</div> : null}
              {printDispatch.handling_notes ? <div><strong>Handling:</strong> {printDispatch.handling_notes}</div> : null}
            </div>
            <Button variant="primary" wrap iconLeft={<Printer size={14} />} onClick={() => window.print()}>
              Print Dispatch Summary
            </Button>
          </div>
        ) : null}
      </DetailSheet>

      <ConfirmDialog
        open={Boolean(confirmDelete)}
        title="Delete Preparation Record"
        description={`Are you sure you want to delete "${confirmDelete?.label ?? ''}"?`}
        confirmLabel="Delete"
        danger
        onCancel={() => setConfirmDelete(null)}
        onConfirm={handleConfirmDelete}
      />
    </div>
  );
};

export default MarketplacePrepView;
