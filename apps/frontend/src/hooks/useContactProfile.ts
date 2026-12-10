import { useEffect, useState } from 'react';

import { getBillFromApi, getLegislatorFromApi } from '../data/api';
import { getCandidateProfile } from '../data/candidates';
import { getProfileOwnContent } from '../data/profileContent';
import type { ContactPurpose, ContactRecordIds } from '../lib/contactPurposes';
import type { ContactProfile } from '../lib/contactUs';
import { legislatorDisplayName } from '../lib/legislatorProfile';
import { legislatorTitleName } from '../lib/profileContent';
import { pathForRoute } from '../navigation/webRoutes';

/**
 * The page a contact purpose names, read from its public records: the name the
 * page prints (a profile's title name or a bill's number), its address and, for
 * `report-position`, the reported position.
 * Undefined until the records arrive, and when the profile cannot be read; the
 * form then stays blank rather than guess. A position that cannot be read (removed,
 * unknown or a failed load) comes back as null.
 */
export function useContactProfile(
  purpose: ContactPurpose | undefined,
  ids: ContactRecordIds,
): ContactProfile | undefined {
  const wanted =
    purpose === 'legislator-profile' || purpose === 'report-position' || purpose === 'profile-ad';
  const legislatorId = wanted ? ids.legislator : undefined;
  const candidateId =
    purpose === 'report-position' || purpose === 'profile-ad' ? ids.candidate : undefined;
  const positionId = purpose === 'report-position' ? ids.position : undefined;
  const billId = purpose === 'bill-ad' ? ids.bill : undefined;
  const key = [purpose, legislatorId, candidateId, positionId, billId].join('|');
  const [read, setRead] = useState<{ key: string; profile: ContactProfile | undefined }>();

  useEffect(() => {
    if (!legislatorId && !candidateId && !billId) return;
    const controller = new AbortController();
    const readName = async (): Promise<Omit<ContactProfile, 'position'> | undefined> => {
      if (billId) {
        const bill = await getBillFromApi(billId);
        // The bill's own number and its page address, as the bill page prints them.
        return bill?.identifier?.trim()
          ? {
              titleName: bill.identifier.trim(),
              path: pathForRoute({ name: 'BillDetail', params: { billId: bill.id } }),
            }
          : undefined;
      }
      if (legislatorId) {
        const legislator = await getLegislatorFromApi(legislatorId);
        if (!legislator) return undefined;
        return {
          // The claim and paid ad requests use the name the profile's heading prints
          // ("Rep. Patty Acomb"); a position report keeps its full title.
          titleName:
            purpose === 'report-position'
              ? legislatorTitleName(legislator.name, legislator.chamber)
              : legislatorDisplayName(legislator.name, legislator.chamber),
          // The profile's own address uses the page name, whichever id the link carried.
          path: pathForRoute({
            name: 'LegislatorProfile',
            params: { legislatorId: legislator.slug ?? legislatorId },
          }),
        };
      }
      const record = await getCandidateProfile(candidateId!, controller.signal);
      const name = record?.candidate?.name;
      return name
        ? {
            titleName: name,
            path: pathForRoute({ name: 'CandidateProfile', params: { candidateId } }),
          }
        : undefined;
    };
    const readPosition = async () => {
      if (!positionId) return undefined;
      try {
        const content = await getProfileOwnContent(
          legislatorId ? 'legislator' : 'candidate',
          (legislatorId ?? candidateId)!,
          controller.signal,
        );
        const position = content?.positions?.find((item) => item.id === positionId);
        return position
          ? { body: position.body, issue: position.issue, publishedAt: position.published_at }
          : null;
      } catch {
        return null;
      }
    };
    Promise.all([readName().catch(() => undefined), readPosition()]).then(([profile, position]) => {
      if (controller.signal.aborted) return;
      setRead({
        key,
        profile: profile && positionId ? { ...profile, position: position ?? null } : profile,
      });
    });
    return () => controller.abort();
  }, [key, legislatorId, candidateId, positionId, billId]);

  return read?.key === key ? read.profile : undefined;
}
