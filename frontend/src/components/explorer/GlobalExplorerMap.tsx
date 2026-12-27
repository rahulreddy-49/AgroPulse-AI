import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  CircleMarker,
  GeoJSON,
  MapContainer,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
  useMapEvents,
} from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import { AlertCircle, Layers, Loader2, MapPin, ShieldAlert } from 'lucide-react';
import { fetchGeoBoundaries } from '../../api/geoService';
import type { AgriculturalMarketItem, BoundaryItem } from '../../types/geoExplorer';
import {
  filterMarketsWithVerifiedCoords,
  formatBboxQuery,
  getBoundarySourceNotice,
  resolveBoundaryRequestPlan,
} from '../../utils/explorerHelpers';
import { isRequestCancellation } from '../../utils/geoRequestLifecycle';

interface GlobalExplorerMapProps {
  selectedCountryIso2: string | null;
  selectedAreaId: string | null;
  selectedAreaName?: string | null;
  focusCoords?: [number, number] | null;
  focusZoom?: number;
  markets: AgriculturalMarketItem[];
  totalMarketsUnfiltered: number;
  selectedMarketId: string | null;
  showCentroidRefs?: boolean;
  onToggleCentroidRefs?: () => void;
  onSelectCountryIso2: (iso2: string) => void;
  onSelectBoundary: (boundary: BoundaryItem) => void;
  onSelectMarket: (market: AgriculturalMarketItem) => void;
  onViewportBboxChange?: (bbox: string | null) => void;
}

const MapViewportController: React.FC<{
  focusCoords?: [number, number] | null;
  focusZoom?: number;
  onViewportChange: (zoom: number, bbox: string | null) => void;
}> = ({ focusCoords, focusZoom, onViewportChange }) => {
  const map = useMap();
  const initialReported = useRef(false);

  useEffect(() => {
    if (focusCoords && Number.isFinite(focusCoords[0]) && Number.isFinite(focusCoords[1])) {
      map.setView(focusCoords, focusZoom ?? map.getZoom(), { animate: true });
    }
  }, [focusCoords?.[0], focusCoords?.[1], focusZoom, map]);

  useEffect(() => {
    if (!initialReported.current) {
      initialReported.current = true;
      const b = map.getBounds();
      onViewportChange(
        map.getZoom(),
        formatBboxQuery(b.getWest(), b.getSouth(), b.getEast(), b.getNorth())
      );
    }
  }, [map, onViewportChange]);

  useMapEvents({
    moveend: () => {
      const b = map.getBounds();
      onViewportChange(
        map.getZoom(),
        formatBboxQuery(b.getWest(), b.getSouth(), b.getEast(), b.getNorth())
      );
    },
    zoomend: () => {
      const b = map.getBounds();
      onViewportChange(
        map.getZoom(),
        formatBboxQuery(b.getWest(), b.getSouth(), b.getEast(), b.getNorth())
      );
    },
  });

  return null;
};

