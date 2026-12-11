interface Point {
  c?: string;
  l0?: number | null;
  no_feedback?: number | null;
}

function finite(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

export function Curves({
  points,
  leftLabel,
  rightLabel,
}: {
  points: Point[];
  leftLabel: string;
  rightLabel: string;
}) {
  const ys = points.flatMap((point) => [point.l0, point.no_feedback]).filter(finite);
  if (ys.length === 0) {
    return <p className="waiting">This figure is waiting for the sealed batch.</p>;
  }
  const width = 640;
  const height = 280;
  const pad = { left: 48, right: 16, top: 16, bottom: 36 };
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;
  let min = Math.min(...ys);
  let max = Math.max(...ys);
  if (min === max) {
    min -= 1;
    max += 1;
  }
  const span = max - min;
  const xAt = (index: number) =>
    pad.left + (points.length === 1 ? innerW / 2 : (index / (points.length - 1)) * innerW);
  const yAt = (value: number) => pad.top + ((max - value) / span) * innerH;
  const pathFor = (key: "l0" | "no_feedback") => {
    let started = false;
    const parts: string[] = [];
    points.forEach((point, index) => {
      const value = point[key];
      if (!finite(value)) {
        return;
      }
      parts.push(`${started ? "L" : "M"} ${xAt(index)} ${yAt(value)}`);
      started = true;
    });
    return parts.join(" ");
  };

  const ticks = [max, (max + min) / 2, min];
  return (
    <figure>
      <svg className="chart" viewBox={`0 0 ${width} ${height}`} role="img">
        {ticks.map((tick) => (
          <g key={tick}>
            <line
              x1={pad.left}
              x2={width - pad.right}
              y1={yAt(tick)}
              y2={yAt(tick)}
              stroke="#e4ddd0"
            />
            <text x={pad.left - 8} y={yAt(tick) + 4} textAnchor="end" fontSize="12" fill="#5c564c">
              {tick.toLocaleString("en-US", { maximumFractionDigits: 3 })}
            </text>
          </g>
        ))}
        <path d={pathFor("l0")} fill="none" stroke="#1f4d3a" strokeWidth="2.5" />
        <path d={pathFor("no_feedback")} fill="none" stroke="#8a3412" strokeWidth="2.5" />
        {points.map((point, index) => (
          <text
            key={point.c ?? index}
            x={xAt(index)}
            y={height - 12}
            textAnchor="middle"
            fontSize="12"
            fill="#5c564c"
          >
            {point.c ?? String(index + 1)}
          </text>
        ))}
      </svg>
      <figcaption className="legend">
        <span>
          <i className="swatch" style={{ background: "#1f4d3a" }} />
          {leftLabel}
        </span>
        <span>
          <i className="swatch" style={{ background: "#8a3412" }} />
          {rightLabel}
        </span>
      </figcaption>
    </figure>
  );
}
