import { useEffect, useRef, useState } from "react";
import maplibregl, { type GeoJSONSource, type Map as MaplibreMap } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";

import type { Route, Vehicle } from "../api";

const STYLE = "https://tiles.openfreemap.org/styles/liberty";
const BAND_COLORS: Record<string, string> = {
  low: "#059669",
  medium: "#d97706",
  high: "#b91c1c",
};

type Props = {
  routes: Route[];
  vehicles: Vehicle[];
  selectedId: string | null;
  onSelect: (vehicleId: string) => void;
};

export default function MapBoard({ routes, vehicles, selectedId, onSelect }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MaplibreMap | null>(null);
  const onSelectRef = useRef(onSelect);
  const [ready, setReady] = useState(false);
  onSelectRef.current = onSelect;

  useEffect(() => {
    if (!containerRef.current) return;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: STYLE,
      center: [36.86, -1.29],
      zoom: 10.1,
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.on("load", () => {
      map.addSource("routes", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "route-lines",
        type: "line",
        source: "routes",
        paint: {
          "line-color": [
            "interpolate",
            ["linear"],
            ["get", "congestion"],
            0, "#059669",
            0.5, "#d97706",
            1, "#b91c1c",
          ],
          "line-width": 5,
          "line-opacity": 0.9,
        },
      });
      map.addSource("vehicles", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "vehicle-markers",
        type: "circle",
        source: "vehicles",
        paint: {
          "circle-radius": ["match", ["get", "band"], "high", 10, "medium", 9, 8],
          "circle-color": ["match", ["get", "band"], "high", "#b91c1c", "medium", "#d97706", "low", "#059669"],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 2,
        },
      });
      map.on("click", "vehicle-markers", (event) => {
        const id = (event.features?.[0]?.properties as { vehicle_id?: string } | undefined)?.vehicle_id;
        if (id) onSelectRef.current(id);
      });
      map.on("mouseenter", "vehicle-markers", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "vehicle-markers", () => {
        map.getCanvas().style.cursor = "";
      });
      setReady(true);
    });
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;
    const routeSource = map.getSource("routes") as GeoJSONSource | undefined;
    if (routeSource) {
      routeSource.setData({
        type: "FeatureCollection",
        features: routes.map((route) => ({
          type: "Feature",
          geometry: JSON.parse(route.geojson),
          properties: { congestion: route.congestion },
        })),
      });
    }
    const vehicleSource = map.getSource("vehicles") as GeoJSONSource | undefined;
    if (vehicleSource) {
      vehicleSource.setData({
        type: "FeatureCollection",
        features: vehicles.map((vehicle) => ({
          type: "Feature",
          geometry: { type: "Point", coordinates: [vehicle.lon, vehicle.lat] },
          properties: {
            vehicle_id: vehicle.vehicle_id,
            band: vehicle.occupancy_band,
            route_id: vehicle.route_id,
          },
        })),
      });
    }
    if (selectedId) {
      const selected = vehicles.find((vehicle) => vehicle.vehicle_id === selectedId);
      if (selected) map.flyTo({ center: [selected.lon, selected.lat], zoom: 13, duration: 800 });
    }
  }, [ready, routes, vehicles, selectedId]);

  const selected = vehicles.find((vehicle) => vehicle.vehicle_id === selectedId) ?? null;

  return (
    <div className="map-wrap">
      <div ref={containerRef} className="map-canvas" />
      <div className="map-legend">
        <span><i className="dot low" />Low occupancy</span>
        <span><i className="dot medium" />Medium</span>
        <span><i className="dot high" />High</span>
        <span className="legend-route"><i className="route-line" />Route colour = congestion</span>
      </div>
      {selected && (
        <div className="map-popup">
          <strong>{selected.vehicle_id}</strong>
          <span>{selected.route_name}</span>
          <span>{selected.passenger_count}/{selected.capacity} passengers</span>
          <button onClick={() => onSelect("")}>Close</button>
        </div>
      )}
    </div>
  );
}