import { useState } from 'react';
import './workspace.css';
import { useResearchSession } from '../auth/session';
import { useLocation } from '../router';
import { useWorkspace, useWrite, type InvestigationContext, type SavedSearch } from './api';

export function rerunPosition(position: string) {
  const url = new URL(position, window.location.origin);
  for (const key of [
    'from',
    'back',
    'savedInvestigation',
    'saved',
    'version',
    'rankVersion',
    'offset',
    'rankOffset',
    'pageYear',
    'through',
    'apage',
    'aversion',
    'rowpage',
    'pages',
    'page',
    'select',
    'focus',
    'rankBack',
  ])
    url.searchParams.delete(key);
  url.searchParams.sort();
  return url.pathname + url.search;
}

export function SaveSearch({
  context,
  matterId,
}: {
  context: InvestigationContext;
  matterId?: string;
}) {
  const session = useResearchSession();
  const position = rerunPosition(context.position);
  const params = new URLSearchParams({ position, ...(matterId ? { matter_id: matterId } : {}) });
  const key = JSON.stringify([session.accessToken, params.toString()]);
  return session.canUseWorkspace ? (
    <Save
      key={key}
      context={{ ...context, position }}
      matterId={matterId}
      params={params.toString()}
    />
  ) : null;
}

function Save({
  context,
  matterId,
  params,
}: {
  context: InvestigationContext;
  matterId?: string;
  params: string;
}) {
  const { write, busy, error } = useWrite();
  const status = useWorkspace<{ saved: boolean }>('saved-searches/status?' + params);
  const [added, setAdded] = useState(false);
  const saved = added || status.data?.saved === true;
  return (
    <div className="wk-inline wk-save-search" aria-live="polite">
      <button
        type="button"
        className="f-btn f-btn-secondary"
        data-saved={saved || undefined}
        aria-busy={busy}
        aria-disabled={busy || saved}
        onClick={async () => {
          if (busy || saved) return;
          const result = await write<SavedSearch>('saved-searches', 'POST', {
            context,
            ...(matterId ? { matter_id: matterId } : {}),
          });
          if (result) setAdded(true);
        }}
      >
        {busy ? 'Saving…' : saved ? 'Search saved' : error ? 'Try again' : 'Save search'}
      </button>
      {error && <span role="alert">{error}</span>}
    </div>
  );
}

/** A directory search can be rerun from the same address, including active filters. */
export function DirectorySaveSearch({
  title,
  terms,
  eligible,
  defaults,
}: {
  title: string;
  terms?: string;
  eligible?: boolean;
  defaults?: Record<string, string>;
}) {
  const loc = useLocation();
  const url = new URL(rerunPosition(loc.pathname + loc.search), window.location.origin);
  const query = terms ?? url.searchParams.get('q') ?? '';
  const filters = [...url.searchParams].filter(
    ([key, value]) => value && !['tab', 'view', 'q'].includes(key),
  );
  if (!(eligible ?? (query.trim() || filters.length))) return null;
  for (const [key, value] of Object.entries(defaults ?? {})) {
    if (!url.searchParams.has(key)) url.searchParams.set(key, value);
  }
  const question = title;
  return (
    <SaveSearch
      context={{
        question,
        position: url.pathname + url.search,
        scope: {
          ...Object.fromEntries(url.searchParams),
          displayed_query: query,
          filter_values: filters.filter(([, value]) => value !== query).map(([, value]) => value),
        },
        trail: [],
      }}
    />
  );
}
