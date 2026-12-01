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
    meaning:
      "One independent L1 run of a framework. Seeds do not see each other. The plan targets three.",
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
    meaning:
      "The smallest gain worth acting on, fixed before any run: log 1.05, a 5 percent MASE improvement.",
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
    <article className="prose">
      <h1>What this study asks</h1>
      <p className="lede">
        Does a language model, searching for forecasting frameworks and shown how they scored,
        find frameworks that are more efficient under a fixed budget than the same budget spent
        without that feedback, or than drawing each framework independently, when the score is
        taken on sources the search never saw?
      </p>
      <p>
        The claim is narrower than the question. Guided search is more efficient, on this
        testbed, than equal-budget independent sampling. Efficient means good across the whole
        budget, not only at the last try. Where that search wins, the same agent with the scores
        removed does not climb across rounds, so the gain is the feedback rather than the number
        of tries.
      </p>
      <p>
        The scope is one task type, univariate point forecasting; fifteen series from fifteen
        independent sources, one series in each cluster; and one pinned model. The question is
        general. The evidence is not. That limit is part of the claim, not a footnote.
      </p>

      <h2>Why forecasting, and why an older model</h2>
      <p>
        The question is about automated design of agents. Forecasting is the testbed because a
        series continues after a model was trained. A window that opens after the training cutoff,
        on series that have no competition, no benchmark, and no published forecasting paper, is
        a test the search cannot have memorised. Math, code, and question-answering benchmarks
        may already sit in the training data, and holding out a random split does not fix that.
      </p>
      <p>
        Forecasting also has a plain scale. The score compares a model with seasonal naive, on a
        log, so being twice as good and twice as bad are the same distance. A gradient-boosting
        pipeline, fit only on the training window and never pretrained, sits beside the means as
        a reference. It is not an arm, and it enters no test.
      </p>
      <p>
        A sealed test needs a model whose published cutoff is before the test window. Frontier
        models have cutoffs that overlap any window long enough to score, so they cannot be used
        without breaking the seal. The pinned model is <code>deepseek-v4-flash-0731</code>, a
        dated snapshot on Alibaba Model Studio. DeepSeek's own wording is that some data was
        collected approximately no later than May 2025. The sealed window starts on 1 July 2025.
        Using an older model is the price of a test that is not already inside the training data.
        Results with newer models are out of scope. The same snapshot is used for L0 and for L1,
        in every arm.
      </p>

      <h2>Seven steps</h2>
      <ol>
        <li>
          <strong>Context.</strong> The objective, the task type, and the caps: tokens,
          GPU-seconds, and CPU core-seconds, both for one L1 run and for the whole run.
        </li>
        <li>
          <strong>L0 writes frameworks.</strong> It edits the shape of L1's context, how L1
          searches over models, and how L1 trains. It chooses how many frameworks to write, and
          how many inner rounds each one gets, inside the caps.
        </li>
        <li>
          <strong>L1 runs.</strong> Each framework, task, and seed is a separate run. L1 trains
          on the training window and checks itself on the eval window. Seeds do not share
          results. The harness snapshots models at the checkpoints. Nothing inside L1 changes
          at a snapshot.
        </li>
        <li>
          <strong>The harness selects and scores.</strong> At each checkpoint it keeps the best
          model so far on the selection window, then scores that model on a window that played
          no part in the choice. Those scores become J_sel.
        </li>
        <li>
          <strong>The report.</strong> L0's next round sees training-task results only. After the
          last round, every arm hands over the same way: the frameworks with the highest J_sel
          on the training tasks, across every iteration, not only the latest one.
        </li>
        <li>
          <strong>Election runs.</strong> Those frameworks are frozen. Each one runs a full inner
          loop on the election tasks. L0 is not updated.
        </li>
        <li>
          <strong>Elect one framework.</strong> The highest J_sel on the election tasks wins. A
          difference smaller than one millionth is a tie, then the cheaper evaluation, then the
          earlier framework. L0 also writes a final report from training-task material only. That
          report is saved and hashed. It does not change the protocol.
        </li>
      </ol>

      <h2>Three task sets</h2>
      <p>
        A framework that was tuned on the training tasks will look better there than it is. The
        choice has to be made on tasks the search never used, and the winner of that choice is
        itself a bit lucky, because it is the best of several. A third set is used by nobody to
        search or to elect.
      </p>
      <table>
        <caption>Who may see each task set</caption>
        <thead>
          <tr>
            <th>Set</th>
            <th>Role</th>
            <th>What L0 may see</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>Training</td>
            <td>Search, every outer iteration</td>
            <td>Its own report, and nothing else</td>
          </tr>
          <tr>
            <td>Election</td>
            <td>The frozen shortlist is scored here, and one framework is elected</td>
            <td>Nothing</td>
          </tr>
          <tr>
            <td>Test</td>
            <td>The sealed comparison only. Never used to search or to elect</td>
            <td>Nothing</td>
          </tr>
        </tbody>
      </table>

      <h2>Five windows</h2>
      <p>
        Every look at a window spends it. L1 tunes on its eval window, so a score there is
        optimistic. The harness picks a model on a later window, and scores it on a window that
        nobody used to pick. The last window is sealed.
      </p>
      <table>
        <caption>Who may see each window</caption>
        <thead>
          <tr>
            <th>Window</th>
            <th>Who may see it</th>
            <th>What it is for</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>Train, first half of the pre-test period</td>
            <td>L1</td>
            <td>Fitting models</td>
          </tr>
          <tr>
            <td>Eval, the next fifth</td>
            <td>L1</td>
            <td>L1's own checks. Not used to select a model</td>
          </tr>
          <tr>
            <td>Selection, the next slice</td>
            <td>The harness only. L1 never sees it</td>
            <td>Picking the best model so far</td>
          </tr>
          <tr>
            <td>Score, the last slice before July 2025</td>
            <td>The harness only. L1 never sees it</td>
            <td>
              The number that enters J_sel. On training tasks it can be reported to L0. On
              election tasks it elects, and L0 does not see it
            </td>
          </tr>
          <tr>
            <td>Sealed window, July 2025 through June 2026</td>
            <td>Nobody during the search. Only Tim, after the batch</td>
            <td>The honest score of the framework an arm delivered</td>
          </tr>
        </tbody>
      </table>

      <h2>Three arms</h2>
      <p>
        Each arm elects with the same seven steps, the same seeds, and the same pinned model.
        The budget is matched in cost, not in a promise of equal iterations. Independent sampling
        spends what the paired guided run actually spent, on tokens, GPU-seconds, and CPU
        core-seconds.
      </p>
      <table>
        <caption>What each arm is allowed to remember</caption>
        <thead>
          <tr>
            <th>Arm</th>
            <th>What is removed</th>
            <th>Role</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>L0 with feedback</td>
            <td>Nothing the protocol shows. It sees the frameworks it wrote and their scores</td>
            <td>The method</td>
          </tr>
          <tr>
            <td>No feedback</td>
            <td>
              The scores. It still sees the frameworks it wrote earlier. The harness still
              computes the scores, uses them to rank the hand-over, and does not show them
            </td>
            <td>The mechanism. Same agent, same iterations, no feedback</td>
          </tr>
          <tr>
            <td>Independent sampling</td>
            <td>
              History and scores. Each framework is written from the same starting context, with
              no earlier framework and no score, until the paired cost is spent
            </td>
            <td>The primary comparator. The model's prior, plus the harness picking the best</td>
          </tr>
        </tbody>
      </table>

      <h2>What efficient means</h2>
      <p>
        Five checkpoints. With at least five inner iterations completed, they are the first, the
        last, and three evenly spaced between them. With fewer, every completed iteration is a
        checkpoint. J_sel averages those checkpoint scores, so a framework that is only good at
        the end does not take the election on its last number alone. At each checkpoint the
        harness keeps the best model so far, then scores it on the held-out score window.
      </p>
      <p>
        Election is a separate step, on tasks the search did not use. The number a user would
        deploy, the last model only, is reported beside the average. It is not the thing the
        arms are tested on.
      </p>
      <p>
        Three caps bind every run: language-model tokens, GPU-seconds, and CPU core-seconds.
        GPU and CPU time are time used by the process, not time on the clock, so a busy machine
        does not change an arm's budget. A wall-clock limit exists only to catch a hang. It is
        not part of the cost.
      </p>

      <h2>The seal, and the order to read</h2>
      <p>
        The sealed scores are computed once, in one batch, by the harness, after every run has
        finished and the test plan is already hashed. Nobody, including both agents, sees a
        sealed number before that. No design choice is made after Tim opens the batch. Only Tim
        sees those numbers. This site does not compute them. It draws the tables and curves the
        hashed analysis program wrote, and only when a later deploy includes that file.
      </p>
      <p>Read the sealed batch in this order.</p>
      <ol>
        <li>
          <strong>RQ1, with B.7 beside it.</strong> On the clusters the search never used, is
          J0 of the framework L0 elected higher than J0 of the framework independent sampling
          elected, at the same cost? The cluster differences, their mean, a cluster-bootstrap
          interval, how many clusters sit above zero, and a one-sided sign-flip. A two-level
          bootstrap and the three fold means sit beside that test. If the folds disagree in
          sign, the pooled result is unsettled. The reading is one of three lines: the sign-flip
          passes, the upper bound lies below delta, or the comparison is unresolved. B.7 is
          reported in every outcome: what the interval rules out, and how far a naive evaluation
          overstates the scores and the gap between arms.
        </li>
        <li>
          <strong>The RQ4 curves.</strong> Five points, two curves, L0 and no-feedback. At each
          point, the framework that would have been elected if the run had stopped there, scored
          later on the test tasks and averaged over runs. There is no test at each point.
        </li>
        <li>
          <strong>The diagnostics.</strong> Whether the election picked well, how optimistic it
          was, whether the winner overfit the tasks it searched or elected on, and whether the
          arms actually tried different frameworks. They are one section and an appendix. Fifteen
          clusters cannot carry them as further claims.
        </li>
      </ol>
      <p>
        L0 against no-feedback is a secondary comparison. Its p-value is Holm-adjusted. It is
        not the primary test. Repeating the main table at two other failure multipliers, one and
        a half and four, is a sensitivity. Those repeats are not extra tests.
      </p>

      <h2>Glossary</h2>
      <dl className="glossary">
        {glossary.map((entry) => (
          <div key={entry.term}>
            <dt>{entry.term}</dt>
            <dd>{entry.meaning}</dd>
          </div>
        ))}
      </dl>
    </article>
  );
}
