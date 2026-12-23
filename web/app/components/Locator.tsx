// Where one project is: GB drawn as one shape from the map's areas, with a dot at its
// British National Grid point (REPD's x and y, in metres).
import shapes from "~/areas.json";

const outline = shapes.areas.map((a) => a.d).join("");

export function Locator({ x, y, label }: { x: number; y: number; label: string }) {
  const cx = (x - shapes.left) / 1000;
  const cy = (shapes.top - y) / 1000;
  return (
    <svg
      className="locator"
      viewBox={`0 0 ${shapes.width} ${shapes.height}`}
      role="img"
      aria-label={label}
    >
      <path d={outline} className="locator-land" />
      <circle cx={cx} cy={cy} r={28} className="locator-halo" />
      <circle cx={cx} cy={cy} r={11} className="locator-dot" />
    </svg>
  );
}
