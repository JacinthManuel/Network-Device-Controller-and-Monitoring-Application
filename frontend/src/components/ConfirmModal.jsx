import Modal from "./Modal.jsx";

export default function ConfirmModal({ title, children, confirmLabel, danger, onConfirm, onCancel }) {
  return (
    <Modal title={title} onClose={onCancel}>
      <div className="confirm-body">{children}</div>
      <div className="actions">
        <button onClick={onCancel}>Cancel</button>
        <button className={danger ? "primary danger-fill" : "primary"} onClick={onConfirm} autoFocus>
          {confirmLabel}
        </button>
      </div>
    </Modal>
  );
}
