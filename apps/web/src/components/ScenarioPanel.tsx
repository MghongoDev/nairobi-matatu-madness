import { useState } from "react";

import { api } from "../api";

const SCENARIOS = [
  { id: "traffic-jam", label: "Traffic jam" },
  { id: "off-route", label: "Off-route vehicle" },
  { id: "fare-spike", label: "Fare spike" },
  { id: "overload", label: "Overload" },
];

export default function ScenarioPanel({
  token,
  onTokenChange,
}: {
  token: string;
  onTokenChange: (value: string) => void;
}) {
  const [minutes, setMinutes] = useState(5);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function trigger(name: string) {
    if (!token) {
      setMessage("Enter the admin token to run a scenario.");
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      await api.scenario(name, minutes, token);
      setMessage(`${name} started for ${minutes} minutes.`);
    } catch (err) {
      setMessage(`Failed: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Scenarios</h2>
      </div>
      <label className="field">
        <span>Admin token</span>
        <input
          type="password"
          value={token}
          placeholder="token"
          onChange={(event) => onTokenChange(event.target.value)}
        />
      </label>
      <label className="field">
        <span>Duration (minutes)</span>
        <select value={minutes} onChange={(event) => setMinutes(Number(event.target.value))}>
          {[1, 5, 10, 20].map((value) => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </select>
      </label>
      <div className="scenario-grid">
        {SCENARIOS.map((scenario) => (
          <button
            key={scenario.id}
            className="ghost small"
            disabled={busy}
            onClick={() => trigger(scenario.id)}
          >
            {scenario.label}
          </button>
        ))}
      </div>
      {message && <p className="muted">{message}</p>}
    </section>
  );
}