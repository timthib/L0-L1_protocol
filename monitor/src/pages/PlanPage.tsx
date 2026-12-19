import { useMemo } from "react";
import { Marked } from "marked";
import planText from "../plan/test_plan.md?raw";
import source from "../plan/plan_source.json";

type PlanSource = {
  stage: "draft" | "hashed";
  source_path: string;
  git_ref: string;
  git_commit: string;
  sha256: string;
  lock_path?: string;
  test_plan_hash?: string;
  lock_created_utc?: string | null;
};

/** From the launch record in SERVER_LOG.md on grok/test-plan-lock. The plan text keeps its planned start. */
const SEARCH_STARTED = "19 Dec 2026, 10:38 CST";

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
        return `<h${depth} id="${id}">${inner}</h${depth}>\n`;
      },
      table(token) {
        // Wrap tables so they scroll sideways on a phone instead of widening the page.
        const head = token.header
          .map((cell) => `<th>${this.parser.parseInline(cell.tokens)}</th>`)
          .join("");
        const rows = token.rows
          .map((row) => `<tr>${row.map((cell) => `<td>${this.parser.parseInline(cell.tokens)}</td>`).join("")}</tr>`)
          .join("");
        return `<div class="table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${rows}</tbody></table></div>\n`;
      },
    },
  });
  const html = marked.parse(text, { async: false });
  return { html, toc };
}

export function PlanPage() {
  const { html, toc } = useMemo(() => render(planText), []);
  const hashed = meta.stage === "hashed";
  return (
    <div className="plan-page">
      <header className="page-head">
        <h1>Test plan</h1>
      </header>
      <aside className={`plan-banner${hashed ? " hashed" : ""}`} role="note">
        {hashed ? (
          <p>
            <strong>Hashed plan.</strong> This is the text the test plan hash pins. Nothing in it
            changes after the hash; a later change is logged as a deviation. The search started on{" "}
            {SEARCH_STARTED}; the plan's "planned search start" is left as hashed.
          </p>
        ) : (
          <p>
            <strong>Draft validated by Tim on 18 Dec 2026; the hashed plan replaces it after the
            launch lock.</strong>
          </p>
        )}
        <dl className="plan-source">
          <div>
            <dt>Source</dt>
            <dd>
              <code>{meta.source_path}</code> at commit <code>{meta.git_commit.slice(0, 12)}</code>
              {hashed ? (
                <>
                  , tag <code>{meta.git_ref}</code>
                </>
              ) : null}
            </dd>
          </div>
          <div>
            <dt>SHA-256 of this text</dt>
            <dd>
              <code className="hash">{meta.sha256}</code>
            </dd>
          </div>
          {hashed && meta.test_plan_hash ? (
            <div>
              <dt>TEST_PLAN_HASH</dt>
              <dd>
                <code className="hash">{meta.test_plan_hash}</code>
              </dd>
            </div>
          ) : null}
        </dl>
      </aside>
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
    </div>
  );
}
