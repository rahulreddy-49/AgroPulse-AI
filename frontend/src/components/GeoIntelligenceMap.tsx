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

// Fix Leaflet icons
import icon from 'leaflet/dist/images/marker-icon.png';
import iconShadow from 'leaflet/dist/images/marker-shadow.png';

let DefaultIcon = L.icon({
  iconUrl: icon,
  shadowUrl: iconShadow,
  iconSize: [25, 41],
  iconAnchor: [12, 41]
});
L.Marker.prototype.options.icon = DefaultIcon;

// --- Types ---
interface RainfallPoint {
  lat: number;
  lng: number;
  intensity: number;
}

interface ActiveLayers {
  rainfall: boolean;
  cropZones: boolean;
  markets: boolean;
  ndvi: boolean; // Add NDVI
}

const NDVILegend: React.FC = () => {
  const legendItems = [
    { color: '#006400', label: 'Healthy (0.8+)', value: 'NDVI' },
    { color: '#32cd32', label: 'Moderate (0.6-0.8)', value: 'NDVI' },
    { color: '#ffff00', label: 'Stress (0.3-0.6)', value: 'NDVI' },
    { color: '#ff0000', label: 'Damage (0-0.3)', value: 'NDVI' }
  ];

  return (
    <div className="absolute bottom-6 right-6 z-20 p-6 bg-black/60 backdrop-blur-3xl rounded-3xl border border-white/5 shadow-2xl space-y-4">
      <h5 className="text-[9px] font-black text-emerald-400 uppercase tracking-[0.2em] flex items-center gap-2 mb-2">
        <Activity size={10} /> NDVI Interpretation
      </h5>
      <div className="space-y-3">
        {legendItems.map((item, idx) => (
          <div key={idx} className="flex items-center gap-4 group">
            <div className="w-4 h-4 rounded-md shadow-lg transition-transform group-hover:scale-125" style={{ backgroundColor: item.color }} />
            <span className="text-[10px] font-bold text-white uppercase tracking-widest">{item.label}</span>
          </div>
        ))}
      </div>
    </div>
  );
};

// --- Sub-Components ---

const RainfallHeatmap: React.FC<{ rainfallData: RainfallPoint[] }> = ({ rainfallData }) => {
  const map = useMap();
  const heatLayerRef = useRef<any>(null);

  useEffect(() => {
    // Access L as any to avoid window extension issues
    const Leaflet = L as any;
    if (!map || !rainfallData || !rainfallData.length || !Leaflet.heatLayer) return;
    
    // Cleanup old layer
    if (heatLayerRef.current) {
      map.removeLayer(heatLayerRef.current);
    }

    // data format: [lat, lng, intensity]
    const points = rainfallData.map((d: RainfallPoint) => [d.lat, d.lng, d.intensity]);
    
    heatLayerRef.current = Leaflet.heatLayer(points, {
      radius: 25,
      blur: 15,
      maxZoom: 17,
      gradient: { 0.4: 'blue', 0.6: 'cyan', 0.7: 'lime', 0.8: 'yellow', 1: 'red' }
    }).addTo(map);

    return () => {
      if (heatLayerRef.current) map.removeLayer(heatLayerRef.current);
    };
  }, [map, rainfallData]);

  return null;
};

// --- Main Component ---

interface GeoIntelligenceMapProps {
  location: { country: string; state: string; district: string; market: string; lat: number; lng: number };
  crop: string;
}

