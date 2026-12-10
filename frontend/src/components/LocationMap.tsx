import React, { useState, useEffect } from 'react';
import { MapContainer, TileLayer, Marker, Popup, useMap, useMapEvents } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import L from 'leaflet';
import { motion } from 'framer-motion';
import { MapPin } from 'lucide-react';

import icon from 'leaflet/dist/images/marker-icon.png';
import iconShadow from 'leaflet/dist/images/marker-shadow.png';

const DefaultIcon = L.icon({
  iconUrl: icon,
  shadowUrl: iconShadow,
  iconSize: [25, 41],
  iconAnchor: [12, 41],
});
L.Marker.prototype.options.icon = DefaultIcon;

interface LocationMapProps {
  onLocationChange: (location: {
    country: string;
    state: string;
    district: string;
    market: string;
    lat: number;
    lng: number;
  }) => void;
  currentCoords: [number, number];
  districtName?: string;
}

const MapRecenter: React.FC<{ coords: [number, number] }> = ({ coords }) => {
  const map = useMap();
  useEffect(() => {
    map.setView(coords, map.getZoom(), { animate: true });
  }, [coords[0], coords[1], map]);
  return null;
};

const LocationMap: React.FC<LocationMapProps> = ({ onLocationChange, currentCoords, districtName }) => {
  const [position, setPosition] = useState<[number, number]>(currentCoords || [17.385, 78.4867]);

  useEffect(() => {
    if (currentCoords && currentCoords[0] && currentCoords[1]) {
      setPosition(currentCoords);
    }
  }, [currentCoords]);

  const MapEvents = () => {
    useMapEvents({
      click: async (e) => {
        const { lat, lng } = e.latlng;
        setPosition([lat, lng]);

        try {
          const response = await fetch(
            `https://nominatim.openstreetmap.org/reverse?lat=${lat}&lon=${lng}&format=json`
          );
          const data = await response.json();

          if (data && data.address) {
            const country = data.address.country || 'India';
            const state = data.address.state || data.address.region || 'Regional Zone';
            const district =
              data.address.city ||
              data.address.town ||
              data.address.county ||
              data.address.state_district ||
              'Selected Region';

            onLocationChange({
              country,
              state,
              district,
              market: `${district} APMC`,
              lat,
              lng,
            });
          }
        } catch (error) {
          console.error('Error reverse geocoding:', error);
          onLocationChange({
            country: 'India',
            state: 'Selected Region',
            district: `${lat.toFixed(2)}, ${lng.toFixed(2)}`,
            market: 'Regional Mandi',
            lat,
            lng,
          });
        }
      },
    });
    return null;
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      className="glass rounded-3xl p-6 shadow-premium overflow-hidden border border-emerald-500/20"
    >
      <div className="flex flex-wrap items-center justify-between gap-4 mb-4">
        <div>
          <h3 className="text-lg font-black flex items-center gap-2">
            <span className="w-1.5 h-5 bg-emerald-500 rounded-full" />
            Location Intelligence Map
          </h3>
          <p className="text-emerald-500/80 text-xs font-semibold">
            Click anywhere on the map to target a farming district & local mandi
          </p>
        </div>
        <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-xs font-bold text-emerald-500">
          <MapPin size={13} />
          {districtName || 'Selected Node'} ({position[0].toFixed(2)}, {position[1].toFixed(2)})
        </div>
      </div>

      <div className="h-80 rounded-2xl overflow-hidden border border-emerald-500/20 shadow-inner relative z-0">
        <MapContainer
          center={position}
          zoom={7}
          scrollWheelZoom={true}
          style={{ height: '320px', width: '100%' }}
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          <MapRecenter coords={position} />
          <Marker position={position}>
            <Popup>
              <div className="font-bold text-slate-900 text-xs">
                {districtName || 'Target Region'}
              </div>
            </Popup>
          </Marker>
          <MapEvents />
        </MapContainer>
      </div>
    </motion.div>
  );
};

export default LocationMap;
