import { useEffect } from "react";
import { HealthBadge, SyncBadge } from "./Badges.jsx";
import { ago, fmt, show } from "../utils.js";

export default function DeviceTable({
  devices, total, loaded, highlightId, busyId, checkingId,
  onDetails, onEdit, onSync, onCheck, onHistory, onDelete,
}) {
  useEffect(() => {
    if (highlightId) {
      document.getElementById(`row-${highlightId}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [highlightId]);

  if (!loaded) return <p className="empty">Loading devices...</p>;
  if (total === 0) return <p className="empty">No devices yet. Enter an IP address above to onboard one.</p>;
  if (devices.length === 0) return <p className="empty">No devices match the current search and filters.</p>;

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Device</th>
            <th>IP</th>
            <th>Health</th>
            <th>Sync</th>
            <th>SSID</th>
            <th>VLAN</th>
            <th title="applied / desired">Version</th>
            <th>Last seen</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {devices.map((d) => (
            <tr
              key={d.id}
              id={`row-${d.id}`}
              className={[d.id === highlightId ? "flash" : "", d.health === "offline" ? "offline" : ""].join(" ")}
            >
              <td>
                <button className="name-link" onClick={() => onDetails(d)}>
                  {d.name || d.device_id}
                </button>
                {d.name && d.name !== d.device_id && <div className="sub">{d.device_id}</div>}
              </td>
              <td>{d.ip_address}</td>
              <td>
                <HealthBadge value={d.health} />
                {d.consecutive_failures > 0 && (
                  <div className="sub warn">
                    {d.consecutive_failures} failed check{d.consecutive_failures > 1 ? "s" : ""}
                  </div>
                )}
              </td>
              <td>
                <SyncBadge value={d.sync_status} title={d.last_sync_error || ""} />
                {d.last_sync_error && <div className="sub err">{d.last_sync_error}</div>}
              </td>
              <td>{show(d.ssid)}</td>
              <td>{show(d.vlan_id)}</td>
              <td title="applied / desired">
                {d.applied_version} / {d.desired_version}
              </td>
              <td title={fmt(d.last_seen_at)}>{ago(d.last_seen_at)}</td>
              <td>
                <div className="btns">
                  <button onClick={() => onEdit(d)}>Edit</button>
                  <button disabled={checkingId === d.id} onClick={() => onCheck(d)}>
                    {checkingId === d.id ? "Checking..." : "Check now"}
                  </button>
                  {d.sync_status !== "synced" && (
                    <button className="accent" disabled={busyId === d.id} onClick={() => onSync(d)}>
                      {busyId === d.id ? "Syncing..." : "Sync now"}
                    </button>
                  )}
                  <button onClick={() => onHistory(d)}>History</button>
                  <button className="danger" onClick={() => onDelete(d)}>
                    Delete
                  </button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
