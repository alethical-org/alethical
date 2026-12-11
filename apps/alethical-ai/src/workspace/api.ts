import { useEffect, useRef, useState, useSyncExternalStore } from 'react';

import { apiPath, useRead } from '../api/read';
import { useResearchSession } from '../auth/session';

export type Scalar = string | number | boolean | null;
export type ExportKind = 'payment' | 'chart' | 'filing_changes';
export interface InvestigationContext {
  id?: string;
  question: string;
  scope: Record<string, unknown>;
  trail: { label: string; path: string }[];
  position: string;
}
export interface FindingChoice {
  id: string;
  title: string;
  detail?: string;
}
export type Selection = {
  context: InvestigationContext;
  source_version: string;
} & ({ mode: 'selected'; ids: string[] } | { mode: 'all_filtered'; evidence_set_id?: string });
export interface Citation {
  source: string;
  approved_copy_url?: string | null;
  source_url: string | null;
  retrieved_at: string | null;
  locator: string | null;
  source_version: string | null;
  document_id?: string | null;
  pdf_page?: number | null;
  page?: number | null;
  original_url?: string | null;
  link_purpose?: string | null;
}
export interface Finding {
  id: string;
  evidence_key: string;
  kind: string;
  title: string;
  context_ids: string[];
  fields: Record<string, Scalar>;
  citations: Citation[];
  officer_records?: { id: string; name: string; period: string; citations: Citation[] }[];
  qualifications: string[];
  export_rows: Partial<Record<ExportKind, Record<string, Scalar>[]>>;
}
export interface ReportSummary {
  id: string;
  title: string;
  status: 'draft' | 'saved';
  revision: number;
  latest_version: number | null;
  versions?: { version: number; as_of: string }[];
  updated_at: string;
  matter_id: string | null;
  finding_count: number;
}
export interface ReportDetail extends ReportSummary {
  evidence_sets?: {
    id: string;
    context_id: string;
    context_ids?: string[];
    count: number;
    added_count: number;
  }[];
  contexts: InvestigationContext[];
  findings: Finding[];
  gaps: string[];
  totals: {
    type: 'payment';
    amount: string;
    currency: 'USD';
    count: number;
    missing_count?: number;
  }[];
  export_kinds: ExportKind[];
  versions: {
    version: number;
    as_of: string;
    title: string;
    finding_count: number;
  }[];
  version: number | null;
  as_of: string | null;
  mutation?: { added: number; already_present: number; removed: number };
}
export interface SavedInvestigation {
  report_id?: string | null;
  saved_search_id?: string | null;
  id: string;
  context: InvestigationContext;
  source_version: string;
  picks: FindingChoice[];
  scroll_y: number;
  saved_at: string;
}
export interface SavedSearch {
  id: string;
  context: InvestigationContext;
  matter_id: string | null;
  saved_at: string;
}
export interface MatterSummary {
  id: string;
  name: string;
  type: 'client' | 'engagement' | 'campaign' | 'issue';
  parent_client_id: string | null;
  created_at: string;
  report_count: number;
}
export interface MatterDetail extends MatterSummary {
  children: MatterSummary[];
  reports: ReportSummary[];
  saved_searches: SavedSearch[];
}
export type SubjectKind =
  'legislator' | 'candidate' | 'committee' | 'lobbyist' | 'principal' | 'bill' | 'payee' | 'donor';
export interface SubjectRef {
  kind: SubjectKind;
  id: string;
}
export interface WatchSummary {
  id: string;
  name: string;
  revision: number;
  subject_count: number;
  created_at: string;
}
export interface WatchDetail extends WatchSummary {
  subjects: (SubjectRef & { label: string; path: string; added_at: string })[];
  updates: {
    subject: SubjectRef;
    title: string;
    observed_at: string;
    path: string;
    citation: Citation;
  }[];
  gaps: string[];
}
export interface Changes {
  base_version: number;
  checked_at: string;
  checked_revision: string;
  gaps: string[];
  changes: {
    finding_id: string;
    title: string;
    status: 'changed' | 'unavailable' | 'ambiguous' | 'withdrawn';
    before: Finding;
    after: Finding | null;
    difference: string | null;
  }[];
}
export interface Collection<T> {
  items: T[];
  next_cursor: string | null;
}
export interface WorkspaceSummary {
  following_count: number;
  saved_search_count: number;
  report_count: number;
  recent_drafts: ReportSummary[];
  recent_versions: ReportSummary[];
}

