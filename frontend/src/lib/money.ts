// Money is sent by the backend as JSON numbers (e.g. 3500.0), never strings.
// See docs/API_CONTRACT.md: "Money: JSON numbers with 2 decimals".

export function formatMoney(value: number, currency = 'KES'): string {
  return new Intl.NumberFormat('en-KE', {
    style: 'currency',
    currency,
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value)
}

export function roundMoney(value: number): number {
  return Math.round(value * 100) / 100
}
