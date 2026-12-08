import { useRead } from '../api/read';

function listScope(path: string) {
  const [endpoint, search] = path.split('?');
  const params = new URLSearchParams(search);
  const query = params.get('q') ?? '';
  params.delete('q');
  params.sort();
  return { key: endpoint + '?' + params, query };
}

/** Retain a previous name search only inside the same filing scope and page. */
export function useResearchList<T>(path: string | null, keepPrevious = true) {
  const read = useRead<T>(path, { keepPrevious, sharePending: true });
  const previous =
    read.data && read.dataPath && path && read.dataPath !== path ? listScope(read.dataPath) : null;
  const retainedQuery =
    previous && path && listScope(path).key === previous.key ? previous.query : null;
  const data = read.dataPath === path || retainedQuery !== null ? read.data : null;
  return { ...read, data, retainedQuery };
}
