export type Segment = { text: string; match: boolean };

/**
 * Splits `text` around the first case-insensitive occurrence of `query`, so the matched
 * part can be emphasized in search suggestions. No match -> one plain segment.
 */
export function highlight(text: string, query: string): Segment[] {
  const needle = query.trim().toLocaleLowerCase();
  if (!needle) return [{ text, match: false }];
  const haystack = text.toLocaleLowerCase();
  const start = haystack.indexOf(needle);
  // Lowercasing can change string length for a few scripts; then skip highlighting.
  if (start < 0 || haystack.length !== text.length) return [{ text, match: false }];
  const end = start + needle.length;
  return [
    { text: text.slice(0, start), match: false },
    { text: text.slice(start, end), match: true },
    { text: text.slice(end), match: false },
  ].filter((s) => s.text);
}
