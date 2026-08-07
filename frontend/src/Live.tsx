import { useEffect, useState } from "react";
import { getEvents, getMetrics, getUsers, getHistory } from "./api";
import type { Customer, EventRecord, HistoryPoint } from "./types";

function HistoryChart({ points }: { points: HistoryPoint[] }) {
  const data = Array.isArray(points) ? points : [];
  const max = Math.max(1, ...data.map((p) => (p.allow ?? 0) + (p.deny ?? 0)));
  const totalAllow = data.reduce((s, p) => s + (p.allow ?? 0), 0);
  const totalDeny = data.reduce((s, p) => s + (p.deny ?? 0), 0);
  const hours = ["00", "04", "08", "12", "16", "20"];

  return (
    <div className="mt-2">
      <div className="hist">
        {data.map((p, i) => {
          const allow = p.allow ?? 0;
          const deny = p.deny ?? 0;
          const hAllow = Math.round((allow / max) * 64);
          const hDeny = Math.round((deny / max) * 64);
          return (
            <div
              key={i}
              className="hist__col"
              title={`${p.hour} · allow ${allow} · deny ${deny}`}
            >
              {deny > 0 && <div className="hist__bar hist__bar--deny" style={{ height: Math.max(hDeny, 2) }} />}
              {allow > 0 && <div className="hist__bar hist__bar--allow" style={{ height: Math.max(hAllow, 2) }} />}
            </div>
          );
        })}
      </div>
      <div className="hist__lbl">
        {hours.map((h) => (
          <span key={h}>{h}:00</span>
        ))}
      </div>
      <div className="hist__meta">
        <span><span className="led led--ok" />ALLOW {totalAllow}</span>
        <span><span className="led led--deny" />DENY {totalDeny}</span>
        <span>PEAK {max}</span>
      </div>
    </div>
  );
}

function istTime(ts: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(new Date(ts));
}

function EventFeed() {
  const [events, setEvents] = useState<EventRecord[]>([]);

  useEffect(() => {
    let cancelled = false;
    const load = () =>
      getEvents(50)
        .then((data) => {
          if (!cancelled) setEvents(data);
        })
        .catch(() => undefined);
    void load();
    const timer = setInterval(load, 3000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  return (
    <section className="frame">
      <header className="h">
        <span className="crosshair">LIVE DECISION FEED / 3S</span>
        <span className="led led--ok" />
      </header>
      <div style={{ padding: 0 }}>
        <div
          className="tel--faint"
          style={{
            display: "grid",
            gridTemplateColumns: "110px 120px 1fr 60px 130px",
            padding: "7px 12px",
            borderBottom: "1px solid var(--hairline-strong)",
            gap: 6,
          }}
        >
          <span>TSTAMP</span>
          <span>CLIENT</span>
          <span>DECISION</span>
          <span>LAT</span>
          <span>ALGO</span>
        </div>
        <div>
          {events.map((e, i) => (
            <div
              key={i}
              className={e.decision === "ALLOW" ? "flash-ok" : "flash-no"}
              style={{
                display: "grid",
                gridTemplateColumns: "110px 120px 1fr 60px 130px",
                padding: "6px 12px",
                borderBottom: "1px solid var(--hairline)",
                fontSize: 12,
                fontVariantNumeric: "tabular-nums",
              }}
            >
              <span className="tel--faint num">{istTime(e.ts)}</span>
              <span className="num">{e.client_key}</span>
              <span className={e.decision === "ALLOW" ? "ok" : "hazard"}>
                {e.decision === "ALLOW" ? "● ALLOW" : "▲ DENY "}
              </span>
              <span className="tel--faint num">{e.latency_ms.toFixed(1)}</span>
              <span className="tel--faint">{e.algorithm}</span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function StatusPanel() {
  const [users, setUsers] = useState<Customer[]>([]);
  const [history, setHistory] = useState<Record<string, HistoryPoint[]>>({});

  useEffect(() => {
    let cancelled = false;
    getUsers()
      .then(async (data) => {
        if (cancelled) return;
        setUsers(data);
        const h: Record<string, HistoryPoint[]> = {};
        for (const u of data) {
          try {
            h[u.user_id] = (await getHistory(u.user_id)) as HistoryPoint[];
          } catch {
            h[u.user_id] = [];
          }
        }
        if (!cancelled) setHistory(h);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <section className="frame">
      <header className="h"><span className="crosshair">UNIT STATUS / HISTORY</span></header>
      <div className="bd">
        {users.map((u) => (
          <div
            key={u.user_id}
            style={{ paddingBottom: 16, marginBottom: 16, borderBottom: "1px solid var(--hairline)" }}
          >
            <div className="between mb-1">
              <span className="display d-sm num">{u.user_id}</span>
              <span className="tel--faint">{u.client_key}</span>
            </div>
            <dl className="tt">
              <dt>TOKENS</dt>
              <dd className="num">{u.stats.current_tokens?.toFixed(2) ?? "—"}</dd>
              <dt>1H REQ/DENY</dt>
              <dd className="num">{u.stats.requests_1h}/{u.stats.denies_1h}</dd>
              <dt>24H REQ/DENY</dt>
              <dd className="num">{u.stats.requests_24h}/{u.stats.denies_24h}</dd>
            </dl>
            <HistoryChart points={history[u.user_id] ?? []} />
          </div>
        ))}
      </div>
    </section>
  );
}

function MetricsPanel() {
  const [metrics, setMetrics] = useState<string>("");

  useEffect(() => {
    let cancelled = false;
    const load = () =>
      getMetrics()
        .then((t) => {
          if (!cancelled) setMetrics(t);
        })
        .catch(() => undefined);
    void load();
    const timer = setInterval(load, 5000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  const lines = metrics.split("\n").filter((l) => l.startsWith("tb_"));

  return (
    <section className="frame">
      <header className="h">
        <span className="crosshair">PROMETHEUS SCRAPE / 5S</span>
        <span className="tel--faint">TBRLS :8080/METRICS</span>
      </header>
      <div className="bd">
        <pre className="readout" style={{ maxHeight: 300 }}>
          {lines.join("\n") || "// NO TB_ METRICS YET — SEND TRAFFIC"}
        </pre>
      </div>
    </section>
  );
}

export function Live() {
  return (
    <div className="col gap-2">
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        <EventFeed />
        <StatusPanel />
      </div>
      <MetricsPanel />
    </div>
  );
}

export default Live;