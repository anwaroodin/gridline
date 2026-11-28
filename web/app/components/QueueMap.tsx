// GB drawn as NESO's 14 DNO licence areas, merged into the queue's areas and shaded by the
// MW waiting. Plain SVG baked into the page: it shows before any script loads.
import shapes from "~/areas.json";
import { gwRange } from "~/lib/format";
import { areaOf, type Totals, type View } from "~/lib/queue";

type Area = Totals & { partial: boolean };

export function QueueMap({
  view,
  byArea,
  max,
  selected,
  onSelect,
}: {
  view: View;
  byArea: Map<string, Area>;
  max: number; // MW that gets the darkest shade, so months compare on one scale
  selected: string | null;
  onSelect: (area: string) => void;
}) {
  // one path per queue area, so each is one tab stop however many DNO areas it spans
  const paths = new Map<string, string>();
  for (const s of shapes.areas) {
    const a = areaOf(s.code, view);
    paths.set(a, (paths.get(a) ?? "") + s.d);
  }
  return (
    <svg
      className="map"
      viewBox={`0 0 ${shapes.width} ${shapes.height}`}
      role="group"
      aria-label="Map of Great Britain. Select an area to see its projects."
    >
      <defs>
        <pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse">
          <path d="M0 6L6 0" stroke="var(--map-hatch)" strokeWidth="1.3" />
        </pattern>
      </defs>
      {[...paths].map(([area, d]) => {
        const t = byArea.get(area);
        const label = t
          ? `${area}: ${gwRange(t.low, t.high)} GW${t.partial ? ", list incomplete" : ""}`
          : `${area}: no projects listed`;
        const choose = () => onSelect(area);
        return (
          <g
            key={area}
            className="area"
            tabIndex={0}
            role="button"
            aria-pressed={selected === area}
            aria-label={label}
            onClick={choose}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                choose();
              }
            }}
          >
            <title>{label}</title>
            <path d={d} fill={t ? shade(t.high / max) : "var(--map-empty)"} />
            {t?.partial && <path d={d} fill="url(#hatch)" />}
            <path d={d} className="edge" />
          </g>
        );
      })}
    </svg>
  );
}

/** 0..1 -> the light end of the accent ramp to the full accent. */
function shade(f: number) {
  const k = Math.round(Math.max(0, Math.min(1, f)) * 85 + 15);
  return `color-mix(in oklab, var(--accent) ${k}%, var(--map-empty))`;
}
