import { Link } from "react-router-dom";
import { ArmDiffs } from "../protocol/ArmDiffs";
import { Schemas } from "./schemas";

const glossary: { term: string; meaning: string }[] = [
  {
    term: "Task",
    meaning: "One series to forecast, with a fixed horizon and a seasonal period.",
  },
  {
    term: "Model",
    meaning: "A program that forecasts one task. It has a fit and a predict.",
  },
  {
    term: "Framework",
    meaning:
      "The instructions, context, and search method an L1 agent uses to build models. L0 writes it.",
  },
  {
    term: "L0",
    meaning: "The agent that writes and revises frameworks. It never forecasts.",
  },
  {
    term: "L1",
    meaning: "The agent that runs one framework on one task and one seed, and builds models.",
  },
  {
    term: "Harness",
    meaning:
      "Plain code, with no model in it. It holds the windows, stops a run at its caps, selects, and scores. Agents do not grade themselves.",
  },
  {
    term: "Arm",
    meaning:
      "One way of producing frameworks. There are three: L0 with feedback, no-feedback, and independent sampling.",
  },
  {
    term: "Iteration",
    meaning:
      "One outer round: L0 writes four frameworks, they run on the training tasks, and the harness scores them. I = 5 rounds, all run, for L0 and no-feedback. L0 cannot stop early (D-4).",
  },
  {
    term: "Seed",
    meaning:
      "One independent L1 run of a framework. Seeds do not see each other. S = 3. The three arms of a run share its seeds, so the comparison inside a run is paired.",
  },
  {
    term: "Run",
    meaning:
      "One repetition of an arm in one fold. R = 8 runs per arm per fold, so 72 search runs in all. Each run elects one framework.",
  },
  {
    term: "Checkpoint",
    meaning:
      "A harness snapshot of every model built so far, taken outside L1. Five of them when the run is long enough: the first iteration, the last, and three evenly spaced between.",
  },
  {
    term: "J_sel",
    meaning:
      "One number per framework. The median over seeds of the mean of the checkpoint scores, then the mean over tasks. It is how a framework is elected.",
  },
  {
    term: "J0",
    meaning:
      "The same average as J_sel, scored on the sealed window. It measures efficiency across the budget, not only the last model.",
  },
  {
    term: "P",
    meaning:
      "The score of the last selected model only, aggregated the same way as J0. It sits beside J0. It is not a second test.",
  },
  {
    term: "Score s",
    meaning:
      "The log of a model's MASE divided by seasonal naive, with a minus sign, so zero matches the seasonal baseline and positive is better. A failure is minus log 2.",
  },
  {
    term: "T_train, T_eval, T_test",
    meaning:
      "The tasks used to search, the tasks used to elect, and the tasks used only in the sealed test. A whole cluster sits in one of them.",
  },
  {
    term: "D1_train, D1_eval",
    meaning: "The windows L1 may see. It trains on the first and checks itself on the second.",
  },
  {
    term: "D1_sel",
    meaning: "The window where the harness picks a model. L1 never sees it.",
  },
  {
    term: "D1_score",
    meaning:
      "The window where the harness scores the model it picked. On the training tasks that score can enter L0's report. On the election tasks, L0 never sees it.",
  },
  {
    term: "D0",
    meaning:
      "The sealed window, from 1 July 2025 through 30 June 2026. Nobody uses it to search or to elect. Only Tim sees those scores, and only after the batch.",
  },
  {
    term: "Cluster",
    meaning:
      "Tasks that share a publisher, a physical system, or inputs. The unit of the test. Here each cluster is one series, and there are 15.",
  },
  {
    term: "Fold",
    meaning:
      "One rotation of the three groups of five clusters across train, election, and test. Three folds, run one after another. Nothing is carried from one fold to another. If fold 3 cannot finish in time, it is dropped whole.",
  },
  {
    term: "Delta",
    meaning: "The smallest gain worth acting on, fixed before any run: log 1.05, a 5 percent MASE improvement.",
  },
  {
    term: "Sign-flip",
    meaning:
      "The primary test. It flips the sign of each cluster's difference in every possible way. The direction is fixed in advance: L0 higher than independent sampling.",
  },
  {
    term: "Deviation",
    meaning:
      "A change to the methodology, recorded with its reason before the hash: D-1 to D-7. A change after the hash is also logged as a deviation, never made silently.",
  },
  {
    term: "Hash",
    meaning:
      "Three of them, at three moments. The test plan hash pins what defines the test. The launch lock pins the search code. The test-phase lock pins the test-phase runner, before any D0 score exists.",
  },
  {
    term: "Seal",
    meaning:
      "D0 is scored once, in one batch, after every search run has finished and the plan is already hashed. The design does not change after that batch is opened.",
  },
];

const EXPECTED: readonly (readonly string[])[] = [
  ["0", "13%", "1%", "23%", "76%"],
  ["δ = 0.049", "54%", "12%", "3%", "85%"],
  ["0.144 (the MDE)", "98%", "85%", "< 1%", "15%"],
  ["0.170", "99%", "93%", "0%", "7%"],
];

