import { apiPath, useRead } from '../../api/read';
import type {
  FileView,
  HistoryEvent,
  PlacementSummary,
  RequestDetail,
  RequestSummary,
} from './model';

/**
 * Policy ad reviews (Policy Ad Admin drawing, Alethical.AI UX v178): an
 * Alethical admin's queue. The served shapes are `GET /admin/access` and the
 * `/admin/policy-ads/...` routes (docs/architecture/policy-ads-system-design.md).
 */

export const ADMIN_ACCESS_PATH = 'admin/access';

/** Whether this account is an Alethical admin: null until the server answers.
 * A failed check counts as not an admin, so nothing admin-only is drawn. */
export function useAdminAccess(enabled = true): boolean | null {
  const read = useRead<{ is_admin?: boolean }>(enabled ? ADMIN_ACCESS_PATH : null);
  if (!enabled) return false;
  if (read.data) return read.data.is_admin === true;
  return read.loading || read.pending ? null : false;
}

export interface QueueItem extends RequestSummary {
  updated_at?: string | null;
  bill_version_changed?: boolean | null;
}

export interface QueuePage {
  data: QueueItem[];
  total: number;
}

export function queuePath(status: 'in_review' | 'approved'): string {
  return apiPath(['admin', 'policy-ads', 'requests'], { status, limit: 100 });
}

export function adminRequestPath(id: string, ...rest: string[]): string {
  return apiPath(['admin', 'policy-ads', 'requests', id, ...rest]);
}

/** How many requests wait for review, for the Admin entry's count; null until known. */
export function usePendingCount(isAdmin: boolean | null): number | null {
  const read = useRead<QueuePage>(isAdmin ? queuePath('in_review') : null, {
    unwrapped: true,
  });
  return typeof read.data?.total === 'number' ? read.data.total : null;
}

export interface SurroundingText {
  cited_version: string | null;
  current_version: string | null;
  source_url: string | null;
  cited_section_held: boolean;
  sections: Array<{
    section: string | null;
    source_order: number;
    heading: string | null;
    text: string | null;
    cited: boolean;
  }>;
}

export interface AdminView extends Omit<RequestDetail, 'current'> {
  updated_at?: string | null;
  approved_revision_number?: number | null;
  current: RequestDetail['current'] & {
    prepared?: {
      public_message?: string | null;
      prepared_at?: string | null;
      captions_file?: FileView | null;
    } | null;
    published_message?: string | null;
    approval_problem?: string | null;
  };
  bill_text: SurroundingText | null;
  history: HistoryEvent[];
  placements: Array<
    PlacementSummary & {
      runs_from?: string | null;
      runs_until?: string | null;
      suspended_on?: string | null;
    }
  >;
}

/** A Live ad is one whose placement is running now. */
export function isRunning(request: Pick<RequestSummary, 'status' | 'placement'>): boolean {
  return request.status === 'approved' && request.placement?.state === 'running';
}

/** The wording staff set last, or the buyer's message before anyone set one. */
export function publicWording(view: AdminView): string {
  const current = view.current;
  return current.prepared?.public_message ?? current.message ?? '';
}

/** Whether staff set this wording or video, so the buyer must OK it by email. */
export function staffChanged(view: AdminView, wording: string, video: string | null): boolean {
  return !!video || wording.trim() !== (view.current.message ?? '').trim();
}

/** The org or person a request is from, as the queue names it: who paid for an
 * ad, or a written position's organization or author. */
export function fromLine(request: Pick<RequestSummary, 'request_type' | 'payer_name' | 'author'>) {
  if (request.request_type === 'bill_written')
    return request.author?.organization?.trim() || request.author?.name?.trim() || '';
  return request.payer_name?.trim() || '';
}
