import { ago, fmt } from "../utils.js";

function uptime(seconds) {
  const d = Math.floor(seconds / 86400);
  const h = Math.floor((seconds % 86400) / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  if (d) return `${d}d ${h}h`;
  if (h) return `${h}h ${m}m`;
  if (m) return `${m}m ${seconds % 60}s`;
  return `${seconds}s`;
}

const kb = (bytes) => (bytes < 1024 ? `${bytes} B` : `${(bytes / 1024).toFixed(1)} KB`);

export default function ControllerPanel({ info, error }) {
  if (!info) {
    return (
      <div className="ctl-panel">
        <div className="ctl-head">
          <strong>Controller</strong>
          <span className={`badge ${error ? "bad" : "muted"}`}>{error ? "unreachable" : "loading"}</span>
        </div>
      </div>
    );
  }
  const monitorOk = info.monitor_enabled && info.monitor_running;
  return (
    <div className="ctl-panel">
      <div className="ctl-head">
        <strong>{info.name}</strong>
        <span className="badge good">online</span>
        <span className="sub">
          v{info.version} | {info.address || "address n/a"}:{info.api_port} | up {uptime(info.uptime_seconds)}
        </span>
      </div>
      <div className="ctl-grid">
        <div>
          <div className="ctl-label">Devices managed</div>
          <div className="ctl-value">{info.devices_managed}</div>
        </div>
        <div>
          <div className="ctl-label">Health monitor</div>
          <div className="ctl-value">
            <span className={`badge ${monitorOk ? "good" : "bad"}`}>{monitorOk ? "running" : "stopped"}</span>
          </div>
          <div className="sub">
            echo every {info.echo_interval_s} s, timeout {info.echo_timeout_s} s, offline after{" "}
            {info.offline_after_failures} failures
          </div>
        </div>
        <div>
          <div className="ctl-label">Last sweep</div>
          <div className="ctl-value">{info.last_cycle_at ? ago(info.last_cycle_at) : "pending"}</div>
          <div className="sub">
            {info.monitor_cycles} sweeps{info.last_cycle_ms != null ? `, last took ${info.last_cycle_ms} ms` : ""}
          </div>
        </div>
        <div>
          <div className="ctl-label">Database (SQLite)</div>
          <div className="ctl-value">{kb(info.database_size_bytes)}</div>
          <div className="sub" title={info.database_path}>{info.database_path}</div>
        </div>
        <div>
          <div className="ctl-label">Started</div>
          <div className="ctl-value small">{fmt(info.started_at)}</div>
        </div>
      </div>
    </div>
  );
}
