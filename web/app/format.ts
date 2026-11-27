/** 634,312.5 MW -> "634.3" (GW, one decimal). */
export const gw = (mw: number) => (mw / 1000).toFixed(1);

/** A low-high GW range, or one figure when both ends round the same. */
export const gwRange = (low: number, high: number) =>
  gw(low) === gw(high) ? gw(low) : `${gw(low)} to ${gw(high)}`;

/** "2026-11-01" -> "November 2026". */
export const monthName = (iso: string) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });

/** "2026-11-19" -> "19 Nov 2026". */
export const day = (iso: string) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });

export const sum = <T>(rows: T[], f: (r: T) => number) =>
  rows.reduce((s, r) => s + f(r), 0);