const listeners = new Set<() => void>();
let workspaceRevision = 0;
function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
function refreshWorkspace() {
  workspaceRevision++;
  listeners.forEach((fn) => fn());
}

export function workspacePath(path: string) {
  return 'finance/workspace/' + path;
}

export function useWorkspace<T>(path: string | null) {
  const { canUseWorkspace } = useResearchSession();
  const revision = useSyncExternalStore(
    subscribe,
    () => workspaceRevision,
    () => 0,
  );
  const address = path && canUseWorkspace ? workspacePath(path) : null;
  const read = useRead<T>(address, {
    revision,
    sharePending: true,
    keepPrevious: true,
  });
  // Keep the same report visible through a write, never a different report or account.
  return read.data && read.dataPath !== address ? { ...read, data: null, loading: true } : read;
}

export function collectionPath(
  collection: string,
  cursor: string | null,
  filters: Record<string, string> = {},
) {
  return apiPath([collection], { ...filters, cursor });
}

class WriteError extends Error {
  constructor(readonly status: number) {
    super('Workspace change failed');
  }
}

export async function writeWorkspace<T>(
  base: string,
  token: string,
  path: string,
  method: string,
  body: Record<string, unknown> | undefined,
  signal: AbortSignal,
): Promise<T> {
  const response = await fetch(base + '/api/v1/' + workspacePath(path), {
    method,
    headers: {
      Authorization: 'Bearer ' + token,
      ...(body ? { 'Content-Type': 'application/json' } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
    cache: 'no-store',
    signal,
  });
  if (!response.ok) throw new WriteError(response.status);
  if (response.status === 204) return true as T;
  return (await response.json()).data as T;
}

export function useWrite({
  requestId = true,
  failureMessage = 'Couldn’t save the change. Try again',
}: { requestId?: boolean; failureMessage?: string } = {}) {
  const { apiBaseUrl, accessToken, canUseWorkspace, retry: recheckAccess } = useResearchSession();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const scope = useRef(accessToken);
  scope.current = accessToken;
  const active = useRef<AbortController | null>(null);
  const operation = useRef<{ key: string; id: string } | null>(null);
  useEffect(() => {
    setBusy(false);
    setError('');
    operation.current = null;
    return () => {
      active.current?.abort();
      active.current = null;
    };
  }, [accessToken]);
  async function write<T>(
    path: string,
    method: string,
    body?: Record<string, unknown>,
  ): Promise<T | undefined> {
    if (active.current || !accessToken || !canUseWorkspace) return;
    const owner = accessToken;
    const key = JSON.stringify([path, method, body]);
    if (key !== operation.current?.key) operation.current = { key, id: crypto.randomUUID() };
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setError('');
    const timeout = window.setTimeout(() => controller.abort(), 30_000);
    try {
      const data = await writeWorkspace<T>(
        apiBaseUrl,
        owner,
        path,
        method,
        body && requestId ? { ...body, request_id: operation.current.id } : body,
        controller.signal,
      );
      if (scope.current !== owner || active.current !== controller) return;
      operation.current = null;
      refreshWorkspace();
      return data;
    } catch (cause) {
      if (active.current !== controller || scope.current !== owner) return;
      const status = cause instanceof WriteError ? cause.status : 0;
      if (status === 401 || status === 403) {
        setError('Your access changed. Sign in again to continue');
        recheckAccess();
      } else if (status === 409) {
        setError('The draft or its source changed. Review the latest records and try again');
        refreshWorkspace();
      } else if (status === 404) setError('This item is no longer available');
      else if (status === 413)
        setError('This selection is too large. Choose fewer records or use all filtered results');
      else if (status === 422)
        setError('This change could not be saved. Check the selection and try again');
      else setError(failureMessage);
    } finally {
      window.clearTimeout(timeout);
      if (active.current === controller) {
        active.current = null;
        setBusy(false);
      }
    }
  }
  return { write, busy, error, clearError: () => setError('') };
}
