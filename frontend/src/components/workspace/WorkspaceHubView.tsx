import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowDown,
  ArrowUp,
  Bookmark,
  Calculator,
  Check,
  Clock,
  Eye,
  EyeOff,
  LayoutGrid,
  MapPin,
  Plus,
  RefreshCw,
  RotateCcw,
  Save,
  Sprout,
  Star,
  Trash2,
} from 'lucide-react';
import { fetchComparableCommodities } from '../../api/marketComparisonService';
import {
  addSavedCrop,
  addSavedMarket,
  clearWorkspaceActivity,
  deleteSavedCrop,
  deleteSavedMarket,
  fetchWorkspaceOverview,
  reorderSavedCrops,
  reorderSavedMarkets,
  resetDashboardLayout,
  routeForActivity,
  saveDashboardLayout,
  searchCanonicalMarkets,
  setDefaultSavedCrop,
  updateWorkspacePreferences,
} from '../../api/workspaceService';
import { useAuth } from '../../context/AuthContext';
import type { ComparableCommodityItem } from '../../types/marketComparison';
import type {
  CanonicalMarketCatalogItem,
  DashboardWidgetConfigEntry,
  SavedCropItem,
  SavedMarketItem,
  WorkspaceOverviewResponse,
} from '../../types/workspace';
import { formatInrCurrency } from '../../utils/formatters';
import { isRequestCancellation } from '../../utils/geoRequestLifecycle';
import {
  AgriVisualAsset,
  Badge,
  BotanicalFieldHero,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  FormField,
  LoadingState,
  SelectControl,
} from '../ui';

