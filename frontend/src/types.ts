export interface CustomerStats {
  client_key: string;
  current_tokens: number | null;
  requests_1h: number;
  denies_1h: number;
  requests_24h: number;
  denies_24h: number;
  avg_latency_ms_1h: number | null;
  avg_latency_ms_24h: number | null;
}

export interface Customer {
  user_id: string;
  client_key: string;
  algorithm: string;
  budget: Record<string, number>;
  personality: string;
  stats: CustomerStats;
}

export interface EventRecord {
  ts: string;
  client_key: string;
  algorithm: string;
  decision: "ALLOW" | "DENY";
  latency_ms: number;
}

export interface HistoryPoint {
  hour: string;
  allow: number;
  deny: number;
}

export interface PlayResult {
  status: number;
  decision: string;
  body: Record<string, unknown>;
  headers: Record<string, string>;
  latency_ms: number;
}
