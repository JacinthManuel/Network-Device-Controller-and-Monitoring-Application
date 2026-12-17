import { label } from "../utils.js";

const HEALTH = { online: "good", offline: "bad", unknown: "muted" };
const SYNC = { synced: "good", out_of_sync: "warn", device_unreachable: "bad" };

export function HealthBadge({ value }) {
  return <span className={`badge ${HEALTH[value] || "muted"}`}>{label(value)}</span>;
}

export function SyncBadge({ value, title }) {
  return (
    <span className={`badge ${SYNC[value] || "muted"}`} title={title}>
      {label(value)}
    </span>
  );
}
