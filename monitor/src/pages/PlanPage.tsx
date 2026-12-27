import { useMemo, useState } from "react";
import { Marked } from "marked";
import planText from "../plan/test_plan.md?raw";
import source from "../plan/plan_source.json";
import { ALWAYS_REPORTED, DEVIATIONS, HASHES, REPO } from "../content/study";

type PlanSource = {
  stage: "draft" | "hashed";
  source_path: string;
  git_ref: string;
  git_commit: string;
  sha256: string;
  test_plan_hash?: string;
};

const meta = source as PlanSource;

function slug(text: string): string {
  return text
    .toLowerCase()
    .replace(/<[^>]+>/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

function render(text: string): { html: string; toc: { id: string; label: string }[] } {
  const toc: { id: string; label: string }[] = [];
  const marked = new Marked({ gfm: true });
  marked.use({
    renderer: {
      heading({ tokens, depth }) {
        const inner = this.parser.parseInline(tokens);
        const label = inner.replace(/<[^>]+>/g, "");
        const id = `plan-${slug(label)}`;
        if (depth === 2) {
          toc.push({ id, label });
        }
        return `<h${depth + 1} id="${id}">${inner}</h${depth + 1}>\n`;
      },
      table(token) {
        const head = token.header.map((cell) => `<th>${this.parser.parseInline(cell.tokens)}</th>`).join("");
        const rows = token.rows
          .map((row) => `<tr>${row.map((cell) => `<td>${this.parser.parseInline(cell.tokens)}</td>`).join("")}</tr>`)
          .join("");
        return `<div class="table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${rows}</tbody></table></div>\n`;
      },
    },
  });
  // The plan's own H1 is replaced by this page's heading.
  const body = text.replace(/^# .*\n/, "");
  const html = marked.parse(body, { async: false });
  return { html, toc };
}

function DecisionRule() {
  return (
    <figure className="decision" aria-label="How the headline result is read">
      <div className="decision-step">
        <span className="decision-n">1</span>
        <div>
          <h4>Is the gain settled?</h4>
          <p>All three must hold:</p>
          <ul>
            <li>the exact sign-flip test over all 2<sup>15</sup> sign patterns passes at α = 0.05, one-sided;</li>
            <li>the two-level bootstrap 95% interval (runs within folds, then sources) excludes 0;</li>
            <li>the mean difference is positive in each of the three folds.</li>
          </ul>
        </div>
        <p className="decision-out yes">Yes: "guided search is more efficient"</p>
      </div>
      <div className="decision-step">
        <span className="decision-n">2</span>
        <div>
          <h4>Otherwise, is a meaningful gain ruled out?</h4>
          <p>
            Both one-sided 95% upper bounds, from the source bootstrap and from the two-level bootstrap, are below δ =
            log 1.05, a 5% improvement in MASE.
          </p>
        </div>
        <p className="decision-out mid">Yes: "no gain of 5% or more, at this budget, on these sources"</p>
      </div>
      <div className="decision-step">
        <span className="decision-n">3</span>
        <div>
          <h4>Otherwise</h4>
          <p>The result is unresolved. The smallest gain the design rules out is reported in every case.</p>
        </div>
        <p className="decision-out no">"Unresolved"</p>
      </div>
      <figcaption>
        The same three readings are given for guided search against search without feedback, as the secondary
        comparison. If the sign-flip passes but another check fails, both are reported and the gain is not called
        settled.
      </figcaption>
    </figure>
  );
}

export function PlanPage() {
  const { html, toc } = useMemo(() => render(planText), []);
  const [open, setOpen] = useState(false);
  return (
    <>
      <header className="page-head">
        <p className="eyebrow">Pre-registration</p>
        <h1>The plan, fixed before the search</h1>
        <p className="lede">
          After the hash, nobody can change a metric, a test, an arm or the number of runs because of what the results
          look like. A reviewer can check every hash against the files in the repository.
        </p>
      </header>

      <section className="section">
        <header className="section-head">
          <h2>The one primary test</h2>
          <p className="section-lede">
            Guided search against independent sampling, on the sealed score J<sub>0</sub>, one-sided. For each run and
            test source, the difference between the two arms' elected frameworks; averaged over the 8 runs, then over the
            15 sources.
          </p>
        </header>
        <DecisionRule />
      </section>

      <section className="section">
        <header className="section-head">
          <h2>Reported whatever the test shows</h2>
          <p className="section-lede">
            The plan expected a null result to be likely and was written for it. These are reported with the same
            prominence in every outcome.
          </p>
        </header>
        <div className="grid-cards">
          {ALWAYS_REPORTED.map((r) => (
            <div key={r.title} className="mini-card">
              <h3>{r.title}</h3>
              <p>{r.body}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="section">
        <header className="section-head">
          <h2>Hashes</h2>
          <p className="section-lede">
            Three hashes at three moments: the plan before the search, the launch lock when the search starts, and the
            test-phase lock before the first test run.
          </p>
        </header>
        <div className="hashes">
          {HASHES.map((h) => (
            <div key={h.label} className="hash-row">
              <div>
                <h3>{h.label}</h3>
                <p>{h.note}</p>
              </div>
              <code className="hash">{h.value}</code>
              {h.href ? (
                <a href={h.href} className="small-link">
                  Lock file
                </a>
              ) : null}
            </div>
          ))}
        </div>
      </section>

      <section className="section" id="deviations">
        <header className="section-head">
          <h2>Deviations</h2>
          <p className="section-lede">
            Every departure from the plan, with the date it was decided. Each was recorded before anyone saw a
            sealed score.
          </p>
        </header>
        <ol className="deviations">
          {DEVIATIONS.map((d) => (
            <li key={d.id}>
              <a href={d.href} className="dev-id">
                {d.id}
              </a>
              <span className="dev-when">{d.when}</span>
              <p>{d.title}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="section" id="full-plan">
        <header className="section-head">
          <h2>The hashed plan, in full</h2>
          <p className="section-lede">
            <code>{meta.source_path}</code> at commit{" "}
            <a href={`${REPO}/commit/${meta.git_commit}`}>
              <code>{meta.git_commit.slice(0, 7)}</code>
            </a>
            . SHA-256 of this text: <code className="hash inline">{meta.sha256}</code>
          </p>
        </header>
        <button type="button" className="button ghost" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Hide the plan text" : "Read the plan text"}
        </button>
        {open ? (
          <div className="plan-layout">
            <nav className="plan-toc" aria-label="Plan sections">
              <ol>
                {toc.map((entry) => (
                  <li key={entry.id}>
                    <a href={`#${entry.id}`}>{entry.label}</a>
                  </li>
                ))}
              </ol>
            </nav>
            <article className="plan-text" dangerouslySetInnerHTML={{ __html: html }} />
          </div>
        ) : null}
      </section>
    </>
  );
}
