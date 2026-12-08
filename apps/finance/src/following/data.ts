import { apiPath } from '../api/read';
import type { Citation } from '../workspace/api';
import { useWorkspace } from '../workspace/api';
export type FollowRole = 'donor' | 'committee' | 'vendor' | 'treasurer';
export type SubjectKind = 'identity' | 'spelling' | 'registration' | 'officer';
export type Target = {
  role: FollowRole;
  subjectKind: SubjectKind;
  subjectKey: string;
  label: string;
};
export interface Watch {
  id: string;
  role: FollowRole;
  subject_kind: SubjectKind;
  subject_key: string;
  label: string;
  path: string;
  paused: boolean;
  mentions: boolean;
  created_at: string;
  baseline_at?: string;
}
export interface Source {
  checked_at: string | null;
  check_held?: boolean;
}
export interface Entry {
  id: string;
  kind: string;
  dataset: string;
  payer: string | null;
  payee: string | null;
  payer_path?: string;
  payee_path?: string;
  amount: string | null;
  purpose: string | null;
  transaction_date: string | null;
  first_seen: string | null;
  observed_at: string;
  source_url: string;
  row_number?: number;
  original?: Citation;
  mention_term?: string;
  mention_evidence?: { document_url: string; locator: string };
  prior?: string;
  beneficiary?: string;
  beneficiary_path?: string;
  paid?: string;
  unpaid_amount?: string;
  previous?: {
    amount?: string;
    source_url?: string;
    transaction_date?: string;
    payer?: string;
    payee?: string;
  };
  reasons: {
    role: FollowRole;
    match: string;
    label: string;
    path: string;
    subject_kind: SubjectKind;
  }[];
}
export type Feed = {
  watches: { total: number; items: Watch[] };
  counts: Record<string, number>;
  new: Page;
  history: Page;
  sources: Record<string, Source>;
};
export type Page = { total: number; items: Entry[]; page?: number };
export function useFeed(summary: boolean, group = 'all', history = 1, fresh = 1, follows = 1) {
  return useWorkspace<Feed>(
    apiPath(['tracking', 'feed'], {
      summary,
      group,
      history_page: history,
      new_page: fresh,
      follows_page: follows,
    }),
  );
}
export function day(str: string | null | undefined) {
  if (!str) return null;
  const d = new Date(str.length === 10 ? str + 'T12:00:00Z' : str);
  return Number.isFinite(d.getTime())
    ? d.toLocaleDateString('en-US', {
        timeZone: 'America/Chicago',
        month: 'short',
        day: 'numeric',
        year: 'numeric',
      })
    : null;
}
export function watchType(w: Watch) {
  if (w.subject_kind === 'spelling') return 'Tracking this exact name';
  if (w.subject_kind === 'registration') return 'Account · #' + w.subject_key;
  return w.path.startsWith('/organizations/') ? 'Organization' : 'Person';
}
