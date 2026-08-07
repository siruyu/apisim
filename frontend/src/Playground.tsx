import { useState } from "react";
import { play } from "./api";
import type { Customer, PlayResult } from "./types";

interface Props {
  users: Customer[];
}

type Endpoint = "chat" | "upload" | "export";

const ENDPOINTS: { id: Endpoint; cost: string; label: string }[] = [
  { id: "chat", cost: "COST 1", label: "CHAT" },
  { id: "upload", cost: "COST = MB", label: "UPLOAD" },
  { id: "export", cost: "COST 5", label: "EXPORT" },
];

function HeaderCells({ result }: { result: PlayResult | null }) {
  const cells: [string, string | undefined][] = [
    ["X-RATELIMIT-LIMIT", result?.headers["x-ratelimit-limit"]],
    ["X-RATELIMIT-REM", result?.headers["x-ratelimit-remaining"]],
    ["X-RATELIMIT-RESET", result?.headers["x-ratelimit-reset"]],
    ["RETRY-AFTER", result?.headers["retry-after"]],
  ];
  return (
    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", marginTop: 16 }}>
      {cells.map(([l, v]) => (
        <div key={l} style={{ border: "1px solid var(--hairline)", padding: "8px 10px", margin: 0 }}>
          <div className="tel--faint">{l}</div>
          <div className="num tel--data" style={{ color: "var(--sync)" }}>{v ?? "—"}</div>
        </div>
      ))}
    </div>
  );
}

export function Playground({ users }: Props) {
  const [endpoint, setEndpoint] = useState<Endpoint>("chat");
  const [userId, setUserId] = useState<string>(users[0]?.user_id ?? "");
  const [message, setMessage] = useState("hello from console");
  const [sizeMb, setSizeMb] = useState(20);
  const [format, setFormat] = useState("csv");
  const [result, setResult] = useState<PlayResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const isAllowed = result?.status === 200;
  const isDenied = result?.status === 429;

  const fire = async () => {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const payload: Record<string, unknown> =
        endpoint === "chat"
          ? { user_id: userId, message }
          : endpoint === "upload"
            ? { user_id: userId, filename: "console.bin", size_mb: sizeMb }
            : { user_id: userId, format };
      setResult(await play(endpoint, payload));
    } catch (e) {
      setError(e instanceof Error ? e.message : "request failed");
    } finally {
      setBusy(false);
    }
  };

  const cost = ENDPOINTS.find((e) => e.id === endpoint)?.cost ?? "";

  return (
    <div className="col gap-2">
      <div className="between">
        <span className="tel">{"[ "}REQUEST CONSOLE / TRANSMIT {cost}{" ]"}</span>
        <span className="tel--faint">POST /V1/{endpoint}</span>
      </div>

      {/* endpoint tabs */}
      <div className="nav">
        {ENDPOINTS.map((ep) => (
          <button
            key={ep.id}
            onClick={() => setEndpoint(ep.id)}
            className={`nav__btn ${endpoint === ep.id ? "nav__btn--active" : ""}`}
          >
            {ep.label}
          </button>
        ))}
      </div>

      <section className="frame">
        <header className="h">
          <span className="crosshair">COMPOSE TRANSMISSION</span>
          <span className="hazard">COST {cost}</span>
        </header>
        <div className="bd" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
          <div>
            <label className="field-label">USER / UNIT</label>
            <select value={userId} onChange={(e) => setUserId(e.target.value)} className="field">
              {users.map((u) => (
                <option key={u.user_id} value={u.user_id}>
                  {u.user_id} // {u.client_key}
                </option>
              ))}
            </select>
          </div>

          {endpoint === "chat" && (
            <div>
              <label className="field-label">MESSAGE (COST 1)</label>
              <input value={message} onChange={(e) => setMessage(e.target.value)} className="field" />
            </div>
          )}
          {endpoint === "upload" && (
            <div>
              <label className="field-label">SIZE_MB {sizeMb} — WEIGHTED</label>
              <input type="range" min={1} max={200} value={sizeMb}
                onChange={(e) => setSizeMb(Number(e.target.value))} className="field" />
            </div>
          )}
          {endpoint === "export" && (
            <div>
              <label className="field-label">FORMAT (COST 5)</label>
              <select value={format} onChange={(e) => setFormat(e.target.value)} className="field">
                <option value="csv">csv</option>
                <option value="json">json</option>
                <option value="pdf">pdf</option>
              </select>
            </div>
          )}
        </div>
        <div className="between" style={{ padding: "12px 14px", borderTop: "1px solid var(--hairline)" }}>
          <span className="tel--faint">POST → TBRLS /api/v1/check</span>
          <button onClick={fire} disabled={busy} className="btn btn--solid">
            {busy ? "TRANSMITTING…" : ">>> SEND"}
          </button>
        </div>
      </section>

      {error && (
        <div className="frame" style={{ borderColor: "var(--hazard)", padding: 12 }}>
          <span className="hazard">⚠ {error}</span>
        </div>
      )}

      {result && (
        <section className={`frame ${isAllowed ? "flash-ok" : isDenied ? "flash-no" : ""}`}>
          <header
            className="h"
            style={{
              borderLeft: `6px solid ${isAllowed ? "var(--sync)" : isDenied ? "var(--hazard)" : "var(--faint)"}`,
              background: isAllowed ? "rgba(74,246,38,0.06)" : isDenied ? "rgba(230,25,25,0.07)" : undefined,
            }}
          >
            <span className="row gap-1">
              <span className={`led ${isAllowed ? "led--ok" : isDenied ? "led--deny" : "led--idle"}`} />
              <span className={isAllowed ? "ok" : "hazard"} style={{ fontSize: 14, letterSpacing: "0.14em" }}>
                {result.decision}
              </span>
            </span>
            <span className="num">HTTP {result.status}</span>
            <span className="num">{result.latency_ms.toFixed(1)} MS</span>
          </header>
          <div className="bd" style={{ background: "var(--crt)" }}>
            <div className="tel--faint mb-1">RESPONSE BODY</div>
            <pre className="readout" style={{ maxHeight: 300 }}>{JSON.stringify(result.body, null, 2)}</pre>
            <HeaderCells result={result} />
          </div>
        </section>
      )}
    </div>
  );
}

export default Playground;