import { useEffect, useState, type ReactNode } from "react";
import { loadResults } from "../data/loadFeed";
import { Curves } from "./Curves";
import { interval, num, readingLine } from "./format";
import { asResults, type MainTable, type ResultsFile } from "./types";

const WAITING = "This figure is waiting for the sealed batch.";

function Frame({
  title,
  intro,
  children,
  empty,
}: {
  title: string;
  intro: string;
  children?: ReactNode;
  empty?: boolean;
}) {
  return (
    <section className="frame">
      <h2>{title}</h2>
      <p className="muted">{intro}</p>
      {empty ? <p className="waiting">{WAITING}</p> : children}
    </section>
  );
}

function MainTableView({ table }: { table: MainTable }) {
  const rows = table.rows ?? [];
  if (rows.length === 0 && typeof table.gbm_s !== "number") {
    return <p className="waiting">{WAITING}</p>;
  }
  return (
    <>
      <p>
        Gradient-boosting s, beside the means: <strong className="num">{num(table.gbm_s)}</strong>
        . Delta = log 1.05 is marked on the log-gap. The ratio is present only where the analysis
        program included it.
      </p>
      <table>
        <caption>J0 and P, unweighted mean over 15 clusters</caption>
        <thead>
          <tr>
            <th>Arm</th>
            <th className="num">J0</th>
            <th className="num">Failure rate</th>
            <th className="num">P</th>
            <th className="num">Log-gap ratio</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.arm ?? "arm"}>
              <td>{row.arm ?? "—"}</td>
              <td className="num">{num(row.j0)}</td>
              <td className="num">{num(row.failure_rate)}</td>
              <td className="num">{num(row.p)}</td>
              <td className="num">
                {typeof row.log_gap_ratio === "number" ? num(row.log_gap_ratio) : (row.log_gap_note ?? "—")}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function hasPoints(points: { l0?: number | null; no_feedback?: number | null }[] | undefined): boolean {
  return Boolean(
    points?.some(
      (point) => typeof point.l0 === "number" || typeof point.no_feedback === "number",
    ),
  );
}

export function ResultFrames() {
  const [raw, setRaw] = useState<unknown | null | undefined>(undefined);
  const [sample, setSample] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const published = await loadResults();
      if (published) {
        if (!cancelled) {
          setSample(false);
          setRaw(published);
        }
        return;
      }
      if (import.meta.env.DEV) {
        const mod = await import("../dev/loadSample");
        const filled = await mod.loadSample();
        if (!cancelled) {
          setSample(Boolean(filled));
          setRaw(filled);
        }
        return;
      }
      if (!cancelled) {
        setSample(false);
        setRaw(null);
      }
    })().catch(() => {
      if (!cancelled) {
        setSample(false);
        setRaw(null);
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  if (raw === undefined) {
    return <p className="muted">Looking for the sealed batch.</p>;
  }

  const file: ResultsFile | null = asResults(raw);
  const rq1 = file?.rq1;
  const b7 = file?.b7_overstatement;
  const rq4 = file?.rq4;
  const rq2 = file?.rq2;
  const rq3 = file?.rq3;
  const diversity = file?.diversity;

  return (
    <div className="results-board">
      <h1>Pre-registered results</h1>
      <p className="intro">
        Read RQ1 first, with B.7 beside it, then the RQ4 curves, then the diagnostics. The page
        draws the analysis file. It does not compute J0, P, the sign-flip, or either bootstrap.
      </p>
      {sample ? (
        <p className="banner">
          Development sample. These numbers are not the sealed batch, and they are not in the
          production build.
        </p>
      ) : null}

      <Frame
        title="Main table"
        intro="J0 and P side by side for each arm. Failure rate sits next to J0. Gradient-boosting s sits beside the means. The log-gap ratio is only where the tree beats seasonal naive by at least 5% MASE. Delta = log 1.05."
        empty={!file?.main}
      >
        {file?.main ? <MainTableView table={file.main} /> : null}
      </Frame>

      <Frame
        title="RQ1"
        intro="Per-cluster D(g) of L0 against independent sampling, the mean, the cluster-bootstrap 95% interval, the count of clusters above 0, and the one-sided sign-flip p-value. The two-level bootstrap interval and the three fold means sit beside the test."
        empty={!rq1}
      >
        {rq1 ? (
          <>
            {rq1.unsettled ? (
              <p>
                <strong>Unsettled.</strong> The folds disagree in sign, so the pooled result is
                not a result.
              </p>
            ) : null}
            <p>
              <strong>{readingLine(rq1.reading)}</strong>
            </p>
            <table>
              <caption>Cluster differences</caption>
              <thead>
                <tr>
                  <th>Cluster</th>
                  <th className="num">D(g)</th>
                </tr>
              </thead>
              <tbody>
                {(rq1.clusters ?? []).map((row) => (
                  <tr key={row.cluster ?? "cluster"}>
                    <td>{row.cluster ?? "—"}</td>
                    <td className="num">{num(row.d)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <table>
              <caption>Summary of D(g)</caption>
              <tbody>
                <tr>
                  <th>Mean</th>
                  <td className="num">{num(rq1.mean)}</td>
                </tr>
                <tr>
                  <th>Cluster-bootstrap 95% interval</th>
                  <td className="num">{interval(rq1.cluster_bootstrap_95)}</td>
                </tr>
                <tr>
                  <th>Clusters above 0</th>
                  <td className="num">{num(rq1.clusters_above_zero)}</td>
                </tr>
                <tr>
                  <th>One-sided sign-flip p-value</th>
                  <td className="num">{num(rq1.sign_flip_p)}</td>
                </tr>
                <tr>
                  <th>Two-level bootstrap 95% interval</th>
                  <td className="num">{interval(rq1.two_level_bootstrap_95)}</td>
                </tr>
              </tbody>
            </table>
            <table>
              <caption>Fold means</caption>
              <thead>
                <tr>
                  <th>Fold</th>
                  <th className="num">Mean of D(g)</th>
                </tr>
              </thead>
              <tbody>
                {(rq1.fold_means ?? []).map((row) => (
                  <tr key={row.fold ?? "fold"}>
                    <td>{row.fold ?? "—"}</td>
                    <td className="num">{num(row.mean)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p>
              Secondary, not the primary test. {rq1.secondary?.comparison ?? "L0 against no-feedback"}
              , Holm-adjusted p-value {num(rq1.secondary?.p_holm)}.
            </p>
          </>
        ) : null}
      </Frame>

      <Frame
        title="B.7 (1)"
        intro="Mean of D(g) with its one-sided 95% upper bound, read against delta = log 1.05. One row for L0 against independent sampling, and one for L0 against no-feedback."
        empty={!file?.b7_upper?.rows?.length}
      >
        <table>
          <caption>What the interval rules out</caption>
          <thead>
            <tr>
              <th>Comparison</th>
              <th className="num">Mean of D(g)</th>
              <th className="num">One-sided 95% upper bound</th>
            </tr>
          </thead>
          <tbody>
            {(file?.b7_upper?.rows ?? []).map((row) => (
              <tr key={row.comparison ?? "comparison"}>
                <td>{row.comparison ?? "—"}</td>
                <td className="num">{num(row.mean)}</td>
                <td className="num">{num(row.upper_95)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="muted">Delta = log 1.05.</p>
      </Frame>

      <Frame
        title="B.7 (2)"
        intro="Overstatement from the tasks, overstatement of the arm gap, and the period gap net of gradient boosting."
        empty={!b7}
      >
        {b7 ? (
          <>
            <table>
              <caption>Overstatement from the tasks</caption>
              <thead>
                <tr>
                  <th>Arm</th>
                  <th className="num">Election score minus sealed</th>
                  <th className="num">Search score minus sealed</th>
                </tr>
              </thead>
              <tbody>
                {(b7.from_tasks ?? []).map((row) => (
                  <tr key={row.arm ?? "arm"}>
                    <td>{row.arm ?? "—"}</td>
                    <td className="num">{num(row.election_minus_sealed)}</td>
                    <td className="num">{num(row.search_minus_sealed)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <table>
              <caption>Overstatement of the arm gap</caption>
              <tbody>
                <tr>
                  <th>Naive gap</th>
                  <td className="num">{num(b7.arm_gap?.naive)}</td>
                </tr>
                <tr>
                  <th>Sealed gap</th>
                  <td className="num">{num(b7.arm_gap?.sealed)}</td>
                </tr>
              </tbody>
            </table>
            <table>
              <caption>Period gap, net of gradient boosting</caption>
              <thead>
                <tr>
                  <th>Arm</th>
                  <th className="num">Net of the tree</th>
                </tr>
              </thead>
              <tbody>
                {(b7.period_gap ?? []).map((row) => (
                  <tr key={row.arm ?? "arm"}>
                    <td>{row.arm ?? "—"}</td>
                    <td className="num">{num(row.net_of_gbm)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        ) : null}
      </Frame>

      <Frame
        title="RQ4"
        intro="Five points, two curves: J0 of the framework that would have been elected if the run stopped at that outer iteration, on the test tasks, averaged over runs. L0 and no-feedback. No test at each point."
        empty={!hasPoints(rq4?.points)}
      >
        {rq4?.points ? (
          <>
            <Curves points={rq4.points} leftLabel="L0" rightLabel="No feedback" />
            <p>
              Runs with fewer than 5 outer iterations:{" "}
              <strong className="num">{num(rq4.runs_fewer_than_5)}</strong>
            </p>
          </>
        ) : null}
      </Frame>

      <Frame
        title="RQ2"
        intro="Model-election percentile pi. Optimism O with its mean, spread, and interval. The distribution of G(independent sampling) minus G(L0)."
        empty={!rq2}
      >
        {rq2 ? (
          <>
            <table>
              <caption>Election diagnostics</caption>
              <tbody>
                <tr>
                  <th>pi</th>
                  <td className="num">{num(rq2.pi)}</td>
                </tr>
                <tr>
                  <th>Optimism, mean</th>
                  <td className="num">{num(rq2.optimism_mean)}</td>
                </tr>
                <tr>
                  <th>Optimism, spread</th>
                  <td className="num">{num(rq2.optimism_spread)}</td>
                </tr>
                <tr>
                  <th>Optimism, interval</th>
                  <td className="num">{interval(rq2.optimism_interval)}</td>
                </tr>
              </tbody>
            </table>
            <p>G(independent sampling) − G(L0), one value per run in the file.</p>
            <ul>
              {(rq2.election_gap_diff ?? []).map((value, index) => (
                <li key={`${index}-${value}`} className="num">
                  {num(value)}
                </li>
              ))}
            </ul>
          </>
        ) : null}
      </Frame>

      <Frame
        title="RQ3"
        intro="Overfit to the training tasks, overfit to the election tasks, and the feedback gap across the five outer points for L0 and no-feedback."
        empty={!rq3}
      >
        {rq3 ? (
          <>
            <table>
              <caption>Task overfit</caption>
              <tbody>
                <tr>
                  <th>Overfit to training tasks</th>
                  <td className="num">{num(rq3.overfit_train)}</td>
                </tr>
                <tr>
                  <th>Overfit to election tasks</th>
                  <td className="num">{num(rq3.overfit_election)}</td>
                </tr>
              </tbody>
            </table>
            {hasPoints(rq3.feedback_gap) ? (
              <Curves
                points={rq3.feedback_gap ?? []}
                leftLabel="L0 feedback gap"
                rightLabel="No-feedback gap"
              />
            ) : (
              <p className="waiting">{WAITING}</p>
            )}
          </>
        ) : null}
      </Frame>

      <Frame
        title="Diversity"
        intro="Mean pairwise framework distance per arm, including over iterations for L0 and no-feedback, and the count of model families per arm."
        empty={!diversity}
      >
        {diversity ? (
          <>
            <table>
              <caption>Mean pairwise distance</caption>
              <thead>
                <tr>
                  <th>Arm</th>
                  <th className="num">Distance</th>
                </tr>
              </thead>
              <tbody>
                {(diversity.distance ?? []).map((row) => (
                  <tr key={row.arm ?? "arm"}>
                    <td>{row.arm ?? "—"}</td>
                    <td className="num">{num(row.mean_pairwise)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <table>
              <caption>Distance over iterations, L0 and no-feedback</caption>
              <thead>
                <tr>
                  <th>Arm</th>
                  <th>Iteration</th>
                  <th className="num">Distance</th>
                </tr>
              </thead>
              <tbody>
                {(diversity.distance_by_iteration ?? []).map((row) => (
                  <tr key={`${row.arm ?? ""}-${row.iteration ?? ""}`}>
                    <td>{row.arm ?? "—"}</td>
                    <td>{row.iteration ?? "—"}</td>
                    <td className="num">{num(row.mean_pairwise)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <table>
              <caption>Model families</caption>
              <thead>
                <tr>
                  <th>Arm</th>
                  <th className="num">Families</th>
                </tr>
              </thead>
              <tbody>
                {(diversity.families ?? []).map((row) => (
                  <tr key={row.arm ?? "arm"}>
                    <td>{row.arm ?? "—"}</td>
                    <td className="num">{num(row.count)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        ) : null}
      </Frame>

      <Frame
        title="Failure multiplier ×1.5"
        intro="The main table again, with failures scored as minus log 1.5. A labeled repeat, not an extra test."
        empty={!file?.sensitivity_1_5}
      >
        {file?.sensitivity_1_5 ? <MainTableView table={file.sensitivity_1_5} /> : null}
      </Frame>

      <Frame
        title="Failure multiplier ×4"
        intro="The main table again, with failures scored as minus log 4. A labeled repeat, not an extra test."
        empty={!file?.sensitivity_4}
      >
        {file?.sensitivity_4 ? <MainTableView table={file.sensitivity_4} /> : null}
      </Frame>
    </div>
  );
}
