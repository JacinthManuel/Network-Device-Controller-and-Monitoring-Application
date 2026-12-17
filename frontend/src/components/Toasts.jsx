export default function Toasts({ toasts, onDismiss }) {
  return (
    <div className="toasts" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className={`toast ${t.kind}`}>
          <span>{t.text}</span>
          <button className="link" onClick={() => onDismiss(t.id)} aria-label="Dismiss">
            x
          </button>
        </div>
      ))}
    </div>
  );
}
