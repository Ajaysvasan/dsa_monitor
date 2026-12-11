import { useState } from "react";
import { Empty, Panel, Row } from "./ui";
type Point = { label: string; value: number; n?: number };
export function Trend({
  title,
  points,
  unit = "",
}: {
  title: string;
  points: Point[];
  unit?: string;
}) {
  const [at, pick] = useState<number | null>(null);
  const w = 520,
    h = 140,
    pad = 28,
    max = Math.max(1, ...points.map((p) => p.value));
  const x = (i: number) =>
      pad + ((w - 2 * pad) * i) / Math.max(1, points.length - 1),
    y = (v: number) => h - pad - ((h - 2 * pad) * v) / max;
  let chosen = at === null ? points.at(-1) : points[at];
  return (
    <Panel title={title} icon="Analytics">
      {points.length ? (
        <div className="chart">
          <svg viewBox={"0 0 " + w + " " + h} role="img" aria-label={title}>
            {[0, 0.5, 1].map((f) => (
              <g key={f}>
                <line x1={pad} x2={w - pad} y1={y(f * max)} y2={y(f * max)} />
                <text x="0" y={y(f * max) + 3}>
                  {Math.round(f * max)}
                </text>
              </g>
            ))}
            <polyline
              points={points.map((p, i) => x(i) + "," + y(p.value)).join(" ")}
            />
            {points.map((p, i) => (
              <circle
                key={i}
                tabIndex={0}
                cx={x(i)}
                cy={y(p.value)}
                r={at === i ? 5 : 3}
                onFocus={() => pick(i)}
                onMouseEnter={() => pick(i)}
                aria-label={p.label + " " + p.value + unit}
              >
                <title>
                  {p.label} · {p.value}
                  {unit}
                </title>
              </circle>
            ))}
          </svg>
          <small>
            {chosen?.label} · {chosen?.value.toFixed(1)}
            {unit}
            {chosen?.n !== undefined ? " · n=" + chosen.n : ""}
          </small>
        </div>
      ) : (
        <Empty>No qualifying observations in this range.</Empty>
      )}
    </Panel>
  );
}
export function Radar({ topics }: { topics: Row }) {
  const list = Object.entries(topics)
    .sort((a, b) => b[1].n - a[1].n)
    .slice(0, 8);
  const xy = (i: number, f: number) => [
    140 + 78 * f * Math.cos((i * 2 * Math.PI) / list.length - Math.PI / 2),
    100 + 78 * f * Math.sin((i * 2 * Math.PI) / list.length - Math.PI / 2),
  ];
  const polygon = (f: number) =>
    list.map((x, i) => xy(i, f < 0 ? x[1].value / 100 : f).join(",")).join(" ");
  return (
    <Panel title="Topic performance" icon="Analytics">
      {list.length >= 3 ? (
        <div className="chart">
          <svg
            viewBox="0 0 280 210"
            role="img"
            aria-label="Independent solve rate by topic"
          >
            {[0.25, 0.5, 0.75, 1].map((v) => (
              <polygon key={v} points={polygon(v)} />
            ))}
            <polygon className="radar" points={polygon(-1)} />
            {list.map(([topic, v], i) => (
              <g key={topic}>
                <title>
                  {topic} · {v.value}% (n={v.n})
                </title>
                <text textAnchor="middle" x={xy(i, 1.15)[0]} y={xy(i, 1.15)[1]}>
                  {topic}
                </text>
              </g>
            ))}
          </svg>
          <small>
            Independent outcomes / classified attempts · up to eight most
            practiced topics
          </small>
        </div>
      ) : (
        <Empty>
          Three topics with classified attempts unlock this comparison.
        </Empty>
      )}
    </Panel>
  );
}
