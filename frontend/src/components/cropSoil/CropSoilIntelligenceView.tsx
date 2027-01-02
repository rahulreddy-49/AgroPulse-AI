import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  BookmarkCheck,
  BookmarkPlus,
  Bug,
  Calculator,
  Droplets,
  FlaskConical,
  Info,
  Layers,
  Lock,
  MapPin,
  RefreshCw,
  Satellite,
  ShieldAlert,
  Sprout,
  Trash2,
} from 'lucide-react';
import { fetchCanonicalCrops, fetchCropDiscovery } from '../../api/geoService';
import { fetchWeatherHistory } from '../../api/service';
import { addSavedCrop, deleteSavedCrop, fetchWorkspaceOverview, setDefaultSavedCrop } from '../../api/workspaceService';
import { useAuth } from '../../context/AuthContext';
import { useShell } from '../../context/ShellContext';
import type { CanonicalCropItem } from '../../types/geoExplorer';
import type { SavedCropItem } from '../../types/workspace';
import { isRequestCancellation } from '../../utils/geoRequestLifecycle';
import type { WeatherHistoryResponse } from '../../utils/provenance';
import DiseaseScanner from '../DiseaseScanner';
import {
  AgriVisualAsset,
  Badge,
  Button,
  Card,
  DataStateBanner,
  EmptyState,
  ErrorState,
  FilterBar,
  FormField,
  KpiCard,
  LoadingState,
  PageHeader,
  RadialProgressRing,
  SelectControl,
  TabBar,
} from '../ui';
import {
  calculateFertilizerEstimate,
  CROP_CLASSIFICATION_BADGE_MAP,
  evaluateRootZoneSoilWetness,
  evaluateShcIndicators,
  filterCanonicalCrops,
  filterIpmGuides,
  getCropSoilUnavailableDisclosures,
  normalizeCropClassification,
  summarizeCropRegistryBreakdown,
  validateShcInputs,
  type ShcPotassiumUnit,
  type ShcPhosphorusUnit,
  type UserShcInput,
} from './cropSoilHelpers';

export type CropSoilTab = 'explorer' | 'soil' | 'health';

const NASA_POWER_SOIL_ANCHORS = [
  { marketId: 'india_telangana_nizamabad_nizamabad-turmeric-yard', label: 'Nizamabad Turmeric Yard (410d)' },
  { marketId: 'IN_AGMARKNET_punjab_fazilka_abohar_apmc', label: 'Abohar APMC (410d)' },
  { marketId: 'IN_AGMARKNET_punjab_nawanshahr_nawanshahar_apmc', label: 'Nawanshahar APMC (410d)' },
  { marketId: 'india_maharashtra_pune_baramati-apmc', label: 'Baramati APMC (14d)' },
  { marketId: 'india_maharashtra_solapur_solapur-apmc', label: 'Solapur APMC (14d)' },
  { marketId: 'india_maharashtra_nagpur_kalamna-market-yard', label: 'Kalamna Market Yard (14d)' },
  { marketId: 'india_madhya-pradesh_bhopal_karond-krishi-upaj-mandi', label: 'Karond Mandi Bhopal (14d)' },
] as const;

function parseOptionalNumber(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const num = Number(trimmed);
  return Number.isFinite(num) ? num : null;
}

