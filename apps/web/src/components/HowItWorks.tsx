export default function HowItWorks({ onClose }: { onClose: () => void }) {
  return (
    <div className="overlay" role="dialog" aria-label="How it works">
      <div className="drawer">
        <div className="panel-head">
          <h2>How it works</h2>
          <button className="ghost small" onClick={onClose}>Close</button>
        </div>
        <ol>
          <li>
            <strong>Simulators</strong> post batched events to the ingress every five seconds.
            Every event carries a UUID, a type and a timestamp.
          </li>
          <li>
            <strong>FastAPI</strong> validates each event against the JSON schemas in
            <code> contracts/</code>. Valid events are produced to Kafka with acks=all and keyed
            by vehicle. Invalid events go to the dead-letter topic.
          </li>
          <li>
            <strong>Consumers</strong> write to PostGIS. The location writer inserts positions
            and upserts the latest row; the occupancy processor applies passenger deltas
            idempotently; the anomaly detector publishes alerts; the alert writer stores them.
          </li>
          <li>
            The dashboard polls every five seconds. MapLibre draws route lines coloured by
            congestion and vehicle dots coloured by occupancy. Clicking a vehicle loads its
            last thirty minutes.
          </li>
          <li>
            Kafka retention, the positions table and a nightly cleanup keep disk use bounded.
            The stack runs on one instance with Postgres and PostGIS in Docker.
          </li>
        </ol>
        <p className="muted">
          All data is simulated. Read the{" "}
          <a href="https://github.com/MghongoDev/nairobi-matatu-madness">repository</a> for the
          architecture and the runbook.
        </p>
      </div>
    </div>
  );
}