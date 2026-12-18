import { useReportSelection } from '../workspace/useReportSelection';
import { useState, type ReactNode } from 'react';
import { useResearchSession } from '../auth/session';
import { useLocation } from '../router';
import { readDraft, saveDraft } from '../ui/drafts';
import { KeepFindings, type FindingChoice } from '../workspace/actions';

export interface AccountPick {
  choice: FindingChoice;
  checked: boolean;
  control: ReactNode;
  select: (choices: FindingChoice[], checked: boolean) => void;
}

export function useAccountSelection(
  topic: string,
  tab: string,
  version: string | undefined,
  year?: number,
  list?: { category: string; subtype: string; query: string; sort?: string; total: number | null },
  displayYear = year,
) {
  const { email } = useResearchSession();
  const loc = useLocation();
  const params = new URLSearchParams(loc.search);
  params.delete('offset');
  params.delete('version');
  params.delete('select');
  const groupedYear = params.get('year') === 'all' && displayYear;
  if (groupedYear) {
    params.set('year', String(groupedYear));
    params.delete('through');
    params.delete('pageYear');
  }
  const position = loc.pathname + (params.size ? '?' + params : '');
  const scope = {
    kind: 'research',
    topic,
    tab,
    ...(year ? { year } : {}),
    ...(list
      ? {
          account_list: { category: list.category, subtype: list.subtype },
          q: list.query,
          ...(list.sort ? { sort: list.sort } : {}),
        }
      : {}),
  };
  const key = JSON.stringify(['account-selection', email, position, version]);
  const [draft, setDraft] = useState<{ key: string; rows: FindingChoice[] }>({ key: '', rows: [] });
  const rows = draft.key === key ? draft.rows : readDraft<FindingChoice[]>(key) || [];
  const mode = useReportSelection(
    key,
    () => {
      saveDraft(key, []);
      setDraft({ key, rows: [] });
    },
    groupedYear ? String(groupedYear) : '1',
  );
  function apply(choices: FindingChoice[], checked: boolean) {
    const ids = new Set(choices.map((choice) => choice.id));
    const picked = rows.filter((row) => !ids.has(row.id));
    if (checked) picked.push(...choices);
    saveDraft(key, picked);
    setDraft({ key, rows: picked });
  }
  function box(id: string | undefined, title: string): AccountPick | null {
    if (!mode.active || !version || !id) return null;
    const choice = { id, title };
    const checked = rows.some((row) => row.id === id);
    return {
      choice,
      checked,
      select: apply,
      control: (
        <label className="inv-research-pick">
          <input
            data-report-choice={mode.choiceId}
            type="checkbox"
            aria-label={'Select ' + title}
            checked={checked}
            onChange={(event) => apply([choice], event.target.checked)}
          />
        </label>
      ),
    };
  }
  const bar =
    mode.active && version && (rows.length || list?.total) ? (
      <aside aria-label="Report actions" className="discovery-selection inv-topic-selection">
        {!!rows.length && <p>{rows.length.toLocaleString('en-US')} selected</p>}
        <KeepFindings
          onSaved={mode.onSaved}
          context={{
            question: topic === 'pcr' ? 'PCR program' : 'Campaign finance',
            scope,
            trail: [{ label: 'Dashboard', path: '/home' }],
            position,
          }}
          sourceVersion={version}
          findings={rows}
          allFilteredCount={list?.total ?? undefined}
        />
      </aside>
    ) : null;
  return { box, bar, control: version && mode.control };
}
