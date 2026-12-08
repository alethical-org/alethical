import { useEffect, useState } from 'react';
import { useResearchSession } from '../auth/session';
import { writeWorkspace, type ExportKind, type ReportDetail, type Selection } from './api';

type Prepared = { count: number; export_kinds: ExportKind[]; totals: ReportDetail['totals'] };
type Request = { groups: Selection[]; report_id?: string; expected_revision?: number };

export function useReportOptions(request: Request | null, filteredCount: number) {
  const { apiBaseUrl, accessToken } = useResearchSession();
  const key = request ? JSON.stringify(request) : '';
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<{
    key: string;
    owner: string;
    data?: Prepared;
    groups?: Selection[];
    failed?: boolean;
  } | null>(null);
  useEffect(() => {
    if (!key || !accessToken) return;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 120_000);
    async function prepare(owner: string) {
      const body: Request = JSON.parse(key);
      const large =
        filteredCount > 1000 && body.groups.find((group) => group.mode === 'all_filtered');
      if (large && large.mode === 'all_filtered') {
        const { prepareEvidenceSet } = await import('./bulkEvidence');
        large.evidence_set_id = await prepareEvidenceSet(
          apiBaseUrl,
          owner,
          large.context,
          large.source_version,
          controller.signal,
        );
      }
      const data = await writeWorkspace<Prepared>(
        apiBaseUrl,
        owner,
        'report-options',
        'POST',
        body,
        controller.signal,
      );
      if (!controller.signal.aborted) setResult({ key, owner, data, groups: body.groups });
    }
    let active = true;
    prepare(accessToken)
      .catch(() => {
        if (active) setResult({ key, owner: accessToken, failed: true });
      })
      .finally(() => clearTimeout(timeout));
    return () => {
      active = false;
      controller.abort();
      clearTimeout(timeout);
    };
  }, [key, accessToken, apiBaseUrl, attempt, filteredCount]);
  return {
    result: result?.key === key && result?.owner === accessToken ? result : null,
    retry: () => {
      setResult(null);
      setAttempt((n) => n + 1);
    },
  };
}
