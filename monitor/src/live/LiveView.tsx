import { useEffect, useState } from "react";
import { loadLive } from "../data/loadFeed";
import { num } from "../results/format";
import { asLive, type Caps, type LiveRun, type Spend } from "./types";

function place(run: { fold?: string | null; arm?: string; run?: string | null }): string {
  const parts = [run.fold, run.arm, run.run].filter((part) => part);
  return parts.join(" / ") || "run";
}

function recorded(value: number | null | undefined, digits = 4): string {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "not recorded";
  }
  return value.toLocaleString("en-US", { maximumFractionDigits: digits });
}

function against(spent: number | null | undefined, cap: number | null | undefined, digits = 4): string {
  const spendText = recorded(spent, digits);
  if (spendText === "not recorded") {
    return spendText;
  }
  if (typeof cap !== "number" || !Number.isFinite(cap)) {
    return spendText;
  }
  return `${spendText} of ${recorded(cap, digits)}`;
}

function SpendBlock({ spend, caps }: { spend: Spend | null | undefined; caps: Caps | null | undefined }) {
  if (!spend) {
    return <p>Spend is not recorded.</p>;
  }
  return (
    <ul>
      <li>Tokens: {against(spend.tokens, caps?.tokens, 0)}</li>
      <li>
        GPU-hours: {against(spend.gpu_hours, caps?.gpu_seconds == null ? null : caps.gpu_seconds / 3600)}
        {" "}
        (raw GPU-seconds {recorded(spend.gpu_seconds, 1)}
        {typeof caps?.gpu_seconds === "number" ? `, cap ${recorded(caps.gpu_seconds, 1)}` : ""})
      </li>
      <li>
        CPU-minutes:{" "}
        {against(
          spend.cpu_minutes,
          caps?.cpu_core_seconds == null ? null : caps.cpu_core_seconds / 60,
        )}
        {" "}
        (raw CPU core-seconds {recorded(spend.cpu_core_seconds, 1)}
        {typeof caps?.cpu_core_seconds === "number" ? `, cap ${recorded(caps.cpu_core_seconds, 1)}` : ""})
      </li>
    </ul>
  );
}

