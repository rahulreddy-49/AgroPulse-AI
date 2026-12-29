import React, { useMemo } from 'react';
import { CircleMarker, GeoJSON, MapContainer, Popup, TileLayer } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import type { ReviewContextCandidate } from '../../types/geoExplorer';

interface ReviewPolygonPreviewMapProps {
  externalLat: number | null;
  externalLng: number | null;
  externalName: string;
  candidates: ReviewContextCandidate[];
  boundaryGeoJson?: {
    type: 'FeatureCollection';
    features: Array<{
      type: 'Feature';
      properties: Record<string, any>;
      geometry: any;
    }>;
  };
}

export const ReviewPolygonPreviewMap: React.FC<ReviewPolygonPreviewMapProps> = ({
  externalLat,
  externalLng,
  externalName,
  candidates,
  boundaryGeoJson,
}) => {
  const center = useMemo<[number, number]>(() => {
    if (externalLat != null && externalLng != null && Number.isFinite(externalLat) && Number.isFinite(externalLng)) {
      return [externalLat, externalLng];
    }
    const candWithCoords = candidates.find((c) => c.lat != null && c.lng != null);
    if (candWithCoords && candWithCoords.lat != null && candWithCoords.lng != null) {
      return [candWithCoords.lat, candWithCoords.lng];
    }
    return [21.1458, 79.0882];
  }, [candidates, externalLat, externalLng]);

  const hasValidCenter =
    (externalLat != null && externalLng != null) ||
    candidates.some((c) => c.lat != null && c.lng != null);

  if (!hasValidCenter) {
    return (
      <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-4 text-xs text-[var(--ap-text-muted)]">
        No finite latitude/longitude available for either the external source point or candidate markets.
      </div>
    );
  }

  return (
    <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] overflow-hidden bg-[var(--ap-bg-subtle)]">
      <div className="h-[240px] sm:h-[280px] w-full relative">
        <MapContainer
          key={`${center[0].toFixed(4)}_${center[1].toFixed(4)}`}
          center={center}
          zoom={9}
          scrollWheelZoom={false}
          className="h-full w-full z-0"
        >
          <TileLayer
            attribution="&copy; OpenStreetMap contributors"
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          {boundaryGeoJson && boundaryGeoJson.features && boundaryGeoJson.features.length > 0 ? (
            <GeoJSON
              key={`geo_${boundaryGeoJson.features.map((f) => f.properties?.geometry_id || '').join('_')}`}
              data={boundaryGeoJson as any}
              style={(feature) => {
                const inside = Boolean(feature?.properties?.external_point_inside);
                return {
                  color: inside ? '#0f766e' : '#b45309',
                  weight: 2,
                  dashArray: inside ? undefined : '5,5',
                  fillColor: inside ? '#14b8a6' : '#f59e0b',
                  fillOpacity: 0.14,
                };
              }}
            />
          ) : null}

          {candidates
            .filter((c) => c.lat != null && c.lng != null)
            .map((c) => (
              <CircleMarker
                key={c.market_id}
                center={[Number(c.lat), Number(c.lng)]}
                radius={7}
                pathOptions={{
                  color: '#0369a1',
                  fillColor: '#0ea5e9',
                  fillOpacity: 0.85,
                  weight: 2,
                }}
              >
                <Popup>
                  <div className="text-xs space-y-0.5">
                    <div className="font-bold">{c.market_name}</div>
                    <div>Status: {c.verification_status} ({c.coordinate_granularity})</div>
                    <div>{c.canonical_district}, {c.canonical_state}</div>
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {externalLat != null && externalLng != null ? (
            <CircleMarker
              center={[externalLat, externalLng]}
              radius={8}
              pathOptions={{
                color: '#9f1239',
                fillColor: '#e11d48',
                fillOpacity: 0.9,
                weight: 2,
              }}
            >
              <Popup>
                <div className="text-xs space-y-0.5">
                  <div className="font-bold">External Source: {externalName}</div>
                  <div>Coords: {externalLat.toFixed(6)}, {externalLng.toFixed(6)}</div>
                </div>
              </Popup>
            </CircleMarker>
          ) : null}
        </MapContainer>
      </div>
      <div className="flex flex-wrap items-center gap-3 px-3 py-2 text-[11px] bg-[var(--ap-bg-surface)] border-t border-[var(--ap-border-subtle)] text-[var(--ap-text-secondary)]">
        <span className="inline-flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-rose-600 inline-block" />
          External Source Point
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-sky-500 inline-block" />
          Canonical/Centroid Point
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 h-2.5 rounded-xs border border-teal-700 bg-teal-500/20 inline-block" />
          Polygon Containment (Teal = Inside, Dashed Amber = Outside)
        </span>
      </div>
    </div>
  );
};

export default ReviewPolygonPreviewMap;
