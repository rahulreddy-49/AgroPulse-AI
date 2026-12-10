import React, { useState, useEffect, useMemo, useRef } from 'react';
import { MapContainer, TileLayer, WMSTileLayer, Marker, Popup, FeatureGroup, useMap, Circle, Tooltip } from 'react-leaflet';
import L from 'leaflet';
import { EditControl } from 'react-leaflet-draw';
import 'leaflet-geometryutil';
import 'leaflet/dist/leaflet.css';
import 'leaflet-draw/dist/leaflet.draw.css';
import 'leaflet.markercluster/dist/MarkerCluster.css';
import 'leaflet.markercluster/dist/MarkerCluster.Default.css';
import { motion } from 'framer-motion';
import { Layers, CloudRain, Sprout, TrendingUp, Maximize, Navigation, Activity } from 'lucide-react';

import icon from 'leaflet/dist/images/marker-icon.png';
import iconShadow from 'leaflet/dist/images/marker-shadow.png';

const DefaultIcon = L.icon({
  iconUrl: icon,
  shadowUrl: iconShadow,
  iconSize: [25, 41],
  iconAnchor: [12, 41],
});
L.Marker.prototype.options.icon = DefaultIcon;

interface RainfallPoint {
  lat: number;
  lng: number;
  intensity: number;
}

interface ActiveLayers {
  rainfall: boolean;
  cropZones: boolean;
  markets: boolean;
  ndvi: boolean;
}

const MapViewSync: React.FC<{ center: [number, number] }> = ({ center }) => {
  const map = useMap();
  useEffect(() => {
    map.setView(center, map.getZoom(), { animate: true });
  }, [center[0], center[1], map]);
  return null;
};

const NDVILegend: React.FC = () => {
  const legendItems = [
    { color: '#006400', label: 'Healthy (0.8+)' },
    { color: '#32cd32', label: 'Moderate (0.6-0.8)' },
    { color: '#ffff00', label: 'Stress (0.3-0.6)' },
    { color: '#ff0000', label: 'Damage (0-0.3)' },
  ];

  return (
    <div className="absolute bottom-4 right-4 z-[400] p-4 bg-slate-950/85 backdrop-blur-xl rounded-2xl border border-white/10 shadow-2xl space-y-2.5">
      <h5 className="text-[9px] font-black text-emerald-400 uppercase tracking-[0.2em] flex items-center gap-2">
        <Activity size={10} /> NDVI Interpretation
      </h5>
      <div className="space-y-2">
        {legendItems.map((item, idx) => (
          <div key={idx} className="flex items-center gap-3">
            <div className="w-3.5 h-3.5 rounded" style={{ backgroundColor: item.color }} />
            <span className="text-[10px] font-bold text-white">{item.label}</span>
          </div>
        ))}
      </div>
    </div>
  );
};

const RainfallHeatmap: React.FC<{ rainfallData: RainfallPoint[] }> = ({ rainfallData }) => {
  const map = useMap();
  const heatLayerRef = useRef<any>(null);

  useEffect(() => {
    const Leaflet = L as any;
    if (!map || !Leaflet.heatLayer) return;

    if (heatLayerRef.current) {
      map.removeLayer(heatLayerRef.current);
      heatLayerRef.current = null;
    }

    if (!rainfallData.length) return;

    const points = rainfallData.map((d) => [d.lat, d.lng, d.intensity]);
    heatLayerRef.current = Leaflet.heatLayer(points, {
      radius: 28,
      blur: 18,
      maxZoom: 17,
      gradient: { 0.4: 'blue', 0.6: 'cyan', 0.7: 'lime', 0.8: 'yellow', 1: 'red' },
    }).addTo(map);

    return () => {
      if (heatLayerRef.current) {
        map.removeLayer(heatLayerRef.current);
        heatLayerRef.current = null;
      }
    };
  }, [map, rainfallData]);

  return null;
};

interface GeoIntelligenceMapProps {
  location: { country: string; state: string; district: string; market: string; lat: number; lng: number };
  crop: string;
  basePrice?: number;
}

