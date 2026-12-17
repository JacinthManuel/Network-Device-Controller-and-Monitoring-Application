import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api.js";
import SummaryCards from "./components/SummaryCards.jsx";
import OnboardForm from "./components/OnboardForm.jsx";
import Filters from "./components/Filters.jsx";
import DeviceTable from "./components/DeviceTable.jsx";
import DetailsModal from "./components/DetailsModal.jsx";
import EditModal from "./components/EditModal.jsx";
import HistoryModal from "./components/HistoryModal.jsx";
import ConfirmModal from "./components/ConfirmModal.jsx";
import Toasts from "./components/Toasts.jsx";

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
      const [list, sum] = await Promise.all([api.listDevices(), api.summary()]);
      setDevices(list);
      setSummary(sum);
      setLoadError("");
      setUpdatedAt(new Date());
    } catch (err) {
      setLoadError(err.message);
    } finally {
      setRefreshing(false);
      setLoaded(true);
    }
  }, []);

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
        onDetails={(d) => setDetailsId(d.id)}
        onEdit={setEditing}
        onSync={syncNow}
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
      <Toasts toasts={toasts} onDismiss={dismiss} />
    </div>
  );
}
