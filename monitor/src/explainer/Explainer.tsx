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
      "One outer round: L0 writes frameworks, they run on the training tasks, and the harness scores them. The cap is the same for every arm. L0 may stop early.",
  },
  {
    term: "Seed",
    meaning: "One independent L1 run of a framework. Seeds do not see each other. The plan targets three.",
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
      "One rotation of the three groups of five clusters across train, election, and test. Three folds. Nothing is carried from one fold to another.",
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
    term: "Seal",
    meaning:
      "D0 is scored once, in one batch, after every search run has finished and the plan is already hashed. The design does not change after that batch is opened.",
  },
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
            snapshot is used for L0 and L1, in every arm. Newer models are out of scope.
          </p>
        </article>
        <article className="fact">
          <h2>Budget</h2>
          <p>
            Matched in cost, not in a promise of equal iterations. Independent sampling spends what
            the paired guided run actually spent, on tokens, GPU-seconds, and CPU core-seconds.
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
        <article className="fact">
          <h2>Caps</h2>
          <p>
            Tokens, GPU-seconds, and CPU core-seconds, for one L1 run and for the whole run. GPU
            and CPU time are process time, not wall-clock time. A wall-clock limit only catches a
            hang. It is not part of the cost.
          </p>
        </article>
        <article className="fact span-2">
          <h2>Seal</h2>
          <p>
            Sealed scores are computed once, in one batch, by the harness, after every run has
            finished and the test plan is already hashed. Nobody, including both agents, sees a
            sealed number before that. No design choice is made after Tim opens the batch. Only
            Tim sees those numbers. This site does not compute them. It draws the tables and curves
            the hashed analysis program wrote, and only when a later deploy includes that file. L0
            also writes a final report from training-task material only. That report is saved and
            hashed. It does not change the protocol.
          </p>
        </article>
        <article className="fact">
          <h2>1 · RQ1 with B.7</h2>
          <p>
            On the clusters the search never used, is J0 of the framework L0 elected higher than
            J0 of the framework independent sampling elected, at the same cost? Mean of D(g), a
            cluster-bootstrap interval, how many clusters sit above zero, and a one-sided
            sign-flip. A two-level bootstrap and the three fold means sit beside that test. If the
            folds disagree in sign, the pooled result is unsettled. The reading is one of three
            lines: the sign-flip passes, the upper bound lies below delta, or the comparison is
            unresolved. B.7 is reported in every outcome: what the interval rules out, and how far
            a naive evaluation overstates the scores and the gap between arms.
          </p>
        </article>
        <article className="fact">
          <h2>2 · RQ4 curves</h2>
          <p>
            Five points, two curves, L0 and no-feedback. At each point, the framework that would
            have been elected if the run had stopped there, scored later on the test tasks and
            averaged over runs. There is no test at each point.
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
