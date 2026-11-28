// The shapes of web/data/*.json, as `gridline site` writes them

export type QueueRow = {
  month: string; // first day of the month, ISO
  technology: string;
  area: string;
  connection: "national grid" | "local network";
  gate: string; // 1, 2, blank or regional
  rows: number;
  naive_mw: number;
  staged_mw: number;
  once_certain_mw: number; // counted once, certain links only: the larger figure
  once_possible_mw: number; // possible matches taken off too: the smaller figure
  coverage: string; // the registers that fed this row, comma-separated
  partial: boolean;
};

export type Release = { register: string; snapshot_id: string; published: string };
