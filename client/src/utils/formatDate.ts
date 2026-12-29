/** "2026-12-31" as a short day and month in `lang`, e.g. "Dec 31". */
export function formatDay(isoDate: string, lang: string) {
  // Noon, so no time zone can move it to another day.
  return new Date(`${isoDate}T12:00:00`).toLocaleDateString(`${lang}-u-nu-latn`, {
    day: 'numeric',
    month: 'short',
  })
}
