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

export function queuePath(status: 'in_review' | 'approved' | 'suspended'): string {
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
    /** Paragraphs of runs; a `deleted` run is wording the bill strikes from current law. */
    paragraphs: Array<Array<{ text: string; deleted: boolean }>>;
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
      amount_paid_cents?: number | null;
      suspended_on?: string | null;
    }
  >;
}

/** A Live ad is one whose placement is running now. */
export function isRunning(request: Pick<RequestSummary, 'status' | 'placement'>): boolean {
  return request.status === 'approved' && request.placement?.state === 'running';
}

/** Where an admin lists a request: Waiting for review, Approved (a paid ad that
 * waits for staff to set its first day), Live (a running ad, an approved written
 * position, which is public once approved, or a suspended ad), or nowhere (an
 * ended ad). */
export function reviewList(
  request: Pick<RequestSummary, 'status' | 'placement' | 'request_type'>,
): 'waiting' | 'approved' | 'live' | null {
  if (request.status === 'in_review') return 'waiting';
  if (request.status === 'suspended') return 'live';
  if (request.status !== 'approved') return null;
  if (request.request_type === 'bill_written' || isRunning(request)) return 'live';
  return request.placement?.state === 'ended' ? null : 'approved';
}

/** The placement a request runs under now, with its dates and amount. */
export function currentPlacement(view: AdminView) {
  const number = view.placement?.placement_number;
  return (
    view.placements?.find((p) => p.placement_number === number) ??
    view.placements?.[view.placements.length - 1] ??
    null
  );
}

/** Whole dollars as staff type them ("1,500"), from cents. */
export function dollarsField(cents: number | null | undefined): string {
  if (cents == null) return '';
  return (cents / 100).toLocaleString('en-US', { maximumFractionDigits: 2 });
}

/** Cents from the amount field: digits and commas only; empty is no amount. */
export function centsFromField(text: string): number | null {
  const digits = text.replace(/[,\s]/g, '');
  if (!digits) return null;
  const value = Number(digits);
  return Number.isFinite(value) ? Math.round(value * 100) : null;
}

export function moneyText(cents: number): string {
  return '$' + dollarsField(cents);
}

/** The public wording staff saved last. A paid video ad's wording starts empty
 * until staff type it; it never starts as the buyer's message. */
export function publicWording(view: AdminView): string {
  return view.current.prepared?.public_message ?? '';
}

/** Whether a request carries Public wording and a video: a paid video ad. Only these
 * show Public wording, and the line asking staff to get the buyer's OK by email
 * always sits above their Approve. Written positions and print ads have neither. */
export function isVideoAd(view: Pick<AdminView, 'request_type'>): boolean {
  return view.request_type === 'bill_video' || view.request_type === 'profile_video';
}

/** The org or person a request is from, as the queue names it: who paid for an
 * ad, or a written position's organization or author. */
export function fromLine(request: Pick<RequestSummary, 'request_type' | 'payer_name' | 'author'>) {
  if (request.request_type === 'bill_written')
    return request.author?.organization?.trim() || request.author?.name?.trim() || '';
  return request.payer_name?.trim() || '';
}