export const CropSoilIntelligenceView: React.FC = () => {
  const { isAuthenticated } = useAuth();
  const { isMobileAppShell } = useShell();

  const [activeTab, setActiveTab] = useState<CropSoilTab>('explorer');

  // 1. Canonical Crop Registry + Discovery Queue (/crops/registry, /crops/discovery)
  const [crops, setCrops] = useState<CanonicalCropItem[]>([]);
  const [cropsLoading, setCropsLoading] = useState(true);
  const [cropsError, setCropsError] = useState<string | null>(null);
  const [discoveryTotal, setDiscoveryTotal] = useState<number | null>(null);

  const [cropSearch, setCropSearch] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [selectedSeason, setSelectedSeason] = useState('');
  const [selectedClassification, setSelectedClassification] = useState('');
  const [selectedCrop, setSelectedCrop] = useState<CanonicalCropItem | null>(null);

  // Saved crops (/workspace/crops)
  const [savedCrops, setSavedCrops] = useState<SavedCropItem[]>([]);
  const [savedBusyId, setSavedBusyId] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  // 2. NASA POWER Root-Zone Soil Wetness (GWETROOT across exact 7 anchors)
  const [anchorMarketId, setAnchorMarketId] = useState<string>(NASA_POWER_SOIL_ANCHORS[0].marketId);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [historyData, setHistoryData] = useState<WeatherHistoryResponse | null>(null);
  const wetnessAbortRef = useRef<AbortController | null>(null);

  // 3. Strictly User-Entered Soil Health Card & Fertilizer Carrier Math
  const [nInput, setNInput] = useState('');
  const [pInput, setPInput] = useState('');
  const [pUnit, setPUnit] = useState<ShcPhosphorusUnit>('elemental_P_kg_ha');
  const [kInput, setKInput] = useState('');
  const [kUnit, setKUnit] = useState<ShcPotassiumUnit>('elemental_K_kg_ha');
  const [phInput, setPhInput] = useState('');
  const [ocInput, setOcInput] = useState('');
  const [areaInput, setAreaInput] = useState('1');
  const [areaUnit, setAreaUnit] = useState<'acre' | 'hectare'>('acre');

  // Target fertilizer doses (user-entered; NEVER inferred from pH/NPK status)
  const [doseNInput, setDoseNInput] = useState('');
  const [doseP2O5Input, setDoseP2O5Input] = useState('');
  const [doseK2OInput, setDoseK2OInput] = useState('');
  const [pCarrier, setPCarrier] = useState<'SSP_16' | 'DAP_18_46'>('SSP_16');

  // 4. IPM Library filter
  const [ipmSearch, setIpmSearch] = useState('');

  const loadCropCatalog = useCallback(async () => {
    setCropsLoading(true);
    setCropsError(null);
    const controller = new AbortController();
    try {
      const [regRes, discRes] = await Promise.all([
        fetchCanonicalCrops({ limit: 300 }, controller.signal),
        fetchCropDiscovery(controller.signal).catch(() => null),
      ]);
      if (controller.signal.aborted) return;
      const items = regRes.items ?? [];
      setCrops(items);
      if (items.length > 0 && !selectedCrop) {
        const firstVerified = items.find((c) => normalizeCropClassification(c.classification) === 'VERIFIED_CROP');
        setSelectedCrop(firstVerified ?? items[0]);
      }
      if (discRes && typeof discRes.total_queue_items === 'number') {
        setDiscoveryTotal(discRes.total_queue_items);
      }
    } catch (err: any) {
      if (!isRequestCancellation(err)) {
        setCropsError(err?.response?.data?.detail || 'Unable to load canonical crop registry.');
      }
    } finally {
      if (!controller.signal.aborted) setCropsLoading(false);
    }
  }, [selectedCrop]);

  const loadSavedCrops = useCallback(async () => {
    if (!isAuthenticated) {
      setSavedCrops([]);
      return;
    }
    try {
      const ov = await fetchWorkspaceOverview();
      setSavedCrops(ov.saved_crops ?? []);
    } catch {
      // Optional workspace enrichment
    }
  }, [isAuthenticated]);

  const loadRootZoneWetness = useCallback(async (mktId: string) => {
    wetnessAbortRef.current?.abort();
    const controller = new AbortController();
    wetnessAbortRef.current = controller;
    setHistoryLoading(true);
    setHistoryError(null);
    try {
      const res = await fetchWeatherHistory(mktId, { limit: 120, signal: controller.signal });
      if (!controller.signal.aborted) setHistoryData(res);
    } catch (err: any) {
      if (!isRequestCancellation(err)) {
        setHistoryError('Unable to load NASA POWER GWETROOT soil wetness series.');
        setHistoryData(null);
      }
    } finally {
      if (!controller.signal.aborted) setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadCropCatalog();
  }, [loadCropCatalog]);

  useEffect(() => {
    void loadSavedCrops();
  }, [loadSavedCrops]);

  useEffect(() => {
    void loadRootZoneWetness(anchorMarketId);
    return () => wetnessAbortRef.current?.abort();
  }, [anchorMarketId, loadRootZoneWetness]);

  const classificationSummary = useMemo(() => summarizeCropRegistryBreakdown(crops), [crops]);

  const categoryOptions = useMemo(() => {
    const uniq = Array.from(new Set(crops.map((c) => c.category).filter(Boolean))).sort();
    return [{ value: '', label: 'All Categories' }, ...uniq.map((c) => ({ value: c, label: c.replace(/_/g, ' ') }))];
  }, [crops]);

  const filteredCrops = useMemo(
    () =>
      filterCanonicalCrops(crops, {
        search: cropSearch,
        category: selectedCategory,
        season: selectedSeason,
        classification: selectedClassification,
      }),
    [crops, cropSearch, selectedCategory, selectedSeason, selectedClassification]
  );

  const wetnessSummary = useMemo(
    () => evaluateRootZoneSoilWetness(anchorMarketId, historyData),
    [anchorMarketId, historyData]
  );

  const shcInput: UserShcInput = useMemo(
    () => ({
      nitrogenKgHa: parseOptionalNumber(nInput),
      phosphorusValue: parseOptionalNumber(pInput),
      phosphorusUnit: pUnit,
      potassiumValue: parseOptionalNumber(kInput),
      potassiumUnit: kUnit,
      soilPh: parseOptionalNumber(phInput),
      organicCarbonPct: parseOptionalNumber(ocInput),
      areaValue: parseOptionalNumber(areaInput),
      areaUnit,
    }),
    [nInput, pInput, pUnit, kInput, kUnit, phInput, ocInput, areaInput, areaUnit]
  );

  const shcValidation = useMemo(() => validateShcInputs(shcInput), [shcInput]);
  const shcIndicators = useMemo(() => evaluateShcIndicators(shcInput), [shcInput]);

  const enteredShcCount = useMemo(
    () => shcIndicators.filter((i) => i.status !== 'WITHHELD').length,
    [shcIndicators]
  );

  const fertilizerEstimate = useMemo(
    () =>
      calculateFertilizerEstimate({
        targetNKgHa: parseOptionalNumber(doseNInput),
        targetP2O5KgHa: parseOptionalNumber(doseP2O5Input),
        targetK2OKgHa: parseOptionalNumber(doseK2OInput),
        areaValue: parseOptionalNumber(areaInput),
        areaUnit,
        phosphorusSource: pCarrier,
      }),
    [doseNInput, doseP2O5Input, doseK2OInput, areaInput, areaUnit, pCarrier]
  );

  const filteredIpm = useMemo(() => filterIpmGuides(ipmSearch), [ipmSearch]);
  const unavailableList = useMemo(() => getCropSoilUnavailableDisclosures(), []);

  const handleToggleSaveCrop = async (crop: CanonicalCropItem) => {
    if (!isAuthenticated) {
      setSavedNotice('Sign in to save crops to your personal farm portfolio.');
      return;
    }
    setSavedBusyId(crop.crop_id);
    setSavedNotice(null);
    const existing = savedCrops.find((s) => s.canonical_crop_id === crop.crop_id);
    try {
      if (existing) {
        await deleteSavedCrop(existing.id);
        setSavedNotice(`Removed ${crop.display_name} from your saved crop portfolio.`);
      } else {
        await addSavedCrop({
          canonical_crop_id: crop.crop_id,
          is_default: savedCrops.length === 0,
        });
        setSavedNotice(`Saved ${crop.display_name} to your personal farm portfolio.`);
      }
      await loadSavedCrops();
    } catch (err: any) {
      setSavedNotice(err?.response?.data?.detail || 'Could not update saved crop portfolio.');
    } finally {
      setSavedBusyId(null);
    }
  };

  const handleLoadIllustrativeShcSample = () => {
    setNInput('215');
    setPInput('14');
    setPUnit('elemental_P_kg_ha');
    setKInput('185');
    setKUnit('elemental_K_kg_ha');
    setPhInput('6.8');
    setOcInput('0.58');
    setAreaInput('2');
    setAreaUnit('acre');
    setDoseNInput('100');
    setDoseP2O5Input('50');
    setDoseK2OInput('40');
    setPCarrier('DAP_18_46');
  };

  return (
    <div className="space-y-5 min-w-0 w-full max-w-full overflow-x-hidden">
      <PageHeader
        title="Crop & Soil Intelligence"
        subtitle="Canonical crop registry, user-entered Soil Health Card nutrient screening, NASA POWER root-zone moisture (7 anchors), and heuristic leaf screening."
        breadcrumbs={[
          { label: 'AgroPulse AI', to: '/' },
          { label: 'Crop & Soil Intelligence' },
        ]}
        heroScene="soil-parcels"
        statusBadge={{
          label: `${classificationSummary.verifiedCount} VERIFIED_CROP / ${classificationSummary.total} Catalog`,
          tone: 'verified',
        }}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <AgriVisualAsset
              variant="crop"
              commodity={selectedCrop?.display_name || 'Wheat'}
              size="sm"
            />
            <Link to="/weather">
              <Button size="sm" variant="secondary">
                Weather &amp; Climate
              </Button>
            </Link>
            <Link to="/explorer">
              <Button size="sm" variant="subtle">
                District Explorer
              </Button>
            </Link>
          </div>
        }
      />

      {/* Reference 03 4-Card Honest Top KPI Summary */}
      <section aria-label="Crop and Soil overview KPIs" className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3.5">
        <KpiCard
          title="Verified Canonical Crops"
          value={cropsLoading ? 'Loading...' : String(classificationSummary.verifiedCount)}
          unitLabel={`/ ${classificationSummary.total} catalog`}
          caption={`${classificationSummary.needsReviewCount} NEEDS_REVIEW · ${classificationSummary.unknownCount} UNKNOWN`}
          provenance={{ label: '/crops/registry', tone: 'verified' }}
          icon={<Sprout size={16} />}
          tone="teal"
        />
        <KpiCard
          title="Saved Crop Portfolio"
          value={isAuthenticated ? String(savedCrops.length) : 'Sign In'}
          caption={
            isAuthenticated
              ? savedCrops.find((s) => s.is_default)?.display_name
                ? `Primary: ${savedCrops.find((s) => s.is_default)?.display_name}`
                : 'Bookmark crops below'
              : 'Guest mode (no invented profile)'
          }
          provenance={{ label: isAuthenticated ? 'User Profile' : 'Auth Required', tone: 'info' }}
          icon={<BookmarkCheck size={16} />}
          tone="blue"
        />
        <KpiCard
          title="User Soil Health Card"
          value={enteredShcCount > 0 ? `${enteredShcCount} / 5 Inputs` : 'Withheld — Enter Lab Values'}
          caption={
            phInput.trim()
              ? `Entered pH: ${phInput.trim()} (User Input)`
              : 'Zero invented lab pH/NPK defaults'
          }
          provenance={{
            label: enteredShcCount > 0 ? 'User Lab Input' : 'Pending User Entry',
            tone: enteredShcCount > 0 ? 'verified' : 'warning',
          }}
          icon={<FlaskConical size={16} />}
          tone="gold"
        />
        <KpiCard
          title="Gridded Root-Zone Wetness"
          value={
            historyLoading
              ? 'Loading...'
              : wetnessSummary.status === 'AVAILABLE' && wetnessSummary.latestWetness != null
                ? `${wetnessSummary.latestWetness} GWET`
                : 'Unavailable'
          }
          caption={
            wetnessSummary.status === 'AVAILABLE'
              ? `${wetnessSummary.marketName} · Mean ${wetnessSummary.meanWetness} (7 anchors only)`
              : 'Gridded NASA POWER (7 anchors only)'
          }
          provenance={{ label: 'Gridded Index != Probe', tone: 'illustrative' }}
          icon={<Droplets size={16} />}
          tone="violet"
        />
      </section>

      <TabBar
        ariaLabel="Crop and Soil sections"
        activeId={activeTab}
        onChange={(id) => setActiveTab(id as CropSoilTab)}
        items={[
          { id: 'explorer', label: '01 · Crop Explorer', count: filteredCrops.length, icon: <Sprout size={14} /> },
          { id: 'soil', label: '02 · Soil Health Card & Nutrient Math', count: `${enteredShcCount}/5`, icon: <FlaskConical size={14} /> },
          { id: 'health', label: '03 · Leaf Screening & IPM Guide', icon: <Bug size={14} /> },
        ]}
      />

      {savedNotice ? <DataStateBanner tone="info" title={savedNotice} /> : null}

      {/* TAB 1: CROP EXPLORER & UNAVAILABLE PARCEL/NDVI HONEST DISCLOSURE */}
      {activeTab === 'explorer' ? (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start min-w-0 w-full">
          <div className="xl:col-span-8 space-y-4 min-w-0">
            <Card
              title="Universal Canonical Crop Registry (/crops/registry)"
              subtitle="Strict classification preservation: VERIFIED_CROP, NEEDS_REVIEW, and UNKNOWN are never conflated."
              badge={
                <Badge tone="neutral">
                  {discoveryTotal != null ? `Discovery Queue: ${discoveryTotal}` : 'AGMARKNET + Registry'}
                </Badge>
              }
              headerActions={
                <Button size="sm" variant="secondary" iconLeft={<RefreshCw size={14} />} onClick={() => void loadCropCatalog()}>
                  Refresh
                </Button>
              }
            >
              <div className="space-y-4">
                <FilterBar
                  searchValue={cropSearch}
                  onSearchChange={setCropSearch}
                  searchPlaceholder="Search crop name, alias, local name (e.g. Paddy, Haldi, Wheat)..."
                  searchLabel="Search crop registry"
                >
                  <div className="w-full sm:w-auto sm:min-w-[155px] min-w-0">
                    <SelectControl
                      id="crop-cat-filter"
                      label="Category"
                      value={selectedCategory}
                      options={categoryOptions}
                      onChange={(e) => setSelectedCategory(e.target.value)}
                    />
                  </div>
                  <div className="w-full sm:w-auto sm:min-w-[140px] min-w-0">
                    <SelectControl
                      id="crop-season-filter"
                      label="Season"
                      value={selectedSeason}
                      options={[
                        { value: '', label: 'All Seasons' },
                        { value: 'kharif', label: 'Kharif' },
                        { value: 'rabi', label: 'Rabi' },
                        { value: 'zaid', label: 'Zaid' },
                        { value: 'perennial', label: 'Perennial' },
                      ]}
                      onChange={(e) => setSelectedSeason(e.target.value)}
                    />
                  </div>
                  <div className="w-full sm:w-auto sm:min-w-[155px] min-w-0">
                    <SelectControl
                      id="crop-class-filter"
                      label="Classification"
                      value={selectedClassification}
                      options={[
                        { value: '', label: 'All Classifications' },
                        { value: 'VERIFIED_CROP', label: 'VERIFIED_CROP' },
                        { value: 'NEEDS_REVIEW', label: 'NEEDS_REVIEW' },
                        { value: 'UNKNOWN', label: 'UNKNOWN' },
                      ]}
                      onChange={(e) => setSelectedClassification(e.target.value)}
                    />
                  </div>
                </FilterBar>

                {cropsLoading ? (
                  <LoadingState rows={5} label="Loading canonical crop catalog..." />
                ) : cropsError ? (
                  <ErrorState message={cropsError} onRetry={() => void loadCropCatalog()} />
                ) : filteredCrops.length === 0 ? (
                  <EmptyState
                    title="No crops match active filters"
                    description="Clear search or classification filters to inspect all 198 canonical registry entries."
                    action={
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => {
                          setCropSearch('');
                          setSelectedCategory('');
                          setSelectedSeason('');
                          setSelectedClassification('');
                        }}
                      >
                        Reset Filters
                      </Button>
                    }
                  />
                ) : (
                  <div
                    className={
                      isMobileAppShell
                        ? 'flex gap-3 overflow-x-auto pb-2 no-scrollbar'
                        : 'grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3'
                    }
                  >
                    {filteredCrops.slice(0, 36).map((crop) => {
                      const cls = normalizeCropClassification(crop.classification);
                      const clsBadge = CROP_CLASSIFICATION_BADGE_MAP[cls];
                      const active = selectedCrop?.crop_id === crop.crop_id;
                      const isSaved = savedCrops.some((s) => s.canonical_crop_id === crop.crop_id);
                      return (
                        <article
                          key={crop.crop_id}
                          onClick={() => setSelectedCrop(crop)}
                          className={`rounded-[var(--ap-radius-md)] border p-3.5 space-y-2 cursor-pointer transition-colors ${
                            isMobileAppShell ? 'min-w-[235px] shrink-0' : 'min-w-0'
                          } ${
                            active
                              ? 'bg-[var(--ap-accent-teal-soft)] border-[var(--ap-accent-teal)]'
                              : 'bg-[var(--ap-bg-subtle)] border-[var(--ap-border-subtle)] hover:border-[var(--ap-border-strong)]'
                          }`}
                        >
                          <div className="flex items-center gap-2 min-w-0">
                            <AgriVisualAsset variant="crop" commodity={crop.display_name} size="sm" photo />
                            <div className="min-w-0 flex-1">
                              <h4 className="text-xs font-bold text-[var(--ap-text-primary)] truncate">
                                {crop.display_name}
                              </h4>
                              <p className="text-[11px] text-[var(--ap-text-muted)] truncate capitalize">
                                {crop.category.replace(/_/g, ' ')}
                              </p>
                            </div>
                          </div>

                          <div className="flex flex-wrap items-center justify-between gap-1.5">
                            <Badge tone={clsBadge.tone} className="whitespace-nowrap shrink-0">
                              {clsBadge.label}
                            </Badge>
                            <span className="text-[11px] text-[var(--ap-text-secondary)]">
                              {crop.season || 'Unspecified'} · <span className="ap-font-mono">{crop.price_unit}</span>
                            </span>
                          </div>

                          <div className="pt-1 flex items-center justify-between gap-2">
                            <Button
                              size="sm"
                              variant={isSaved ? 'primary' : 'subtle'}
                              iconLeft={isSaved ? <BookmarkCheck size={12} /> : <BookmarkPlus size={12} />}
                              disabled={savedBusyId === crop.crop_id}
                              onClick={(e) => {
                                e.stopPropagation();
                                void handleToggleSaveCrop(crop);
                              }}
                            >
                              {isAuthenticated ? (isSaved ? 'Saved' : 'Save Crop') : 'Sign In'}
                            </Button>
                            {crop.official_agmarknet_names?.length > 0 ? (
                              <span className="text-[10px] font-semibold text-[var(--ap-accent-teal)]">
                                {crop.official_agmarknet_names.length} AGMARKNET
                              </span>
                            ) : (
                              <span className="text-[10px] text-[var(--ap-text-muted)]">No AGMARKNET link</span>
                            )}
                          </div>
                        </article>
                      );
                    })}
                  </div>
                )}

                {filteredCrops.length > 36 ? (
                  <p className="text-[11px] text-[var(--ap-text-muted)]">
                    Showing first 36 matching crops ({filteredCrops.length} total match). Refine search or filters to narrow results.
                  </p>
                ) : null}
              </div>
            </Card>
          </div>

          {/* Right Rail: Crop Detail + Saved Portfolio + Honest Field Parcel / NDVI Disclosure */}
          <div className="xl:col-span-4 space-y-4 min-w-0">
            <Card
              title={selectedCrop ? `${selectedCrop.display_name} Provenance` : 'Select a Crop'}
              badge={
                selectedCrop ? (
                  <Badge tone={CROP_CLASSIFICATION_BADGE_MAP[normalizeCropClassification(selectedCrop.classification)].tone}>
                    {normalizeCropClassification(selectedCrop.classification)}
                  </Badge>
                ) : undefined
              }
            >
              {!selectedCrop ? (
                <p className="text-xs text-[var(--ap-text-muted)]">Click any crop card to inspect aliases, local names, and AGMARKNET mapping provenance.</p>
              ) : (
                <div className="space-y-3 text-xs">
                  <div className="flex items-center gap-3 pb-2 border-b border-[var(--ap-border-subtle)]">
                    <AgriVisualAsset variant="crop" commodity={selectedCrop.display_name} size="md" photo />
                    <div className="min-w-0 flex-1 space-y-1">
                      <p className="font-bold text-sm text-[var(--ap-text-primary)] truncate">
                        {selectedCrop.display_name}
                      </p>
                      <p className="text-[var(--ap-text-secondary)]">
                        <strong>Crop ID:</strong> <code className="ap-font-mono">{selectedCrop.crop_id}</code> ·{' '}
                        <strong>Season:</strong> {selectedCrop.season || 'Unspecified'}
                      </p>
                    </div>
                  </div>
                  <p className="text-[var(--ap-text-secondary)] break-words">
                    <strong>Aliases / Local:</strong>{' '}
                    {[...(selectedCrop.aliases || []), ...(selectedCrop.local_names || [])].join(', ') || 'None recorded'}
                  </p>
                  <p className="text-[var(--ap-text-secondary)] break-words">
                    <strong>Official AGMARKNET Strings:</strong>{' '}
                    {(selectedCrop.official_agmarknet_names || []).join(', ') || 'Unmapped in AGMARKNET dataset'}
                  </p>
                  <p className="text-[11px] text-[var(--ap-text-muted)] pt-1 border-t border-[var(--ap-border-subtle)]">
                    <strong>Source / Provenance:</strong> {selectedCrop.provenance || 'Canonical registry'}
                    {selectedCrop.evidence_note ? ` — ${selectedCrop.evidence_note}` : ''}
                  </p>
                  <div className="flex flex-wrap gap-2 pt-1">
                    <Link to="/markets" className="text-xs font-bold text-[var(--ap-accent-teal)] underline">
                      Check Markets
                    </Link>
                    <Link to="/forecasts" className="text-xs font-bold text-[var(--ap-accent-blue)] underline">
                      Statistical Forecasts
                    </Link>
                  </div>
                </div>
              )}
            </Card>

            <Card
              title="My Saved Farm Crops"
              badge={<Badge tone={isAuthenticated ? 'verified' : 'neutral'}>{isAuthenticated ? `${savedCrops.length} Saved` : 'Guest'}</Badge>}
            >
              {!isAuthenticated ? (
                <div className="text-xs space-y-2">
                  <p className="text-[var(--ap-text-secondary)] flex items-center gap-1.5">
                    <Lock size={13} /> Sign in to manage saved farm crops across Dashboard, Markets &amp; Economics.
                  </p>
                  <Link to="/login" className="font-bold text-[var(--ap-accent-teal)] underline">
                    Sign In
                  </Link>
                </div>
              ) : savedCrops.length === 0 ? (
                <p className="text-xs text-[var(--ap-text-muted)]">No saved crops yet. Click &quot;Save Crop&quot; on any catalog entry.</p>
              ) : (
                <ul className="space-y-2 text-xs">
                  {savedCrops.map((sc) => (
                    <li
                      key={sc.id}
                      className="flex items-center justify-between gap-2 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2"
                    >
                      <div className="min-w-0">
                        <span className="font-bold text-[var(--ap-text-primary)]">{sc.display_name}</span>
                        {sc.is_default ? <span className="ml-1.5 text-[10px] font-bold text-[var(--ap-accent-teal)]">(Primary)</span> : null}
                      </div>
                      <div className="flex items-center gap-1 shrink-0">
                        {!sc.is_default ? (
                          <Button
                            size="sm"
                            variant="subtle"
                            onClick={() => void setDefaultSavedCrop(sc.id).then(loadSavedCrops)}
                          >
                            Set Primary
                          </Button>
                        ) : null}
                        <Button
                          size="sm"
                          variant="subtle"
                          onClick={() => void deleteSavedCrop(sc.id).then(loadSavedCrops)}
                          aria-label={`Remove ${sc.display_name}`}
                        >
                          <Trash2 size={12} />
                        </Button>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            {/* Reference 03 Explicit Field Parcel & Satellite NDVI Honest Unavailable Panel */}
            <Card
              title="Field Parcel Map & Satellite NDVI"
              badge={<Badge tone="warning">Unavailable</Badge>}
            >
              <div className="space-y-2.5 text-xs">
                <div className="rounded-[var(--ap-radius-sm)] border border-dashed border-[var(--ap-border-strong)] bg-[var(--ap-bg-subtle)] p-4 text-center space-y-2">
                  <Satellite size={24} className="mx-auto text-[var(--ap-text-muted)]" />
                  <p className="font-bold text-[var(--ap-text-primary)]">
                    Field Parcel Boundaries &amp; NDVI Telemetry Unavailable
                  </p>
                  <p className="text-[11px] text-[var(--ap-text-secondary)] leading-relaxed">
                    AgroPulse does not store farm plot polygons or Sentinel/Landsat NDVI feeds, so synthetic parcel overlays or fake greenness scores are never drawn.
                  </p>
                </div>
                <Link to="/explorer" className="inline-block font-bold text-[var(--ap-accent-teal)] underline">
                  Inspect Verified District Admin Polygons in Global Explorer
                </Link>
              </div>
            </Card>
          </div>
        </div>
      ) : null}

      {/* TAB 2: SOIL HEALTH CARD (USER-ENTERED ONLY), NUTRIENT CONVERSIONS & NASA POWER GWETROOT */}
      {activeTab === 'soil' ? (
        <div className="space-y-5">
          <DataStateBanner
            tone="warning"
            title="Soil Health Card & Nutrient Calculator — User Lab Inputs Only (No Lab DB / No Auto-Prescriptions)"
            detail="No Soil Health Card laboratory database or soil sensor stream exists in AgroPulse. Leave blank fields unentered to see 'Withheld — Enter Lab Values'. Conversions distinguish elemental P vs P₂O₅ and K vs K₂O explicitly, never infer nutrient targets automatically from pH, and never prescribe lime/gypsum solely from pH."
          />

          <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
            {/* Left Column: User SHC Lab Input Form + Fertilizer Target Dose Form */}
            <div className="xl:col-span-6 space-y-4 min-w-0">
              <Card
                title="1. Enter Soil Health Card Lab Values"
                badge={<Badge tone="neutral">100% User Input</Badge>}
                headerActions={
                  <Button size="sm" variant="subtle" onClick={handleLoadIllustrativeShcSample}>
                    Load Illustrative SHC Example
                  </Button>
                }
              >
                <div className="space-y-3">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <FormField
                      id="shc-nitrogen"
                      label="Available Nitrogen N (kg/ha)"
                      inputProps={{
                        type: 'number',
                        min: 0,
                        step: 0.1,
                        placeholder: 'Optional (blank = Withheld)',
                        value: nInput,
                        onChange: (e) => setNInput(e.target.value),
                      }}
                    />
                    <FormField
                      id="shc-ph"
                      label="Soil pH (0.0 – 14.0)"
                      inputProps={{
                        type: 'number',
                        min: 0,
                        max: 14,
                        step: 0.1,
                        placeholder: 'Optional (e.g. 6.8)',
                        value: phInput,
                        onChange: (e) => setPhInput(e.target.value),
                      }}
                    />
                    <FormField
                      id="shc-phosphorus"
                      label={`Available Phosphorus (${pUnit === 'elemental_P_kg_ha' ? 'Elemental P kg/ha' : 'P₂O₅ kg/ha'})`}
                      inputProps={{
                        type: 'number',
                        min: 0,
                        step: 0.1,
                        placeholder: 'Choose ONE unit below',
                        value: pInput,
                        onChange: (e) => setPInput(e.target.value),
                      }}
                    />
                    <SelectControl
                      id="shc-p-unit"
                      label="Phosphorus Lab Representation"
                      value={pUnit}
                      options={[
                        { value: 'elemental_P_kg_ha', label: 'Elemental P (kg/ha)' },
                        { value: 'P2O5_kg_ha', label: 'Phosphate P₂O₅ (kg/ha)' },
                      ]}
                      onChange={(e) => setPUnit(e.target.value as ShcPhosphorusUnit)}
                    />
                    <FormField
                      id="shc-potassium"
                      label={`Available Potassium (${kUnit === 'elemental_K_kg_ha' ? 'Elemental K kg/ha' : 'K₂O kg/ha'})`}
                      inputProps={{
                        type: 'number',
                        min: 0,
                        step: 0.1,
                        placeholder: 'Choose ONE unit below',
                        value: kInput,
                        onChange: (e) => setKInput(e.target.value),
                      }}
                    />
                    <SelectControl
                      id="shc-k-unit"
                      label="Potassium Lab Representation"
                      value={kUnit}
                      options={[
                        { value: 'elemental_K_kg_ha', label: 'Elemental K (kg/ha)' },
                        { value: 'K2O_kg_ha', label: 'Potash K₂O (kg/ha)' },
                      ]}
                      onChange={(e) => setKUnit(e.target.value as ShcPotassiumUnit)}
                    />
                    <FormField
                      id="shc-oc"
                      label="Organic Carbon OC (%)"
                      inputProps={{
                        type: 'number',
                        min: 0,
                        max: 15,
                        step: 0.01,
                        placeholder: 'Optional (e.g. 0.55)',
                        value: ocInput,
                        onChange: (e) => setOcInput(e.target.value),
                      }}
                    />
                  </div>

                  {!shcValidation.valid ? (
                    <div role="alert" className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-error)] bg-[var(--ap-status-error-bg)] p-2.5 text-xs text-[var(--ap-status-error)]">
                      {shcValidation.errors.join(' ')}
                    </div>
                  ) : null}
                </div>
              </Card>

              <Card
                title="2. Transparent Fertilizer Carrier Calculator"
                subtitle="Enter explicit target N, P₂O₅, and K₂O doses (kg/ha) — NOT auto-inferred from soil pH or NPK status."
                badge={<Badge tone="illustrative">Arithmetic Estimate</Badge>}
              >
                <div className="space-y-3">
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <FormField
                      id="dose-n"
                      label="Target N (kg/ha)"
                      inputProps={{
                        type: 'number',
                        min: 0,
                        step: 1,
                        placeholder: 'e.g. 100',
                        value: doseNInput,
                        onChange: (e) => setDoseNInput(e.target.value),
                      }}
                    />
                    <FormField
                      id="dose-p2o5"
                      label="Target P₂O₅ (kg/ha)"
                      inputProps={{
                        type: 'number',
                        min: 0,
                        step: 1,
                        placeholder: 'e.g. 50',
                        value: doseP2O5Input,
                        onChange: (e) => setDoseP2O5Input(e.target.value),
                      }}
                    />
                    <FormField
                      id="dose-k2o"
                      label="Target K₂O (kg/ha)"
                      inputProps={{
                        type: 'number',
                        min: 0,
                        step: 1,
                        placeholder: 'e.g. 40',
                        value: doseK2OInput,
                        onChange: (e) => setDoseK2OInput(e.target.value),
                      }}
                    />
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <FormField
                      id="dose-area"
                      label="Field Area"
                      inputProps={{
                        type: 'number',
                        min: 0.01,
                        step: 0.1,
                        value: areaInput,
                        onChange: (e) => setAreaInput(e.target.value),
                      }}
                    />
                    <SelectControl
                      id="dose-area-unit"
                      label="Area Unit"
                      value={areaUnit}
                      options={[
                        { value: 'acre', label: 'Acre (×0.4047 ha)' },
                        { value: 'hectare', label: 'Hectare' },
                      ]}
                      onChange={(e) => setAreaUnit(e.target.value as 'acre' | 'hectare')}
                    />
                    <SelectControl
                      id="dose-p-carrier"
                      label="Phosphorus Carrier"
                      value={pCarrier}
                      options={[
                        { value: 'SSP_16', label: 'SSP (16% P₂O₅)' },
                        { value: 'DAP_18_46', label: 'DAP (18% N + 46% P₂O₅)' },
                      ]}
                      onChange={(e) => setPCarrier(e.target.value as 'SSP_16' | 'DAP_18_46')}
                    />
                  </div>
                </div>
              </Card>
            </div>

            {/* Right Column: Reference 03 Screened SHC Indicators + Fertilizer Output + NASA POWER Root Wetness */}
            <div className="xl:col-span-6 space-y-4 min-w-0">
              <Card
                title="Soil Health Screening Results"
                subtitle="User-entered values vs generic Indian SHC educational thresholds"
                badge={<Badge tone={enteredShcCount > 0 ? 'info' : 'warning'}>{enteredShcCount > 0 ? `${enteredShcCount} Entered` : 'Withheld'}</Badge>}
              >
                <div className="space-y-3">
                  {phInput.trim() && Number.isFinite(Number(phInput)) ? (
                    <div className="flex flex-wrap items-center gap-4 p-3 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)]">
                      <RadialProgressRing
                        value={(Math.min(14, Math.max(0, Number(phInput))) / 14) * 100}
                        label="User Entered pH"
                        sublabel={`pH ${Number(phInput).toFixed(1)}`}
                        variant="semicircle"
                        size={112}
                        color={Number(phInput) >= 6.5 && Number(phInput) <= 7.5 ? 'teal' : 'gold'}
                      />
                      <div className="min-w-0 flex-1 text-xs space-y-1">
                        <p className="font-bold text-[var(--ap-text-primary)]">pH Radial Scale (User Lab Value)</p>
                        <p className="text-[var(--ap-text-secondary)]">
                          6.5–7.5 neutral range. Lime or gypsum amendments are never auto-prescribed from pH alone.
                        </p>
                      </div>
                    </div>
                  ) : null}

                  <div className="space-y-2">
                    {shcIndicators.map((ind) => {
                      const markerPercent =
                        ind.status === 'WITHHELD'
                          ? null
                          : ind.id === 'ph'
                            ? ind.status === 'ACIDIC'
                              ? 24
                              : ind.status === 'ALKALINE'
                                ? 78
                                : 50
                            : ind.status === 'LOW'
                              ? 20
                              : ind.status === 'HIGH'
                                ? 82
                                : 52;
                      const spectrumLabels =
                        ind.id === 'ph'
                          ? ['Acidic', 'Neutral (6.5–7.5)', 'Alkaline']
                          : ['Low', 'Medium', 'High'];

                      return (
                        <div
                          key={ind.id}
                          className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1.5"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="text-xs font-bold text-[var(--ap-text-primary)]">{ind.label}</span>
                            <Badge
                              tone={
                                ind.status === 'WITHHELD'
                                  ? 'warning'
                                  : ind.status === 'HIGH' || ind.status === 'NEUTRAL'
                                    ? 'verified'
                                    : ind.status === 'LOW' || ind.status === 'ACIDIC' || ind.status === 'ALKALINE'
                                      ? 'info'
                                      : 'neutral'
                              }
                            >
                              {ind.statusLabel}
                            </Badge>
                          </div>
                          <p className="ap-font-mono text-xs font-semibold text-[var(--ap-text-primary)]">
                            {ind.enteredValueLabel}
                          </p>
                          {markerPercent !== null ? (
                            <div className="space-y-1 pt-0.5" aria-label={`${ind.label} visual range indicator`}>
                              <div className="relative h-2 w-full rounded-full overflow-hidden bg-gradient-to-r from-amber-500 via-emerald-500 to-sky-500 opacity-85">
                                <span
                                  className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 h-3.5 w-2 rounded-full bg-white border-2 border-[var(--ap-text-primary)] shadow"
                                  style={{ left: `${markerPercent}%` }}
                                />
                              </div>
                              <div className="flex items-center justify-between text-[10px] font-medium text-[var(--ap-text-muted)]">
                                <span>{spectrumLabels[0]}</span>
                                <span>{spectrumLabels[1]}</span>
                                <span>{spectrumLabels[2]}</span>
                              </div>
                            </div>
                          ) : null}
                          <p className="text-[11px] text-[var(--ap-text-secondary)]">{ind.normalizedLabel}</p>
                          <p className="text-[11px] text-[var(--ap-text-muted)]">{ind.note}</p>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </Card>

              <Card
                title="Estimated Fertilizer Quantities (kg)"
                badge={
                  <Badge tone={fertilizerEstimate.status === 'COMPUTED' ? 'illustrative' : 'warning'}>
                    {fertilizerEstimate.status === 'COMPUTED' ? 'Computed Estimate' : 'Withheld'}
                  </Badge>
                }
              >
                {fertilizerEstimate.status === 'WITHHELD' ? (
                  <EmptyState
                    title="Fertilizer Estimate Withheld"
                    description={
                      fertilizerEstimate.reasonIfWithheld ||
                      'Enter valid target N, P₂O₅, K₂O (kg/ha) doses and area to compute carrier weights.'
                    }
                  />
                ) : (
                  <div className="space-y-3 text-xs">
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                      <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5">
                        <div className="text-[11px] text-[var(--ap-text-muted)]">Urea (46% N)</div>
                        <div className="ap-font-mono text-lg font-bold text-[var(--ap-text-primary)]">
                          {fertilizerEstimate.ureaKg} kg
                        </div>
                      </div>
                      <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5">
                        <div className="text-[11px] text-[var(--ap-text-muted)]">
                          {fertilizerEstimate.dapKg != null ? 'DAP (18-46-0)' : 'SSP (16% P₂O₅)'}
                        </div>
                        <div className="ap-font-mono text-lg font-bold text-[var(--ap-text-primary)]">
                          {fertilizerEstimate.dapKg ?? fertilizerEstimate.sspKg} kg
                        </div>
                      </div>
                      <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5">
                        <div className="text-[11px] text-[var(--ap-text-muted)]">MOP (60% K₂O)</div>
                        <div className="ap-font-mono text-lg font-bold text-[var(--ap-text-primary)]">
                          {fertilizerEstimate.mopKg} kg
                        </div>
                      </div>
                    </div>

                    <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] p-3 space-y-1">
                      <p className="font-bold text-[var(--ap-text-primary)] flex items-center gap-1.5">
                        <Calculator size={13} /> Transparent Formula &amp; Product Assumptions
                      </p>
                      {fertilizerEstimate.formulasUsed.map((f) => (
                        <p key={f} className="ap-font-mono text-[11px] text-[var(--ap-text-secondary)] break-words">
                          • {f}
                        </p>
                      ))}
                      {fertilizerEstimate.assumptions.map((a) => (
                        <p key={a} className="text-[11px] text-[var(--ap-text-muted)]">
                          Assumption: {a}
                        </p>
                      ))}
                    </div>
                    <p className="text-[11px] text-[var(--ap-status-warning)]">{fertilizerEstimate.disclaimer}</p>
                  </div>
                )}
              </Card>

              <Card
                title="NASA POWER Root-Zone Soil Wetness (GWETROOT · 7 Anchors Only)"
                subtitle="Gridded satellite/model root-zone index (0–1 scale) — NOT an in-soil moisture probe."
                badge={<Badge tone={wetnessSummary.status === 'AVAILABLE' ? 'info' : 'warning'}>{wetnessSummary.status}</Badge>}
              >
                <div className="space-y-3 text-xs">
                  <div className="flex flex-wrap gap-1.5">
                    {NASA_POWER_SOIL_ANCHORS.map((a) => (
                      <button
                        key={a.marketId}
                        type="button"
                        onClick={() => setAnchorMarketId(a.marketId)}
                        className={`min-h-[34px] rounded-full border px-2.5 py-1 text-[11px] font-semibold cursor-pointer ${
                          anchorMarketId === a.marketId
                            ? 'bg-[var(--ap-accent-teal)] text-[var(--ap-text-inverse)] border-transparent'
                            : 'bg-[var(--ap-bg-subtle)] text-[var(--ap-text-secondary)] border-[var(--ap-border-subtle)]'
                        }`}
                      >
                        <MapPin size={11} className="inline mr-1" />
                        {a.label}
                      </button>
                    ))}
                  </div>

                  {historyLoading ? (
                    <LoadingState rows={2} label="Fetching NASA POWER GWETROOT..." />
                  ) : historyError ? (
                    <ErrorState message={historyError} onRetry={() => void loadRootZoneWetness(anchorMarketId)} />
                  ) : wetnessSummary.status === 'UNAVAILABLE' ? (
                    <div className="flex flex-wrap items-center gap-4 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3">
                      <RadialProgressRing
                        value={null}
                        max={1}
                        unit="GWET"
                        showAsPercentage={false}
                        variant="segmented"
                        color="blue"
                        label="Root-Zone Wetness"
                        sublabel="Unavailable"
                        size={126}
                      />
                      <p className="min-w-0 flex-1 text-[var(--ap-text-muted)]">{wetnessSummary.disclosure}</p>
                    </div>
                  ) : (
                    <div className="flex flex-wrap items-center gap-4 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3">
                      <RadialProgressRing
                        value={wetnessSummary.latestWetness}
                        max={1}
                        unit="GWET"
                        showAsPercentage={false}
                        variant="segmented"
                        color="blue"
                        label="Root-Zone Wetness"
                        sublabel={wetnessSummary.marketName || 'Anchor'}
                        size={132}
                      />
                      <div className="min-w-0 flex-1 space-y-1.5">
                        <p className="font-bold text-[var(--ap-text-primary)]">
                          {wetnessSummary.marketName}: Latest {wetnessSummary.latestWetness} GWET ({wetnessSummary.latestDate}) · Period Mean {wetnessSummary.meanWetness} ({wetnessSummary.validDaysCount}d)
                        </p>
                        <p className="text-[11px] text-[var(--ap-text-secondary)]">{wetnessSummary.disclosure}</p>
                      </div>
                    </div>
                  )}
                </div>
              </Card>
            </div>
          </div>
        </div>
      ) : null}

      {/* TAB 3: HEURISTIC LEAF SCREENING & EDUCATIONAL IPM REFERENCE LIBRARY */}
      {activeTab === 'health' ? (
        <div className="space-y-5">
          <DataStateBanner
            tone="warning"
            title="Heuristic Simulation — Not Verified Pathology CV Model"
            detail="Leaf screening reuses POST /api/ai/detect-disease (filename keyword & SHA-256 byte-hash heuristic simulation). The IPM Reference Library below provides cultural scouting education only — always verify CIBRC product labels and local KVK advisories before any intervention."
          />

          <DiseaseScanner />

          <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
            <Card
              title="Educational Integrated Pest Management (IPM) Reference Library"
              subtitle="Cultural practices & scouting awareness — strictly educational (no automated chemical prescriptions)"
              badge={<Badge tone="illustrative">Educational IPM Reference</Badge>}
              className="xl:col-span-7"
            >
              <div className="space-y-4">
                <FilterBar
                  searchValue={ipmSearch}
                  onSearchChange={setIpmSearch}
                  searchPlaceholder="Filter IPM guides by crop or pest (Rice, Wheat, Turmeric, Onion, Cotton)..."
                  searchLabel="Filter IPM reference library"
                />

                <div className="space-y-3">
                  {filteredIpm.map((guide) => (
                    <article
                      key={guide.id}
                      className="rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3.5 space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h4 className="text-xs font-bold text-[var(--ap-text-primary)]">{guide.cropGroup}</h4>
                        <Badge tone="neutral">{guide.focusPestOrDisease}</Badge>
                      </div>
                      <ul className="list-disc pl-4 space-y-1 text-xs text-[var(--ap-text-secondary)]">
                        {guide.culturalPractices.map((pt) => (
                          <li key={pt}>{pt}</li>
                        ))}
                      </ul>
                      <p className="text-[11px] text-[var(--ap-text-primary)]">
                        <strong>Scouting Check:</strong> {guide.scoutingTrigger}
                      </p>
                      <p className="text-[11px] text-[var(--ap-status-warning)] flex items-center gap-1">
                        <ShieldAlert size={12} className="shrink-0" /> {guide.disclaimer}
                      </p>
                    </article>
                  ))}
                </div>
              </div>
            </Card>

            <Card
              title="Stage 2.5 Unavailable Capabilities & Data Boundaries"
              subtitle="Capabilities intentionally withheld until verified lab, sensor, parcel, or CV pipelines exist"
              badge={<Badge tone="neutral">Honesty Registry</Badge>}
              className="xl:col-span-5"
            >
              <div className="space-y-2.5 text-xs">
                {unavailableList.map((item) => (
                  <div
                    key={item.id}
                    className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-[var(--ap-text-primary)]">{item.capability}</span>
                      <Badge tone={item.status === 'HEURISTIC_ONLY' ? 'illustrative' : 'warning'}>
                        {item.status}
                      </Badge>
                    </div>
                    <p className="text-[11px] text-[var(--ap-text-secondary)] leading-relaxed">{item.explanation}</p>
                  </div>
                ))}
                <p className="text-[11px] text-[var(--ap-text-muted)] pt-1 flex items-center gap-1">
                  <Info size={12} /> Rural Services / KVK Directory workflows belong cleanly to Stage 2.6 (`/services`).
                </p>
                <Link to="/dashboard?tab=ai-health" className="inline-flex items-center gap-1 font-bold text-[var(--ap-accent-teal)] underline">
                  <Layers size={12} /> View Leaf Scanner inside Dashboard
                </Link>
              </div>
            </Card>
          </div>
        </div>
      ) : null}
    </div>
  );
};

export default CropSoilIntelligenceView;
