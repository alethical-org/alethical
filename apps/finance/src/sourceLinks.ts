import { hrefFor } from './routes';

const copyPrefix = '/api/v1/finance/media-buys/public-copies/';
const publicationId = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;

export const FCC_DIRECTORY = 'https://publicfiles.fcc.gov/';
export const BOARD_DIRECTORY = 'https://cfb.mn.gov/reports-and-data/';
export const FEC_DIRECTORY = 'https://www.fec.gov/data/';
export const ELECTION_DIRECTORY = 'https://www.sos.mn.gov/elections-voting/election-results/';

export function approvedCopyPath(id: string) {
  return publicationId.test(id) ? copyPrefix + id : null;
}

/** Only a published copy ID can name a PDF on the configured Finance API. */
export function publicCopyHref(value?: string | null, page?: number | null) {
  if (!value?.startsWith(copyPrefix)) return null;
  const id = value.slice(copyPrefix.length);
  return approvedCopyPath(id)
    ? hrefFor('public-copy', { id }, { page: page && page > 0 ? String(page) : null })
    : null;
}

export function portableSourceUrl(value: string, page?: number | null) {
  const path = publicCopyHref(value, page);
  return path ? new URL(path, window.location.origin).href : value;
}

export function citationAction(
  c: { approved_copy_url?: string | null; link_purpose?: string | null },
  fallback: string,
) {
  if (publicCopyHref(c.approved_copy_url)) return 'Open public copy';
  if (c.link_purpose === 'Open public copy') return c.link_purpose;
  return c.link_purpose === 'View source directory' ? c.link_purpose : fallback;
}
