import type { ReactNode } from 'react';

import { useResearchSession } from '../../auth/session';
import { BOARD_DIRECTORY, ELECTION_DIRECTORY, FEC_DIRECTORY } from '../../sourceLinks';
import { useRead } from '../../api/read';
import { EvidencePanel, Refused, type Evidence } from '../../ui/controls';
import { LoadingLine } from '../../ui/parts';
import { useElectionAttachment } from './attachments';
import type { SourceLinesAnswer } from './data';

export interface ElectionEvidence {
  evidence: Evidence;
  attachment: string | null;
  lines?: string | null;
  selectedLines?: number[];
  pdfPage?: number;
  children?: ReactNode;
}

function electionDirectory(path: string) {
  if (path.includes('/external-finance/sources/')) return FEC_DIRECTORY;
  if (
    path.includes('/finance/sources/') ||
    path.includes('/analytics/sources/') ||
    path.includes('/outside-spending/source?')
  )
    return BOARD_DIRECTORY;
  return null;
}

/** Original bytes stay inside Alethical.AI access. Never point a private source button
 * at the vendor's current download or send an account token to a source URL. */
export function RetainedEvidence({
  selection,
  onClose,
  onReload,
}: {
  selection: ElectionEvidence;
  onClose: () => void;
  onReload?: () => void;
}) {
  const { canEdit } = useResearchSession();
  const retained = selection.attachment ?? selection.lines ?? '';
  const directory = canEdit
    ? null
    : (electionDirectory(retained) ??
      (selection.evidence.sourceHref === ELECTION_DIRECTORY ? ELECTION_DIRECTORY : null));
  const attachment = useElectionAttachment(directory ? null : selection.attachment);
  const sourceDirectory =
    directory ?? (!canEdit && attachment.restricted ? ELECTION_DIRECTORY : null);
  const linePath = sourceDirectory ? null : (selection.lines ?? null);
  const lines = useRead<SourceLinesAnswer>(linePath);
  const body = lines.data?.lines.filter(
    (line) => !selection.selectedLines || selection.selectedLines.includes(line.number),
  );
  const evidence: Evidence = {
    ...selection.evidence,
    ...(sourceDirectory
      ? { sourceHref: sourceDirectory, sourceLabel: 'View source directory' }
      : {}),
    ...(body?.length
      ? {
          quote: body.map((line) => `${line.number}  ${line.text}`).join('\n'),
          quoteLabel: 'SOURCE LINES',
        }
      : {}),
    ...(attachment.objectUrl
      ? {
          sourceHref:
            attachment.objectUrl + (selection.pdfPage ? `#page=${selection.pdfPage}` : ''),
          sourceLabel: selection.pdfPage
            ? `Open retained report · Page ${selection.pdfPage}`
            : 'Download original source',
        }
      : {}),
  };
  return (
    <EvidencePanel evidence={evidence} onClose={onClose}>
      {selection.attachment && attachment.state === 'loading' && (
        <LoadingLine>Loading original source…</LoadingLine>
      )}
      {selection.attachment && attachment.changed && (
        <div className="ec-notice" role="status">
          These records changed
          <button className="ec-button" onClick={onReload ?? attachment.retry}>
            Reload comparison
          </button>
        </div>
      )}
      {selection.attachment &&
        attachment.state === 'failed' &&
        !attachment.changed &&
        !sourceDirectory && <Refused onRetry={attachment.retry}>Couldn’t load source</Refused>}
      {linePath && lines.loading && <LoadingLine>Loading source lines…</LoadingLine>}
      {linePath && lines.failed && (
        <Refused onRetry={lines.retry} retrying={lines.pending}>
          Couldn’t load source lines
        </Refused>
      )}
      {linePath && lines.notFound && <p>This source is not held</p>}
      {selection.children}
    </EvidencePanel>
  );
}
