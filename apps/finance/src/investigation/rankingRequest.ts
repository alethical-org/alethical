import { apiPath, useRead } from '../api/read';
import type { DashboardRankingKind } from './dashboardMatches';
import type { Finding } from './Investigation';

type RankingRow = {
  key: string;
  label: string;
  amounts: Record<string, string | null>;
  count?: number;
  counts?: Record<string, number>;
  note?: string;
};
export type RankingGroup = {
  key: string;
  label: string;
  from_date?: string | null;
  to_date?: string | null;
  rows: RankingRow[];
  note?: string;
  total?: number;
};
type Ranking = {
  from_date?: string | null;
  to_date?: string | null;
  excluded?: { label: string; reason: string }[];
  groups: RankingGroup[];
  records: Finding[];
  total: number;
  title?: string;
  note?: string;
  source_version?: string;
};
export const rankingPageSize = 50;

type RankParams = {
  rankGroup: string;
  rankKey: string;
  rankMeasure: string;
  rankOffset: string;
  rankVersion: string;
};

export function useRankingRequest(
  kind: DashboardRankingKind | undefined,
  state: RankParams,
  savedVersion?: string,
) {
  const { rankGroup: group, rankKey: key, rankMeasure: measure } = state;
  const requested = Number(state.rankOffset);
  const offset = Number.isSafeInteger(requested) && requested > 0 ? requested : 0;
  const version = savedVersion || state.rankVersion;
  const path = kind
    ? apiPath(['finance', 'investigations', 'dashboard-rankings', kind], {
        group,
        key,
        measure,
        limit: rankingPageSize,
        offset,
        version,
      })
    : null;
  const read = useRead<Ranking>(path, { sharePending: true });
  return { group, key, measure, offset, version, path, read };
}
export type RankingRequest = ReturnType<typeof useRankingRequest>;
