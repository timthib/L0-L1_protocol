import katex from "katex";
import "katex/dist/katex.min.css";
import { useMemo } from "react";
import { METRICS, type MetricId } from "../content/notation";

/** Render TeX with KaTeX. Inline by default; `block` for a displayed equation. */
export function TeX({ tex, block }: { tex: string; block?: boolean }) {
  const html = useMemo(() => katex.renderToString(tex, { displayMode: !!block, throwOnError: false, strict: false }), [tex, block]);
  return block ? <div className="tex-block" dangerouslySetInnerHTML={{ __html: html }} /> : <span className="tex" dangerouslySetInnerHTML={{ __html: html }} />;
}

/** Text with inline math between $…$. */
export function MathText({ text }: { text: string }) {
  const parts = text.split(/(\$[^$]+\$)/g);
  return (
    <>
      {parts.map((p, i) => (p.startsWith("$") && p.endsWith("$") && p.length > 2 ? <TeX key={i} tex={p.slice(1, -1)} /> : <span key={i}>{p}</span>))}
    </>
  );
}

/** What a plot or table shows: the metric, its formula, and how it is computed. */
export function MetricNote({ ids, title }: { ids: MetricId[]; title?: string }) {
  return (
    <aside className="metric-note">
      {title ? <p className="metric-note-title">{title}</p> : null}
      {ids.map((id) => {
        const m = METRICS[id];
        return (
          <div key={id} className="metric-item">
            <p className="metric-name">
              <MathText text={m.name} />
            </p>
            <TeX tex={m.tex} block />
            <p className="metric-how">
              <MathText text={m.how} />
            </p>
          </div>
        );
      })}
    </aside>
  );
}
