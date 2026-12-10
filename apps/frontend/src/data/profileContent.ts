import { apiRequest, publicApiRequest } from './api';
import type {
  ProfileKind,
  ProfileOwnContent,
  ProfilePolicyAds,
  ProfilePosition,
} from '../lib/profileContent';

const profilePath = (kind: ProfileKind, id: string) =>
  `/profiles/${kind}/${encodeURIComponent(id)}`;

/** The profile's public positions and, once approved, a legislator's own video. */
export async function getProfileOwnContent(
  kind: ProfileKind,
  id: string,
  signal?: AbortSignal,
): Promise<ProfileOwnContent> {
  const body = await publicApiRequest<{ data: ProfileOwnContent }>(
    `${profilePath(kind, id)}/own-content`,
    signal,
    { cache: 'no-store' },
  );
  return body.data;
}

/** Running ads booked on this profile, in a fresh order on each read. */
export async function getProfilePolicyAds(
  kind: ProfileKind,
  id: string,
  signal?: AbortSignal,
): Promise<ProfilePolicyAds> {
  const body = await publicApiRequest<{ data: ProfilePolicyAds }>(
    `${profilePath(kind, id)}/policy-ads`,
    signal,
    { cache: 'no-store' },
  );
  return body.data;
}

/**
 * The bill key for a number typed into Bill (optional), from the current
 * Legislature's bills. Null when Alethical holds no such bill.
 */
export async function findBillKey(number: string, signal?: AbortSignal): Promise<string | null> {
  const query = new URLSearchParams({ q: number, scope: 'legislature', limit: '5' });
  const body = await publicApiRequest<{
    data: Array<{ id: string; file_type: string; file_number: number; session?: unknown }>;
  }>(`/bills?${query}`, signal);
  const wanted = number.replace(/\s+/g, '').toUpperCase();
  // A special session numbers its files from 1 again; only the regular session's
  // bill answers a bare number.
  const match = body.data.find(
    (bill) => !bill.session && `${bill.file_type}${bill.file_number}`.toUpperCase() === wanted,
  );
  return match?.id ?? null;
}

// --- The candidate owner's positions -----------------------------------------------

export interface PositionDraft {
  issue: string;
  body: string;
  bill_key: string | null;
}

const ownerPath = (kind: ProfileKind, id: string) =>
  `/me/profile-content/${kind}/${encodeURIComponent(id)}`;

type OwnerContent = { profile: { kind: ProfileKind; id: string }; positions: ProfilePosition[] };

async function ownerCall(token: string, path: string, init: RequestInit): Promise<OwnerContent> {
  const body = await apiRequest<{ data: OwnerContent }>(
    path,
    { cache: 'no-store', ...init },
    token,
  );
  return body.data;
}

export function getOwnerContent(
  token: string,
  kind: ProfileKind,
  id: string,
  signal?: AbortSignal,
) {
  return ownerCall(token, ownerPath(kind, id), { signal });
}

export function addPosition(
  token: string,
  kind: ProfileKind,
  id: string,
  draft: PositionDraft,
  signal?: AbortSignal,
) {
  return ownerCall(token, `${ownerPath(kind, id)}/positions`, {
    method: 'POST',
    body: JSON.stringify(draft),
    signal,
  });
}

export function editPosition(
  token: string,
  kind: ProfileKind,
  id: string,
  positionId: string,
  draft: PositionDraft & { expected_version: number },
  signal?: AbortSignal,
) {
  return ownerCall(token, `${ownerPath(kind, id)}/positions/${encodeURIComponent(positionId)}`, {
    method: 'PUT',
    body: JSON.stringify(draft),
    signal,
  });
}

export function removePosition(
  token: string,
  kind: ProfileKind,
  id: string,
  positionId: string,
  expectedVersion: number,
  signal?: AbortSignal,
) {
  return ownerCall(token, `${ownerPath(kind, id)}/positions/${encodeURIComponent(positionId)}`, {
    method: 'DELETE',
    body: JSON.stringify({ expected_version: expectedVersion }),
    signal,
  });
}
