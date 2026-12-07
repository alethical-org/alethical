import { useCallback, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { filingEvidenceRows } from '../pages/media/filingEvidence';
import { publicCopyHref, citationAction } from '../sourceLinks';
import { EvidencePanel } from '../ui/controls';
import { formatDay } from '../ui/money';

type FilingCitation = {
  source: string;
  approved_copy_url?: string | null;
  link_purpose?: string | null;
  source_url: string | null;
  locator: string | null;
  retrieved_at: string | null;
};

export function ResearchFilingSource({
  title,
  fields,
  citation,
  qualifications,
}: {
  title: string;
  fields: Record<string, string | number | boolean | null>;
  citation?: FilingCitation;
  qualifications: string[];
}) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const close = useCallback(() => {
    setOpen(false);
  }, []);

  const button = (
    <button
      ref={trigger}
      type="button"
      className="mbf-source"
      aria-label={'View source for ' + title}
      aria-haspopup="dialog"
      aria-expanded={open}
      onClick={() => {
        trigger.current?.focus({ preventScroll: true });
        setOpen(true);
      }}
    >
      View source
    </button>
  );
  if (!open) return button;
  const text = (key: string) => (typeof fields[key] === 'string' ? fields[key] : null);
  const rows = filingEvidenceRows(
    {
      station: text('station'),
      service: text('service'),
      folder: text('folder'),
      file_id: text('file_id'),
      uploaded: text('uploaded'),
      pdf: text('pdf'),
    },
    text('saved_on'),
  );
  if (citation?.locator && ![text('file_id'), text('folder')].includes(citation.locator)) {
    rows.push({ label: 'Source locator', value: citation.locator });
  }
  const retrieved = formatDay(citation?.retrieved_at?.slice(0, 10));
  if (retrieved) rows.push({ label: 'Retrieved', value: retrieved });
  return (
    <>
      {button}
      {createPortal(
        <EvidencePanel
          evidence={{
            title,
            rows,
            checked: null,
            authority: citation?.source ?? 'FCC Public Inspection Files',
            sourceHref:
              publicCopyHref(citation?.approved_copy_url) ??
              (citation?.source_url?.startsWith('https://') ? citation.source_url : undefined),
            sourceLabel: citationAction(citation ?? {}, 'View the FCC source'),
          }}
          onClose={close}
        >
          {qualifications.map((note) => (
            <p key={note}>{note}</p>
          ))}
        </EvidencePanel>,
        document.body,
      )}
    </>
  );
}
