import { useEffect, useId, useRef, useState } from 'react';
import { navigate } from '../router';
import { hrefFor } from '../routes';
import { useWrite, type ReportDetail } from './api';

export function DeleteReport({ report, disabled }: { report: ReportDetail; disabled: boolean }) {
  const trigger = useRef<HTMLButtonElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const dismiss = useRef<HTMLButtonElement>(null);
  const heading = useId();
  const [review, setReview] = useState<{ title: string; revision: number } | null>(null);
  const { write, error, clearError, busy } = useWrite({
    failureMessage: 'Couldn’t delete the report. Try again.',
  });
  useEffect(() => {
    if (!review) return;
    const el = dialog.current;
    el?.showModal();
    dismiss.current?.focus();
    return () => el?.close();
  }, [review]);

  function close() {
    dialog.current?.close();
    setReview(null);
    trigger.current?.focus();
  }
  const changed = review !== null && review.revision !== report.revision;
  useEffect(() => {
    if (changed && !busy) dismiss.current?.focus();
  }, [changed, busy]);
  return (
    <>
      <button
        ref={trigger}
        type="button"
        className="wk-text"
        disabled={disabled}
        aria-haspopup="dialog"
        onClick={() => {
          clearError();
          setReview({ title: report.title, revision: report.revision });
        }}
      >
        Delete report
      </button>
      {review && (
        <dialog
          ref={dialog}
          className="wk-dialog wk-delete-report"
          aria-labelledby={heading}
          onCancel={(e) => {
            e.preventDefault();
            if (!busy) close();
          }}
        >
          <h2 id={heading}>Delete “{review.title}”?</h2>
          <p>This draft will be permanently removed from My Reports</p>
          <div className="wk-actions">
            <button
              ref={dismiss}
              type="button"
              className="f-btn f-btn-secondary"
              disabled={busy}
              onClick={close}
            >
              {changed ? 'Close' : 'Cancel'}
            </button>
            <button
              type="button"
              className="f-btn wk-confirm-delete"
              disabled={busy || changed}
              aria-disabled={busy || changed}
              onClick={async () => {
                if (
                  await write('reports/' + report.id, 'DELETE', {
                    expected_revision: review.revision,
                  })
                ) {
                  navigate(hrefFor('reports'), { replace: true, state: { reportDeleted: true } });
                }
              }}
            >
              <span aria-live="polite">{busy ? 'Deleting…' : 'Delete report'}</span>
            </button>
          </div>
          {changed || error ? (
            <p role="alert">
              {changed
                ? 'This draft changed. Close this message and review the report before deleting it.'
                : error}
            </p>
          ) : null}
        </dialog>
      )}
    </>
  );
}