const GeoIntelligenceMap: React.FC<GeoIntelligenceMapProps> = ({ location, crop, basePrice = 3200 }) => {
  const [mapMode, setMapMode] = useState<'standard' | 'satellite'>('standard');
  const [activeLayers, setActiveLayers] = useState<ActiveLayers>({
    rainfall: true,
    cropZones: true,
    markets: true,
    ndvi: false,
  });
  const [farmArea, setFarmArea] = useState<number | null>(null);
  const center: [number, number] = [location.lat || 17.385, location.lng || 78.4867];

  const rainfallPoints = useMemo(() => {
    const offsets = [
      [-0.6, -0.5, 0.75], [-0.3, 0.4, 0.9], [0.2, -0.3, 0.6], [0.5, 0.6, 0.85],
      [0.8, -0.1, 0.5], [-0.7, 0.2, 0.65], [0.1, 0.7, 0.8], [-0.2, -0.7, 0.7],
      [0.4, 0.2, 0.95], [-0.4, 0.6, 0.55], [0.6, -0.6, 0.72], [-0.1, 0.1, 0.88],
    ];
    return offsets.map(([dLat, dLng, intensity]) => ({
      lat: center[0] + dLat,
      lng: center[1] + dLng,
      intensity,
    }));
  }, [center[0], center[1]]);

  const cropZones = useMemo(
    () => [
      { name: 'High Yield Zone', color: '#10b981', lat: center[0] + 0.18, lng: center[1] + 0.18, suitability: 'High' },
      { name: 'Optimal Moisture Zone', color: '#3b82f6', lat: center[0] - 0.24, lng: center[1] - 0.12, suitability: 'Optimal' },
      { name: 'Dryland Stress Zone', color: '#f59e0b', lat: center[0] + 0.35, lng: center[1] - 0.28, suitability: 'Moderate' },
    ],
    [center[0], center[1]]
  );

  const nearbyMarkets = useMemo(
    () => [
      { name: `${location.market || 'APMC Central'}`, price: Math.round(basePrice), lat: center[0] + 0.08, lng: center[1] - 0.08, dist: 12 },
      { name: `${location.district || 'Regional'} Mandi`, price: Math.round(basePrice * 0.96), lat: center[0] - 0.18, lng: center[1] + 0.18, dist: 24 },
      { name: 'State Export Hub', price: Math.round(basePrice * 1.08), lat: center[0] + 0.32, lng: center[1] + 0.25, dist: 45 },
    ],
    [center[0], center[1], basePrice, location.market, location.district]
  );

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
      className="glass border border-emerald-500/20 rounded-3xl p-8 shadow-premium overflow-hidden relative"
    >
      <div className="flex flex-col lg:flex-row justify-between items-start lg:items-center gap-6 mb-8">
        <div>
          <div className="flex items-center gap-3 mb-1.5">
            <div className="w-10 h-10 bg-emerald-500/15 rounded-2xl flex items-center justify-center text-emerald-500">
              <Maximize size={20} />
            </div>
            <h3 className="text-2xl font-black tracking-tight uppercase">GeoSpatial Intelligence Center</h3>
          </div>
          <p className="text-emerald-500/80 font-medium text-sm">
            Terrain analysis, mandi proximity & polygon area calculator for {location.district}, {location.state}
          </p>
        </div>

        <div className="flex gap-2">
          {(['standard', 'satellite'] as const).map((mode) => (
            <button
              key={mode}
              onClick={() => setMapMode(mode)}
              className={`px-4 py-2 rounded-xl text-xs font-black uppercase tracking-widest transition-all ${
                mapMode === mode
                  ? 'bg-emerald-500 text-white shadow-lg shadow-emerald-500/30'
                  : 'bg-slate-800/40 text-slate-400 hover:text-white'
              }`}
            >
              {mode}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-4 gap-8">
        <div className="space-y-6">
          <div className="p-6 rounded-3xl bg-slate-900/50 border border-white/10 space-y-4">
            <h4 className="text-[10px] font-black text-emerald-500 uppercase tracking-[0.2em] flex items-center gap-2">
              <Layers size={12} /> Intelligence Layers
            </h4>
            {[
              { id: 'rainfall', label: 'Rainfall Heatmap', icon: CloudRain },
              { id: 'cropZones', label: 'Crop Suitability', icon: Sprout },
              { id: 'markets', label: 'Market Proximity', icon: TrendingUp },
              { id: 'ndvi', label: 'NDVI Crop Health', icon: Activity },
            ].map((layer) => {
              const layerId = layer.id as keyof ActiveLayers;
              return (
                <label key={layer.id} className="flex items-center justify-between cursor-pointer">
                  <div className="flex items-center gap-3">
                    <div
                      className={`p-2 rounded-lg ${
                        activeLayers[layerId] ? 'bg-emerald-500/20 text-emerald-400' : 'bg-slate-800 text-slate-500'
                      }`}
                    >
                      <layer.icon size={14} />
                    </div>
                    <span className={`text-sm font-bold ${activeLayers[layerId] ? 'text-white' : 'text-slate-400'}`}>
                      {layer.label}
                    </span>
                  </div>
                  <input
                    type="checkbox"
                    checked={activeLayers[layerId]}
                    onChange={() => toggleLayer(layerId)}
                    className="w-4 h-4 rounded border-slate-700 bg-slate-800 text-emerald-500 focus:ring-emerald-500"
                  />
                </label>
              );
            })}
          </div>

          <div className="p-6 rounded-3xl bg-linear-to-br from-emerald-500/15 to-emerald-950/60 border border-emerald-500/20">
            <h4 className="text-[10px] font-black text-emerald-400 uppercase tracking-[0.2em] mb-4 flex items-center gap-2">
              <Activity size={12} className="animate-pulse" /> Geo AI Insights
            </h4>
            <div className="space-y-4">
              <div>
                <p className="text-[10px] text-slate-400 font-bold uppercase mb-1">Active Crop</p>
                <p className="text-lg font-black text-white">{crop}</p>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <p className="text-[10px] text-slate-400 font-bold uppercase mb-1">Yield Potential</p>
                  <p className="text-sm font-black text-emerald-400">High (+14%)</p>
                </div>
                <div>
                  <p className="text-[10px] text-slate-400 font-bold uppercase mb-1">Top Hub</p>
                  <p className="text-sm font-black text-amber-400">State Export Hub</p>
                </div>
              </div>
              {farmArea !== null ? (
                <div className="pt-4 border-t border-white/10">
                  <p className="text-[10px] text-slate-400 font-bold uppercase mb-1">Measured Farmland</p>
                  <p className="text-sm font-black text-emerald-400">{farmArea} Hectares</p>
                </div>
              ) : (
                <p className="text-[11px] text-slate-400 pt-2 border-t border-white/10">
                  Tip: Use the polygon tool on the top-right of the map to measure farm hectares.
                </p>
              )}
            </div>
          </div>
        </div>

        <div className="xl:col-span-3 h-[480px] rounded-3xl overflow-hidden border border-white/10 shadow-2xl relative">
          <MapContainer center={center} zoom={8} style={{ height: '480px', width: '100%' }} className="z-0">
            {mapMode === 'standard' ? (
              <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
            ) : (
              <TileLayer
                url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
                attribution="Tiles &copy; Esri"
              />
            )}

            <MapViewSync center={center} />

            {activeLayers.ndvi && (
              <WMSTileLayer
                url="https://tiles.maps.eox.at/wms"
                layers="s2cloudless-2020_3857"
                styles="ndvi"
                format="image/png"
                transparent={true}
                version="1.1.1"
                opacity={0.8}
                attribution="&copy; EOX IT Services"
              />
            )}

            <Marker position={center}>
              <Popup>
                <div className="p-1 font-bold text-slate-900 text-xs flex items-center gap-1.5">
                  <Navigation size={12} /> {location.district}, {location.state}
                </div>
              </Popup>
            </Marker>

            {activeLayers.cropZones &&
              cropZones.map((zone, idx) => (
                <Circle
                  key={idx}
                  center={[zone.lat, zone.lng]}
                  radius={18000}
                  pathOptions={{ color: zone.color, fillOpacity: 0.22 }}
                >
                  <Tooltip>
                    <div className="font-bold text-xs">
                      {zone.suitability} {crop} Suitability
                    </div>
                  </Tooltip>
                </Circle>
              ))}

            {activeLayers.markets &&
              nearbyMarkets.map((m, idx) => (
                <Marker key={idx} position={[m.lat, m.lng]}>
                  <Popup>
                    <div className="p-1 font-bold text-slate-900 space-y-1">
                      <p className="text-[10px] text-emerald-600 uppercase">{m.dist} km away</p>
                      <h5 className="text-sm font-black">{m.name}</h5>
                      <p className="text-base text-emerald-700">₹{m.price.toLocaleString()} / qtl</p>
                    </div>
                  </Popup>
                </Marker>
              ))}

            <RainfallHeatmap rainfallData={activeLayers.rainfall ? rainfallPoints : []} />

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

            {activeLayers.ndvi && <NDVILegend />}
          </MapContainer>

          <div className="absolute top-4 left-4 z-[400] bg-slate-950/75 backdrop-blur-md px-3 py-1.5 rounded-full border border-white/10 flex items-center gap-2">
            <div className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <span className="text-[9px] font-black uppercase text-white tracking-widest">Geo Sync Active</span>
          </div>
        </div>
      </div>
    </motion.div>
  );
};

export default GeoIntelligenceMap;
