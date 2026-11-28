// The three steps behind the dataset, and the stack.
export function HowItWorks() {
  const steps = [
    {
      title: "Archive every release",
      text: "The official lists overwrite themselves. Gridline keeps each release, twice weekly for the national list and monthly for the regional ones, so every change can be traced.",
    },
    {
      title: "Link projects across lists",
      text: "Matching rules give each project one ID across the national and regional lists. In a hand-checked sample, 98.6% of links are correct.",
    },
    {
      title: "Publish openly",
      text: "The dataset is rebuilt every day and free to download. This site is generated from the same files.",
      link: { to: "https://github.com/anwaroodin/gridline/releases/tag/data", text: "Download the data" },
    },
  ];
  return (
    <section className="section" aria-labelledby="how">
      <header className="section-head">
        <h2 id="how">How it works</h2>
      </header>
      <ol className="how">
        {steps.map((s, i) => (
          <li key={s.title}>
            <span className="how-num" aria-hidden="true">
              {i + 1}
            </span>
            <h3>{s.title}</h3>
            <p>
              {s.text} {s.link && <a href={s.link.to}>{s.link.text}</a>}
            </p>
          </li>
        ))}
      </ol>
      <p className="stack">
        Built with Python and Polars for the data pipeline, and TypeScript with React Router
        for this site, served as static files from Cloudflare.{" "}
        <a href="https://github.com/anwaroodin/gridline">View the source on GitHub</a>.
      </p>
    </section>
  );
}
