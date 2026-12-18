export type Activity = {
  date: string;
  firm: string | null;
  lobbyist: string;
  registration: string;
  activity: string;
  note: string;
  client: string;
  entity_id: string;
  sources: {
    url: string;
    page: number | null;
    label: string;
    locator: string;
  }[];
};

function text(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0;
}

function validSource(source: Activity['sources'][number]) {
  if (!source || !text(source.url) || !text(source.label) || !text(source.locator)) return false;
  if (source.page !== null && !(Number.isSafeInteger(source.page) && source.page > 0)) return false;
  try {
    return new URL(source.url).protocol === 'https:';
  } catch {
    return false;
  }
}

export function validActivity(row: Activity) {
  return (
    !!row &&
    text(row.registration) &&
    /^\d+$/.test(row.registration) &&
    text(row.entity_id) &&
    /^\d+$/.test(row.entity_id) &&
    (row.firm === null || text(row.firm)) &&
    [row.lobbyist, row.client, row.activity, row.note, row.date].every(text) &&
    /^\d{4}-\d{2}-\d{2}$/.test(row.date) &&
    Number.isFinite(Date.parse(row.date)) &&
    new Date(row.date).toISOString().slice(0, 10) === row.date &&
    Array.isArray(row.sources) &&
    row.sources.length > 0 &&
    row.sources.every(validSource)
  );
}
