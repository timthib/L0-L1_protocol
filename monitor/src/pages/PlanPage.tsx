import { useMemo, useState } from "react";
import { Marked } from "marked";
import planText from "../plan/test_plan.md?raw";
import source from "../plan/plan_source.json";
import { DEVIATIONS, HASHES, REPO, RQS, RUN_LOG } from "../content/study";
import { RqCard } from "../components/RQ";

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

function renderSections(text: string): { intro: string; sections: { id: string; n: string; label: string; html: string }[] } {
  const body = text.replace(/^# .*\n/, "");
  const parts = body.split(/\n(?=## )/);
  const intro = render(parts[0].startsWith("## ") ? "" : parts.shift() ?? "").html;
  const sections = parts.map((part) => {
    const first = part.split("\n", 1)[0].replace(/^## /, "");
    const m = first.match(/^(\d+)\.\s*(.*)$/);
    const rest = part.slice(part.indexOf("\n") + 1);
    return { id: `plan-${slug(first)}`, n: m ? m[1] : "", label: m ? m[2] : first, html: render(rest).html };
  });
  return { intro, sections };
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
            Both one-sided 95% upper bounds, from the task bootstrap and from the two-level bootstrap, are below δ =
            log 1.05, a 5% improvement in MASE.
          </p>
        </div>
        <p className="decision-out mid">Yes: "no gain of 5% or more, at this budget, on these tasks"</p>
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
  const { intro, sections } = useMemo(() => renderSections(planText), []);
  const before = DEVIATIONS.filter((d) => !["D-13", "D-14", "D-15"].includes(d.id));
  const after = DEVIATIONS.filter((d) => ["D-13", "D-14", "D-15"].includes(d.id));
  const [all, setAll] = useState(false);
  return (
    <>
      <header className="page-head">
        <p className="eyebrow">Pre-registration</p>
        <h1>The plan, fixed before the search</h1>
        <p className="lede">
          Four research questions, each with its metric, how it is measured and how it is read, all written and hashed
          before the search began. After the hash nobody can change a metric, a test, an arm or the number of runs
          because of what the results look like.
        </p>
      </header>

      <section className="section" id="questions">
        <header className="section-head">
          <h2>Research questions</h2>
          <p className="section-lede">
            First one claim: is the protocol useful (Q1). Then how the protocol behaves: does the feedback help, does
            searching longer help, are the models strong, does the election pick well. B.7 is reported whatever Q1 shows.
            Each question names the analysis of the hashed plan it maps to, so it can be checked against the hash.
            Anything not in that plan is marked exploratory.
          </p>
        </header>
        <nav className="rq-nav" aria-label="Questions">
          {RQS.map((q) => (
            <a key={q.id} href={`#rq-${q.id.toLowerCase().replace(".", "")}`}>
              {q.id} · {q.short}
            </a>
          ))}
        </nav>
        <div className="rq-list">
          {RQS.map((q) => (
            <RqCard key={q.id} rq={q} />
          ))}
        </div>
      </section>

      <section className="section">
        <header className="section-head">
          <h2>How Q1 is read (RQ1 in the plan)</h2>
          <p className="section-lede">The decision rule, in the order the plan applies it.</p>
        </header>
        <DecisionRule />
      </section>

      <section className="section" id="changes">
        <header className="section-head">
          <h2>What changed during and after the search</h2>
          <p className="section-lede">
            Paris time. Changes made before the search started cannot have been steered by its results; the ones made
            during or after it are the ones a reader should check. Orange: a change to the study. Red: an outage. Every
            change was decided before anyone saw a sealed score.
          </p>
        </header>
        <p className="runlog-legend">
          <span className="c">Change (deviation)</span>
          <span className="s">Outage</span>
          <span>Milestone</span>
        </p>
        <ol className="runlog">
          {RUN_LOG.map((e) => (
            <li key={e.when + e.what} className={e.kind}>
              <time>{e.when}</time>
              <p>{e.what}</p>
            </li>
          ))}
        </ol>
        <ul className="deviations compact">
          {after.map((d) => (
            <li key={d.id}>
              <a href={d.href} className="dev-id">
                {d.id}
              </a>{" "}
              full record
            </li>
          ))}
        </ul>
        <button type="button" className="button ghost" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? "Hide" : "Show"} the {before.length} changes made before the search
        </button>
        {all ? (
          <ol className="deviations">
            {before.map((d) => (
              <li key={d.id}>
                <a href={d.href} className="dev-id">
                  {d.id}
                </a>
                <span className="dev-when">{d.when}</span>
                <p>{d.title}</p>
              </li>
            ))}
          </ol>
        ) : null}
      </section>

      <section className="section" id="full-plan">
        <header className="section-head">
          <h2>The hashed plan</h2>
          <p className="section-lede">
            The full text, section by section, exactly as hashed: <code>{meta.source_path}</code> at commit{" "}
            <a href={`${REPO}/commit/${meta.git_commit}`}>
              <code>{meta.git_commit.slice(0, 7)}</code>
            </a>
            . SHA-256 of the text: <code className="hash inline">{meta.sha256}</code>
          </p>
        </header>
        <div className="plan-sections">
          <details className="plan-sec">
            <summary>
              <span className="plan-sec-n">·</span> What this file is
            </summary>
            <article className="plan-text" dangerouslySetInnerHTML={{ __html: intro }} />
          </details>
          {sections.map((sec) => (
            <details key={sec.id} className="plan-sec" id={sec.id}>
              <summary>
                <span className="plan-sec-n">{sec.n || "·"}</span> {sec.label}
              </summary>
              <article className="plan-text" dangerouslySetInnerHTML={{ __html: sec.html }} />
            </details>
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
    </>
  );
}
