import { useEffect, useState } from "react";
import Modal from "./Modal.jsx";
import { api } from "../api.js";
import { fmt, label } from "../utils.js";

const KIND = {
  online: "good", synced: "good", registered: "muted", config_changed: "muted",
  offline: "bad", sync_failed: "warn", version_reconciled: "muted",
};

export default function HistoryModal({ device, onClose }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.history(device.id).then(setRows).catch((e) => setError(e.message));
  }, [device.id]);

  return (
    <Modal title={`History: ${device.device_id}`} onClose={onClose} wide>
      {error && <div className="alert error">{error}</div>}
      {!rows && !error && <p className="sub">Loading...</p>}
      {rows && rows.length === 0 && <p>No events yet.</p>}
      {rows && rows.length > 0 && (
        <table className="history">
          <thead>
            <tr><th>Time</th><th>Event</th><th>Detail</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{fmt(r.recorded_at)}</td>
                <td><span className={`badge ${KIND[r.status] || "muted"}`}>{label(r.status)}</span></td>
                <td>{r.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Modal>
  );
}
