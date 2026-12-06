import { formatDay } from '../../ui/money';
import type { EvidenceRow } from '../../ui/controls';

export const PENDING_LABEL = 'Check pending';

type FilingMetadata = {
  station: string | null;
  service: string | null;
  folder: string | null;
  file_id: string | null;
  uploaded: string | null;
  pdf: string | null;
};

/** Omitting savedOn waits for a detail read; a verified copy can also have no saved date. */
export function filingEvidenceRows(filing: FilingMetadata, savedOn?: string | null): EvidenceRow[] {
  const rows: EvidenceRow[] = [
    {
      label: 'Station or provider',
      value: [filing.station, filing.service].filter(Boolean).join(' · ') || 'Not given',
    },
    { label: 'Folder', value: filing.folder || 'Not given' },
    { label: 'FCC file ID', value: filing.file_id || 'Not given' },
    { label: 'Uploaded', value: formatDay(filing.uploaded) ?? 'Not given' },
  ];
  if (filing.pdf === 'saved') {
    if (savedOn !== undefined) {
      const date = formatDay(savedOn);
      rows.push({ label: 'Filing PDF', value: date ? `Saved ${date}` : 'Saved' });
    }
  } else {
    rows.push({
      label: 'Filing PDF',
      value: filing.pdf === 'unavailable' ? 'Not available' : PENDING_LABEL,
    });
  }
  return rows;
}
