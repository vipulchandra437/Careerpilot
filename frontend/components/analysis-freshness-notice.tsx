type Props = {
  title?: string;
  message: string;
  actionLabel?: string;
  onAction?: () => void;
  busy?: boolean;
};

export function AnalysisFreshnessNotice({ title = "Analysis may be outdated", message, actionLabel, onAction, busy }: Props) {
  return (
    <div className="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900" role="status" aria-live="polite">
      <p className="font-medium">{title}</p>
      <p className="mt-1 text-amber-800">{message}</p>
      {actionLabel && onAction ? (
        <button type="button" onClick={onAction} disabled={busy} className="mt-3 btn-secondary focus-ring !px-3 !py-1.5 !text-xs disabled:opacity-50">
          {busy ? "Updating..." : actionLabel}
        </button>
      ) : null}
    </div>
  );
}
