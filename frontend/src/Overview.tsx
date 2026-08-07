import { useEffect, useState } from "react";
import type { Customer } from "./types";
import { getUsers } from "./api";

function DenyMeter({ denyRate }: { denyRate: number }) {
  const warn = denyRate > 40;
  return (
    <div>
      <div className="between mb-1">
        <span className="tel--faint">DENY RATE / 24H</span>
        <span className={`num ${warn ? "hazard" : "ok"}`}>
          {denyRate}% {warn ? "▲" : "▼"}
        </span>
      </div>
      <div className="meter">
        <div
          className={`meter__fill ${warn ? "meter__fill--warn" : "meter__fill--ok"}`}
          style={{ width: `${Math.max(denyRate, 4)}%` }}
        />
      </div>
    </div>
  );
}

function UnitPanel({ customer, index }: { customer: Customer; index: number }) {
  const { user_id, client_key, algorithm, budget, personality, stats } = customer;
  const total = stats.requests_24h + stats.denies_24h;
  const denyRate = total ? Math.round((stats.denies_24h / total) * 100) : 0;
  const allow24 = stats.requests_24h - stats.denies_24h;
  const throttled = denyRate > 40;

  const isToken = algorithm === "token_bucket";
  const budgetLabel = isToken
    ? `${budget.rate}/s · BURST ${budget.burst}`
    : `${budget.max_requests} REQ / ${budget.window_seconds}s`;

  return (
    <section className="frame" style={{ position: "relative", overflow: "hidden" }}>
      <div className="sweep" />
      <header
        className={throttled ? "h h--red" : "h"}
        style={{ borderBottom: `1px solid ${throttled ? "var(--hazard)" : "var(--hairline)"}` }}
      >
        <span className="crosshair">
          UNIT {String(index + 1).padStart(2, "0")} / {client_key}
        </span>
        <span className={throttled ? "hazard" : "ok"}>
          <span className={`led ${throttled ? "led--deny" : "led--ok"}`} />
          {throttled ? "THROTTLED" : "NOMINAL"}
        </span>
      </header>

      <div className="bd">
        <div className="between" style={{ alignItems: "baseline" }}>
          <h2 className="display d-md num">{user_id}</h2>
          <span className="tel--faint">{algorithm}</span>
        </div>
        <div className="mt-1">
          <span className="tel" style={{ border: "1px solid var(--hairline-strong)", padding: "2px 7px" }}>
            {budgetLabel}
          </span>
        </div>

        <div className="mt-2">
          <dl className="tt">
            <dt>TOKENS</dt>
            <dd>{stats.current_tokens != null ? stats.current_tokens.toFixed(2) : "—"}</dd>
            <dt>1H REQ / DENY</dt>
            <dd>{stats.requests_1h} / {stats.denies_1h}</dd>
            <dt>24H ALLOW / DENY</dt>
            <dd>{allow24} / {stats.denies_24h}</dd>
            <dt>LAT 1H / 24H</dt>
            <dd>
              {stats.avg_latency_ms_1h != null ? `${stats.avg_latency_ms_1h.toFixed(1)}` : "—"}
              {" / "}
              {stats.avg_latency_ms_24h != null ? `${stats.avg_latency_ms_24h.toFixed(1)}ms` : "—"}
            </dd>
          </dl>
        </div>

        <div className="mt-2">
          <DenyMeter denyRate={denyRate} />
        </div>
        <div className="mt-1" style={{ minHeight: 14 }}>
          <span className="tel--faint" style={{ fontSize: 9.5 }}>{personality}</span>
        </div>
      </div>
    </section>
  );
}

export function Overview() {
  const [users, setUsers] = useState<Customer[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [stamp, setStamp] = useState("");

  const load = () => {
    setLoading(true);
    const t0 = performance.now();
    getUsers()
      .then((data) => {
        setUsers(data);
        setError(null);
        setStamp(`${(performance.now() - t0).toFixed(0)}MS`);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "LOAD FAILED"))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="col gap-2">
      <div className="between">
        <span className="tel">
          {"[ "}CUSTOMER UNITS — LIVE TELEMETRY{" ]"}
        </span>
        <span className="row gap-1">
          <span className="tel--faint">LAST POLL {stamp}</span>
          <button onClick={load} className="btn">⟳ REFRESH</button>
        </span>
      </div>

      {error && (
        <div className="frame" style={{ borderColor: "var(--hazard)", padding: 12 }}>
          <span className="hazard">⚠ {error}</span>
        </div>
      )}

      {loading && users.length === 0 ? (
        <span className="tel--faint">SCANNING REGISTRY<span className="cursor" /></span>
      ) : (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))",
            gap: 16,
          }}
        >
          {users.map((u, i) => (
            <UnitPanel key={u.user_id} customer={u} index={i} />
          ))}
        </div>
      )}
    </div>
  );
}

export default Overview;