import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  MapContainer,
  TileLayer,
  WMSTileLayer,
  Marker,
  Popup,
  FeatureGroup,
  useMap,
  CircleMarker,
  Tooltip,
} from 'react-leaflet';
import L from 'leaflet';
import { EditControl } from 'react-leaflet-draw';
import 'leaflet-geometryutil';
import 'leaflet/dist/leaflet.css';
import 'leaflet-draw/dist/leaflet.draw.css';
import 'leaflet.markercluster/dist/MarkerCluster.css';
import 'leaflet.markercluster/dist/MarkerCluster.Default.css';
import { motion } from 'framer-motion';
import {
  Layers,
  CloudRain,
  Droplets,
  TrendingUp,
  Maximize,
  Navigation,
  Activity,
  AlertCircle,
  Loader2,
  Sliders,
} from 'lucide-react';
import {
  fetchCanonicalCrops,
  fetchExternalWeatherDaily,
  fetchGeoMarkets,
  fetchVerifiedObservations,
  type WeatherDailyItem,
} from '../api/geoService';
import type { AgriculturalMarketItem, MarketObservationItem } from '../types/geoExplorer';
import { filterMarketsWithVerifiedCoords } from '../utils/explorerHelpers';

import icon from 'leaflet/dist/images/marker-icon.png';
import iconShadow from 'leaflet/dist/images/marker-shadow.png';

const DefaultIcon = L.icon({
  iconUrl: icon,
  shadowUrl: iconShadow,
  iconSize: [25, 41],
  iconAnchor: [12, 41],
});
L.Marker.prototype.options.icon = DefaultIcon;

// Register leaflet.heat once on the shared Leaflet global after L is initialized.
let heatPluginPromise: Promise<void> | null = null;
export function ensureLeafletHeat(): Promise<void> {
  if (typeof window === 'undefined') return Promise.resolve();
  if (!(window as any).L) {
    (window as any).L = L;
  }
  if (typeof (L as any).heatLayer === 'function') {
    return Promise.resolve();
  }
  if (!heatPluginPromise) {
    heatPluginPromise = import('leaflet.heat')
      .then(() => undefined)
      .catch((err) => {
        heatPluginPromise = null;
        throw err;
      });
  }
  return heatPluginPromise;
}

interface AggregatedWeatherPoint {
  marketId: string;
  marketName: string;
  stateName: string;
  lat: number;
  lng: number;
  latestDate: string;
  latestMmDay: number;
  meanMmDay: number;
  peakMmDay: number;
  obsCount: number;
  measurementType: string;
  dataRepresentation: string;
  isDirectStationMeasurement: boolean;
}

interface AggregatedMoisturePoint {
  marketId: string;
  marketName: string;
  stateName: string;
  lat: number;
  lng: number;
  latestDate: string;
  wetnessIndex: number;
  measurementType: string;
}

interface ActiveLayers {
  rainfall: boolean;
  moisture: boolean;
  markets: boolean;
  trueColorSatellite: boolean;
}

const MapViewSync: React.FC<{ center: [number, number] }> = ({ center }) => {
  const map = useMap();
  useEffect(() => {
    map.setView(center, map.getZoom(), { animate: true });
  }, [center[0], center[1], map]);
  return null;
};

function haversineKm(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const R = 6371;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLng = ((lng2 - lng1) * Math.PI) / 180;
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos((lat1 * Math.PI) / 180) *
      Math.cos((lat2 * Math.PI) / 180) *
      Math.sin(dLng / 2) ** 2;
  return Math.round(2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a)));
}

