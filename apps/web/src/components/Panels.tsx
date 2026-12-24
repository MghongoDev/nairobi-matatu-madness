import { useEffect, useState } from "react";

import type { Route, Vehicle } from "../api";
import { api } from "../api";

import type { Alert, PipelineHealth } from "../api";

export function AlertPanel({ alerts }: { alerts: Alert[] }) {
  const [expanded, setExpanded] = useState<string | null>(null);
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Alerts</h2>
        <span className="count">{alerts.length}</span>
      </div>
      {alerts.length === 0 && <p className="muted">No alerts in the last 24 hours.</p>}
      <ul className="alert-list">
        {alerts.map((alert) => (
          <li key={alert.event_id} className={`alert ${alert.severity}`}>
            <button
              className="alert-row"
              onClick={() => setExpanded(expanded === alert.event_id ? null : alert.event_id)}
            >
              <span className={`sev ${alert.severity}`}>{alert.alert_type}</span>
              <span className="muted">{alert.vehicle_id ?? "unassigned"}</span>
              <span className="time">{new Date(alert.detected_at).toLocaleTimeString()}</span>
            </button>
            {expanded === alert.event_id && (
              <pre className="evidence">{JSON.stringify(alert.evidence, null, 2)}</pre>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function PipelinePanel({ pipeline }: { pipeline: PipelineHealth | null }) {
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Pipeline</h2>
      </div>
      {!pipeline && <p className="muted">Waiting for the API…</p>}
      {pipeline && (
        <>
          <dl className="stats">
            <div><dt>Events/s</dt><dd>{pipeline.events_per_second.toFixed(1)}</dd></div>
            <div><dt>Dead letter (1h)</dt><dd>{pipeline.dead_last_hour}</dd></div>
            <div><dt>Newest position</dt><dd>{pipeline.newest_position_age_s === null ? "—" : `${pipeline.newest_position_age_s.toFixed(0)}s`}</dd></div>
          </dl>
          <div className="lag">
            <h3>Consumer lag</h3>
            {Object.entries(pipeline.lag_by_group).map(([group, lag]) => (
              <div key={group} className="lag-row">
                <span>{group}</span>
                <b>{lag < 0 ? "unknown" : lag}</b>
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  );
}

export function RoutePanel({
  routes,
  selectedRoute,
  filter,
  onFilter,
  vehicleCounts,
}: {
  routes: Route[];
  selectedRoute: Route | null;
  filter: string | null;
  onFilter: (routeId: string | null) => void;
  vehicleCounts: Record<string, number>;
}) {
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Routes</h2>
        <button className="ghost small" onClick={() => onFilter(null)}>All</button>
      </div>
      <div className="route-list">
        {routes.map((route) => (
          <button
            key={route.id}
            className={`route-card ${filter === route.id ? "selected" : ""}`}
            onClick={() => onFilter(filter === route.id ? null : route.id)}
          >
            <span className="route-dot" style={{ background: route.color }} />
            <span className="route-name">{route.name}</span>
            <span className="route-meta">
              {vehicleCounts[route.id] ?? 0} vehicles · congestion {Math.round(route.congestion * 100)}%
            </span>
          </button>
        ))}
      </div>
      {selectedRoute && <RouteDetail route={selectedRoute} />}
    </section>
  );
}

function RouteDetail({ route }: { route: Route }) {
  return (
    <div className="route-detail">
      <span>{route.capacity} seats · fare {route.fare_min}–{route.fare_max} KES</span>
      <span className="muted">Free flow {route.free_flow_kph} km/h</span>
    </div>
  );
}

export function TrackPanel({
  track,
  vehicle,
}: {
  track: { positions: { occurred_at: string; speed_kph: number; lat: number; lon: number }[]; alerts: Alert[] };
  vehicle: Vehicle;
}) {
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{vehicle.vehicle_id} track</h2>
        <span className="muted">last 30 min</span>
      </div>
      <p className="muted">
        {track.positions.length} pings · top speed {Math.max(0, ...track.positions.map((p) => p.speed_kph)).toFixed(1)} km/h
      </p>
      <ul className="tiny-list">
        {track.alerts.map((alert) => (
          <li key={alert.event_id} className={`alert ${alert.severity}`}>
            {alert.alert_type} · {new Date(alert.detected_at).toLocaleTimeString()}
          </li>
        ))}
        {track.alerts.length === 0 && <li className="muted">No alerts on this vehicle.</li>}
      </ul>
    </section>
  );
}