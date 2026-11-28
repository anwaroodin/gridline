// Small flat illustrations: wind turbines, solar panels, batteries and the land they sit
// on. Each draws at its own origin (base centre) so it can be placed inside any SVG.

type At = { x?: number; y?: number; s?: number };
const place = ({ x = 0, y = 0, s = 1 }: At) => `translate(${x} ${y}) scale(${s})`;

const Turbine = (p: At) => (
  <g transform={place(p)}>
    <path d="M-1.6 0L-0.7-30H0.7L1.6 0Z" className="ill-white" />
    {[15, 135, 255].map((r) => (
      <path
        key={r}
        d="M0-30C2-34 2-44 0-50C-1-44-1.4-35 0-30Z"
        className="ill-white"
        transform={`rotate(${r} 0 -30)`}
      />
    ))}
    <circle cy="-30" r="1.8" className="ill-ink" />
  </g>
);

const Panel = (p: At) => (
  <g transform={place(p)}>
    <path d="M4 0V-5M22 0V-5" className="ill-stroke" strokeWidth="1.4" />
    <path d="M-2-5L6-17H30L22-5Z" className="ill-panel" />
    <path d="M8.7-9H26.3M3.3-13H24.7M6-5L14-17M14-5L22-17" className="ill-grid" />
  </g>
);

const Battery = (p: At) => (
  <g transform={place(p)}>
    <rect x="-12" y="-14" width="24" height="14" rx="2" className="ill-battery" />
    <rect x="12" y="-10" width="3" height="6" className="ill-ink" />
    <path d="M1-12L-4-6H0L-2-2L4-8H0Z" className="ill-bolt" />
  </g>
);

const Flame = (p: At) => (
  <g transform={place(p)}>
    <rect x="-7" y="-10" width="14" height="10" rx="1.5" className="ill-ink" />
    <path d="M0-12C-5-16-3-21 0-26C1-22 6-19 3-13C2-15 1-16 0-17C-1-15-1-14 0-12Z" className="ill-flame" />
  </g>
);

const Mountain = (p: At) => (
  <g transform={place(p)}>
    <path d="M-18 0L0-24L18 0Z" className="ill-hill-dark" />
    <path d="M-18 0L0-24L-4 0Z" className="ill-hill-light" />
  </g>
);

/** A small icon for a technology, for lists. */
export function TechIcon({ tech }: { tech: string }) {
  const art = tech.includes("wind") ? (
    <Turbine x={20} y={44} s={0.82} />
  ) : tech === "solar" ? (
    <Panel x={6} y={32} />
  ) : tech === "battery" ? (
    <Battery x={20} y={30} s={1.15} />
  ) : tech === "hybrid" ? (
    <>
      <Panel x={3} y={24} s={0.7} />
      <Battery x={29} y={38} s={0.7} />
    </>
  ) : tech === "gas" ? (
    <Flame x={20} y={36} />
  ) : (
    <circle cx="20" cy="22" r="5" className="ill-hill-dark" />
  );
  return (
    <svg className="tech-icon" viewBox="0 0 40 44" aria-hidden="true">
      {art}
    </svg>
  );
}

/** The opening landscape: offshore wind, hills, solar and storage on land. */
export function Scene() {
  return (
    <svg className="scene" viewBox="0 0 520 120" aria-hidden="true">
      <path d="M0 104H520" className="ill-sea-line" />
      {[24, 64, 104].map((x, i) => (
        <path key={x} d={`M${x - 14} ${110 + i}q7-4 14 0t14 0`} className="ill-wave" />
      ))}
      <Turbine x={40} y={102} s={1.5} />
      <Turbine x={88} y={102} s={1.2} />
      <Turbine x={124} y={102} s={0.95} />
      <path
        d="M160 104C190 86 214 80 250 82C300 84 330 70 380 66C430 62 480 72 520 80V104Z"
        className="ill-land"
      />
      <Mountain x={300} y={76} s={1.6} />
      <Mountain x={336} y={72} s={1.2} />
      <Panel x={208} y={96} />
      <Panel x={244} y={94} />
      <Battery x={410} y={84} />
      <Battery x={440} y={86} />
      <Turbine x={478} y={80} s={1.1} />
    </svg>
  );
}
