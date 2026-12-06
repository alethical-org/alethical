import { useEffect, useState } from 'react';
import { useFinanceSession } from '../auth/session';
import { returnTarget } from '../returnContext';
import { useLocation } from '../router';
import { filingDocument, OriginalFilingCitation } from '../pages/committee/OriginalFilingRows';
import { BackLink } from '../ui/parts';

export function SourceDocument({ id }: { id: string }) {
  const { apiBaseUrl, accessToken } = useFinanceSession();
  const location = useLocation();
  const back = returnTarget(location.search) ?? {
    to: '/research',
    name: 'Research',
  };
  const page = Math.max(1, Number(location.searchParams.get('page')) || 1);
  const [result, setResult] = useState<{
    key: string;
    url?: string;
    failed?: boolean;
    mime?: string;
  }>();
  const [attempt, retry] = useState(0);
  const version = location.searchParams.get('version') || '';
  const key = JSON.stringify([id, version, accessToken, attempt]);
  useEffect(() => {
    const controller = new AbortController();
    let url: string | undefined;
    if (!accessToken) return;
    void fetch(
      apiBaseUrl +
        '/api/v1/finance/investigations/documents/' +
        encodeURIComponent(id) +
        (version ? '?version=' + encodeURIComponent(version) : ''),
      {
        headers: { Authorization: 'Bearer ' + accessToken },
        cache: 'no-store',
        signal: controller.signal,
      },
    )
      .then(async (response) => {
        if (!response.ok) throw Error();
        const blob = await response.blob();
        if (controller.signal.aborted) return;
        url = URL.createObjectURL(blob);
        setResult({ key, url, mime: blob.type });
      })
      .catch(() => {
        if (!controller.signal.aborted) setResult({ key, failed: true });
      });
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [id, version, apiBaseUrl, accessToken, key]);
  const shown = result?.key === key ? result : null;
  const src =
    shown?.url && (shown.mime === 'application/pdf' ? shown.url + '#page=' + page : shown.url);
  return (
    <main id="main" className="f-page inv-main">
      <div className="inv-content">
        <BackLink {...back} />
        {!(src && id === filingDocument && (page === 4 || page === 8)) && (
          <h1 tabIndex={-1}>Original source</h1>
        )}
        {src ? (
          <>
            {id === filingDocument && (page === 4 || page === 8) && (
              <OriginalFilingCitation
                page={page}
                row={location.searchParams.get('row')}
                version={version}
              />
            )}
            <a href={src} target="_blank" rel="noreferrer">
              Open original in a new tab
            </a>
            <iframe title={'Original source, page ' + page} src={src} className="inv-original" />
          </>
        ) : shown?.failed ? (
          <div role="alert">
            Couldn’t open the original{' '}
            <button onClick={() => retry((n) => n + 1)}>Try again</button>
          </div>
        ) : (
          <p role="status">Opening original…</p>
        )}
      </div>
    </main>
  );
}
