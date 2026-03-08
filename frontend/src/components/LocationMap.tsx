import React, { useState, useEffect } from 'react';
import { MapContainer, TileLayer, Marker, useMapEvents } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import L from 'leaflet';
import { motion } from 'framer-motion';

// Fix for default marker icons in Leaflet with React
import icon from 'leaflet/dist/images/marker-icon.png';
import iconShadow from 'leaflet/dist/images/marker-shadow.png';

let DefaultIcon = L.icon({
  iconUrl: icon,
  shadowUrl: iconShadow,
  iconSize: [25, 41],
  iconAnchor: [12, 41]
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
}

const LocationMap: React.FC<LocationMapProps> = ({ onLocationChange, currentCoords }) => {
  const [position, setPosition] = useState<[number, number]>(currentCoords || [20.5937, 78.9629]); // Default to India center

  useEffect(() => {
    if (currentCoords) {
      setPosition(currentCoords);
    }
  }, [currentCoords]);

  const MapEvents = () => {
    useMapEvents({
      click: async (e) => {
        const { lat, lng } = e.latlng;
        setPosition([lat, lng]);
        
        try {
          const response = await fetch(`https://nominatim.openstreetmap.org/reverse?lat=${lat}&lon=${lng}&format=json`);
          const data = await response.json();
          
          if (data && data.address) {
            const country = data.address.country || '';
            const state = data.address.state || data.address.region || '';
            const district = data.address.county || data.address.city_district || data.address.suburb || '';
            
            onLocationChange({
              country,
              state,
              district,
              market: 'Local Market', // Defaulting as OSM doesn't specifically give "Market"
              lat,
              lng
            });
          }
        } catch (error) {
          console.error("Error reverse geocoding:", error);
        }
      },
    });
    return null;
  };

  return (
    <motion.div 
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className="bg-white/10 backdrop-blur-xl border border-emerald-500/30 rounded-3xl p-6 shadow-2xl overflow-hidden"
    >
      <div className="flex flex-col mb-4">
        <h3 className="text-xl font-bold text-white flex items-center gap-2">
          <span className="w-2 h-6 bg-emerald-500 rounded-full"></span>
          Location Intelligence Map
        </h3>
        <p className="text-emerald-400/70 text-sm">Select your farming region directly from the map</p>
      </div>
      
      <div className="h-100 rounded-2xl overflow-hidden border border-emerald-500/20 shadow-inner z-0">
        <MapContainer 
          center={position} 
          zoom={6} 
          scrollWheelZoom={true}
          style={{ height: '400px', width: '100%' }}
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          <Marker position={position} />
          <MapEvents />
        </MapContainer>
      </div>
    </motion.div>
  );
};

export default LocationMap;