export const WorkspaceHubView: React.FC = () => {
  const { user } = useAuth();
  const [overview, setOverview] = useState<WorkspaceOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [actionBusy, setActionBusy] = useState(false);

  // Market search & add
  const [marketSearch, setMarketSearch] = useState('');
  const [marketCatalog, setMarketCatalog] = useState<CanonicalMarketCatalogItem[]>([]);
  const [selectedMarketId, setSelectedMarketId] = useState('');
  const [followedCropId, setFollowedCropId] = useState('');
  const [marketNotes, setMarketNotes] = useState('');

  // Crop search & add
  const [crops, setCrops] = useState<ComparableCommodityItem[]>([]);
  const [cropToSave, setCropToSave] = useState('wheat');
  const [cropVariety, setCropVariety] = useState('');
  const [cropGrade, setCropGrade] = useState('');
  const [cropDefault, setCropDefault] = useState(false);

  // Geographic preferences
  const [prefState, setPrefState] = useState('');
  const [prefDistrict, setPrefDistrict] = useState('');

  // Dashboard layout draft
  const [widgetDraft, setWidgetDraft] = useState<DashboardWidgetConfigEntry[]>([]);
  const [layoutDensity, setLayoutDensity] = useState<'standard' | 'compact'>('standard');

  // Destructive confirmation state
  const [confirmState, setConfirmState] = useState<
    | { kind: 'market'; item: SavedMarketItem }
    | { kind: 'crop'; item: SavedCropItem }
    | { kind: 'activity' }
    | null
  >(null);

  const loadWorkspace = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchWorkspaceOverview(signal);
      setOverview(data);
      setPrefState(data.preferences.default_state ?? '');
      setPrefDistrict(data.preferences.default_district ?? '');
      setWidgetDraft(data.dashboard_layout.widgets ?? []);
      setLayoutDensity((data.dashboard_layout.display_prefs?.density as 'standard' | 'compact') || 'standard');
    } catch (err) {
      if (!isRequestCancellation(err, signal)) {
        setError('Unable to load your personalized workspace.');
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadWorkspace(controller.signal);
    searchCanonicalMarkets({ limit: 30 }, controller.signal)
      .then((list) => {
        setMarketCatalog(list);
        if (list.length > 0) setSelectedMarketId(list[0].canonical_market_id);
      })
      .catch(() => {});
    fetchComparableCommodities({ min_markets: 1, limit: 100 }, controller.signal)
      .then((res) => setCrops(res.items ?? []))
      .catch(() => {});
    return () => controller.abort();
  }, [loadWorkspace]);

  const handleMarketSearch = async () => {
    try {
      const res = await searchCanonicalMarkets({ query: marketSearch, limit: 30 });
      setMarketCatalog(res);
      if (res.length > 0) setSelectedMarketId(res[0].canonical_market_id);
    } catch {
      setError('Failed to search verified markets.');
    }
  };

  const handleSavePrefs = async () => {
    setActionBusy(true);
    setError(null);
    setNotice(null);
    try {
      await updateWorkspacePreferences({
        default_state: prefState.trim(),
        default_district: prefDistrict.trim(),
      });
      setNotice('Geographic workspace preferences updated.');
      await loadWorkspace();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to update preferences.');
    } finally {
      setActionBusy(false);
    }
  };

  const handleAddMarket = async () => {
    if (!selectedMarketId) return;
    setActionBusy(true);
    setError(null);
    setNotice(null);
    try {
      await addSavedMarket({
        canonical_market_id: selectedMarketId,
        followed_crop_id: followedCropId.trim(),
        notes: marketNotes.trim(),
      });
      setMarketNotes('');
      setNotice('Market saved to your workspace favourites.');
      await loadWorkspace();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to save market.');
    } finally {
      setActionBusy(false);
    }
  };

  const handleMoveMarket = async (idx: number, dir: -1 | 1) => {
    if (!overview) return;
    const list = [...overview.saved_markets];
    const target = idx + dir;
    if (target < 0 || target >= list.length) return;
    const [moved] = list.splice(idx, 1);
    list.splice(target, 0, moved);
    setActionBusy(true);
    try {
      const updated = await reorderSavedMarkets(list.map((m) => m.id));
      setOverview({ ...overview, saved_markets: updated });
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to reorder saved markets.');
    } finally {
      setActionBusy(false);
    }
  };

  const handleAddCrop = async () => {
    if (!cropToSave.trim()) return;
    setActionBusy(true);
    setError(null);
    setNotice(null);
    try {
      await addSavedCrop({
        canonical_crop_id: cropToSave.trim(),
        preferred_variety: cropVariety.trim(),
        preferred_grade: cropGrade.trim(),
        is_default: cropDefault,
      });
      setCropVariety('');
      setCropGrade('');
      setCropDefault(false);
      setNotice('Crop saved to My Crops.');
      await loadWorkspace();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Unable to save crop.');
    } finally {
      setActionBusy(false);
    }
  };

  const handleSetDefaultCrop = async (recordId: string) => {
    setActionBusy(true);
    setError(null);
    try {
      await setDefaultSavedCrop(recordId);
      setNotice('Default crop updated.');
      await loadWorkspace();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to set default crop.');
    } finally {
      setActionBusy(false);
    }
  };

  const handleMoveCrop = async (idx: number, dir: -1 | 1) => {
    if (!overview) return;
    const list = [...overview.saved_crops];
    const target = idx + dir;
    if (target < 0 || target >= list.length) return;
    const [moved] = list.splice(idx, 1);
    list.splice(target, 0, moved);
    setActionBusy(true);
    try {
      const updated = await reorderSavedCrops(list.map((c) => c.id));
      setOverview({ ...overview, saved_crops: updated });
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to reorder saved crops.');
    } finally {
      setActionBusy(false);
    }
  };

  const handleMoveWidget = (idx: number, dir: -1 | 1) => {
    const next = [...widgetDraft];
    const target = idx + dir;
    if (target < 0 || target >= next.length) return;
    const [item] = next.splice(idx, 1);
    next.splice(target, 0, item);
    setWidgetDraft(next);
  };

  const handleSaveLayout = async () => {
    setActionBusy(true);
    setError(null);
    setNotice(null);
    try {
      const saved = await saveDashboardLayout({
        widgets: widgetDraft.map((w) => ({ widget_id: w.widget_id, visible: w.visible })),
        display_prefs: { density: layoutDensity },
      });
      setWidgetDraft(saved.widgets);
      setNotice('Dashboard widget layout saved and synced to your account.');
      await loadWorkspace();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to save dashboard layout.');
    } finally {
      setActionBusy(false);
    }
  };

  const handleResetLayout = async () => {
    setActionBusy(true);
    setError(null);
    setNotice(null);
    try {
      const def = await resetDashboardLayout();
      setWidgetDraft(def.widgets);
      setNotice('Dashboard restored to default widget layout.');
      await loadWorkspace();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to reset layout.');
    } finally {
      setActionBusy(false);
    }
  };

  const executeConfirmedDelete = async () => {
    if (!confirmState) return;
    setActionBusy(true);
    setError(null);
    try {
      if (confirmState.kind === 'market') {
        await deleteSavedMarket(confirmState.item.id);
        setNotice(`Removed ${confirmState.item.market.market_name} from Saved Markets.`);
      } else if (confirmState.kind === 'crop') {
        await deleteSavedCrop(confirmState.item.id);
        setNotice(`Removed ${confirmState.item.display_name} from My Crops.`);
      } else {
        await clearWorkspaceActivity();
        setNotice('Cleared recent workspace activity history.');
      }
      setConfirmState(null);
      await loadWorkspace();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Action failed.');
    } finally {
      setActionBusy(false);
    }
  };

  if (loading && !overview) {
    return <LoadingState rows={5} label="Loading personalized AgroPulse workspace..." />;
  }

  return (
    <div className="space-y-5 min-w-0">
      <BotanicalFieldHero
        eyebrow={`${user?.role ?? 'AUTHENTICATED'} Workspace`}
        title={`Personal Workspace — ${user?.display_name ?? 'Member'}`}
        subtitle="Saved canonical mandis, crop portfolio, dashboard widget layouts, and activity belong strictly to your account."
        scene="farm-panorama"
        imageSrc="/assets/agri/farm-field-morning.webp"
        badge={{ label: 'Account Synced', tone: 'verified' }}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Link
              to="/explorer"
              className="min-h-[38px] inline-flex items-center gap-1 rounded-[var(--ap-radius-sm)] bg-white/90 px-3 py-1.5 text-xs font-bold text-emerald-950 hover:bg-white transition-colors"
            >
              Market Map &amp; Coverage
            </Link>
            {user?.role && ['FARMER', 'TRADER', 'FPO', 'PLATFORM_ADMIN'].includes(user.role) ? (
              <Link
                to="/marketplace"
                className="min-h-[38px] inline-flex items-center gap-1 rounded-[var(--ap-radius-sm)] bg-white/90 px-3 py-1.5 text-xs font-bold text-emerald-950 hover:bg-white transition-colors"
              >
                Marketplace Prep
              </Link>
            ) : null}
            <Button
              size="sm"
              variant="secondary"
              iconLeft={<RefreshCw size={13} />}
              onClick={() => loadWorkspace()}
              className="!bg-white/90 !text-emerald-950 !border-transparent hover:!bg-white"
            >
              Refresh
            </Button>
          </div>
        }
        telemetry={[
          {
            label: 'Saved Mandis',
            value: String(overview?.saved_markets?.length ?? 0),
            tone: 'live',
          },
          {
            label: 'Saved Crops',
            value: String(overview?.saved_crops?.length ?? 0),
            tone: 'verified',
          },
          {
            label: 'Preferred Region',
            value: [prefDistrict, prefState].filter(Boolean).join(', ') || 'Not Set',
            tone: prefState ? 'verified' : 'neutral',
          },
        ]}
      />

      {error ? <ErrorState message={error} onRetry={() => loadWorkspace()} /> : null}
      {notice ? (
        <div role="status" className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-success-border)] bg-[var(--ap-status-success-bg)] px-3.5 py-2.5 text-xs font-semibold text-[var(--ap-status-success)]">
          {notice}
        </div>
      ) : null}

      {/* Geographic Context */}
      <Card title="Geographic & Workspace Context" badge={<Badge tone="verified">Persisted</Badge>}>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
          <FormField
            id="ws-pref-state"
            label="Preferred State"
            inputProps={{
              value: prefState,
              placeholder: 'e.g. Telangana',
              onChange: (e) => setPrefState(e.target.value),
            }}
          />
          <FormField
            id="ws-pref-district"
            label="Preferred District"
            inputProps={{
              value: prefDistrict,
              placeholder: 'e.g. Nizamabad',
              onChange: (e) => setPrefDistrict(e.target.value),
            }}
          />
          <div>
            <Button size="md" variant="primary" iconLeft={<Save size={14} />} onClick={handleSavePrefs} disabled={actionBusy}>
              Save Geography
            </Button>
          </div>
        </div>
      </Card>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5 items-start">
        {/* Saved Markets */}
        <Card
          title="Saved Markets (Favourite Mandis)"
          subtitle="Canonical AGMARKNET & registry mandis with optional followed crop snapshot."
          badge={<Badge tone="live">{overview?.saved_markets.length ?? 0} Saved</Badge>}
        >
          <div className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-12 gap-2 items-end">
              <div className="sm:col-span-8">
                <FormField
                  id="ws-market-search"
                  label="Search Verified Mandis"
                  inputProps={{
                    value: marketSearch,
                    placeholder: 'Search mandi or district...',
                    onChange: (e) => setMarketSearch(e.target.value),
                  }}
                />
              </div>
              <div className="sm:col-span-4">
                <Button size="md" fullWidth variant="secondary" onClick={handleMarketSearch}>
                  Search
                </Button>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 items-end">
              <SelectControl
                id="ws-market-select"
                label="Canonical Market"
                value={selectedMarketId}
                options={
                  marketCatalog.length > 0
                    ? marketCatalog.map((m) => ({
                        value: m.canonical_market_id,
                        label: `${m.market_name} (${m.district}, ${m.state})`,
                      }))
                    : [{ value: '', label: 'Search to load markets' }]
                }
                onChange={(e) => setSelectedMarketId(e.target.value)}
              />
              <SelectControl
                id="ws-market-crop"
                label="Followed Commodity (Optional)"
                value={followedCropId}
                options={[
                  { value: '', label: 'All Commodities' },
                  ...crops.map((c) => ({ value: c.canonical_crop_id, label: c.display_name })),
                ]}
                onChange={(e) => setFollowedCropId(e.target.value)}
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-12 gap-2.5 items-end">
              <div className="sm:col-span-8">
                <FormField
                  id="ws-market-notes"
                  label="Note (Optional)"
                  inputProps={{
                    value: marketNotes,
                    placeholder: 'e.g. Primary spice yard',
                    onChange: (e) => setMarketNotes(e.target.value),
                  }}
                />
              </div>
              <div className="sm:col-span-4">
                <Button size="md" fullWidth variant="primary" iconLeft={<Plus size={14} />} onClick={handleAddMarket} disabled={actionBusy || !selectedMarketId}>
                  Add Market
                </Button>
              </div>
            </div>

            {overview?.saved_markets.length === 0 ? (
              <EmptyState
                title="No saved markets yet"
                description="Select a canonical market above to pin it to your personalized dashboard and quick comparisons."
              />
            ) : (
              <div className="space-y-2.5 pt-2">
                {overview?.saved_markets.map((item, idx) => (
                  <div
                    key={item.id}
                    className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex flex-wrap items-center justify-between gap-2.5"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <MapPin size={14} className="text-[var(--ap-accent-teal)] shrink-0" />
                        <span className="font-bold text-sm text-[var(--ap-text-primary)] break-words">
                          {item.market.market_name}
                        </span>
                        <Badge tone={item.market.coordinates_verified ? 'verified' : 'warning'}>
                          {item.market.coordinates_verified ? 'Coords Verified' : 'Unlocated'}
                        </Badge>
                      </div>
                      <p className="text-xs text-[var(--ap-text-secondary)] mt-0.5">
                        {item.market.district}, {item.market.state}
                        {item.followed_crop_name ? ` · Crop: ${item.followed_crop_name}` : ''}
                      </p>
                      {item.latest_observed_snapshot ? (
                        <p className="text-[11px] font-semibold text-[var(--ap-accent-teal)] mt-0.5">
                          Latest: {formatInrCurrency(item.latest_observed_snapshot.modal_price)} ({item.latest_observed_snapshot.arrival_date})
                        </p>
                      ) : null}
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Link to="/markets/compare" className="text-xs font-bold text-[var(--ap-accent-blue)] underline mr-1">
                        Compare
                      </Link>
                      <Button size="sm" variant="subtle" aria-label={`Move ${item.market.market_name} up`} onClick={() => handleMoveMarket(idx, -1)} disabled={idx === 0 || actionBusy}>
                        <ArrowUp size={13} />
                      </Button>
                      <Button size="sm" variant="subtle" aria-label={`Move ${item.market.market_name} down`} onClick={() => handleMoveMarket(idx, 1)} disabled={idx === (overview?.saved_markets.length ?? 0) - 1 || actionBusy}>
                        <ArrowDown size={13} />
                      </Button>
                      <Button size="sm" variant="danger" aria-label={`Remove ${item.market.market_name}`} onClick={() => setConfirmState({ kind: 'market', item })} disabled={actionBusy}>
                        <Trash2 size={13} />
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>

        {/* My Crops */}
        <Card
          title="My Crops"
          subtitle="Save preferred crops, verified varieties/grades, and set one default crop."
          badge={<Badge tone="verified">{overview?.saved_crops.length ?? 0} Crops</Badge>}
        >
          <div className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              <SelectControl
                id="ws-crop-select"
                label="Canonical Crop"
                value={cropToSave}
                options={
                  crops.length > 0
                    ? crops.map((c) => ({ value: c.canonical_crop_id, label: c.display_name }))
                    : [
                        { value: 'wheat', label: 'Wheat' },
                        { value: 'turmeric', label: 'Turmeric' },
                        { value: 'rice', label: 'Rice' },
                      ]
                }
                onChange={(e) => setCropToSave(e.target.value)}
              />
              <FormField
                id="ws-crop-variety"
                label="Preferred Variety (Opt)"
                inputProps={{
                  value: cropVariety,
                  placeholder: 'e.g. Dara / Finger',
                  onChange: (e) => setCropVariety(e.target.value),
                }}
              />
              <FormField
                id="ws-crop-grade"
                label="Preferred Grade (Opt)"
                inputProps={{
                  value: cropGrade,
                  placeholder: 'e.g. FAQ / Local',
                  onChange: (e) => setCropGrade(e.target.value),
                }}
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2">
              <label htmlFor="ws-crop-default" className="inline-flex items-center gap-2 text-xs font-medium text-[var(--ap-text-secondary)] cursor-pointer">
                <input
                  id="ws-crop-default"
                  name="is_default_crop"
                  type="checkbox"
                  checked={cropDefault}
                  onChange={(e) => setCropDefault(e.target.checked)}
                  className="h-4 w-4 accent-[var(--ap-accent-teal)]"
                />
                Set as default crop
              </label>
              <Button size="sm" variant="primary" iconLeft={<Plus size={14} />} onClick={handleAddCrop} disabled={actionBusy}>
                Add to My Crops
              </Button>
            </div>

            {overview?.saved_crops.length === 0 ? (
              <EmptyState
                title="No saved crops yet"
                description="Save your frequently tracked crops to jump cleanly into Market Intelligence and Farm Economics."
              />
            ) : (
              <div className="space-y-2.5 pt-2">
                {overview?.saved_crops.map((item, idx) => (
                  <div
                    key={item.id}
                    className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex flex-wrap items-center justify-between gap-2.5"
                  >
                    <div className="flex items-start gap-2.5 min-w-0 flex-1">
                      <AgriVisualAsset variant="crop" commodity={item.display_name} size="sm" photo />
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Sprout size={14} className="text-[var(--ap-accent-teal)] shrink-0" />
                          <span className="font-bold text-sm text-[var(--ap-text-primary)]">{item.display_name}</span>
                          {item.is_default ? <Badge tone="verified">Default</Badge> : null}
                        </div>
                        <p className="text-xs text-[var(--ap-text-secondary)] mt-0.5">
                          {item.preferred_variety || 'Any variety'} / {item.preferred_grade || 'Any grade'}
                        </p>
                        <div className="flex flex-wrap gap-3 mt-1 text-[11px]">
                          <Link to="/markets/compare" className="font-bold text-[var(--ap-accent-blue)] underline">
                            Compare Mandis
                          </Link>
                          <Link to="/farm-economics" className="font-bold text-[var(--ap-accent-teal)] underline">
                            Profit Planner
                          </Link>
                        </div>
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {!item.is_default ? (
                        <Button size="sm" variant="secondary" iconLeft={<Star size={12} />} onClick={() => handleSetDefaultCrop(item.id)} disabled={actionBusy}>
                          Set Default
                        </Button>
                      ) : null}
                      <Button size="sm" variant="subtle" aria-label={`Move ${item.display_name} up`} onClick={() => handleMoveCrop(idx, -1)} disabled={idx === 0 || actionBusy}>
                        <ArrowUp size={13} />
                      </Button>
                      <Button size="sm" variant="subtle" aria-label={`Move ${item.display_name} down`} onClick={() => handleMoveCrop(idx, 1)} disabled={idx === (overview?.saved_crops.length ?? 0) - 1 || actionBusy}>
                        <ArrowDown size={13} />
                      </Button>
                      <Button size="sm" variant="danger" aria-label={`Remove ${item.display_name}`} onClick={() => setConfirmState({ kind: 'crop', item })} disabled={actionBusy}>
                        <Trash2 size={13} />
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>
      </div>

      {/* Personalized Dashboard Widget Customization */}
      <Card
        title="Personalized Dashboard Widget Layout"
        subtitle="Enable, hide, and reorder approved dashboard widgets. Changes apply directly to Dashboard Overview."
        badge={<Badge tone={overview?.dashboard_layout.is_customized ? 'verified' : 'neutral'}>{overview?.dashboard_layout.is_customized ? `v${overview.dashboard_layout.layout_version} Customized` : 'Default Layout'}</Badge>}
        headerActions={
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" iconLeft={<RotateCcw size={13} />} onClick={handleResetLayout} disabled={actionBusy}>
              Restore Default
            </Button>
            <Button size="sm" variant="primary" iconLeft={<Check size={13} />} onClick={handleSaveLayout} disabled={actionBusy}>
              Save Layout
            </Button>
          </div>
        }
      >
        <div className="mb-3 max-w-xs">
          <SelectControl
            id="ws-layout-density"
            label="Widget Density"
            value={layoutDensity}
            options={[
              { value: 'standard', label: 'Standard Cards' },
              { value: 'compact', label: 'Compact Strip' },
            ]}
            onChange={(e) => setLayoutDensity(e.target.value as 'standard' | 'compact')}
          />
        </div>
        <div className="space-y-2">
          {widgetDraft.map((w, idx) => (
            <div
              key={w.widget_id}
              className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5 flex flex-wrap items-center justify-between gap-2"
            >
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <LayoutGrid size={14} className="text-[var(--ap-accent-teal)] shrink-0" />
                  <span className="font-bold text-xs sm:text-sm text-[var(--ap-text-primary)]">{w.title}</span>
                  <Badge tone={w.visible ? 'verified' : 'neutral'}>{w.visible ? 'Visible' : 'Hidden'}</Badge>
                </div>
                <p className="text-[11px] text-[var(--ap-text-muted)] mt-0.5">
                  {w.description} · Source: {w.data_source}
                </p>
              </div>
              <div className="flex items-center gap-1.5">
                <Button
                  size="sm"
                  variant="secondary"
                  iconLeft={w.visible ? <Eye size={13} /> : <EyeOff size={13} />}
                  onClick={() =>
                    setWidgetDraft((prev) =>
                      prev.map((item, i) => (i === idx ? { ...item, visible: !item.visible } : item))
                    )
                  }
                >
                  {w.visible ? 'Hide' : 'Show'}
                </Button>
                <Button size="sm" variant="subtle" aria-label={`Move ${w.title} up`} onClick={() => handleMoveWidget(idx, -1)} disabled={idx === 0}>
                  <ArrowUp size={13} />
                </Button>
                <Button size="sm" variant="subtle" aria-label={`Move ${w.title} down`} onClick={() => handleMoveWidget(idx, 1)} disabled={idx === widgetDraft.length - 1}>
                  <ArrowDown size={13} />
                </Button>
              </div>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5 items-start">
        {/* Saved Farm Economics Shortcuts (Referenced by ID only) */}
        <Card
          title="Saved Farm Economics Scenarios"
          subtitle="Direct shortcuts referencing your existing Farm Economics records without duplicating data."
          headerActions={
            <Link to="/farm-economics" className="text-xs font-bold text-[var(--ap-accent-teal)] underline">
              Open Planner
            </Link>
          }
        >
          {overview?.recent_scenarios.length === 0 ? (
            <EmptyState
              title="No saved economics scenarios"
              description="Create a cost & profit budget in Farm Economics to see quick shortcuts here."
            />
          ) : (
            <div className="space-y-2.5">
              {overview?.recent_scenarios.map((sc) => (
                <div
                  key={sc.id}
                  className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 flex flex-wrap items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 font-bold text-sm text-[var(--ap-text-primary)]">
                      <Calculator size={14} className="text-[var(--ap-accent-teal)] shrink-0" />
                      <span className="break-words">{sc.title}</span>
                    </div>
                    <p className="text-xs text-[var(--ap-text-secondary)]">
                      Crop: {sc.crop_id} · Net Return:{' '}
                      {sc.net_estimated_return != null ? formatInrCurrency(sc.net_estimated_return) : 'Incomplete'}
                    </p>
                  </div>
                  <Link to="/farm-economics" className="text-xs font-bold text-[var(--ap-accent-teal)] underline">
                    Open in Planner
                  </Link>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* Bounded Recent Activity */}
        <Card
          title="Recent Workspace Activity"
          subtitle={`Bounded to latest ${overview?.policy.max_recent_activity ?? 25} entries; no secrets or full URLs stored.`}
          headerActions={
            (overview?.recent_activity.length ?? 0) > 0 ? (
              <Button size="sm" variant="danger" iconLeft={<Trash2 size={13} />} onClick={() => setConfirmState({ kind: 'activity' })} disabled={actionBusy}>
                Clear History
              </Button>
            ) : null
          }
        >
          {overview?.recent_activity.length === 0 ? (
            <EmptyState
              title="No recent activity recorded"
              description="Views of commodities, market comparisons, markets, and scenarios will appear here cleanly for quick resume."
            />
          ) : (
            <div className="space-y-2">
              {overview?.recent_activity.map((act) => (
                <div
                  key={act.id}
                  className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5 flex flex-wrap items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5 text-xs font-bold text-[var(--ap-text-primary)]">
                      <Clock size={13} className="text-[var(--ap-accent-blue)] shrink-0" />
                      <span>{act.activity_type.replace(/_/g, ' ')}</span>
                      <Badge tone="neutral">{act.resource_id}</Badge>
                    </div>
                    <p className="text-[11px] text-[var(--ap-text-muted)] mt-0.5">
                      {new Date(act.updated_at).toLocaleString()}
                    </p>
                  </div>
                  <Link to={routeForActivity(act)} className="text-xs font-bold text-[var(--ap-accent-teal)] underline inline-flex items-center gap-1">
                    <Bookmark size={12} /> Resume
                  </Link>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      <ConfirmDialog
        open={Boolean(confirmState)}
        title={
          confirmState?.kind === 'market'
            ? 'Remove Saved Market'
            : confirmState?.kind === 'crop'
              ? 'Remove Saved Crop'
              : 'Clear Recent Activity'
        }
        description={
          confirmState?.kind === 'market'
            ? `Remove "${confirmState.item.market.market_name}" from your saved markets?`
            : confirmState?.kind === 'crop'
              ? `Remove "${confirmState.item.display_name}" from My Crops?`
              : 'Clear all recorded recent activity entries from your workspace?'
        }
        confirmLabel="Confirm"
        danger
        onCancel={() => setConfirmState(null)}
        onConfirm={executeConfirmedDelete}
      />
    </div>
  );
};

export default WorkspaceHubView;
