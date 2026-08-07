import { useEffect, useState } from "react";
import { getUsers, adminCall } from "./api";
import { useAdminKey } from "./adminKey";
import type { Customer } from "./types";

export function Operate() {
  const { adminKey, setAdminKey } = useAdminKey();
  const [showKeyModal, setShowKeyModal] = useState(!adminKey);
  const [keyInput, setKeyInput] = useState(adminKey);
  const [keyError, setKeyError] = useState<string | null>(null);

  const [users, setUsers] = useState<Customer[]>([]);
  const [reload, setReload] = useState(0);
  const [selected, setSelected] = useState<string>("");
  const [rate, setRate] = useState("10");
  const [burst, setBurst] = useState("20");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [tenant, setTenant] = useState({
    user_id: "",
    algorithm: "token_bucket",
    rate: "10",
    burst: "20",
  });
  const [rotatedKey, setRotatedKey] = useState<string | null>(null);

  const loadUsers = () => getUsers().then(setUsers).catch(() => undefined);

  useEffect(() => {
    void loadUsers();
  }, [reload, adminKey]);

  const rememberKey = () => {
    if (!keyInput) {
      setKeyError("ADMIN KEY REQUIRED");
      return;
    }
    setAdminKey(keyInput);
    setKeyInput("");
    setKeyError(null);
    setShowKeyModal(false);
    setReload((n) => n + 1);
  };

  const api = async (method: string, path: string, body?: Record<string, unknown>) => {
    setError(null);
    setMessage(null);
    const res = await adminCall(method, path, body, adminKey);
    if (res.status >= 400) {
      const detail = (res.body as { detail?: string })?.detail ?? res.status;
      setError(
        detail === "invalid or missing admin key" ? "ADMIN KEY REJECTED — CHECK INPUT" : `REQUEST FAILED (${res.status})`,
      );
      return null;
    }
    setMessage("OPERATION ACKNOWLEDGED");
    return res.body;
  };

  const bump = async () => {
    const cust = users.find((u) => u.user_id === selected);
    if (!cust) return;
    await api("PATCH", `/v1/admin/clients/${cust.client_key}`, {
      rate: Number(rate),
      burst: Number(burst),
    });
    setReload((n) => n + 1);
  };

  const refill = async (clientKey: string) => {
    await api("POST", `/v1/admin/clients/${clientKey}/bucket/refill`);
    setReload((n) => n + 1);
  };

  const reset = async (clientKey: string) => {
    await api("POST", `/v1/admin/clients/${clientKey}/bucket/reset`);
    setReload((n) => n + 1);
  };

  const addTenant = async () => {
    if (!tenant.user_id) {
      setError("USER_ID REQUIRED");
      return;
    }
    await api("POST", "/v1/admin/clients", {
      user_id: tenant.user_id,
      algorithm: tenant.algorithm,
      rate: Number(tenant.rate),
      burst: Number(tenant.burst),
    });
    setTenant((t) => ({ ...t, user_id: "" }));
    setReload((n) => n + 1);
  };

  const rotate = async () => {
    const res = await api("POST", "/v1/admin/keys/rotate");
    const key = (res as { key?: string })?.key;
    if (key) {
      setRotatedKey(key);
      setAdminKey(key);
    }
  };

  return (
    <div className="col gap-2">
      <div className="between">
        <span className="tel">{"[ "}OPS PANEL — ADMIN CLEARANCE{" ]"}</span>
        <button onClick={() => setShowKeyModal(true)} className="btn btn--red">
          {adminKey ? "◈ CHANGE KEY" : "◈ SET KEY"}
        </button>
      </div>

      {showKeyModal && (
        <div className="modal">
          <section className="modal__panel">
            <header className="h h--red">
              <span className="crosshair">ADMIN CREDENTIALS</span>
              <span className="tel--faint">X-ADMIN-KEY</span>
            </header>
            <div className="bd">
              <p className="tel--faint mb-1">
                REQUIRED FOR TIER BUMPS / BUCKET OPS / NEW TENANT / KEY ROTATION. SESSION-ONLY.
              </p>
              <input type="password" value={keyInput}
                onChange={(e) => setKeyInput(e.target.value)} placeholder="X-ADMIN-KEY" className="field" />
              {keyError && <p className="hazard mt-1">{keyError}</p>}
              <div className="row gap-1 mt-2" style={{ justifyContent: "flex-end" }}>
                <button onClick={() => setShowKeyModal(false)} className="btn">CANCEL</button>
                <button onClick={rememberKey} className="btn btn--solid">AUTH</button>
              </div>
            </div>
          </section>
        </div>
      )}

      {error && (
        <div className="frame" style={{ borderColor: "var(--hazard)", padding: 12 }}>
          <span className="hazard">⚠ {error}</span>
        </div>
      )}
      {message && (
        <div className="frame" style={{ borderColor: "var(--sync)", padding: 12 }}>
          <span className="ok">✓ {message}</span>
        </div>
      )}
      {rotatedKey && (
        <section className="frame" style={{ borderColor: "var(--hazard)" }}>
          <header className="h h--red">
            <span className="hazard">▲ NEW KEY — RECORD IMMEDIATELY (SHOWN ONCE)</span>
          </header>
          <div className="bd"><code className="readout">{rotatedKey}</code></div>
        </section>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        {/* tier bump */}
        <section className="frame">
          <header className="h"><span className="crosshair">LIVE TIER BUMP</span></header>
          <div className="bd">
            <label className="field-label">TARGET UNIT</label>
            <select
              value={selected}
              onChange={(e) => {
                setSelected(e.target.value);
                const cust = users.find((u) => u.user_id === e.target.value);
                if (cust?.algorithm === "token_bucket" && cust.budget) {
                  setRate(String(cust.budget.rate ?? ""));
                  setBurst(String(cust.budget.burst ?? ""));
                }
              }}
              className="field"
            >
              <option value="">— SELECT —</option>
              {users.map((u) => (
                <option key={u.user_id} value={u.user_id}>{u.user_id} // {u.algorithm}</option>
              ))}
            </select>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginTop: 12 }}>
              <div>
                <label className="field-label">RATE</label>
                <input value={rate} onChange={(e) => setRate(e.target.value)} className="field" />
              </div>
              <div>
                <label className="field-label">BURST</label>
                <input value={burst} onChange={(e) => setBurst(e.target.value)} className="field" />
              </div>
            </div>
            <button onClick={bump} className="btn btn--solid" style={{ width: "100%", marginTop: 14 }}>
              APPLY PATCH // NO RESTART
            </button>
          </div>
        </section>

        {/* bucket ops */}
        <section className="frame">
          <header className="h"><span className="crosshair">BUCKET OPS</span></header>
          <div style={{ padding: 0 }}>
            {users.map((u) => (
              <div key={u.user_id} className="between" style={{ padding: "10px 14px", borderBottom: "1px solid var(--hairline)" }}>
                <span className="num">{u.user_id}</span>
                <span className="row gap-1">
                  <button onClick={() => refill(u.client_key)} className="btn">REFILL</button>
                  <button onClick={() => reset(u.client_key)} className="btn">RESET</button>
                </span>
              </div>
            ))}
          </div>
        </section>

        {/* new tenant */}
        <section className="frame">
          <header className="h"><span className="crosshair">NEW TENANT // ON THE FLY</span></header>
          <div className="bd">
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
              <div>
                <label className="field-label">USER_ID</label>
                <input value={tenant.user_id} onChange={(e) => setTenant((t) => ({ ...t, user_id: e.target.value }))} className="field" />
              </div>
              <div>
                <label className="field-label">ALGORITHM</label>
                <select value={tenant.algorithm} onChange={(e) => setTenant((t) => ({ ...t, algorithm: e.target.value }))} className="field">
                  <option value="token_bucket">token_bucket</option>
                  <option value="sliding_window">sliding_window</option>
                </select>
              </div>
              <div>
                <label className="field-label">RATE</label>
                <input value={tenant.rate} onChange={(e) => setTenant((t) => ({ ...t, rate: e.target.value }))} className="field" />
              </div>
              <div>
                <label className="field-label">BURST</label>
                <input value={tenant.burst} onChange={(e) => setTenant((t) => ({ ...t, burst: e.target.value }))} className="field" />
              </div>
            </div>
            <button onClick={addTenant} className="btn" style={{ width: "100%", marginTop: 14 }}>
              {String.fromCharCode(62, 62, 62)} PROVISION TENANT
            </button>
          </div>
        </section>

        {/* key rotation */}
        <section className="frame" style={{ borderColor: "var(--hazard)" }}>
          <header className="h h--red"><span className="crosshair">ADMIN KEY ROTATION</span></header>
          <div className="bd">
            <p className="tel--faint mb-1">REVOKES OLD KEY INSTANTLY. NEW KEY RETURNED EXACTLY ONCE.</p>
            <div className="stripes mb-1" />
            <button onClick={rotate} className="btn btn--red" style={{ width: "100%" }}>▲ ROTATE KEY</button>
          </div>
        </section>
      </div>
    </div>
  );
}

export default Operate;