const RainfallHeatmap: React.FC<{
  rainfallData: AggregatedWeatherPoint[];
  visualSensitivity: number;
}> = ({ rainfallData, visualSensitivity }) => {
  const map = useMap();
  const heatLayerRef = useRef<any>(null);
  const [heatReady, setHeatReady] = useState(
    () => typeof (L as any).heatLayer === 'function'
  );

  useEffect(() => {
    let active = true;
    ensureLeafletHeat()
      .then(() => {
        if (active && typeof (L as any).heatLayer === 'function') {
          setHeatReady(true);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const Leaflet = L as any;
    if (!map || !heatReady || typeof Leaflet.heatLayer !== 'function') return;

    if (heatLayerRef.current) {
      map.removeLayer(heatLayerRef.current);
      heatLayerRef.current = null;
    }

    if (!rainfallData.length) return;

    // Visual sensitivity scales ONLY overlay rendering weight & radius; measured mm/day values remain unchanged.
    const points = rainfallData.map((d) => {
      const normalized = Math.min(1, Math.max(0.22, (d.peakMmDay / 30) * visualSensitivity));
      return [d.lat, d.lng, normalized];
    });

    heatLayerRef.current = Leaflet.heatLayer(points, {
      radius: Math.round(26 + (visualSensitivity - 1) * 10),
      blur: 18,
      maxZoom: 17,
      minOpacity: Math.min(0.85, 0.35 * visualSensitivity),
      gradient: { 0.3: '#38bdf8', 0.55: '#22d3ee', 0.75: '#10b981', 0.9: '#facc15', 1: '#ef4444' },
    }).addTo(map);

    return () => {
      if (heatLayerRef.current) {
        map.removeLayer(heatLayerRef.current);
        heatLayerRef.current = null;
      }
    };
  }, [map, heatReady, rainfallData, visualSensitivity]);

  return null;
};

interface GeoIntelligenceMapProps {
  location: { country: string; state: string; district: string; market: string; lat: number; lng: number };
  crop: string;
  basePrice?: number;
  isDemo?: boolean;
}

const GeoIntelligenceMap: React.FC<GeoIntelligenceMapProps> = ({ location, crop, isDemo = false }) => {
  const [mapMode, setMapMode] = useState<'osm' | 'satellite'>('osm');
  const [activeLayers, setActiveLayers] = useState<ActiveLayers>({
    rainfall: true,
    moisture: true,
    markets: true,
    trueColorSatellite: false,
  });
  const [visualSensitivity, setVisualSensitivity] = useState<number>(1.0);
  const [stateFilterOnly, setStateFilterOnly] = useState<boolean>(false);
  const [farmArea, setFarmArea] = useState<number | null>(null);

  const [rainfallRaw, setRainfallRaw] = useState<WeatherDailyItem[]>([]);
  const [moistureRaw, setMoistureRaw] = useState<WeatherDailyItem[]>([]);
  const [cropMarkets, setCropMarkets] = useState<AgriculturalMarketItem[]>([]);
  const [cropObservations, setCropObservations] = useState<MarketObservationItem[]>([]);
  const [resolvedCropId, setResolvedCropId] = useState<string>('');
  const [loadingGeoData, setLoadingGeoData] = useState<boolean>(false);
  const [geoError, setGeoError] = useState<string | null>(null);

  const center: [number, number] = [location.lat || 17.385, location.lng || 78.4867];

  // Fetch verified NASA POWER agroclimatology observations (PRECTOTCORR & GWETROOT)
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      fetchExternalWeatherDaily({ parameter_name: 'PRECTOTCORR', limit: 200 }, controller.signal),
      fetchExternalWeatherDaily({ parameter_name: 'GWETROOT', limit: 60 }, controller.signal),
    ])
      .then(([rainRes, moistRes]) => {
        setRainfallRaw(rainRes.items || []);
        setMoistureRaw(moistRes.items || []);
      })
      .catch((err: any) => {
        if (err?.name !== 'CanceledError' && err?.code !== 'ERR_CANCELED') {
          setGeoError('Unable to load verified NASA POWER agroclimatology data.');
        }
      });
    return () => controller.abort();
  }, []);

  // Resolve selected crop & load genuinely observed coordinate-verified markets + latest verified prices
  useEffect(() => {
    const controller = new AbortController();
    setLoadingGeoData(true);
    setGeoError(null);

    const searchTerm = crop.split('/')[0].trim();
    fetchCanonicalCrops({ search: searchTerm, limit: 15 }, controller.signal)
      .then(async (cropRes) => {
        const items = cropRes.items || [];
        const cropLower = crop.trim().toLowerCase();
        const exact =
          items.find((c) => c.display_name.toLowerCase() === cropLower) ||
          items.find((c) => c.crop_id.toLowerCase() === cropLower) ||
          items.find((c) => c.aliases.some((a) => a.toLowerCase() === cropLower)) ||
          items[0];
        const cid = exact?.crop_id || searchTerm.toLowerCase().replace(/[^a-z0-9]+/g, '_');
        setResolvedCropId(cid);

        const [mktRes, obsRes] = await Promise.all([
          fetchGeoMarkets(
            {
              crop_id: cid,
              admin_level_1: stateFilterOnly && location.state ? location.state : undefined,
              has_coordinates: 'true',
              limit: 100,
            },
            controller.signal
          ),
          fetchVerifiedObservations(
            {
              crop_id: cid,
              state: stateFilterOnly && location.state ? location.state : undefined,
              limit: 200,
            },
            controller.signal
          ),
        ]);

        setCropMarkets(filterMarketsWithVerifiedCoords(mktRes.items || []));
        setCropObservations(obsRes.items || []);
      })
      .catch((err: any) => {
        if (err?.name !== 'AbortError' && err?.name !== 'CanceledError' && err?.code !== 'ERR_CANCELED') {
          setGeoError('Unable to load verified markets for the selected crop.');
        }
      })
      .finally(() => setLoadingGeoData(false));

    return () => controller.abort();
  }, [crop, stateFilterOnly, location.state]);

  // Aggregate genuine PRECTOTCORR per verified market coordinate
  const rainfallAnchors = useMemo<AggregatedWeatherPoint[]>(() => {
    const byMarket = new Map<string, WeatherDailyItem[]>();
    for (const row of rainfallRaw) {
      if (!Number.isFinite(row.latitude) || !Number.isFinite(row.longitude)) continue;
      if (stateFilterOnly && location.state && row.admin_level_1?.toLowerCase() !== location.state.toLowerCase()) {
        continue;
      }
      const list = byMarket.get(row.market_id) || [];
      list.push(row);
      byMarket.set(row.market_id, list);
    }
    const result: AggregatedWeatherPoint[] = [];
    for (const [marketId, rows] of byMarket.entries()) {
      rows.sort((a, b) => b.observation_date.localeCompare(a.observation_date));
      const latest = rows[0];
      const sum = rows.reduce((acc, r) => acc + Number(r.value || 0), 0);
      const peak = rows.reduce((mx, r) => Math.max(mx, Number(r.value || 0)), 0);
      result.push({
        marketId,
        marketName: latest.market_name || marketId,
        stateName: latest.admin_level_1 || '',
        lat: latest.latitude,
        lng: latest.longitude,
        latestDate: latest.observation_date,
        latestMmDay: Number(latest.value),
        meanMmDay: Number((sum / rows.length).toFixed(2)),
        peakMmDay: Number(peak.toFixed(2)),
        obsCount: rows.length,
        measurementType: latest.measurement_type,
        dataRepresentation: latest.data_representation,
        isDirectStationMeasurement: Boolean(latest.is_direct_station_measurement),
      });
    }
    return result;
  }, [rainfallRaw, stateFilterOnly, location.state]);

  // Aggregate genuine GWETROOT soil-wetness points per verified market coordinate
  const moistureAnchors = useMemo<AggregatedMoisturePoint[]>(() => {
    const seen = new Map<string, AggregatedMoisturePoint>();
    const sorted = [...moistureRaw].sort((a, b) => b.observation_date.localeCompare(a.observation_date));
    for (const row of sorted) {
      if (!Number.isFinite(row.latitude) || !Number.isFinite(row.longitude)) continue;
      if (stateFilterOnly && location.state && row.admin_level_1?.toLowerCase() !== location.state.toLowerCase()) {
        continue;
      }
      if (!seen.has(row.market_id)) {
        seen.set(row.market_id, {
          marketId: row.market_id,
          marketName: row.market_name || row.market_id,
          stateName: row.admin_level_1 || '',
          lat: row.latitude,
          lng: row.longitude,
          latestDate: row.observation_date,
          wetnessIndex: Number(row.value),
          measurementType: row.measurement_type,
        });
      }
    }
    return Array.from(seen.values());
  }, [moistureRaw, stateFilterOnly, location.state]);

  // Match verified crop markets with real AGMARKNET modal prices (never fabricated multipliers)
  const verifiedMarketPins = useMemo(() => {
    const obsByMarketId = new Map<string, MarketObservationItem>();
    const obsByNameKey = new Map<string, MarketObservationItem>();
    for (const obs of cropObservations) {
      if (obs.canonical_market_id && !obsByMarketId.has(obs.canonical_market_id)) {
        obsByMarketId.set(obs.canonical_market_id, obs);
      }
      const key = `${obs.state.toLowerCase()}|${obs.district.toLowerCase()}|${obs.market.toLowerCase()}`;
      if (!obsByNameKey.has(key)) {
        obsByNameKey.set(key, obs);
      }
    }

    return cropMarkets.map((mkt) => {
      const nameKey = `${mkt.admin_level_1.toLowerCase()}|${mkt.admin_level_2.toLowerCase()}|${mkt.market_name.toLowerCase()}`;
      const matchedObs = obsByMarketId.get(mkt.market_id) || obsByNameKey.get(nameKey) || null;
      return {
        market: mkt,
        observation: matchedObs,
        distanceKm: haversineKm(center[0], center[1], mkt.lat as number, mkt.lng as number),
      };
    });
  }, [cropMarkets, cropObservations, center[0], center[1]]);

  const topObservedMarket = useMemo(() => {
    const withPrice = verifiedMarketPins.filter((p) => p.observation && p.observation.modal_price > 0);
    if (!withPrice.length) return null;
    return withPrice.reduce((best, cur) =>
      (cur.observation?.modal_price || 0) > (best.observation?.modal_price || 0) ? cur : best
    );
  }, [verifiedMarketPins]);

  const onCreated = (e: any) => {
    const { layerType, layer } = e;
    if (layerType === 'polygon' && (L as any).GeometryUtil) {
      const area = (L as any).GeometryUtil.geodesicArea(layer.getLatLngs()[0]);
      setFarmArea(Number((area / 10000).toFixed(2)));
    }
  };

  const toggleLayer = (id: keyof ActiveLayers) => {
    setActiveLayers((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      className="glass border border-emerald-500/20 rounded-3xl p-3.5 sm:p-6 lg:p-8 shadow-premium overflow-hidden relative min-w-0 max-w-full"
    >
      <div className="flex flex-col lg:flex-row justify-between items-start lg:items-center gap-4 sm:gap-6 mb-6 sm:mb-8 min-w-0">
        <div className="min-w-0 flex-1 max-w-full">
          <div className="flex items-center gap-3 mb-1.5 min-w-0">
            <div className="w-10 h-10 bg-emerald-500/15 rounded-2xl flex items-center justify-center text-emerald-500 shrink-0">
              <Maximize size={20} />
            </div>
            <h3 className="text-base sm:text-2xl font-black tracking-tight uppercase break-words min-w-0">GeoSpatial Intelligence Center</h3>
          </div>
          <p className="text-emerald-600 dark:text-emerald-400 font-medium text-xs sm:text-sm break-words">
            Verified AGMARKNET market coordinates, NASA POWER gridded rainfall &amp; polygon area calculator for {location.district}, {location.state}
          </p>
        </div>

        <div className="flex flex-wrap gap-2 max-w-full">
          {isDemo && (
            <span className="px-3 py-2 rounded-xl text-[10px] font-black uppercase tracking-wider bg-amber-500/15 text-amber-800 dark:text-amber-300 border border-amber-500/30">
              Live Reference Overlay • Demo KPIs Simulated
            </span>
          )}
          {([
            { id: 'osm', label: 'OSM Map' },
            { id: 'satellite', label: 'Satellite (Esri)' },
          ] as const).map((mode) => (
            <button
              key={mode.id}
              type="button"
              onClick={() => setMapMode(mode.id)}
              className={`px-4 py-2 rounded-xl text-xs font-black uppercase tracking-widest transition-all cursor-pointer ${
                mapMode === mode.id
                  ? 'bg-emerald-600 text-white shadow-lg shadow-emerald-500/30'
                  : 'bg-slate-200 dark:bg-slate-800/60 text-slate-700 dark:text-slate-300 hover:bg-slate-300 dark:hover:bg-slate-700'
              }`}
            >
              {mode.label}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-4 gap-6 sm:gap-8 min-w-0">
        <div className="space-y-6 min-w-0">
          <div className="p-4 sm:p-6 rounded-3xl bg-white/80 dark:bg-slate-900/60 border border-slate-200 dark:border-white/10 space-y-4 min-w-0">
            <h4 className="text-[10px] font-black text-emerald-600 dark:text-emerald-400 uppercase tracking-[0.2em] flex items-center gap-2">
              <Layers size={12} /> Verified Map Layers
            </h4>
            {[
              { id: 'rainfall', label: `Rainfall Heatmap (${rainfallAnchors.length})`, icon: CloudRain },
              { id: 'moisture', label: `Root-Zone Wetness (${moistureAnchors.length})`, icon: Droplets },
              { id: 'markets', label: `${crop} Markets (${verifiedMarketPins.length})`, icon: TrendingUp },
              { id: 'trueColorSatellite', label: 'True-Color Satellite (EOX)', icon: Activity },
            ].map((layer) => {
              const layerId = layer.id as keyof ActiveLayers;
              return (
                <label
                  key={layer.id}
                  htmlFor={`geo-layer-${layer.id}`}
                  className="flex items-center justify-between cursor-pointer gap-2"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <div
                      className={`p-2 rounded-lg shrink-0 ${
                        activeLayers[layerId]
                          ? 'bg-emerald-500/20 text-emerald-600 dark:text-emerald-400'
                          : 'bg-slate-200 dark:bg-slate-800 text-slate-500'
                      }`}
                    >
                      <layer.icon size={14} />
                    </div>
                    <span
                      className={`text-xs font-bold leading-snug break-words ${
                        activeLayers[layerId] ? 'text-slate-900 dark:text-white' : 'text-slate-500 dark:text-slate-400'
                      }`}
                    >
                      {layer.label}
                    </span>
                  </div>
                  <input
                    id={`geo-layer-${layer.id}`}
                    name={`geo_layer_${layer.id}`}
                    type="checkbox"
                    checked={activeLayers[layerId]}
                    onChange={() => toggleLayer(layerId)}
                    className="w-4 h-4 rounded border-slate-300 dark:border-slate-700 text-emerald-600 focus:ring-emerald-500 cursor-pointer"
                  />
                </label>
              );
            })}

            <div className="pt-3 border-t border-slate-200 dark:border-white/10 space-y-2.5">
              <label
                htmlFor="geo-visual-sensitivity"
                className="flex items-center justify-between text-[11px] font-bold text-slate-700 dark:text-slate-300"
              >
                <span className="flex items-center gap-1.5">
                  <Sliders size={12} className="text-emerald-600 dark:text-emerald-400" />
                  Visual Sensitivity
                </span>
                <span className="font-mono">{visualSensitivity.toFixed(1)}x</span>
              </label>
              <input
                id="geo-visual-sensitivity"
                name="heatmap_visual_sensitivity"
                type="range"
                min={0.5}
                max={2.0}
                step={0.1}
                value={visualSensitivity}
                onChange={(e) => setVisualSensitivity(Number(e.target.value))}
                aria-label="Heatmap visual sensitivity"
                className="w-full accent-emerald-600 cursor-pointer"
              />
              <p className="text-[10px] text-slate-500 dark:text-slate-400 leading-relaxed">
                Adjusts heatmap visual intensity only; underlying NASA POWER mm/day values remain unchanged.
              </p>

              <label
                htmlFor="geo-state-filter"
                className="flex items-center justify-between pt-2 text-[11px] font-bold text-slate-700 dark:text-slate-300 cursor-pointer"
              >
                <span>Filter to {location.state || 'State'} only</span>
                <input
                  id="geo-state-filter"
                  name="geo_state_filter_only"
                  type="checkbox"
                  checked={stateFilterOnly}
                  onChange={(e) => setStateFilterOnly(e.target.checked)}
                  className="w-4 h-4 rounded text-emerald-600 cursor-pointer"
                />
              </label>
            </div>
          </div>

          <div className="p-3.5 sm:p-6 rounded-3xl bg-emerald-50/90 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-500/20 min-w-0 max-w-full">
            <h4 className="text-[10px] font-black text-emerald-700 dark:text-emerald-400 uppercase tracking-[0.14em] sm:tracking-[0.2em] mb-4 flex items-center gap-2 break-words">
              <Activity size={12} className="shrink-0" /> <span>Verified Geo Summary</span>
            </h4>
            <div className="space-y-4 min-w-0">
              <div className="min-w-0">
                <p className="text-[10px] text-slate-600 dark:text-slate-400 font-bold uppercase mb-1">Active Crop Filter</p>
                <p className="text-base font-black text-slate-900 dark:text-white break-words">
                  {crop} {resolvedCropId ? `(${resolvedCropId})` : ''}
                </p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 min-w-0">
                <div className="min-w-0">
                  <p className="text-[10px] text-slate-600 dark:text-slate-400 font-bold uppercase mb-1">Mapped Markets</p>
                  <p className="text-sm font-black text-emerald-700 dark:text-emerald-400">
                    {loadingGeoData ? 'Loading...' : `${verifiedMarketPins.length} verified`}
                  </p>
                </div>
                <div className="min-w-0">
                  <p className="text-[10px] text-slate-600 dark:text-slate-400 font-bold uppercase mb-1">Top Observed Hub</p>
                  <p className="text-xs font-black text-amber-700 dark:text-amber-400 break-words leading-snug">
                    {topObservedMarket
                      ? `${topObservedMarket.market.market_name} (₹${topObservedMarket.observation!.modal_price.toLocaleString()})`
                      : 'No price quote in view'}
                  </p>
                </div>
              </div>

              <div className="pt-3 border-t border-emerald-200 dark:border-white/10 text-[10px] text-slate-600 dark:text-slate-400 leading-relaxed space-y-1 min-w-0">
                {isDemo && (
                  <p className="break-words text-amber-800 dark:text-amber-300 font-semibold">
                    <strong>Demo Mode Separation:</strong> This map displays real SQLite reference markets and NASA POWER anchors independently of the simulated Demo Mode KPI numbers above.
                  </p>
                )}
                <p className="break-words">
                  <strong>Weather Provenance:</strong> Gridded satellite/model-derived NASA POWER agroclimatology anchored to verified market coordinates (not mandi sensors).
                </p>
                <p className="break-words">
                  <strong>NDVI Status:</strong> Disabled until a genuine spectral NDVI raster feed is configured; satellite overlay is true-color only.
                </p>
              </div>

              {farmArea !== null ? (
                <div className="pt-3 border-t border-emerald-200 dark:border-white/10 min-w-0">
                  <p className="text-[10px] text-slate-600 dark:text-slate-400 font-bold uppercase mb-1">Measured Farmland</p>
                  <p className="text-sm font-black text-emerald-700 dark:text-emerald-400">{farmArea} Hectares</p>
                </div>
              ) : (
                <p className="text-[11px] text-slate-600 dark:text-slate-400 pt-2 border-t border-emerald-200 dark:border-white/10 break-words">
                  Tip: Use the polygon tool on the top-right of the map to measure farm hectares.
                </p>
              )}
            </div>
          </div>
        </div>

        <div className="xl:col-span-3 space-y-3 min-w-0 max-w-full">
          <div className="flex flex-wrap items-center gap-2 min-w-0 max-w-full">
            <div className="bg-slate-900/90 text-white px-3 py-1.5 rounded-full border border-white/15 flex items-center gap-2 max-w-full">
              {loadingGeoData ? (
                <Loader2 size={12} className="animate-spin text-emerald-400 shrink-0" />
              ) : (
                <div className="w-2 h-2 rounded-full bg-emerald-400 shrink-0" />
              )}
              <span className="text-[10px] font-black uppercase tracking-wider break-words">
                {verifiedMarketPins.length} {crop} Markets • {rainfallAnchors.length} NASA Anchors
              </span>
            </div>

            {geoError && (
              <div className="bg-rose-950/90 text-rose-200 px-3 py-1.5 rounded-full border border-rose-500/40 text-[10px] font-bold flex items-center gap-1.5 max-w-full break-words">
                <AlertCircle size={12} className="shrink-0" /> <span>{geoError}</span>
              </div>
            )}

            {!loadingGeoData && !geoError && verifiedMarketPins.length === 0 && (
              <div className="bg-amber-950/90 text-amber-200 px-3 py-1.5 rounded-full border border-amber-500/40 text-[10px] font-bold flex items-center gap-1.5 max-w-full break-words">
                <AlertCircle size={12} className="shrink-0" />
                <span>
                  No coordinate-verified markets found for {crop}
                  {stateFilterOnly && location.state ? ` in ${location.state}` : ''}
                </span>
              </div>
            )}
          </div>

          <div className="h-[320px] sm:h-[480px] w-full max-w-full rounded-3xl overflow-hidden border border-slate-200 dark:border-white/10 shadow-2xl relative">
            <MapContainer center={center} zoom={5} style={{ height: '100%', width: '100%' }} className="z-0">
            {mapMode === 'osm' ? (
              <TileLayer
                url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
              />
            ) : (
              <TileLayer
                url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
                attribution="Tiles &copy; Esri"
              />
            )}

            <MapViewSync center={center} />

            {activeLayers.trueColorSatellite && (
              <WMSTileLayer
                url="https://tiles.maps.eox.at/wms"
                layers="s2cloudless-2020_3857"
                format="image/png"
                transparent={true}
                version="1.1.1"
                opacity={0.75}
                attribution="Sentinel-2 cloudless &copy; EOX IT Services (True-Color)"
              />
            )}

            <Marker position={center}>
              <Popup>
                <div className="p-1 font-bold text-slate-900 text-xs flex items-center gap-1.5">
                  <Navigation size={12} /> Selected Focus: {location.district}, {location.state}
                </div>
              </Popup>
            </Marker>

            {activeLayers.moisture &&
              moistureAnchors.map((pt) => (
                <CircleMarker
                  key={`moist_${pt.marketId}`}
                  center={[pt.lat, pt.lng]}
                  radius={10}
                  pathOptions={{
                    color: '#2563eb',
                    weight: 1.5,
                    fillColor: pt.wetnessIndex >= 0.45 ? '#10b981' : '#3b82f6',
                    fillOpacity: Math.min(0.75, 0.25 * visualSensitivity),
                  }}
                >
                  <Tooltip>
                    <div className="text-xs font-semibold text-slate-900 space-y-0.5">
                      <p className="font-bold">{pt.marketName} ({pt.stateName})</p>
                      <p>NASA POWER GWETROOT: {pt.wetnessIndex.toFixed(2)} (0–1)</p>
                      <p className="text-[10px] text-slate-600">Date: {pt.latestDate} • Gridded agroclimatology</p>
                    </div>
                  </Tooltip>
                </CircleMarker>
              ))}

            {activeLayers.markets &&
              verifiedMarketPins.map(({ market, observation, distanceKm }) => (
                <Marker key={market.market_id} position={[market.lat as number, market.lng as number]}>
                  <Popup>
                    <div className="p-1 font-bold text-slate-900 space-y-1 min-w-[180px]">
                      <p className="text-[10px] text-emerald-700 uppercase">
                        {distanceKm} km from selected focus • {market.admin_level_1}
                      </p>
                      <h5 className="text-sm font-black">{market.market_name}</h5>
                      {observation ? (
                        <>
                          <p className="text-base text-emerald-700">
                            ₹{observation.modal_price.toLocaleString()} / {observation.price_unit || 'qtl'}
                          </p>
                          <p className="text-[10px] text-slate-600">
                            Observed: {observation.arrival_date} • {observation.commodity}
                            {observation.variety ? ` (${observation.variety})` : ''}
                          </p>
                        </>
                      ) : (
                        <p className="text-[11px] text-amber-700">
                          Verified market coords ({market.observation_count} total obs)
                        </p>
                      )}
                    </div>
                  </Popup>
                </Marker>
              ))}

            <RainfallHeatmap
              rainfallData={activeLayers.rainfall ? rainfallAnchors : []}
              visualSensitivity={visualSensitivity}
            />

            {activeLayers.rainfall &&
              rainfallAnchors.map((pt) => (
                <CircleMarker
                  key={`rain_anchor_${pt.marketId}`}
                  center={[pt.lat, pt.lng]}
                  radius={5}
                  pathOptions={{
                    color: '#0284c7',
                    weight: 1.5,
                    fillColor: '#38bdf8',
                    fillOpacity: 0.55,
                  }}
                >
                  <Tooltip>
                    <div className="text-xs font-semibold text-slate-900 space-y-0.5">
                      <p className="font-bold">{pt.marketName} ({pt.stateName})</p>
                      <p>NASA POWER PRECTOTCORR: {pt.latestMmDay.toFixed(2)} mm/day ({pt.latestDate})</p>
                      <p className="text-[10px] text-slate-700">
                        Window Peak: {pt.peakMmDay.toFixed(2)} mm/day • Mean: {pt.meanMmDay.toFixed(2)} mm/day ({pt.obsCount}d)
                      </p>
                      <p className="text-[10px] text-slate-500">Gridded agroclimatology — not a direct mandi sensor</p>
                    </div>
                  </Tooltip>
                </CircleMarker>
              ))}

            <FeatureGroup>
              <EditControl
                position="topright"
                onCreated={onCreated}
                draw={{
                  rectangle: false,
                  circle: false,
                  circlemarker: false,
                  marker: false,
                  polyline: false,
                }}
              />
            </FeatureGroup>
          </MapContainer>
          </div>
        </div>
      </div>
    </motion.div>
  );
};

export default GeoIntelligenceMap;
