import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "./api.js";
import ControllerPanel from "./components/ControllerPanel.jsx";
import SummaryCards from "./components/SummaryCards.jsx";
import OnboardForm from "./components/OnboardForm.jsx";
import Filters from "./components/Filters.jsx";
import DeviceTable from "./components/DeviceTable.jsx";
import DetailsModal from "./components/DetailsModal.jsx";
import EditModal from "./components/EditModal.jsx";
import HistoryModal from "./components/HistoryModal.jsx";
import ConfirmModal from "./components/ConfirmModal.jsx";
import Toasts from "./components/Toasts.jsx";
import { ago } from "./utils.js";

const REFRESH_MS = 10000;
const DEFAULT_FILTERS = { q: "", health: "all", sync: "all" };

export default function App() {
  const [devices, setDevices] = useState([]);
  const [summary, setSummary] = useState(null);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [updatedAt, setUpdatedAt] = useState(null);
  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const [toasts, setToasts] = useState([]);
  const [busyId, setBusyId] = useState(null);
  const [checkingId, setCheckingId] = useState(null);
  const [monitor, setMonitor] = useState(null);
  const [controller, setController] = useState(null);
  const prevHealth = useRef(null);
  const [highlightId, setHighlightId] = useState(null);
  const [detailsId, setDetailsId] = useState(null);
  const [editing, setEditing] = useState(null);
  const [viewing, setViewing] = useState(null);
  const [confirming, setConfirming] = useState(null);

  const notify = useCallback((kind, text) => {
    const id = `${Date.now()}-${Math.random()}`;
    setToasts((t) => [...t.slice(-3), { id, kind, text }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 7000);
  }, []);
  const dismiss = (id) => setToasts((t) => t.filter((x) => x.id !== id));

  const refresh = useCallback(async () => {
    setRefreshing(true);
    try {
      const [list, sum, mon, ctl] = await Promise.all([
        api.listDevices(), api.summary(), api.monitor().catch(() => null), api.controller().catch(() => null),
      ]);
      // Tell the user when a device changes health between two refreshes.
      if (prevHealth.current) {
        for (const d of list) {
          const before = prevHealth.current[d.id];
          if (!before || before === d.health) continue;
          if (d.health === "offline") {
            notify("error", `${d.device_id} went offline after ${d.consecutive_failures} failed health checks`);
          } else if (d.health === "online" && before === "offline") {
            notify("success", `${d.device_id} is back online`);
          }
        }
      }
      prevHealth.current = Object.fromEntries(list.map((d) => [d.id, d.health]));
      setDevices(list);
      setSummary(sum);
      setMonitor(mon);
      setController(ctl);
      setLoadError("");
      setUpdatedAt(new Date());
    } catch (err) {
      setLoadError(err.message);
    } finally {
      setRefreshing(false);
      setLoaded(true);
    }
  }, [notify]);

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, REFRESH_MS);
    return () => clearInterval(timer);
  }, [refresh]);

  const visible = useMemo(() => {
    const q = filters.q.trim().toLowerCase();
    return devices.filter((d) => {
      if (q && ![d.name, d.device_id, d.ip_address, d.ssid, d.location].some((v) => (v || "").toLowerCase().includes(q))) return false;
      if (filters.health !== "all" && d.health !== filters.health) return false;
      if (filters.sync !== "all" && d.sync_status !== filters.sync) return false;
      return true;
    });
  }, [devices, filters]);

  function showDevice(id) {
    setFilters(DEFAULT_FILTERS);
    setHighlightId(id);
    setTimeout(() => setHighlightId(null), 3500);
  }

  async function syncNow(d) {
    setBusyId(d.id);
    try {
      const r = await api.sync(d.id);
      if (r.sync_status === "synced") notify("success", `${d.device_id} is in sync (version ${r.applied_version})`);
      else notify("warn", `${d.device_id} is still out of sync: ${r.last_sync_error || "unknown reason"}`);
      refresh();
    } catch (err) {
      notify("error", err.message);
    } finally {
      setBusyId(null);
    }
  }

  async function checkNow(d) {
    setCheckingId(d.id);
    try {
      const r = await api.check(d.id);
      if (r.health === "online") notify("success", `${d.device_id} answered the health check`);
      else if (r.health === "offline") notify("error", `${d.device_id} is offline (${r.consecutive_failures} failed checks in a row)`);
      else notify("warn", `${d.device_id} did not answer: ${r.consecutive_failures} failed check (offline after 2 in a row)`);
      refresh();
    } catch (err) {
      notify("error", err.message);
    } finally {
      setCheckingId(null);
    }
  }

  async function doDelete() {
    const d = confirming;
    setConfirming(null);
    try {
      await api.remove(d.id);
      notify("success", `Removed ${d.device_id}. You can onboard it again by IP.`);
      if (detailsId === d.id) setDetailsId(null);
      refresh();
    } catch (err) {
      notify("error", err.message);
    }
  }

  const detailsDevice = devices.find((d) => d.id === detailsId);

  return (
    <div className="app">
      <header>
        <h1>WLAN Controller</h1>
        <span className="sub">Auto-refreshes every {REFRESH_MS / 1000} seconds</span>
      </header>

      {loadError && (
        <div className="alert error">
          {loadError} <button onClick={refresh}>Try again</button>
        </div>
      )}

      <ControllerPanel info={controller} error={loadError} />
      <SummaryCards summary={summary} />
      <OnboardForm devices={devices} onDone={refresh} onShow={showDevice} notify={notify} />
      <Filters
        filters={filters}
        onChange={setFilters}
        onRefresh={refresh}
        refreshing={refreshing}
        updatedAt={updatedAt}
        shown={visible.length}
        total={devices.length}
      />
      <DeviceTable
        devices={visible}
        total={devices.length}
        loaded={loaded}
        highlightId={highlightId}
        busyId={busyId}
        checkingId={checkingId}
        onDetails={(d) => setDetailsId(d.id)}
        onEdit={setEditing}
        onSync={syncNow}
        onCheck={checkNow}
        onHistory={setViewing}
        onDelete={setConfirming}
      />

      {detailsDevice && (
        <DetailsModal
          device={detailsDevice}
          busy={busyId === detailsDevice.id}
          onClose={() => setDetailsId(null)}
          onEdit={(d) => { setDetailsId(null); setEditing(d); }}
          onSync={syncNow}
        />
      )}
      {editing && <EditModal device={editing} onClose={() => setEditing(null)} onSaved={refresh} notify={notify} />}
      {viewing && <HistoryModal device={viewing} onClose={() => setViewing(null)} />}
      {confirming && (
        <ConfirmModal
          title="Remove device?"
          confirmLabel="Remove"
          danger
          onConfirm={doDelete}
          onCancel={() => setConfirming(null)}
        >
          <p>
            Remove <strong>{confirming.device_id}</strong> ({confirming.ip_address}) from the controller?
          </p>
          <p className="sub">
            The device keeps running, but the controller forgets it and its status history. You can onboard it again
            by IP.
          </p>
        </ConfirmModal>
      )}
      <footer className="monitor-bar">
        {monitor && monitor.enabled
          ? `Health monitor: echo every ${monitor.interval_s} s, offline after ${monitor.offline_after_failures} failed checks. ` +
            (monitor.last_cycle_at ? `Last sweep ${ago(monitor.last_cycle_at)} (${monitor.last_cycle_ms} ms).` : "First sweep pending.")
          : "Health monitor is not running."}
      </footer>
      <Toasts toasts={toasts} onDismiss={dismiss} />
    </div>
  );
}
