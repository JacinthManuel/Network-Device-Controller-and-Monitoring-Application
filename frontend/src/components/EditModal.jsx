import { useState } from "react";
import Modal from "./Modal.jsx";
import { api } from "../api.js";
import { DEVICE_TYPES, MAC, label } from "../utils.js";

const KEYS = ["name", "mac_address", "ssid", "vlan_id", "location", "device_type"];

function validate(f) {
  const e = {};
  if (f.name.trim().length > 64) e.name = "At most 64 characters";
  if (f.mac_address.trim() && !MAC.test(f.mac_address.trim())) e.mac_address = "Use the format AA:BB:CC:DD:EE:FF";
  if (f.ssid.trim().length > 32) e.ssid = "At most 32 characters";
  if (String(f.vlan_id).trim() !== "") {
    const n = Number(f.vlan_id);
    if (!Number.isInteger(n) || n < 1 || n > 4094) e.vlan_id = "Enter a whole number from 1 to 4094";
  }
  if (f.location.trim().length > 128) e.location = "At most 128 characters";
  return e;
}

export default function EditModal({ device, onClose, onSaved, notify }) {
  const [form, setForm] = useState(
    Object.fromEntries(KEYS.map((k) => [k, device[k] === null || device[k] === undefined ? "" : String(device[k])]))
  );
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function save(e) {
    e.preventDefault();
    const found = validate(form);
    setErrors(found);
    setServerError("");
    if (Object.keys(found).length) return;

    const fields = {};
    for (const k of KEYS) {
      const value = String(form[k]).trim();
      const current = device[k] === null || device[k] === undefined ? "" : String(device[k]);
      if (value === current) continue;
      fields[k] = value === "" ? null : k === "vlan_id" ? Number(value) : value; // empty clears the field
    }
    if (Object.keys(fields).length === 0) return onClose();

    setBusy(true);
    try {
      const result = await api.updateConfig(device.id, fields);
      if (result.sync_status === "synced") {
        notify("success", `Configuration pushed to ${device.device_id} (version ${result.applied_version})`);
      } else {
        notify("warn", `Saved for ${device.device_id}, but delivery failed: ${result.last_sync_error || "device unreachable"}. It stays out of sync until it can be reached.`);
      }
      onSaved();
      onClose();
    } catch (err) {
      setServerError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const field = (k, text, input) => (
    <label className={errors[k] ? "has-error" : ""}>
      {text}
      {input}
      {errors[k] && <span className="field-error">{errors[k]}</span>}
    </label>
  );

  return (
    <Modal title={`Edit ${device.device_id}`} onClose={onClose}>
      <form onSubmit={save} className="form" noValidate>
        <label>
          Management IP
          <input value={device.ip_address} disabled />
          <small>Set at onboarding and cannot be changed. To use a new IP, remove the device and onboard it again.</small>
        </label>
        {field("name", "Name", <input value={form.name} onChange={set("name")} maxLength={64} />)}
        {field("mac_address", "MAC address", <input value={form.mac_address} onChange={set("mac_address")} placeholder="AA:BB:CC:DD:EE:FF" />)}
        {field("ssid", "SSID", <input value={form.ssid} onChange={set("ssid")} maxLength={32} />)}
        {field("vlan_id", "VLAN ID (1-4094)", <input type="number" value={form.vlan_id} onChange={set("vlan_id")} />)}
        {field("location", "Location", <input value={form.location} onChange={set("location")} maxLength={128} />)}
        {field("device_type", "Device type",
          <select value={form.device_type} onChange={set("device_type")}>
            <option value="">(not set)</option>
            {DEVICE_TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}
          </select>
        )}
        <small>Empty a field to clear it. Changes are pushed to the device immediately.</small>
        {serverError && <div className="alert error">{serverError}</div>}
        <div className="actions">
          <button type="button" onClick={onClose}>Cancel</button>
          <button className="primary" disabled={busy}>{busy ? "Saving and pushing..." : "Save and push"}</button>
        </div>
      </form>
    </Modal>
  );
}
