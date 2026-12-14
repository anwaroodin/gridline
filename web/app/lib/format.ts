/** 634,312.5 MW -> "634.3" (GW, one decimal); a sliver shows as "<0.1", not "0.0". */
export const gw = (mw: number) => (mw > 0 && mw < 50 ? "<0.1" : (mw / 1000).toFixed(1));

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

/** "2033-10-31" -> "Oct 2033": a date to connect, which is never more precise than that. */
export const due = (iso: string) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", {
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });

/** "accepted to connect" -> "Accepted to connect". */
export const label = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