export const GlobalExplorerMap: React.FC<GlobalExplorerMapProps> = ({
  selectedCountryIso2,
  selectedAreaId,
  selectedAreaName,
  focusCoords,
  focusZoom,
  markets,
  totalMarketsUnfiltered,
  selectedMarketId,
  showCentroidRefs = false,
  onToggleCentroidRefs,
  onSelectCountryIso2,
  onSelectBoundary,
  onSelectMarket,
  onViewportBboxChange,
}) => {
  const [basemap, setBasemap] = useState<'osm' | 'satellite'>('osm');
  const [showBoundaries, setShowBoundaries] = useState(true);
  const [showMarkets, setShowMarkets] = useState(true);
  const [admLevelOverride, setAdmLevelOverride] = useState<'AUTO' | 'ADM0' | 'ADM1' | 'ADM2'>('AUTO');

  const [zoomLevel, setZoomLevel] = useState<number>(3);
  const [viewportBbox, setViewportBbox] = useState<string | null>(null);
  const [boundaries, setBoundaries] = useState<BoundaryItem[]>([]);
  const [activeBoundary, setActiveBoundary] = useState<BoundaryItem | null>(null);
  const [loadingBounds, setLoadingBounds] = useState(false);
  const [boundError, setBoundError] = useState<string | null>(null);
  const boundRequestSeqRef = useRef<number>(0);

  const handleViewportChange = React.useCallback(
    (zoom: number, bbox: string | null) => {
      setZoomLevel(zoom);
      setViewportBbox(bbox);
      onViewportBboxChange?.(bbox);
    },
    [onViewportBboxChange]
  );

  // Clear active boundary caption when selected country changes
  useEffect(() => {
    setActiveBoundary(null);
  }, [selectedCountryIso2]);

  // Lazy-load boundaries constrained by zoom level, selected country, and current viewport bbox
  useEffect(() => {
    if (!showBoundaries) {
      boundRequestSeqRef.current += 1;
      setBoundaries([]);
      setBoundError(null);
      setLoadingBounds(false);
      return;
    }
    const requestId = ++boundRequestSeqRef.current;
    const controller = new AbortController();
    const isCurrent = () =>
      boundRequestSeqRef.current === requestId && !controller.signal.aborted;

    const timer = setTimeout(async () => {
      if (!isCurrent()) {
        return;
      }
      setLoadingBounds(true);
      setBoundError(null);
      try {
        const autoPlan = resolveBoundaryRequestPlan(zoomLevel, selectedCountryIso2);
        const effLevel = admLevelOverride === 'AUTO' ? autoPlan.admLevel : admLevelOverride;
        const params: Record<string, any> = {
          adm_level: effLevel,
          include_geometry: true,
          valid_only: true,
          limit: effLevel === 'ADM0' ? 95 : 120,
        };
        if (selectedCountryIso2 && (effLevel !== 'ADM0' || admLevelOverride === 'ADM0')) {
          params.country_iso2 = selectedCountryIso2;
        }
        if (viewportBbox && !(selectedCountryIso2 && effLevel !== 'ADM2')) {
          params.bbox = viewportBbox;
        } else if (viewportBbox && effLevel === 'ADM2') {
          params.bbox = viewportBbox;
        }
        const res = await fetchGeoBoundaries(params, controller.signal);
        if (!isCurrent()) {
          return;
        }
        let items = res.items || [];
        // Fallback to ADM0 polygon when zooming into a country with no imported ADM1/ADM2 geometry
        if (items.length === 0 && selectedCountryIso2 && admLevelOverride === 'AUTO' && effLevel !== 'ADM0') {
          const fallbackRes = await fetchGeoBoundaries(
            {
              country_iso2: selectedCountryIso2,
              adm_level: 'ADM0',
              include_geometry: true,
              valid_only: true,
              limit: 5,
            },
            controller.signal
          );
          if (!isCurrent()) {
            return;
          }
          items = fallbackRes.items || [];
        }
        setBoundaries(items);
      } catch (err: any) {
        if (!isCurrent() || isRequestCancellation(err, controller.signal)) {
          return;
        }
        setBoundError('Unable to load boundary polygons for this viewport.');
      } finally {
        if (isCurrent()) {
          setLoadingBounds(false);
        }
      }
    }, 180);

    return () => {
      boundRequestSeqRef.current += 1;
      clearTimeout(timer);
      controller.abort();
    };
  }, [showBoundaries, zoomLevel, viewportBbox, selectedCountryIso2, admLevelOverride]);

  const mappableMarkets = useMemo(
    () => filterMarketsWithVerifiedCoords(markets, { includeCentroids: showCentroidRefs }),
    [markets, showCentroidRefs]
  );
  const verifiedPinCount = useMemo(
    () => filterMarketsWithVerifiedCoords(markets, { includeCentroids: false }).length,
    [markets]
  );
  const unmappedCoordsCount = Math.max(0, totalMarketsUnfiltered - mappableMarkets.length);

  return (
    <div className="bg-white border border-stone-200 rounded-2xl shadow-sm overflow-hidden flex flex-col min-w-0 max-w-full">
      {/* Map Toolbar */}
      <div className="px-3.5 sm:px-4 py-3 border-b border-stone-200 bg-stone-50/70 flex flex-col gap-2.5 min-w-0">
        <div className="flex items-start sm:items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-xl bg-amber-100 text-amber-700 flex items-center justify-center shrink-0">
            <Layers size={16} />
          </div>
          <div className="min-w-0 flex-1">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 min-w-0 break-words">
              Interactive Geographic &amp; Market Explorer Map
            </h3>
            <p className="text-[11px] text-slate-600 break-words">
              Zoom-aware WGS84 boundaries + verified-coordinate markets (markets without coordinates are excluded from map pins)
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 min-w-0">
          {/* Layer toggles */}
          <button
            type="button"
            onClick={() => setShowBoundaries((v) => !v)}
            className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition-colors cursor-pointer ${
              showBoundaries
                ? 'bg-violet-50 text-violet-800 border-violet-300'
                : 'bg-white text-slate-600 border-stone-200 hover:bg-stone-50'
            }`}
          >
            Polygons ({boundaries.length})
          </button>

          <button
            type="button"
            onClick={() => setShowMarkets((v) => !v)}
            className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition-colors cursor-pointer ${
              showMarkets
                ? 'bg-rose-50 text-rose-800 border-rose-300'
                : 'bg-white text-slate-600 border-stone-200 hover:bg-stone-50'
            }`}
          >
            Verified Pins ({verifiedPinCount})
          </button>

          {onToggleCentroidRefs ? (
            <button
              type="button"
              onClick={onToggleCentroidRefs}
              className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition-colors cursor-pointer ${
                showCentroidRefs
                  ? 'bg-amber-50 text-amber-900 border-amber-300'
                  : 'bg-white text-slate-600 border-stone-200 hover:bg-stone-50'
              }`}
            >
              {showCentroidRefs ? `Showing Unverified Centroids (${mappableMarkets.length})` : 'Show Unverified Centroids'}
            </button>
          ) : null}

          {/* Boundary Depth Selector */}
          <label className="sr-only" htmlFor="map-adm-depth">
            Boundary Depth
          </label>
          <select
            id="map-adm-depth"
            name="adm_depth"
            value={admLevelOverride}
            onChange={(e) => setAdmLevelOverride(e.target.value as any)}
            className="px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-white border border-stone-200 text-slate-800 cursor-pointer max-w-full min-w-0"
          >
            <option value="AUTO">Zoom-Auto Level</option>
            <option value="ADM0">Country (ADM0)</option>
            <option value="ADM1">State / Region (ADM1)</option>
            <option value="ADM2">Districts (IND-ADM2)</option>
          </select>

          {/* Basemap toggle */}
          <div className="flex rounded-lg border border-stone-200 overflow-hidden bg-white">
            <button
              type="button"
              onClick={() => setBasemap('osm')}
              className={`px-2.5 py-1.5 text-xs font-semibold cursor-pointer ${
                basemap === 'osm' ? 'bg-amber-600 text-white' : 'text-slate-600 hover:bg-stone-50'
              }`}
            >
              OSM Map
            </button>
            <button
              type="button"
              onClick={() => setBasemap('satellite')}
              className={`px-2.5 py-1.5 text-xs font-semibold cursor-pointer ${
                basemap === 'satellite' ? 'bg-amber-600 text-white' : 'text-slate-600 hover:bg-stone-50'
              }`}
            >
              Satellite
            </button>
          </div>
        </div>
      </div>

      {/* Map Canvas */}
      <div className="relative h-[320px] sm:h-[420px] lg:h-[470px] w-full bg-stone-100">
        <MapContainer
          center={focusCoords || [20.5937, 78.9629]}
          zoom={focusZoom || 4}
          minZoom={2}
          maxZoom={15}
          style={{ height: '100%', width: '100%' }}
          className="z-0"
        >
          {basemap === 'osm' ? (
            <TileLayer
              url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            />
          ) : (
            <TileLayer
              url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
              attribution="Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community"
            />
          )}

          <MapViewportController
            focusCoords={focusCoords}
            focusZoom={focusZoom}
            onViewportChange={handleViewportChange}
          />

          {/* Validated GeoJSON Polygons */}
          {showBoundaries &&
            boundaries.map((b) => {
              if (!b.geometry) return null;
              const isSelected =
                (selectedAreaId && b.area_id === selectedAreaId) ||
                (selectedCountryIso2 && b.adm_level === 'ADM0' && b.country_iso2 === selectedCountryIso2) ||
                activeBoundary?.geom_id === b.geom_id;

              const color =
                b.adm_level === 'ADM2'
                  ? '#E11D48'
                  : b.adm_level === 'ADM1'
                  ? '#7C3AED'
                  : '#D97706';

              return (
                <GeoJSON
                  key={b.geom_id}
                  data={
                    {
                      type: 'Feature',
                      properties: { geom_id: b.geom_id, name: b.feature_name },
                      geometry: b.geometry,
                    } as any
                  }
                  style={{
                    color: isSelected ? '#B45309' : color,
                    weight: isSelected ? 2.5 : 1.2,
                    fillColor: isSelected ? '#F59E0B' : color,
                    fillOpacity: isSelected ? 0.25 : 0.08,
                  }}
                  eventHandlers={{
                    click: () => {
                      setActiveBoundary(b);
                      onSelectBoundary(b);
                      if (b.adm_level === 'ADM0' && b.country_iso2) {
                        onSelectCountryIso2(b.country_iso2);
                      }
                    },
                  }}
                >
                  <Tooltip sticky>
                    <div className="text-xs font-semibold text-slate-900">
                      {b.feature_name} ({b.country_iso2} • {b.adm_level})
                    </div>
                  </Tooltip>
                </GeoJSON>
              );
            })}

          {/* Agricultural Markets ONLY with Verified Finite Coordinates (or explicitly opted-in centroid refs) */}
          {showMarkets &&
            mappableMarkets.map((m) => {
              const isSelected = selectedMarketId === m.market_id;
              const isPointVerified =
                m.coord_verification_status === 'VERIFIED' ||
                (!m.coord_verification_status && m.agmarknet_verified);
              return (
                <CircleMarker
                  key={m.market_id}
                  center={[m.lat as number, m.lng as number]}
                  radius={isSelected ? 9 : isPointVerified ? 7 : 5}
                  pathOptions={{
                    color: '#FFFFFF',
                    weight: isSelected ? 2.5 : 1.5,
                    fillColor: isPointVerified ? '#059669' : '#D97706',
                    fillOpacity: isPointVerified ? 0.94 : 0.72,
                  }}
                  eventHandlers={{
                    click: () => onSelectMarket(m),
                  }}
                >
                  <Popup>
                    <div className="text-xs space-y-1.5 min-w-[210px]">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-bold text-slate-900">{m.market_name}</span>
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                            isPointVerified
                              ? 'bg-emerald-100 text-emerald-900'
                              : 'bg-amber-100 text-amber-900'
                          }`}
                        >
                          {m.coord_verification_status || (isPointVerified ? 'VERIFIED' : 'UNVERIFIED')}
                        </span>
                      </div>
                      <p className="text-slate-600">
                        {m.admin_level_2 ? `${m.admin_level_2}, ` : ''}
                        {m.admin_level_1} ({m.country_iso2})
                      </p>
                      {m.latest_observation ? (
                        <div className="p-1.5 rounded bg-stone-50 border border-stone-200 text-[11px]">
                          <span className="font-bold text-slate-900">
                            {m.latest_observation.commodity}: ₹{m.latest_observation.modal_price.toLocaleString()}
                          </span>{' '}
                          <span className="text-slate-500">({m.latest_observation.price_unit})</span>
                          <span className="block text-[10px] text-slate-500">
                            Observed {m.latest_observation.arrival_date} · {m.latest_observation.source_name}
                          </span>
                        </div>
                      ) : null}
                      <div className="text-[11px] text-slate-600 pt-1 border-t border-stone-200 space-y-0.5">
                        <p>
                          <span className="font-semibold">Precision:</span> {m.coordinate_granularity}
                        </p>
                        <p>
                          <span className="font-semibold">Source:</span> {m.source_name || m.source_id}
                        </p>
                        <p>
                          <span className="font-semibold">Obs Count:</span> {m.observation_count}
                        </p>
                      </div>
                    </div>
                  </Popup>
                </CircleMarker>
              );
            })}
        </MapContainer>

        {/* Status Pill Overlay */}
        <div className="absolute top-3 left-3 z-[400] flex flex-wrap items-center gap-2 pointer-events-none">
          <div className="bg-white/95 backdrop-blur px-3 py-1.5 rounded-full border border-stone-200 shadow-sm text-[11px] font-semibold text-slate-800 flex items-center gap-2">
            {loadingBounds ? (
              <>
                <Loader2 size={12} className="animate-spin text-amber-600" />
                <span>Loading viewport polygons...</span>
              </>
            ) : (
              <>
                <MapPin size={12} className="text-rose-600" />
                <span>
                  Zoom {zoomLevel} • {selectedCountryIso2 || 'GLOBAL'}
                  {selectedAreaName ? ` › ${selectedAreaName}` : ''}
                </span>
              </>
            )}
          </div>

          {boundError && (
            <div className="bg-rose-50 px-3 py-1.5 rounded-full border border-rose-200 text-[11px] font-semibold text-rose-800 flex items-center gap-1.5">
              <AlertCircle size={12} /> {boundError}
            </div>
          )}
        </div>

        {/* Boundary Source Disclaimer & Map Legend */}
        <div className="absolute bottom-3 left-3 right-3 z-[400] flex flex-wrap items-end justify-between gap-2 pointer-events-none">
          <div className="bg-white/95 backdrop-blur px-3 py-2 rounded-xl border border-stone-200 shadow-sm text-[11px] text-slate-700 max-w-md pointer-events-auto">
            {activeBoundary ? (
              <p>
                <span className="font-bold text-slate-900">{activeBoundary.feature_name}:</span>{' '}
                {getBoundarySourceNotice(activeBoundary)}
              </p>
            ) : (
              <p className="flex items-center gap-1.5">
                <ShieldAlert size={13} className="text-amber-600 shrink-0" />
                <span>
                  Natural Earth boundaries are generalized cartographic datasets, not legally authoritative borders.
                </span>
              </p>
            )}
          </div>

          <div className="bg-white/95 backdrop-blur px-3 py-2 rounded-xl border border-stone-200 shadow-sm flex flex-wrap items-center gap-3 text-[11px] font-medium text-slate-700">
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-emerald-600 inline-block" /> Verified Market Point
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-amber-600 inline-block" /> Unverified Centroid Ref
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-3 h-0.5 bg-violet-600 inline-block" /> ADM1 / District
            </span>
          </div>
        </div>
      </div>

      {/* Explicit Unmapped Coords Honesty Strip */}
      <div className="px-4 py-2.5 bg-amber-50/70 border-t border-amber-200/80 text-xs text-amber-950 flex flex-wrap items-center justify-between gap-2">
        <span>
          <strong>Map Coordinate Policy:</strong> Only markets with verified finite latitude/longitude ({mappableMarkets.length} shown in current filter) appear as map pins.
        </span>
        {unmappedCoordsCount > 0 && (
          <span className="font-semibold text-amber-900">
            {unmappedCoordsCount.toLocaleString()} additional markets lack verified coordinates and appear only in the Market Registry table.
          </span>
        )}
      </div>
    </div>
  );
};

export default GlobalExplorerMap;

