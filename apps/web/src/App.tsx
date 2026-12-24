import { useCallback, useEffect, useMemo, useState } from "react";

import MapBoard from "./components/MapBoard";
import ScenarioPanel from "./components/ScenarioPanel";
import HowItWorks from "./components/HowItWorks";
import { AlertPanel, PipelinePanel, RoutePanel, TrackPanel } from "./components/Panels";
import { api, type Alert, type PipelineHealth, type Route, type Track, type Vehicle } from "./api";

const POLL_MS = 5000;

export default function App() {
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [routes, setRoutes] = useState<Route[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [pipeline, setPipeline] = useState<PipelineHealth | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [routeFilter, setRouteFilter] = useState<string | null>(null);
  const [track, setTrack] = useState<Track | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adminToken, setAdminToken] = useState("");
  const [howItWorks, setHowItWorks] = useState(false);
  const [lastRefresh, setLastRefresh] = useState<number | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [nextVehicles, nextRoutes, nextAlerts, nextPipeline] = await Promise.all([
        api.vehicles(),
        api.routes(),
        api.alerts(),
        api.pipeline(),
      ]);
      setVehicles(nextVehicles);
      setRoutes(nextRoutes);
      setAlerts(nextAlerts);
      setPipeline(nextPipeline);
      setError(null);
      setLastRefresh(Date.now());
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    refresh();
    const timer = window.setInterval(() => {
      if (!document.hidden) refresh();
    }, POLL_MS);
    const onVisibility = () => {
      if (!document.hidden) refresh();
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [refresh]);

  useEffect(() => {
    if (!selected) {
      setTrack(null);
      return;
    }
    let cancelled = false;
    api
      .track(selected)
      .then((data) => {
        if (!cancelled) setTrack(data);
      })
      .catch(() => {
        if (!cancelled) setTrack(null);
      });
    return () => {
      cancelled = true;
    };
  }, [selected]);

  const visibleVehicles = useMemo(
    () => (routeFilter ? vehicles.filter((vehicle) => vehicle.route_id === routeFilter) : vehicles),
    [vehicles, routeFilter],
  );

  const counts = useMemo(() => {
    const result: Record<string, number> = {};
    for (const vehicle of vehicles) result[vehicle.route_id] = (result[vehicle.route_id] ?? 0) + 1;
    return result;
  }, [vehicles]);

  const selectedVehicle = vehicles.find((vehicle) => vehicle.vehicle_id === selected) ?? null;
  const selectedRoute =
    routes.find((route) => route.id === (selectedVehicle?.route_id ?? routeFilter)) ?? null;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">M</span>
          <div>
            <h1>Nairobi Matatu Madness</h1>
            <p>Simulated vehicles, live on a map. All data is synthetic.</p>
          </div>
        </div>
        <div className="topbar-right">
          <span className="badge simulated">Simulated data</span>
          {pipeline && (
            <span className={pipeline.stale ? "badge warn" : "badge ok"}>
              {pipeline.stale ? "pipeline stale" : "pipeline live"}
            </span>
          )}
          <button className="ghost" onClick={() => setHowItWorks(true)}>How it works</button>
        </div>
      </header>

      {error && <div className="error-banner">{error}</div>}

      <main className="workspace">
        <section className="map-pane">
          <MapBoard
            routes={routes}
            vehicles={visibleVehicles}
            selectedId={selected}
            onSelect={setSelected}
          />
          <div className="map-hint">
            {visibleVehicles.length} vehicles · polls every 5 s
            {lastRefresh ? ` · last update ${new Date(lastRefresh).toLocaleTimeString()}` : ""}
          </div>
        </section>

        <aside className="sidebar">
          <RoutePanel
            routes={routes}
            selectedRoute={selectedRoute}
            filter={routeFilter}
            onFilter={setRouteFilter}
            vehicleCounts={counts}
          />
          <AlertPanel alerts={alerts} />
          <PipelinePanel pipeline={pipeline} />
          <ScenarioPanel token={adminToken} onTokenChange={setAdminToken} />
          {track && selectedVehicle && <TrackPanel track={track} vehicle={selectedVehicle} />}
        </aside>
      </main>

      <footer className="footer">
        All vehicles, routes and passengers are simulated. Routes are illustrative and
        not real Nairobi routes.
      </footer>

      {howItWorks && <HowItWorks onClose={() => setHowItWorks(false)} />}
    </div>
  );
}