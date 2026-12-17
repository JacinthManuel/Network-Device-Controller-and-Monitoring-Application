import { useEffect, useState } from "react";
import Modal from "./Modal.jsx";
import { HealthBadge, SyncBadge } from "./Badges.jsx";
import { api } from "../api.js";
import { ago, fmt, label, show } from "../utils.js";

const FIELDS = [
  ["name", "Name"],
  ["mac_address", "MAC address"],
  ["ssid", "SSID"],
  ["vlan_id", "VLAN ID"],
  ["location", "Location"],
  ["device_type", "Device type"],
];

export default function DetailsModal({ device, busy, onClose, onEdit, onSync }) {
  const [cfg, setCfg] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setCfg(null);
    setError("");
    api.config(device.id).then(setCfg).catch((e) => setError(e.message));
  }, [device.id, device.desired_version, device.applied_version, device.sync_status]);

  const live = cfg?.live;

  return (
    <Modal title={device.name || device.device_id} onClose={onClose} wide>
      <div className="detail-grid">
        <section>
          <h3>Identity</h3>
          <dl className="kv">
            <dt>Device ID</dt><dd>{device.device_id}</dd>
            <dt>Management IP</dt><dd>{device.ip_address}</dd>
            <dt>Model</dt><dd>{show(device.model)}</dd>
            <dt>Firmware</dt><dd>{show(device.firmware_version)}</dd>
            <dt>Hostname</dt><dd>{show(device.hostname)}</dd>
            <dt>Registered</dt><dd>{fmt(device.created_at)}</dd>
          </dl>
        </section>
        <section>
          <h3>Status</h3>
          <dl className="kv">
            <dt>Health</dt><dd><HealthBadge value={device.health} /></dd>
            <dt>Sync</dt><dd><SyncBadge value={device.sync_status} /></dd>
            <dt>Last seen</dt><dd title={fmt(device.last_seen_at)}>{ago(device.last_seen_at)}</dd>
            <dt>Failed checks</dt><dd>{device.consecutive_failures}</dd>
            <dt>Version</dt><dd>applied {device.applied_version} / desired {device.desired_version}</dd>
            {device.last_sync_error && (<><dt>Last error</dt><dd className="err">{device.last_sync_error}</dd></>)}
          </dl>
        </section>
      </div>

      <h3>Configuration: desired vs on the device</h3>
      {error && <div className="alert error">{error}</div>}
      {!cfg && !error && <p className="sub">Reading the device...</p>}
      {cfg && !live && (
        <div className="alert warn">
          The device did not answer, so only the controller copy is shown. Differences are checked once it responds.
        </div>
      )}
      {cfg && (
        <table className="compare">
          <thead>
            <tr>
              <th>Field</th>
              <th>Desired (controller)</th>
              <th>Applied (device)</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {FIELDS.map(([key, name]) => {
              const desired = show(cfg[key]);
              const applied = live ? show(live[key]) : "n/a";
              const differs = live && desired !== applied;
              return (
                <tr key={key} className={differs ? "diff" : ""}>
                  <td>{name}</td>
                  <td>{key === "device_type" && cfg[key] ? label(cfg[key]) : desired}</td>
                  <td>{key === "device_type" && live?.[key] ? label(live[key]) : applied}</td>
                  <td>{live ? (differs ? "differs" : "match") : ""}</td>
                </tr>
              );
            })}
            <tr>
              <td>Version</td>
              <td>{cfg.desired_version}</td>
              <td>{live ? live.version : "n/a"}</td>
              <td></td>
            </tr>
          </tbody>
        </table>
      )}
      {live?.updated_at && <p className="sub">Device applied this configuration at {fmt(live.updated_at)}.</p>}

      <div className="actions">
        {device.sync_status !== "synced" && (
          <button className="accent" disabled={busy} onClick={() => onSync(device)}>
            {busy ? "Syncing..." : "Sync now"}
          </button>
        )}
        <button className="primary" onClick={() => onEdit(device)}>Edit configuration</button>
      </div>
    </Modal>
  );
}
