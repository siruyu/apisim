import { useEffect, useState } from "react";
import Overview from "./Overview";
import Playground from "./Playground";
import Operate from "./Operate";
import Live from "./Live";
import { getUsers } from "./api";
import type { Customer } from "./types";

type Tab = "overview" | "playground" | "operate" | "live";

const TABS: { id: Tab; label: string }[] = [
  { id: "overview", label: "UNITS" },
  { id: "playground", label: "PLAYGROUND" },
  { id: "operate", label: "OPERATE" },
  { id: "live", label: "TELEMETRY" },
];

function useClock(): string {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(now);
}

function istStamp(date = new Date()): string {
  const d = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(date);
  const part: Record<string, string> = {};
  for (const x of d) part[x.type] = x.value;
  const time = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(date);
  return `${part.year}-${part.month}-${part.day} ${time}`;
}

function Ticker() {
  const line =
    ">>> LIVE ENFORCEMENT FEED <<<  TBRLS :8080  GATEWAY :9000  " +
    istStamp() +
    " IST  //  ALLOW/DENY TRACKED PER UNIT  //  WEIGHTED COST ENGAGED  //  TOKEN BUCKET + SLIDING WINDOW ACTIVE  //  ";
  return (
    <div className="ticker">
      <div className="ticker__track">
        {line.repeat(4)}
      </div>
    </div>
  );
}

function Rail({ users, clock }: { users: Customer[]; clock: string }) {
  const allow = users.reduce((s, u) => s + Math.max(0, u.stats.requests_24h - u.stats.denies_24h), 0);
  const deny = users.reduce((s, u) => s + u.stats.denies_24h, 0);
  const req = users.reduce((s, u) => s + u.stats.requests_24h, 0);
  const latency = users
    .map((u) => u.stats.avg_latency_ms_24h)
    .filter((v): v is number => v != null);
  const p95 = latency.length ? [...latency].sort((a, b) => a - b)[Math.floor(latency.length * 0.95)] : null;

  return (
    <aside className="rail">
      <div className="rail__cell">
        <span className="tel">UNITS TRACKED</span>
        <span className="rail__kpi">{users.length}</span>
      </div>
      <div className="rail__cell">
        <span className="tel">24H REQUESTS</span>
        <span className="rail__kpi num">{req}</span>
      </div>
      <div className="rail__cell">
        <span className="tel ok">ALLOW</span>
        <span className="rail__kpi ok num">{allow}</span>
      </div>
      <div className="rail__cell">
        <span className="tel hazard">DENY</span>
        <span className="rail__kpi hazard num">{deny}</span>
      </div>
      <div className="rail__cell">
        <span className="tel">24H DENY RATE</span>
        <span className="rail__kpi num">{req ? Math.round((deny / req) * 100) : 0}%</span>
      </div>
      <div className="rail__cell">
        <span className="tel">P95 LATENCY</span>
        <span className="rail__kpi num" style={{ fontSize: 20 }}>
          {p95 != null ? `${p95.toFixed(1)}ms` : "—"}
        </span>
      </div>
      <div className="rail__cell">
        <span className="tel">IST CLOCK</span>
        <span className="rail__kpi num" style={{ fontSize: 18 }}>
          {clock}
        </span>
      </div>
      <div className="rail__cell" style={{ marginTop: "auto" }}>
        <span className="tel--faint">STATUS</span>
        <span className="tel" style={{ color: "var(--sync)" }}>
          <span className="led led--ok" /> ONLINE
        </span>
      </div>
    </aside>
  );
}

export function App() {
  const [tab, setTab] = useState<Tab>("overview");
  const [users, setUsers] = useState<Customer[]>([]);
  const clock = useClock();

  useEffect(() => {
    getUsers().then(setUsers).catch(() => undefined);
  }, []);

  return (
    <div className="boot shell">
      {/* utility strip */}
      <div className="strip">
        <div className="seg">
          <span className="dot" />
          <span>APISIM®</span>
          <span>MANUAL 00</span>
          <span>REV 2.6</span>
          <span className="mark">SB-TBRLS/01</span>
        </div>
        <div className="seg">
          <span>TBRLS <span className="hazard">:8080</span></span>
          <span>GATEWAY <span className="hazard">:9000</span></span>
          <span className="mark">© 2026</span>
        </div>
      </div>

      {/* hero */}
      <header className="hero">
        <div className="hero__id">
          <div className="hero__emblem">
            A<span style={{ color: "var(--hazard)" }}>·</span>S
            <br />
            <span style={{ fontSize: 10 }}>TACTICAL</span>
          </div>
          <div>
            <div className="crosshair" />
            <div className="tel--faint" style={{ lineHeight: 1.6 }}>
              TIERED API
              <br />
              BUSINESS SIM
            </div>
          </div>
        </div>

        <div className="hero__title" style={{ position: "relative" }} data-mark="RL/9000">
          <h1 className="display d-lg glow">
            RATE / LIMIT
            <br />
            <span style={{ color: "var(--hazard)" }}>CONTROL CONSOLE</span>
          </h1>
          <div className="hero__meta">
            <span className="tel">TBRLS ENFORCEMENT — LIVE</span>
            <span className="tel">ALGORITHMS: TOKEN BUCKET / SLIDING WINDOW</span>
            <span className="tel hazard">▲ ENFORCEMENT ACTIVE</span>
          </div>
        </div>

        <div className="hero__clock">
          <div>
            <div className="tel--data num" style={{ fontSize: 30 }}>
              {clock}
            </div>
            <div className="tel--faint">IST / GMT+05:30</div>
          </div>
        </div>
      </header>

      <Ticker />

      <nav className="nav">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`nav__btn ${tab === t.id ? "nav__btn--active" : ""}`}
          >
            {t.label}
          </button>
        ))}
      </nav>

      <div className="layout">
        <Rail users={users} clock={clock} />
        <main className="main-area" style={{ minWidth: 0, padding: 22 }}>
          <div className="boot" key={tab}>
            {tab === "overview" && <Overview />}
            {tab === "playground" && <Playground users={users} />}
            {tab === "operate" && <Operate />}
            {tab === "live" && <Live />}
          </div>
        </main>
      </div>

      <footer
        className="strip"
        style={{ borderTop: "1px solid var(--hairline-strong)", borderBottom: 0 }}
      >
        <div className="seg">
          <span className="barcode" />
          <span>UNIT / D-01</span>
        </div>
        <div className="seg">
          <span className="mark">ENFORCEMENT RED ▲ / ALLOW SYNC ●</span>
        </div>
      </footer>
    </div>
  );
}

export default App;