const GeoIntelligenceMap: React.FC<GeoIntelligenceMapProps> = ({ location, crop }) => {
  const [mapMode, setMapMode] = useState<'standard' | 'satellite'>('standard');
  const [activeLayers, setActiveLayers] = useState<ActiveLayers>({
    rainfall: true,
    cropZones: true,
    markets: true,
    ndvi: false, // Initial state for NDVI
  });
  const [farmArea, setFarmArea] = useState<number | null>(null);
  const [center, setCenter] = useState<[number, number]>([location.lat, location.lng]);

  useEffect(() => {
    setCenter([location.lat, location.lng]);
  }, [location.lat, location.lng]);

  // Mock Rainfall Data
  const rainfallPoints = useMemo(() => {
    return Array.from({ length: 20 }, () => ({
      lat: location.lat + (Math.random() - 0.5) * 5,
      lng: location.lng + (Math.random() - 0.5) * 5,
      intensity: Math.random()
    }));
  }, [location]);

  // Mock Crop Zones
  const cropZones = useMemo(() => [
    { name: 'High Yield Zone', color: '#10b981', lat: location.lat + 0.2, lng: location.lng + 0.2, suitability: 'High' },
    { name: 'Optimal Moisture Zone', color: '#3b82f6', lat: location.lat - 0.3, lng: location.lng - 0.1, suitability: 'Optimal' },
    { name: 'Low Fertility Area', color: '#ef4444', lat: location.lat + 0.5, lng: location.lng - 0.4, suitability: 'Low' }
  ], [location]);

  // Mock Markets
  const nearbyMarkets = useMemo(() => [
    { name: 'APMC Central', price: 2450, lat: location.lat + 0.1, lng: location.lng - 0.1, dist: 12 },
    { name: 'Regional Mandi', price: 2380, lat: location.lat - 0.2, lng: location.lng + 0.2, dist: 24 },
    { name: 'Export Hub', price: 2610, lat: location.lat + 0.4, lng: location.lng + 0.3, dist: 45 }
  ], [location]);

  const onCreated = (e: any) => {
    const { layerType, layer } = e;
    if (layerType === 'polygon' && (L as any).GeometryUtil) {
      const area = (L as any).GeometryUtil.geodesicArea(layer.getLatLngs()[0]);
      setFarmArea(Number((area / 10000).toFixed(2))); // Convert sq m to hectares
    }
  };

  const toggleLayer = (id: keyof ActiveLayers) => {
    setActiveLayers(prev => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <motion.div 
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      className="bg-white/5 backdrop-blur-3xl border border-emerald-500/20 rounded-[2.5rem] p-8 shadow-premium overflow-hidden relative"
    >
      <div className="flex flex-col lg:flex-row justify-between items-start lg:items-center gap-6 mb-8">
        <div>
          <div className="flex items-center gap-3 mb-2">
            <div className="w-10 h-10 bg-emerald-500/10 rounded-2xl flex items-center justify-center text-emerald-500">
              <Maximize size={20} />
            </div>
            <h3 className="text-2xl font-black tracking-tight text-white uppercase">GeoSpatial Intelligence Center</h3>
          </div>
          <p className="text-emerald-400/60 font-medium text-sm">Advanced terrain analysis and yield zone mapping for {location.district}</p>
        </div>

        <div className="flex flex-wrap gap-2">
          {['standard', 'satellite'].map((mode) => (
            <button key={mode} 
              onClick={() => setMapMode(mode as any)}
              className={`px-4 py-2 rounded-xl text-xs font-black uppercase tracking-widest transition-all shadow-lg ${mapMode === mode ? 'bg-emerald-500 text-white shadow-emerald-500/50' : 'bg-slate-800 text-slate-400 hover:text-white'}`}
            >
              {mode}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-4 gap-8">
        {/* Layer Controls & Insights */}
        <div className="space-y-6">
          <div className="p-6 rounded-3xl bg-slate-900/50 border border-white/5 space-y-4 shadow-inner">
            <h4 className="text-[10px] font-black text-emerald-500 uppercase tracking-[0.2em] flex items-center gap-2">
              <Layers size={12} /> Intelligence Layers
            </h4>
            {[
              { id: 'rainfall', label: 'Rainfall Heatmap', icon: CloudRain },
              { id: 'cropZones', label: 'Crop Suitability', icon: Sprout },
              { id: 'markets', label: 'Market Proximity', icon: TrendingUp },
              { id: 'ndvi', label: 'NDVI Crop Health', icon: Activity } // Add to Layer Control
            ].map((layer) => {
              const layerId = layer.id as keyof ActiveLayers;
              return (
                <label key={layer.id} className="flex items-center justify-between group cursor-pointer">
                  <div className="flex items-center gap-3">
                    <div className={`p-2 rounded-lg ${activeLayers[layerId] ? 'bg-emerald-500/20 text-emerald-500' : 'bg-slate-800 text-slate-500'} transition-all`}>
                      <layer.icon size={14} />
                    </div>
                    <span className={`text-sm font-bold ${activeLayers[layerId] ? 'text-white' : 'text-slate-500'}`}>{layer.label}</span>
                  </div>
                  <input 
                    type="checkbox" 
                    checked={activeLayers[layerId]} 
                    onChange={() => toggleLayer(layerId)}
                    className="w-4 h-4 rounded border-slate-700 bg-slate-800 text-emerald-500 focus:ring-emerald-500 focus:ring-offset-slate-900"
                  />
                </label>
              );
            })}
          </div>

          <div className="p-6 rounded-3xl bg-linear-to-br from-emerald-500/10 to-emerald-900/40 border border-emerald-500/20 shadow-premium">
            <h4 className="text-[10px] font-black text-emerald-400 uppercase tracking-[0.2em] mb-4 flex items-center gap-2">
              <Activity size={12} className="animate-pulse" /> Geo AI Insights
            </h4>
            <div className="space-y-4">
              <div>
                <p className="text-[10px] text-slate-400 font-bold uppercase mb-1">Recommended Cultivar</p>
                <p className="text-lg font-black text-white">{crop} (Premium)</p>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <p className="text-[10px] text-slate-400 font-bold uppercase mb-1">Yield Potential</p>
                  <p className="text-sm font-black text-emerald-400">High (+14%)</p>
                </div>
                <div>
                  <p className="text-[10px] text-slate-400 font-bold uppercase mb-1">Best Market</p>
                  <p className="text-sm font-black text-amber-500">APMC Central</p>
                </div>
              </div>
              {farmArea && (
                <div className="pt-4 border-t border-white/10">
                  <p className="text-[10px] text-slate-400 font-bold uppercase mb-1">Analyzed Farmland</p>
                  <p className="text-sm font-black text-emerald-400 animate-pulse">{farmArea} Hectares</p>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* The Map Component */}
        <div className="xl:col-span-3 h-125 rounded-4xl overflow-hidden border border-white/5 shadow-2xl relative">
          <MapContainer 
            center={center} 
            zoom={8} 
            style={{ height: '500px', width: '100%' }}
            className="z-0"
          >
            {mapMode === 'standard' ? (
              <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
            ) : (
              <TileLayer 
                url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
                attribution="Tiles &copy; Esri"
              />
            )}

            {/* NDVI Layer Toggle */}
            {activeLayers.ndvi && (
                <WMSTileLayer 
                    url="https://tiles.maps.eox.at/wms"
                    layers="s2cloudless-2020"
                    styles="ndvi"
                    format="image/png"
                    transparent={true}
                    version="1.1.1"
                    opacity={0.8}
                    attribution="&copy; EOX IT Services"
                />
            )}

            {/* Custom Markers and Regions */}
            <Marker position={center}>
              <Popup>
                <div className="p-2 font-black text-slate-900">
                  <h5 className="flex items-center gap-2"><Navigation size={12}/> {location.district}</h5>
                </div>
              </Popup>
            </Marker>

            {/* Suitability Zones */}
            {activeLayers.cropZones && cropZones.map((zone, idx) => (
              <Circle 
                key={idx}
                center={[zone.lat, zone.lng]} 
                radius={20000} 
                pathOptions={{ color: zone.color, fillOpacity: 0.2 }}
              >
                <Tooltip>
                  <div className="font-bold">{zone.suitability} {crop} Suitability</div>
                </Tooltip>
              </Circle>
            ))}

            {/* Market Markers */}
            {activeLayers.markets && nearbyMarkets.map((m, idx) => (
              <Marker key={idx} position={[m.lat, m.lng]}>
                <Popup>
                  <div className="p-2 font-black text-slate-900 space-y-1">
                    <p className="text-[10px] text-emerald-600 uppercase tracking-widest">{m.dist}km away</p>
                    <h5 className="text-sm font-black">{m.name}</h5>
                    <p className="text-lg text-emerald-600">₹{m.price}</p>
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
          
          <div className="absolute top-4 left-4 z-10 bg-black/60 backdrop-blur-md px-3 py-1.5 rounded-full border border-white/10 flex items-center gap-2">
            <div className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <span className="text-[9px] font-black uppercase text-white tracking-widest">Geo Sync Active</span>
          </div>
        </div>
      </div>
    </motion.div>
  );
};

export default GeoIntelligenceMap;
