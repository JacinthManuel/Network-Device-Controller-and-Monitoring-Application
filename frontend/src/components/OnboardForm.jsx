import { useState } from "react";
import { api } from "../api.js";
import { IPV4 } from "../utils.js";

// Both 409 messages contain "...registered with IP [address] x.x.x.x", so the owner can be found.
const IP_IN_MESSAGE = /IP(?: address)? (\d{1,3}(?:\.\d{1,3}){3})/;

function explain(err, value, devices) {
  if (err.status === 409) {
    const m = err.message.match(IP_IN_MESSAGE);
    const existing =
      devices.find((d) => d.ip_address === value) ||
      (m && devices.find((d) => d.ip_address === m[1]));
    return {
      kind: "warn",
      title: "Already registered",
      text: existing
        ? `${existing.device_id} is already onboarded with IP ${existing.ip_address}. A device can only be registered once.`
        : err.message,
      action: existing ? { label: "Show device", id: existing.id } : null,
    };
  }
  if (err.status === 502) return { kind: "error", title: "Device unreachable", text: err.message };
  if (err.status === 504) return { kind: "error", title: "Device did not respond", text: err.message };
  if (err.status === 0) return { kind: "error", title: "Controller unreachable", text: err.message };
  return { kind: "error", title: "Onboarding failed", text: err.message };
}

export default function OnboardForm({ devices, onDone, onShow, notify }) {
  const [ip, setIp] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(null);

  async function submit(e) {
    e.preventDefault();
    const value = ip.trim();
    if (!IPV4.test(value)) {
      setProblem({ kind: "error", title: "Invalid IP address", text: "Enter an IPv4 address, for example 172.28.0.11." });
      return;
    }
    setBusy(true);
    setProblem(null);
    try {
      const d = await api.onboard(value);
      notify("success", `Onboarded ${d.device_id} (${d.ip_address}) as ${d.health}`);
      setIp("");
      onDone();
    } catch (err) {
      setProblem(explain(err, value, devices));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="onboard-wrap">
      <form className="onboard" onSubmit={submit}>
        <input
          value={ip}
          onChange={(e) => {
            setIp(e.target.value);
            if (problem) setProblem(null);
          }}
          placeholder="Device IP, e.g. 172.28.0.11"
          aria-label="Device IP address"
          disabled={busy}
        />
        <button className="primary" disabled={busy || !ip.trim()}>
          {busy ? "Connecting over gRPC..." : "Onboard device"}
        </button>
      </form>
      {problem && (
        <div className={`inline-msg ${problem.kind}`} role="alert">
          <div>
            <strong>{problem.title}</strong>
            <div>{problem.text}</div>
          </div>
          {problem.action && (
            <button
              onClick={() => {
                onShow(problem.action.id);
                setProblem(null);
              }}
            >
              {problem.action.label}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
