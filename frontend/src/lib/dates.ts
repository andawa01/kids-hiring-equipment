// Backend uses inclusive dates: a booking 10-12 Nov holds the 10th, 11th and 12th.
// One booking ending the 12th and one starting the 13th are back-to-back.

export function parseISODate(s: string): Date {
  const parts = s.split('-').map(Number)
  const y = parts[0] ?? 0
  const m = parts[1] ?? 1
  const d = parts[2] ?? 1
  return new Date(y, m - 1, d)
}

export function formatISODate(d: Date): string {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

export function inclusiveDays(start: string, end: string): number {
  const s = parseISODate(start)
  const e = parseISODate(end)
  return Math.round((e.getTime() - s.getTime()) / 86400000) + 1
}
