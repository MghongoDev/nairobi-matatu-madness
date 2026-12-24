export type OccupancyBand = "low" | "medium" | "high";

export type Vehicle = {
  vehicle_id: string;
  route_id: string;
  route_name: string;
  color: string;
  lat: number;
  lon: number;
  speed_kph: number;
  occurred_at: string;
  passenger_count: number;
  capacity: number;
  occupancy_ratio: number;
  occupancy_band: OccupancyBand;
};

export type Route = {
  id: string;
  name: string;
  color: string;
  free_flow_kph: number;
  capacity: number;
  fare_min: number;
  fare_max: number;
  geojson: string;
  stops: unknown[];
  congestion: number;
};

export type Alert = {
  event_id: string;
  alert_type: string;
  severity: string;
  vehicle_id: string | null;
  route_id: string | null;
  evidence: Record<string, unknown>;
  detected_at: string;
};

export type PipelineHealth = {
  events_per_second: number;
  lag_by_group: Record<string, number>;
  dead_last_hour: number;
  newest_position_age_s: number | null;
  stale: boolean;
  checked_at: string;
};

export type TrackPoint = {
  event_id: string;
  occurred_at: string;
  lat: number;
  lon: number;
  speed_kph: number;
  route_id: string;
};

export type Track = {
  vehicle_id: string;
  positions: TrackPoint[];
  alerts: Alert[];
};

async function getJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    headers: { Accept: "application/json" },
    ...init,
  });
  if (!response.ok) {
    throw new Error(`${response.status} ${response.statusText} for ${path}`);
  }
  return (await response.json()) as T;
}

export const api = {
  vehicles: () => getJson<Vehicle[]>("/api/vehicles/latest"),
  routes: () => getJson<Route[]>("/api/routes"),
  alerts: (since?: string) =>
    getJson<Alert[]>(`/api/alerts${since ? `?since=${encodeURIComponent(since)}` : ""}`),
  pipeline: () => getJson<PipelineHealth>("/api/pipeline/health"),
  track: (vehicleId: string, minutes = 30) =>
    getJson<Track>(`/api/vehicles/${encodeURIComponent(vehicleId)}/track?minutes=${minutes}`),
  routeSummary: (routeId: string, minutes = 5) =>
    getJson<Record<string, unknown>>(`/api/routes/${routeId}/summary?minutes=${minutes}`),
  scenario: (name: string, minutes: number, token: string) =>
    getJson<unknown>(`/api/admin/scenarios/${name}?minutes=${minutes}`, {
      method: "POST",
      headers: { "X-Admin-Token": token },
    }),
};