import { useEffect, useState } from 'react';
import { useResearchSession } from '../auth/session';
import { returnTarget } from '../returnContext';
import { useLocation } from '../router';
import { filingDocument, OriginalFilingCitation } from '../pages/committee/OriginalFilingRows';
import { approvedCopyPath, BOARD_DIRECTORY, FCC_DIRECTORY } from '../sourceLinks';
import { BackLink } from '../ui/parts';

export function SourceDocument({ id, publicCopy = false }: { id: string; publicCopy?: boolean }) {
  const { apiBaseUrl, accessToken } = useResearchSession();
  const location = useLocation();
  const back = returnTarget(location.search) ?? {
    to: publicCopy ? '/media-buys' : '/home',
    name: publicCopy ? 'Media buys' : 'Dashboard',
  };
  const page = Math.max(1, Number(location.searchParams.get('page')) || 1);
  const [result, setResult] = useState<{
    key: string;
    url?: string;
    failed?: boolean;
    missing?: boolean;
    directory?: string;
  }>();
  const [attempt, retry] = useState(0);
  const version = location.searchParams.get('version') || '';
  const path = publicCopy
    ? approvedCopyPath(id)
    : '/api/v1/finance/investigations/documents/' +
      encodeURIComponent(id) +
      (version ? '?version=' + encodeURIComponent(version) : '');
  const key = JSON.stringify([path, apiBaseUrl, accessToken, attempt]);
  const title = publicCopy ? 'Public copy' : 'Original source';
  useEffect(() => {
    const controller = new AbortController();
    let url: string | undefined;
    if (!accessToken || !path) return;
    void fetch(apiBaseUrl + path, {
      headers: { Authorization: 'Bearer ' + accessToken },
      cache: 'no-store',
      redirect: 'error',
      signal: controller.signal,
    })
      .then(async (response) => {
        if (
          response.status === 403 &&
          !publicCopy &&
          !controller.signal.aborted &&
          (id.startsWith('board-') || id.startsWith('fcc-') || id.startsWith('kstp-'))
        ) {
          setResult({ key, directory: id.startsWith('board-') ? BOARD_DIRECTORY : FCC_DIRECTORY });
          return;
        }
        if (!publicCopy && response.status === 404 && !controller.signal.aborted) {
          setResult({ key, missing: true });
          return;
        }
        if (!response.ok || response.redirected) throw Error();
        const blob = await response.blob();
        if (blob.type.split(';')[0] !== 'application/pdf') throw Error();
        if (controller.signal.aborted) return;
        url = URL.createObjectURL(blob);
        setResult({ key, url });
      })
      .catch(() => {
        if (!controller.signal.aborted) setResult({ key, failed: true });
      });
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [id, path, publicCopy, apiBaseUrl, accessToken, key]);
  const shown = result?.key === key ? result : null;
  const src = shown?.url && shown.url + '#page=' + page;
  return (
    <main
      id="main"
      className={publicCopy ? 'f-page inv-main' : 'f-page inv-main inv-original-page'}
    >
      <div className="inv-content">
        <BackLink {...back} />
        {shown?.missing ? (
          <h1 tabIndex={-1} className="inv-original-missing">
            No original page with this address
          </h1>
        ) : !publicCopy && id === filingDocument && (page === 4 || page === 8) && accessToken ? (
          <OriginalFilingCitation
            page={page}
            row={location.searchParams.get('row')}
            version={version}
            originalReady={Boolean(src)}
          />
        ) : (
          <h1 tabIndex={-1}>{title}</h1>
        )}
        {src ? (
          <>
            <a href={src} target="_blank" rel="noreferrer">
              {publicCopy ? 'Open public copy in a new tab' : 'Open original in a new tab'}
            </a>
            <iframe title={title + ', page ' + page} src={src} className="inv-original" />
          </>
        ) : shown?.directory ? (
          <a href={shown.directory} target="_blank" rel="noreferrer">
            View source directory
          </a>
        ) : shown?.missing ? null : !path ? (
          <p role="alert">Couldn’t find this public copy</p>
        ) : shown?.failed ? (
          <div role="alert">
            {publicCopy ? 'Couldn’t open the public copy' : 'Couldn’t open the original'}{' '}
            <button onClick={() => retry((n) => n + 1)}>Try again</button>
          </div>
        ) : (
          <p role="status">{publicCopy ? 'Opening public copy…' : 'Opening original…'}</p>
        )}
      </div>
    </main>
  );
}