export function Explainer() {
  return (
    <div className="explainer">
      <header className="page-head">
        <h1>Explainer</h1>
      </header>
      <Schemas />
      <ArmDiffs />
      <section className="facts" aria-label="Facts">
        <article className="fact span-all">
          <h2>Question</h2>
          <p>
            Does a language model, searching for forecasting frameworks and shown how they scored,
            find frameworks that are more efficient under a fixed budget than the same budget spent
            without that feedback, or than drawing each framework independently, when the score is
            taken on sources the search never saw?
          </p>
        </article>
        <article className="fact span-2">
          <h2>Claim</h2>
          <p>
            Guided search is more efficient, on this testbed, than equal-budget independent
            sampling. Efficient means good across the whole budget, not only at the last try. Where
            that search wins, the same agent with the scores removed does not climb across rounds,
            so the gain is the feedback.
          </p>
        </article>
        <article className="fact span-2">
          <h2>Scope</h2>
          <p>
            Univariate point forecasting. Fifteen series, fifteen independent sources, one series
            in each cluster. One pinned model. The question is general. The evidence is not.
          </p>
        </article>
        <article className="fact">
          <h2>Testbed</h2>
          <p>
            A series continues after training. The window has no competition, no benchmark, and no
            published forecasting paper. Math, code, and question-answering benchmarks may already
            sit in the training data. A random split does not fix that.
          </p>
        </article>
        <article className="fact">
          <h2>Scale</h2>
          <p>
            Score s is minus the log of MASE over seasonal naive. Zero matches the seasonal
            baseline. Twice as good and twice as bad are the same distance. A failure is minus log
            2. A gradient-boosting fit on the training window only, never pretrained, sits beside
            the means. It is not an arm and enters no test.
          </p>
        </article>
        <article className="fact">
          <h2>Pinned model</h2>
          <p>
            <code>deepseek-v4-flash-0731</code> on Alibaba Model Studio. Some data was collected
            approximately no later than May 2025. The sealed window starts 1 July 2025. The same
            snapshot, at temperature 0.7, is used for L0 and L1, in every arm. Newer models are out
            of scope.
          </p>
          <p>
            A cutoff probe on 17 Dec 2026 found 3 of 4 controls, 0 of 2 boundary events (May 2025)
            and 0 of 11 events from June to September 2025 answered correctly: consistent with the
            stated cutoff.
          </p>
        </article>
        <article className="fact">
          <h2>Hardware</h2>
          <p>
            CPU only (D-6). One container for the search and the test phase. No GPU is visible to
            any L1 run, model or scoring job, so GPU spend is 0 and the GPU cap never binds. The
            reproducibility re-run uses the same hardware that built the model.
          </p>
        </article>
        <article className="fact span-2">
          <h2>Design</h2>
          <p>
            Three arms × three folds × R = 8 runs = 72 search runs. Each run has I = 5 outer
            iterations of n = 4 frameworks, each run with S = 3 seeds on the five training tasks.
            Each run hands n_E = 4 frameworks to the election on T_eval. That is 25,920 search L1
            runs, plus about 2,880 L1 runs on T_eval for the RQ4 points.
          </p>
        </article>
        <article className="fact">
          <h2>Budget</h2>
          <p>
            Matched in cost, not in iterations. Independent sampling stops when it reaches its
            paired L0 run's spend on any one of tokens, GPU-seconds or CPU core-seconds, or the cap
            for a whole run. It has no framework cap. Its run r starts only after L0 run r ends.
          </p>
        </article>
        <article className="fact">
          <h2>Caps</h2>
          <p>
            One L1 run: 62,000 tokens and 1,306 CPU core-seconds, on 2 cores and 4 GB. One whole
            search run: 22,420,000 tokens and 470,160 CPU core-seconds. CPU time is process time,
            not wall-clock time. A wall-clock limit only catches a hang. It is not part of the cost.
          </p>
        </article>
        <article className="fact span-2">
          <h2>Schedule</h2>
          <p>
            The search started on 19 Dec 2026 at 10:38 CST, after the plan was hashed (the plan's
            planned start was 18 Dec, 12:00 CST). It runs fold by fold (D-7). Each
            fold is frozen when its runs end, and its test-phase L1 runs, which see only D1_train
            and D1_eval, start then. All D0 scoring happens in one batch, after the last fold. All
            work, the copy off the server included, ends by 24 Dec 2026, 00:00 CST.
          </p>
          <p>
            Fallback, fixed in advance: if fold 3's search cannot finish by 22 Dec 2026, 12:00 CST,
            fold 3 is dropped whole and RQ1 is computed on the ten clusters of folds 1 and 2. The
            paper reports the cut. A cut inside a fold is not allowed: it would fall on independent
            sampling, which runs last.
          </p>
        </article>
        <article className="fact span-2">
          <h2>Pilot and the seed gate</h2>
          <p>
            The pilot measured σ_Δ = 0.221, so the smallest effect fifteen clusters can detect is
            0.144. The seed gate, as corrected by D-1, compares SD_seed/√S = 0.185 with half that
            effect, 0.072. It fails. Running at S = 3 anyway is a waiver, recorded as deviation D-2,
            not a pass. The run gate passes at R = 8. The pilot's reading: a null RQ1 is expected,
            and B.7 leads the paper. Every pilot number was measured with a scoring shortcut, at
            I = 10, with GPUs visible (D-3).
          </p>
        </article>
        <article className="fact span-2">
          <h2>Efficiency</h2>
          <p>
            Five checkpoints when at least five inner iterations complete: the first, the last, and
            three between. With fewer, every completed iteration is a checkpoint. The harness keeps
            the best model so far on D1_sel, then scores it on D1_score. J_sel averages those
            checkpoint scores. P, the last model only, is reported beside J0 and is not the test.
            Seeds do not share results. Nothing inside L1 changes at a snapshot.
          </p>
        </article>
        <article className="fact span-2">
          <h2>Seal</h2>
          <p>
            Sealed scores are computed once, in one batch, by the harness, after every run has
            finished and the test plan is already hashed. Nobody, including both agents, sees a
            sealed number before that. No design choice is made after Tim opens the batch. Only
            Tim sees those numbers. This site does not compute them. It draws the tables and curves
            the hashed analysis program wrote, and only when a later deploy includes that file. Three
            hashes back this: the test plan, the launch lock, and the test-phase lock. L0
            also writes a final report from training-task material only. That report is saved and
            hashed. It does not change the protocol.
          </p>
        </article>
        <article className="fact span-2">
          <h2>1 · RQ1 with B.7</h2>
          <p>
            On the clusters the search never used, is J0 of the framework L0 elected higher than
            J0 of the framework independent sampling elected, at the same cost? D(g) is the mean
            over runs of that difference on cluster g. The test is an exact one-sided sign-flip
            over all 2<sup>15</sup> sign patterns, at α = 0.05, with a cluster-bootstrap interval
            and a two-level bootstrap beside it.
          </p>
          <p>
            Settled only if the sign-flip passes, the two-level 95% interval excludes zero, and all
            three fold means are positive. B.7 (1) is read in that order (D-5): "L0 is more
            efficient" if settled; else "no gain of δ or more" if both upper bounds U and U_2L lie
            below δ; else "unresolved". U is always reported as the smallest gain the design rules
            out. B.7 (2) reports how far a naive evaluation overstates the scores and the gap
            between arms.
          </p>
        </article>
        <article className="fact">
          <h2>2 · RQ4 curves</h2>
          <p>
            Five points, two curves, L0 and no-feedback. At each point, the framework that would
            have been elected if the run had stopped after that outer iteration, scored later on
            the test tasks and averaged over runs. There is no test at each point. One contrast is
            fixed in advance and described with an interval: the climb from the first point to the
            last for L0, minus the same for no-feedback.
          </p>
        </article>
        <article className="fact">
          <h2>3 · Diagnostics</h2>
          <p>
            Whether the election picked well, how optimistic it was, whether the winner overfit the
            tasks it searched or elected on, and whether the arms tried different frameworks. One
            section and an appendix. Fifteen clusters cannot carry them as further claims. L0
            against no-feedback is secondary, and its p-value is Holm-adjusted. Repeating the main
            table at failure multipliers one and a half and four is a sensitivity, not extra tests.
          </p>
        </article>
        <article className="fact span-all">
          <h2>What to expect, stated before the search</h2>
          <p>
            Simulated on the per-run pilot data, 10,000 draws, R = 8, S = 3, three folds × five
            clusters, with the full "settled" rule and the D-5 readings. Share of draws:
          </p>
          <div className="table-wrap">
            <table className="expect">
              <thead>
                <tr>
                  <th scope="col">True mean D</th>
                  <th scope="col">Sign-flip passes</th>
                  <th scope="col">Settled</th>
                  <th scope="col">No gain ≥ δ</th>
                  <th scope="col">Unresolved</th>
                </tr>
              </thead>
              <tbody>
                {EXPECTED.map((row) => (
                  <tr key={row[0]}>
                    {row.map((cell, index) => (
                      <td key={index}>{cell}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            At a true mean of 0 the sign-flip alone passes 13% of the time, not 5%: runs are shared
            across a fold's clusters, so those clusters are correlated. The full "settled" rule
            passes 1% of the time at 0. The test itself is unchanged. The upper bound U is expected
            to sit about 0.094 above the observed mean, so with a mean near 0 the design rules out
            gains above about 10% in MASE, not 5%. Under the fold-3 fallback, settled is 1%, 11%,
            71% and 83% at the same four effects.
          </p>
        </article>
        <article className="fact span-all plan-link">
          <h2>Test plan</h2>
          <p>
            Every value on this page comes from the test plan. The full text is on the{" "}
            <Link to="/plan">Test plan</Link> page: the hashed plan (tag <code>test-plan-v1</code>),
            with its TEST_PLAN_HASH.
          </p>
        </article>
      </section>
      <section className="glossary-board" aria-label="Glossary">
        <h2>Glossary</h2>
        <dl>
          {glossary.map((entry) => (
            <div key={entry.term}>
              <dt>{entry.term}</dt>
              <dd>{entry.meaning}</dd>
            </div>
          ))}
        </dl>
      </section>
    </div>
  );
}
