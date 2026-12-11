/** Discovery only. Keep each matching record, its filed name and its ID intact. */
export function matchesNameWords(name: string, query: string): boolean {
  const value = name.toLowerCase();
  const typed = query.trim().toLowerCase();
  if (value.includes(typed)) return true;
  if (/[%_\\]/u.test(typed)) return false;
  const words = typed.match(/[\p{L}\p{N}]+/gu);
  return !!words && words.every((word) => value.includes(word));
}
