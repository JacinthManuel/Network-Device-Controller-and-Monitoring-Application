// All communication with the controller goes through this file (REST only).
const BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

export class ApiError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function describe(detail) {
  if (Array.isArray(detail)) return detail.map((d) => `${d.field}: ${d.message}`).join("; ");
  return detail ? String(detail) : "Request failed";
}

async function request(path, options = {}) {
  let res;
  try {
    res = await fetch(BASE + path, { headers: { "Content-Type": "application/json" }, ...options });
  } catch {
    throw new ApiError(0, "network", "Cannot reach the controller API. Is it running?");
  }
  if (res.status === 204) return null;
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, body?.error || "error", describe(body?.detail));
  return body;
}

const json = (method, body) => ({ method, body: JSON.stringify(body) });

export const api = {
  listDevices: () => request("/api/devices"),
  summary: () => request("/api/summary"),
  onboard: (ip_address) => request("/api/devices", json("POST", { ip_address })),
  config: (id) => request(`/api/devices/${id}/config`),
  updateConfig: (id, fields) => request(`/api/devices/${id}/config`, json("PUT", fields)),
  sync: (id) => request(`/api/devices/${id}/sync`, { method: "POST" }),
  check: (id) => request(`/api/devices/${id}/health-check`, { method: "POST" }),
  controller: () => request("/api/controller"),
  monitor: () => request("/api/monitor"),
  history: (id) => request(`/api/devices/${id}/history?limit=50`),
  remove: (id) => request(`/api/devices/${id}`, { method: "DELETE" }),
};
