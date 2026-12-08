import { useState } from 'react';
import { useFinanceSession } from '../auth/session';
import { useLocation } from '../router';
import { readDraft, saveDraft } from '../ui/drafts';
import { KeepFindings, type FindingChoice } from '../workspace/actions';

export function useAccountSelection(
  topic: string,
  tab: string,
  version: string | undefined,
  year?: number,
) {
  const { canUseWorkspace, email } = useFinanceSession();
  const loc = useLocation();
  const params = new URLSearchParams(loc.search);
  params.delete('offset');
  params.delete('version');
  const position = loc.pathname + (params.size ? '?' + params : '');
  const scope = { kind: 'research', topic, tab, ...(year ? { year } : {}) };
  const key = JSON.stringify(['account-selection', email, position, version]);
  const [draft, setDraft] = useState<{ key: string; rows: FindingChoice[] }>({ key: '', rows: [] });
  const rows = draft.key === key ? draft.rows : readDraft<FindingChoice[]>(key) || [];
  function box(id: string | undefined, title: string) {
    if (!canUseWorkspace || !version || !id) return null;
    return (
      <label className="inv-research-pick">
        <input
          type="checkbox"
          aria-label={'Select ' + title}
          checked={rows.some((r) => r.id === id)}
          onChange={(e) => {
            const picked = rows.filter((r) => r.id !== id);
            if (e.target.checked) picked.push({ id, title });
            saveDraft(key, picked);
            setDraft({ key, rows: picked });
          }}
        />
      </label>
    );
  }
  const bar =
    canUseWorkspace && version && rows.length ? (
      <aside aria-label="Report actions" className="discovery-selection inv-topic-selection">
        <p>{rows.length.toLocaleString('en-US')} selected</p>
        <KeepFindings
          context={{
            question: topic === 'pcr' ? 'PCR program' : 'Campaign finance',
            scope,
            trail: [{ label: 'Research', path: '/research' }],
            position,
          }}
          sourceVersion={version}
          findings={rows}
        />
      </aside>
    ) : null;
  return { box, bar };
}