function RunCard({ run }: { run: LiveRun }) {
  const checks = run.checks ?? {};
  const drill = run.drilldown ?? {};
  const state = run.state ?? "not_started";
  return (
    <article className="panel">
      <h2>
        {place(run)}{" "}
        <span className={`state state-${state}`}>{state.replace("_", " ")}</span>
      </h2>
      <p className="muted">
        {run.run_id ? `Run id ${run.run_id}. ` : ""}
        {run.task ? `Task ${run.task}. ` : ""}
        {run.elected ? `Elected ${run.elected}. ` : ""}
        {typeof run.llm_calls === "number" ? `LLM calls ${run.llm_calls}.` : ""}
      </p>
      <h3>Spend</h3>
      <SpendBlock spend={run.spend} caps={run.caps} />
      <p>
        Gateway token count: {recorded(run.gateway_tokens, 0)}. This is the log total, not a second
        budget.
      </p>
      <h3>T_train</h3>
      {(run.train ?? []).length === 0 ? (
        <p>No T_train score with a recorded bank.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Framework</th>
              <th className="num">J_sel</th>
              <th className="num">Overfit gap</th>
              <th className="num">Selection gap</th>
            </tr>
          </thead>
          <tbody>
            {(run.train ?? []).map((row) => (
              <tr key={row.name ?? "framework"}>
                <td>{row.name ?? "—"}</td>
                <td className="num">{num(row.j_sel)}</td>
                <td className="num">{num(row.overfit_gap)}</td>
                <td className="num">{num(row.selection_gap)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <h3>Harness checks</h3>
      <table>
        <caption>Pass or fail only when a sidecar recorded it</caption>
        <tbody>
          <tr>
            <th>Valid output</th>
            <td>{checks.valid_output ?? "not recorded"}</td>
          </tr>
          <tr>
            <th>5% re-run</th>
            <td>{checks.rerun_5pct ?? "not recorded"}</td>
          </tr>
          <tr>
            <th>Leakage</th>
            <td>{checks.leakage ?? "not recorded"}</td>
          </tr>
          <tr>
            <th>Bit-identical</th>
            <td>{checks.bit_identical ?? "not recorded"}</td>
          </tr>
        </tbody>
      </table>
      <h3>Drill-down</h3>
      {(drill.frameworks ?? []).map((framework) => (
        <details key={framework.name}>
          <summary>
            {framework.name}{" "}
            <span className="muted">{framework.content_hash ?? "no content hash"}</span>
          </summary>
          {framework.source ? <p>Source: {framework.source}</p> : null}
          <h4>framework.py</h4>
          <pre>{framework.framework_py ?? "absent"}</pre>
          <h4>prompts.md</h4>
          <pre>{framework.prompts_md ?? "absent"}</pre>
          <h4>config.yaml</h4>
          <pre>{framework.config_yaml ?? "absent"}</pre>
        </details>
      ))}
      {(drill.completions ?? []).map((call) => (
        <details key={call.name}>
          <summary>{call.name}</summary>
          <pre>{call.text}</pre>
        </details>
      ))}
      <details>
        <summary>agent_report.txt</summary>
        <pre>{drill.agent_report ?? "absent"}</pre>
      </details>
      <details>
        <summary>final_report.txt</summary>
        <pre>{drill.final_report ?? "absent"}</pre>
      </details>
      <details>
        <summary>Registry identities, T_train only</summary>
        {(drill.registry ?? []).length === 0 ? <p>No T_train registry row.</p> : null}
        {(drill.registry ?? []).map((row, index) => (
          <pre key={index}>{JSON.stringify(row.identity ?? {}, null, 2)}</pre>
        ))}
      </details>
    </article>
  );
}

export function LiveView() {
  const [raw, setRaw] = useState<unknown | null | undefined>(undefined);

  useEffect(() => {
    let cancelled = false;
    loadLive().then((value) => {
      if (!cancelled) {
        setRaw(value);
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  if (raw === undefined) {
    return <p className="muted">Looking for the feed.</p>;
  }
  if (raw === null) {
    return (
      <section className="live">
        <h1>Live run</h1>
        <p className="waiting">The feed is not published yet.</p>
      </section>
    );
  }
  const feed = asLive(raw);
  if (!feed) {
    return (
      <section className="live">
        <h1>Live run</h1>
        <p className="waiting">The feed could not be read.</p>
      </section>
    );
  }
  const errors = feed.errors ?? {};
  return (
    <section className="live">
      <h1>Live run</h1>
      <p className="muted">
        T_eval scores are not in this feed. The harness checks stay &quot;not recorded&quot; until a
        sidecar writes them. This page does not read the sealed window.
      </p>
      <section className="panel">
        <h2>Errors</h2>
        <p>Failed submits: {(errors.failed_submits ?? []).length}</p>
        <ul>
          {(errors.failed_submits ?? []).map((row, index) => (
            <li key={index}>
              {place(row)} submit {row.index}
            </li>
          ))}
        </ul>
        <p>Gateway API errors: {(errors.gateway_api_errors ?? []).length}</p>
        <ul>
          {(errors.gateway_api_errors ?? []).map((row, index) => (
            <li key={index}>
              {place(row)} status {row.status} × {row.count}
            </li>
          ))}
        </ul>
        <p>Runs with files and no summary: {(errors.runs_without_summary ?? []).length}</p>
        <ul>
          {(errors.runs_without_summary ?? []).map((row, index) => (
            <li key={index}>{place(row)}</li>
          ))}
        </ul>
      </section>
      {(feed.runs ?? []).length === 0 ? <p>No runs in the feed.</p> : null}
      {(feed.runs ?? []).map((run) => (
        <RunCard key={place(run)} run={run} />
      ))}
    </section>
  );
}
