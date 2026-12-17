export default function SummaryCards({ summary }) {
  if (!summary) return <div className="cards skeleton" />;
  const cards = [
    ["Total devices", summary.total, ""],
    ["Online", summary.online, "good"],
    ["Offline", summary.offline, "bad"],
    ["Unknown", summary.unknown, "muted"],
    ["Out of sync", summary.out_of_sync, "warn"],
    ["Unreachable", summary.device_unreachable, "bad"],
  ];
  return (
    <div className="cards">
      {cards.map(([name, value, kind]) => (
        <div key={name} className={`card ${kind}`}>
          <div className="card-value">{value}</div>
          <div className="card-label">{name}</div>
        </div>
      ))}
    </div>
  );
}
