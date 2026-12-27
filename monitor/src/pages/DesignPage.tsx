import { ArmCards, FoldGrid, ProtocolLoop, WindowBar } from "../components/Figures";
import { MODEL } from "../content/study";

export function DesignPage() {
  return (
    <>
      <header className="page-head">
        <p className="eyebrow">Design</p>
        <h1>How the study works</h1>
        <p className="lede">
          One question, three arms, fifteen sources, and a harness that keeps the agents away from every number that
          decides the outcome.
        </p>
      </header>

      <nav className="toc" aria-label="On this page">
        <a href="#protocol">Protocol</a>
        <a href="#arms">Arms</a>
        <a href="#sources">Sources and folds</a>
        <a href="#time">Time windows</a>
        <a href="#score">Scoring</a>
        <a href="#budget">Budget</a>
        <a href="#model">Model</a>
      </nav>

      <section className="section" id="protocol">
        <header className="section-head">
          <h2>The protocol</h2>
          <p className="section-lede">
            Two levels of agents. L0 designs frameworks. L1 follows one framework to build forecasting models for one
            series. The harness does everything that decides a score.
          </p>
        </header>
        <ProtocolLoop />
        <div className="cols">
          <div>
            <h3>What a framework is</h3>
            <p>
              A small package L0 writes: Python code for the inner loop, the prompts L1 receives, and a configuration
              (for example how many inner iterations L1 gets, between 6 and 20). It is a recipe for building forecasters,
              not a forecaster.
            </p>
          </div>
          <div>
            <h3>How a framework is scored</h3>
            <p>
              At five checkpoints during L1's run, the harness takes every model built so far, picks the best on a
              selection window, and scores it on a later window. A framework's score averages over checkpoints, takes
              the median over three seeds, and the mean over tasks. Being good throughout the budget counts, not only at
              the end.
            </p>
          </div>
          <div>
            <h3>Checks before any score counts</h3>
            <p>
              Valid output, a re-run within 5% of the original, and no leakage. Models run in a sandbox with no network
              except the pinned model's endpoint. A failed model scores a fixed penalty, the same in every arm.
            </p>
          </div>
        </div>
      </section>

      <section className="section" id="arms">
        <header className="section-head">
          <h2>Three arms</h2>
          <p className="section-lede">
            8 runs per arm in each of 3 folds: 72 search runs. Each run has its own seeds, shared by the three arms, so
            the comparison inside a run is paired.
          </p>
        </header>
        <ArmCards />
        <div className="callout">
          <h3>Why independent sampling is the comparator that matters</h3>
          <p>
            Recent work found that simple baselines match code-evolution search. If guided search cannot beat the same
            budget spent on independent tries, its feedback loop adds nothing. Independent sampling stops when its spend
            reaches its paired guided run's spend on any one resource.
          </p>
        </div>
      </section>

      <section className="section" id="sources">
        <header className="section-head">
          <h2>Sources and folds</h2>
          <p className="section-lede">
            Fifteen univariate series from fifteen independent public sources: energy, air quality, mobility, web
            activity, public health, hydrology and finance. One series per source, so a source is the unit of the test.
          </p>
        </header>
        <FoldGrid />
        <p className="note">
          The sources were screened before any run under a written contamination rule: no forecasting competition, no
          benchmark, no published forecasting work on the series. The rule and the screening record are in the
          repository.
        </p>
      </section>

      <section className="section" id="time">
        <header className="section-head">
          <h2>Time windows</h2>
          <p className="section-lede">
            Each series is cut in time order. The agents work on the early part. The harness keeps the next two windows.
            The last year is sealed.
          </p>
        </header>
        <WindowBar />
      </section>

      <section className="section" id="score">
        <header className="section-head">
          <h2>Scoring</h2>
        </header>
        <div className="cols">
          <div>
            <h3>One honest scale</h3>
            <p>
              A model's score on a window is minus the log of its MASE relative to seasonal naive. Zero means as good as
              repeating last season, positive is better, and log units read as ratios across very different series.
            </p>
          </div>
          <div>
            <h3>Two references, outside the test</h3>
            <p>
              A gradient-boosting pipeline with a small fixed grid gives an absolute reference. A hand-written framework,
              what a careful practitioner would write, gives a no-search reference. Both are described, not tested.
            </p>
          </div>
          <div>
            <h3>The sealed score</h3>
            <p>
              J<sub>0</sub> is the framework score with the sealed year as the scoring window, computed for the elected
              framework of every run. One value per test source; the unweighted mean over sources.
            </p>
          </div>
        </div>
      </section>

      <section className="section" id="budget">
        <header className="section-head">
          <h2>Budget</h2>
          <p className="section-lede">Every arm runs under the same caps. Spend is counted, never estimated.</p>
        </header>
        <dl className="specs">
          <div>
            <dt>Per inner run</dt>
            <dd>62,000 LLM tokens · 1,306 CPU core-seconds · 2 cores, 4 GB</dd>
          </div>
          <div>
            <dt>Per search run</dt>
            <dd>360 inner runs: 5 rounds × 4 frameworks × 3 seeds × 5 tasks, plus the election</dd>
          </div>
          <div>
            <dt>Whole search</dt>
            <dd>72 runs, about 26,000 inner runs, CPU only</dd>
          </div>
          <div>
            <dt>Equal cost</dt>
            <dd>Independent sampling stops at its paired guided run's spend on any one resource</dd>
          </div>
        </dl>
      </section>

      <section className="section" id="model">
        <header className="section-head">
          <h2>One pinned, older model</h2>
          <p className="section-lede">
            A sealed test needs a model whose training data ends before the test window. Current frontier models overlap
            any test window long enough to score. The price of an honest test is an older model.
          </p>
        </header>
        <dl className="specs">
          <div>
            <dt>Model</dt>
            <dd>
              <code>{MODEL.id}</code>, for L0 and L1 in every arm, temperature {MODEL.temperature}
            </dd>
          </div>
          <div>
            <dt>Served by</dt>
            <dd>{MODEL.host}</dd>
          </div>
          <div>
            <dt>Stated cutoff</dt>
            <dd>"{MODEL.cutoff}", checked with a cutoff probe on events from May to September 2025</dd>
          </div>
          <div>
            <dt>Tools</dt>
            <dd>No browsing, no search. The sandbox's only network route is the model endpoint.</dd>
          </div>
        </dl>
      </section>
    </>
  );
}
