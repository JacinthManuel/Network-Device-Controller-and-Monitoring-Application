export default function Filters({ filters, onChange, onRefresh, refreshing, updatedAt, shown, total }) {
  const set = (k) => (e) => onChange({ ...filters, [k]: e.target.value });
  return (
    <div className="filters">
      <input
        className="search"
        value={filters.q}
        onChange={set("q")}
        placeholder="Search name, ID, IP, SSID or location"
        aria-label="Search devices"
      />
      <select value={filters.health} onChange={set("health")} aria-label="Filter by health">
        <option value="all">All health</option>
        <option value="online">Online</option>
        <option value="offline">Offline</option>
        <option value="unknown">Unknown</option>
      </select>
      <select value={filters.sync} onChange={set("sync")} aria-label="Filter by sync status">
        <option value="all">All sync states</option>
        <option value="synced">Synced</option>
        <option value="out_of_sync">Out of sync</option>
        <option value="device_unreachable">Device unreachable</option>
      </select>
      <button onClick={onRefresh} disabled={refreshing}>
        {refreshing ? "Refreshing..." : "Refresh"}
      </button>
      <span className="sub meta">
        Showing {shown} of {total}
        {updatedAt ? ` | updated ${updatedAt.toLocaleTimeString()}` : ""}
      </span>
    </div>
  );
}
