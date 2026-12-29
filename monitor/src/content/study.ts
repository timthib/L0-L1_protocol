/**
 * Every fact the site states about the study, in one place.
 *
 * This site is public. It describes the design, the plan and where the study stands. Reasons
 * given for design choices must be the ones recorded in methodology.md or the plan. The raw
 * results live in public/data/results.json (built by monitor/scripts/build_results.py) and are
 * shown on the results page as numbers with explanations of how to read them. The site states no
 * conclusion and no reading of RQ1 until the study's lead writes one.
 */

export const REPO = "https://github.com/timthib/L0-L1_protocol";

export function repoFile(path: string, ref = "main"): string {
  return `${REPO}/blob/${ref}/${path}`;
}

export const STATUS_DATE = "27 December 2026";

export const MODEL = {
  id: "deepseek-v4-flash-0731",
  host: "Alibaba Model Studio, Singapore endpoint",
  cutoff: "some data collected approximately no later than May 2025",
  temperature: 0.7,
};

export const SEALED_WINDOW = "1 July 2025 to 30 June 2026";

export type Fact = { value: string; label: string };

export const HEADLINE_FACTS: Fact[] = [
  { value: "15", label: "independent public sources, one series each" },
  { value: "3", label: "folds, each task tested exactly once" },
  { value: "72", label: "search runs, 24 per arm" },
  { value: "1,320", label: "frameworks written by the agents" },
  { value: "4,365", label: "sealed test-phase units" },
  { value: "1", label: "batch of sealed scores, computed once" },
];

export type ArmInfo = { key: string; name: string; role: string; sees: string[]; hidden: string[]; body: string };

export const ARMS: ArmInfo[] = [
  {
    key: "l0",
    name: "Guided search",
    role: "The method",
    sees: ["Its earlier frameworks", "Their scores and failure reports"],
    hidden: [],
    body:
      "An LLM agent (L0) writes four forecasting frameworks per outer iteration for five outer iterations. After each one it reads how its frameworks scored and writes the next ones.",
  },
  {
    key: "no_feedback",
    name: "Search without feedback",
    role: "The mechanism control",
    sees: ["Its earlier frameworks"],
    hidden: ["Scores and failure reports"],
    body:
      "The same agent, the same outer iterations, the same history, with every score removed. If guided search wins and this arm does not improve over outer iterations, the gain comes from the feedback, not from trying more often.",
  },
  {
    key: "independent",
    name: "Independent sampling",
    role: "The primary comparator",
    sees: [],
    hidden: ["History", "Scores"],
    body:
      "Fresh frameworks drawn from the same starting prompt, each on its own, until this arm has spent what its paired guided run spent on any one resource. The equal-cost baseline any search method has to beat.",
  },
];

export type Step = { n: number; title: string; body: string; who: "agent" | "harness" };

export const PROTOCOL_STEPS: Step[] = [
  { n: 1, title: "Context", body: "The objective, the training tasks and the budget caps. The same text for every arm.", who: "harness" },
  { n: 2, title: "L0 writes frameworks", body: "Four per outer iteration: code, prompts and a configuration that tell L1 how to build a forecaster.", who: "agent" },
  { n: 3, title: "L1 builds models", body: "For each framework, task and seed, an inner agent writes and refines forecasting code, for up to the 6 to 20 iterations L0 set, within fixed caps.", who: "agent" },
  { n: 4, title: "Harness scores", body: "Checks every model, picks the best so far on a selection window and scores it on a later window the agents never see.", who: "harness" },
  { n: 5, title: "Report", body: "Training-task scores go back to L0 (guided arm only). Then the next outer iteration starts.", who: "harness" },
  { n: 6, title: "Election", body: "After five outer iterations, the top four frameworks are re-run on election tasks the search never used, and one is elected.", who: "harness" },
  { n: 7, title: "Sealed test", body: "The elected framework is run fresh on test tasks nobody used, and scored once on the sealed year.", who: "harness" },
];

export type FoldRow = { fold: number; train: string; elect: string; test: string };

export const GROUPS: Record<string, string[]> = {
  A: ["ARXIV", "ENERGINET", "GIOS", "TREASURY", "ZENODO"],
  B: ["BFE", "MUENCHEN_RAD", "STACKEX", "WATERINFO_VL", "XVPCA"],
  C: ["FLUNET", "IRCEL", "LYFT", "RIVM", "TOR"],
};

export const FOLDS: FoldRow[] = [
  { fold: 1, train: "A", elect: "B", test: "C" },
  { fold: 2, train: "B", elect: "C", test: "A" },
  { fold: 3, train: "C", elect: "A", test: "B" },
];

export type Window = { name: string; share: string; use: string; tone: "agent" | "harness" | "sealed" };

export const WINDOWS: Window[] = [
  { name: "D1_train", share: "50%", use: "L1 fits models", tone: "agent" },
  { name: "D1_eval", share: "20%", use: "L1 checks its own work", tone: "agent" },
  { name: "D1_sel", share: "15%", use: "Harness picks the best model", tone: "harness" },
  { name: "D1_score", share: "15%", use: "Harness scores it", tone: "harness" },
  { name: "D0", share: "12 months", use: "Sealed test year, scored once", tone: "sealed" },
];

export type Hash = { label: string; value: string; note: string; href?: string };

export const PLAN_COMMIT = "cc999c2e498ac0c71fbfda4fb704e03c830e63be";

export const HASHES: Hash[] = [
  {
    label: "Test plan v3 (in force)",
    value: "705fe16d900f823020d9cf64b8c00241d493c3983978cec24dc9c0914959c432",
    note: "Hashed 23 Dec 2026, 17:12 UTC, before the corrected search started. Pins the plan text, the methodology, the analysis code, the harness, the data manifest and the environment.",
    href: repoFile("m8/test_plan.v3.lock.json", PLAN_COMMIT),
  },
  {
    label: "Test plan v1 (superseded)",
    value: "caee57efdad771574069570d11283f8b85412a779f1806a1ea5d013bc922bd5b",
    note: "Hashed 19 Dec 2026 for the first search, which was replaced (deviation D-8). Kept as a record.",
    href: repoFile("m8/test_plan.lock.json"),
  },
];

export type Deviation = { id: string; title: string; when: string; href: string };

const METHOD = repoFile("methodology.md");
const DEV_REF = "claude/project-thread-ew1bee";

export const DEVIATIONS: Deviation[] = [
  { id: "D-1", when: "before the hash", title: "The seed gate is corrected to the spread of the mean over seeds, as its stated purpose requires.", href: METHOD },
  { id: "D-2", when: "10 Dec", title: "The search runs at 3 seeds with the seed gate failed. Recorded as a waiver, not a pass.", href: METHOD },
  { id: "D-3", when: "17 Dec", title: "The pilot's sizing numbers were measured with a scoring shortcut. Disclosed; nothing in the experiment changes.", href: METHOD },
  { id: "D-4", when: "17 Dec", title: "Four frameworks per outer iteration and five outer iterations, the same for every arm.", href: METHOD },
  { id: "D-5", when: "17 Dec", title: "Stricter readings for the headline result: a gain is claimed only when every check passes.", href: METHOD },
  { id: "D-6", when: "17 Dec", title: "CPU only, so a hardware change can never fall unevenly on the arms.", href: METHOD },
  { id: "D-7", when: "17 Dec", title: "Schedule, fold-by-fold freezes, and a pre-declared fallback that drops fold 3 whole.", href: METHOD },
  { id: "D-8", when: "22 Dec", title: "The first search ran on an inner-agent harness that hid basic facts from the agent. The search is rerun in full on a corrected harness.", href: METHOD },
  { id: "D-9", when: "22 Dec", title: "A gate pilot opens the rerun, with pass thresholds fixed in advance.", href: METHOD },
  { id: "D-10", when: "23 Dec", title: "The end date and the fold-3 cut-off move to 25 Dec.", href: METHOD },
  { id: "D-11", when: "23 Dec", title: "The first gate pilot failed on two intake faults of ours. Both are fixed; the gate pilot is repeated under plan v3 and passes.", href: METHOD },
  { id: "D-13", when: "25 Dec", title: "Fold 3 is brought back after its cut-off, which outside outages had caused. Decided before any test-phase output existed. (Replaces a draft, D-12, never used.)", href: repoFile("loop/deviations/D-13.md", DEV_REF) },
  { id: "D-14", when: "25 Dec", title: "32 test units hit by a sandbox permission fault were run again. The analysis is reported both ways: as recorded, and with all 32 counted as failures.", href: repoFile("loop/deviations/D-14.md", DEV_REF) },
  { id: "D-15", when: "25 Dec", title: "The model drift checks on the rerun ran late; the final one ran after the sealed batch had started.", href: repoFile("loop/deviations/D-15.md", DEV_REF) },
];

export type Milestone = { date: string; title: string; body: string; state: "done" | "now" | "next" };

export const TIMELINE: Milestone[] = [
  { date: "Nov 2026", state: "done", title: "Protocol and design", body: "The seven-step protocol, the 15 tasks chosen under a written contamination rule, and the fold assignment." },
  { date: "4 Dec", state: "done", title: "Pilot", body: "One fold, used only to size the study. Its runs are discarded." },
  { date: "19–20 Dec", state: "done", title: "First search", body: "Plan v1 hashed and 72 runs completed. An audit then found that most inner-agent runs failed because of our harness, so this search was replaced (D-8)." },
  { date: "22–23 Dec", state: "done", title: "Corrected harness and plan v3", body: "Harness fixed, plan v3 hashed, and a gate pilot with pass thresholds set in advance. It failed once, was fixed and then passed (D-9, D-11)." },
  { date: "24–25 Dec", state: "done", title: "Search, on the corrected harness", body: "72 runs and 1,320 frameworks across 3 folds, through a full disk, an API billing stop and a host outage. Fold 3 was brought back after its cut-off (D-13)." },
  { date: "25 Dec", state: "done", title: "Freeze and sealed test phase", body: "Each fold frozen, the test-phase runner locked, then 4,365 units run fresh on test tasks (D-14)." },
  { date: "25 Dec", state: "done", title: "Sealed scores and analysis", body: "The sealed year scored once, in one batch. The pre-registered analysis and its sensitivity version were run as hashed." },
  { date: "27 Dec", state: "done", title: "Raw results published", body: "The study's lead read the sealed results first, as the plan requires. The raw numbers are now public, with explanations and without interpretation." },
  { date: "Now", state: "now", title: "Interpreting the results", body: "The readings the plan defines, and the discussion, are being written." },
  { date: "Next", state: "next", title: "Write-up", body: "The results and every deviation, reported whatever they show." },
];

export const ALWAYS_REPORTED = [
  {
    title: "The one primary test",
    body: "Guided search against independent sampling on the sealed score, one-sided, with its intervals and the three fold means.",
  },
  {
    title: "The smallest gain the design rules out",
    body: "So that a null result reads as \"no gain larger than this\" instead of \"no evidence\".",
  },
  {
    title: "How much a naive evaluation overstates",
    body: "Scores measured without the task and time seals, set against the sealed ones. A headline result in its own right.",
  },
  {
    title: "Whether feedback helps over outer iterations",
    body: "The score of the framework that would have been elected after each outer iteration, guided against no-feedback.",
  },
  {
    title: "Diagnostics",
    body: "How well the election picks, how optimistic it is, overfitting, failure rates, and how diverse each arm's frameworks were.",
  },
  {
    title: "Every deviation",
    body: "Including the replaced first search and the 32 re-drawn test units, with the analysis reported both ways.",
  },
];

/**
 * Tasks where the gradient-boosting reference scores the failure value. Found by reading the
 * test-phase records (27 Dec 2026); the pinned analysis is unchanged.
 */
export const GBM_FAILURES: { source: string; cause: "gap" | "timeout"; detail: string }[] = [
  { source: "FLUNET", cause: "gap", detail: "All 8 grid points stop on D1_eval at an origin with a missing lag; the tie rule picks point 0, which stops the same way on D1_score." },
  { source: "IRCEL", cause: "gap", detail: "All 8 grid points stop on D1_eval at an origin with a missing lag; the tie rule picks point 0, which stops the same way on D1_score." },
  { source: "RIVM", cause: "gap", detail: "All 8 grid points stop on D1_eval at an origin with a missing lag; the tie rule picks point 0, which stops the same way on D1_score." },
  { source: "TOR", cause: "gap", detail: "All 8 grid points stop on D1_eval at an origin with a missing lag; the tie rule picks point 0, which stops the same way on D1_score." },
  { source: "GIOS", cause: "gap", detail: "The grid runs on D1_eval, but the chosen point meets an origin with a missing lag on D1_score." },
  { source: "ENERGINET", cause: "timeout", detail: "The D1_score job hit the 380 s time limit during the busiest scoring hour of the test phase. Rerun off the server, the same code passes the checks in about 20 s." },
];

/** Each limit of the search, how the harness enforces it, and who is told about it. */
export const ENFORCED: { limit: string; value: string; how: string; told: string }[] = [
  { limit: "LLM tokens, per L1 run", value: "62,000", how: "The harness adds up the usage of every API call and stops the run once the total crosses the cap. A model from the call that crosses it is not kept, so a run can overshoot by one call at most.", told: "L0" },
  { limit: "CPU, per L1 run", value: "1,306 core-seconds", how: "Measured from the run's control group; the whole process tree is killed at the cap.", told: "—" },
  { limit: "Cores and memory", value: "2 cores, 4 GB", how: "Each run sits in its own systemd scope with a 200% CPU quota and a 4 GB memory limit, pinned to two cores.", told: "L0 and L1" },
  { limit: "Wall clock, per L1 run", value: "380 s", how: "The run is killed when it is reached. It catches hangs; it is not counted as spend.", told: "L0" },
  { limit: "One fit and its predictions", value: "60 s", how: "Checked by the harness on every submitted model.", told: "L0 and L1" },
  { limit: "Tool calls", value: "30 per iteration", how: "Counted in the L1 harness.", told: "L0" },
  { limit: "Iterations per L1 run, Kₘₐₓ (T₁ in the plan)", value: "6 to 20, set by L0", how: "Read from the framework's configuration and moved to the nearest end if outside the range; 6 if missing.", told: "L0" },
  { limit: "GPU", value: "None", how: "No GPU is visible to any run (deviation D-6), so the GPU cap never binds.", told: "—" },
  { limit: "Whole search run", value: "22.4 M tokens, 470,160 CPU core-seconds", how: "Checked before every outer iteration. Independent sampling stops as soon as its spend reaches its paired guided run's on any one resource.", told: "—" },
  { limit: "L0 calls", value: "500 per run", how: "Capped in the client that sends L0's calls.", told: "—" },
];

/** Model scoring: what we want, then the rule that gives it (methodology.md, steps 4 and the harness checks). */
export const MODEL_DECISIONS: { want: string; decision: string; detail?: string }[] = [
  {
    want: "Scores that compare across series with very different scales, where doubling the error and halving it are equally far from the baseline.",
    decision: "A model's score is −log(MASE ÷ MASE of seasonal naive) on a window. 0 means as good as repeating the last season; higher is better.",
    detail: "The mean of these scores over tasks is the log of the geometric mean of the error ratios, the usual way to average relative errors.",
  },
  {
    want: "A model is never judged on data used to build or to pick it.",
    decision: "Each series is cut in time order, with a one-horizon gap between windows: L1 fits on D1_train and checks on D1_eval; the harness picks on D1_sel and scores on D1_score; D0 is sealed.",
    detail: "Every decision uses up the data it looks at. L1 tunes on D1_eval, so scores there are optimistic; picking on D1_sel makes scores there optimistic too; so the score comes from D1_score, which played no part in any choice.",
  },
  {
    want: "A framework that makes many models gains only if choosing among them really finds a better one.",
    decision: "No cap on the number of models. The pick is made on D1_sel and the score is taken on D1_score.",
    detail: "The lucky draw happens on D1_sel; the winner's bias stays there and does not reach the score.",
  },
  {
    want: "A score counts only if the model is usable, can be rebuilt, and used no data it should not have.",
    decision: "Three checks before scoring: valid output (the right number of finite values); a rebuild from scratch with the stored seed whose error on D1_sel is within 5% of the original's; and no read beyond the history the model was handed.",
    detail: "The goal of the rebuild check is stable performance, not identical predictions: models may use randomness by design, and one rule covers every model, so nobody decides case by case which models may vary. Whether predictions are bit-identical is recorded, not required. The check is explained in full below.",
  },
  {
    want: "A broken model counts as a bad result, never as a missing one.",
    decision: "A failed model scores −log 2 ≈ −0.69, the score of a model twice as bad as seasonal naive, in the same units as every other score.",
    detail: "The analysis is repeated with −log 1.5 and −log 4, and failure rates are reported beside the scores.",
  },
  {
    want: "No search data of any task overlaps the test year of any task, and the test year is after the LLM's training cutoff.",
    decision: "The sealed year starts on the same date, 1 July 2025, for every task.",
  },
];

export const SOURCES_COMPARATOR: { label: string; href: string; note: string }[] = [
  {
    label: "Gideoni, Risi and Gal, Simple Baselines are Competitive with Code Evolution, arXiv:2602.16805 (2026)",
    href: "https://arxiv.org/abs/2602.16805",
    note: "Independent random sampling and sequential conditioned sampling against ShinkaEvolve, ADAS and AIDE.",
  },
  {
    label: "Hu, Lu and Clune, Automated Design of Agentic Systems, ICLR 2025, arXiv:2408.08435",
    href: "https://arxiv.org/abs/2408.08435",
    note: "ADAS, the agent-design search compared above; the closest prior design to L0.",
  },
];

/** Agentic search systems the study is often compared with: what each searches over, and how this study differs. */
export const RELATED_SYSTEMS: { name: string; href: string; cite: string; searches: string; judged: string; here: string }[] = [
  {
    name: "ADAS",
    cite: "Hu, Lu and Clune, Automated Design of Agentic Systems, ICLR 2025, arXiv:2408.08435",
    href: "https://arxiv.org/abs/2408.08435",
    searches: "A meta agent writes new agent designs in code, guided by an archive of earlier designs and their scores.",
    judged: "On held-out questions of the benchmark it searched on, and on transfer to other domains and models.",
    here: "The closest design to L0: a search over agents. Here the agent L0 designs (L1) is itself a search over models.",
  },
  {
    name: "AIDE",
    cite: "Jiang et al., AIDE: AI-Driven Exploration in the Space of Code, arXiv:2502.13138 (2025)",
    href: "https://arxiv.org/abs/2502.13138",
    searches: "A tree search over solution code for one machine-learning task: draft, debug, improve.",
    judged: "On that task's held-out metric.",
    here: "Close to what one L1 run does: a search over models for one series.",
  },
  {
    name: "AlphaEvolve, ShinkaEvolve",
    cite: "Novikov et al., AlphaEvolve, arXiv:2506.13131 (2025); Lange, Imajuku and Cetin, ShinkaEvolve, arXiv:2509.19349 (2025)",
    href: "https://arxiv.org/abs/2506.13131",
    searches: "Evolution of programs by an LLM, with an automatic evaluator choosing which programs survive.",
    judged: "By the evaluator's score on the problem being solved.",
    here: "One level: they search for a solution. L0 searches for a way of searching for solutions.",
  },
];

export const HOW_WE_DIFFER: { title: string; body: string }[] = [
  {
    title: "Two levels",
    body: "L0's output is not a model or a program but a search method (a framework). A framework is judged by how good the models it makes L1 find are, on tasks it was not searched on.",
  },
  {
    title: "A sealed test",
    body: "The final score comes from tasks the search never used and from a year that starts after the LLM's training cutoff.",
  },
  {
    title: "An equal-budget control, fixed in advance",
    body: "The headline test is pre-registered: guided search against independent sampling at the same cost, with search without feedback as the mechanism control.",
  },
];

/**
 * The research questions as the plan and methodology define them: question, metric, how it is
 * measured, how it is read. Wording follows methodology.md B.3 to B.5 and B.7 and plan v3 section 9.
 */
/**
 * The questions, in the order of the study's rationale: one claim (is the protocol useful), then how the
 * protocol behaves. `locked` names the analysis of the hashed plan each one maps to, so a reader can check
 * it against the hash. `exploratory` lists additions that are not in the locked plan.
 */
export type RQ = {
  id: string;
  locked: string;
  short: string;
  question: string;
  role: string;
  note?: string;
  metrics: string[];
  how: string[];
  read: string[];
  exploratory?: string[];
};

export const RQS: RQ[] = [
  {
    id: "Q1",
    locked: "RQ1, the primary test",
    short: "Is guided search worth its budget?",
    question: "On tasks the search never used, does the framework guided search (GS) elects score higher on the sealed year than the one independent sampling (IS) elects at the same spend?",
    role: "The one claim of the study: a single test, declared with its direction before the search.",
    note: "Why the comparator is independent sampling and not 0. A search that improves over its outer iterations may only be drawing more: the best of N independent draws gets better as N grows. And 0 is seasonal naive, which the LLM can beat from its first prompt with no search at all. Independent sampling uses the same LLM, starting prompt, election and spend, and lacks only the loop (no history, no scores), so D(g) is what the loop adds. Shared luck cancels too: run r of each arm shares its seeds, each D(g) averages 8 runs, and the sign-flip test asks whether D̄ is larger than random signs would give.",
    metrics: [
      "$J_0(i;g)$: the framework score with the sealed year D0 as scoring window, on test task $g$.",
      "$d(r,g)=J_0(\\phi^{\\star}_{\\mathrm{GS}}(r);g)-J_0(\\phi^{\\star}_{\\mathrm{IS}}(r);g)$, and $D(g)$ its mean over the $R=8$ runs of the fold that tests $g$.",
      "$\\bar D$ = the mean of $D(g)$ over the 15 test tasks. The search was run three times, once per fold; the task groups rotate, so each task is a test task in exactly one fold: 5 per fold, 15 in all.",
    ],
    how: [
      "Exact sign-flip test over all $2^{15}$ sign patterns of $D(g)$, one-sided (GS higher), $\\alpha=0.05$.",
      "Task bootstrap, 10,000 draws: 95% interval and $U$, its 95th percentile.",
      "Two-level bootstrap (runs within each fold, then tasks): a second interval and $U_{2\\mathrm{L}}$.",
      "The three fold means of $D(g)$.",
    ],
    read: [
      "\"Guided search is more efficient\" only if the sign-flip passes, the two-level interval excludes 0 and all three fold means are positive.",
      "Otherwise \"no gain of 5% or more\" if $U$ and $U_{2\\mathrm{L}}$ are both below $\\delta=\\log 1.05$.",
      "Otherwise \"unresolved\". In every case the smallest gain the design rules out, $e^{U}-1$ in MASE, is reported.",
      "With 15 tasks the design detects an effect of about 0.65 standard deviations of D(g) at 80% power; smaller effects stay unresolved.",
    ],
  },
  {
    id: "Q2",
    locked: "Secondary test and the RQ4 contrast",
    short: "Does the feedback help?",
    question: "Does guided search beat the same search loop with the scores removed (no feedback, NF)?",
    role: "The mechanism. NF keeps the loop, the history and the number of tries, and removes only the scores.",
    note: "Equal tries. GS and NF both write n = 4 frameworks in each of I = 5 outer iterations, all run, with no early stop (deviation D-4): 20 per run, 480 per arm. The report is read only by L0, whose tokens are under 1% of a run's spend, so it does not cut GS's tries. Holm: the secondary test is in a family of one. ADAS against GS was planned as its second member and was not run, so the adjustment changes nothing; the primary test stands alone.",
    metrics: [
      "$\\bar D$ with NF in place of IS: $d(r,g)=J_0(\\phi^{\\star}_{\\mathrm{GS}}(r);g)-J_0(\\phi^{\\star}_{\\mathrm{NF}}(r);g)$.",
      "$C=[\\bar J_0^{\\mathrm{GS}}(5)-\\bar J_0^{\\mathrm{GS}}(1)]-[\\bar J_0^{\\mathrm{NF}}(5)-\\bar J_0^{\\mathrm{NF}}(1)]$, from the curves of Q3.",
    ],
    how: [
      "The test: the same sign-flip, bootstraps and rule as Q1, Holm-adjusted.",
      "The contrast: per task, then averaged over the 15 test tasks, with a task-bootstrap 95% interval. No p-value.",
    ],
    read: [
      "The test, by the rule of Q1: the scores help, add less than 5%, or unresolved.",
      "$C$'s interval above 0: the feedback adds to iterating. Containing 0: no separation, read with both curves. Below 0: the feedback misdirects.",
      "Q1 can hold without Q2 (iterating on one's own frameworks may be what helps), and the reverse.",
    ],
  },
  {
    id: "Q3",
    locked: "RQ4 curves",
    short: "Does searching longer help?",
    question: "Does the framework a run elects get better as the search runs more outer iterations?",
    role: "A measurement over outer iterations, for guided search and no feedback.",
    metrics: [
      "$\\phi^{\\star}_a(r,t)$: the framework arm $a$ would elect had run $r$ stopped after outer iteration $t$ (top 4 of outer iterations $1\\dots t$ by $J_{\\mathrm{sel}}$ on $T_{\\mathrm{train}}$, then the best on $T_{\\mathrm{eval}}$).",
      "$\\bar J_0^{a}(t)$: its $J_0$ on the test tasks, mean over runs and tasks, at $t=1,\\dots,5$.",
    ],
    how: [
      "The elections at each point are made by the harness during the search and never shown to an agent.",
      "Each point's framework is run on the test tasks in the test phase and scored on D0.",
    ],
    read: ["No single point of a curve is read as a finding; the locked reading is the contrast $C$ of Q2."],
    exploratory: [
      "Each arm's own rise, $\\bar J_0^{a}(5)-\\bar J_0^{a}(1)$, with an interval. Not in the locked plan; not computed.",
      "Independent sampling over its draws. It has no outer iterations (it draws batches of 4 until it reaches its paired GS run's spend), and the recorded runs hold no sealed score for what it would elect after each batch, so this curve is not available.",
    ],
  },
  {
    id: "Q4",
    locked: "Reference rows (descriptions)",
    short: "Are the models strong?",
    question: "How do the elected frameworks of each arm compare with seasonal naive and with a fixed gradient-boosting model?",
    role: "Descriptions reported beside the means. No test.",
    metrics: [
      "$\\bar J_0^{a}$: the arm's sealed score, mean over test tasks. 0 is seasonal naive.",
      "$s(\\mu_{\\mathrm{GBM}};D0)$: one LightGBM pipeline per task, its grid point chosen on D1_eval, refit and scored by the harness like any model.",
      "The share of the gap to the tree an arm closes, $s(\\phi^{\\star};D0)/s(\\mu_{\\mathrm{GBM}};D0)$, on tasks where the tree beats naive by 5% in MASE.",
      "$P$ (last checkpoint only) and the failure share.",
    ],
    how: ["Means over runs and tasks, as computed by the pinned analysis."],
    read: ["0 is as good as seasonal naive; a share of 1 is as good as the tree."],
    exploratory: ["A test of an arm against a reference. Not in the locked plan; not computed."],
  },
  {
    id: "Q5",
    locked: "RQ2 and RQ3",
    short: "Does the election pick well, and how biased is it?",
    question: "When the protocol picks a model, then a framework, does it pick a good one, and how much better does the pick look than it is?",
    role: "Diagnostics: they show whether Q1 could be an artifact of the election or of the tasks.",
    metrics: [
      "$\\pi$: the share of the other models of an L1 run that its picked model beats, on D1_score and D0 pooled. 0.5 is chance, 1 a perfect pick.",
      "$O$: how much the picked model's score drops from D1_score to D0, minus the average drop of the models not picked.",
      "$G(r)=J_{\\mathrm{sel}}(\\phi^{\\star}(r);T_{\\mathrm{eval}})-J_0(\\phi^{\\star}(r);T_{\\mathrm{test}})$, reported as $G_{\\mathrm{IS}}-G_{\\mathrm{GS}}$.",
      "Overfit $A_{\\mathrm{train}}(g)$, $A_{\\mathrm{eval}}(g)$: $J_0(\\phi^{\\star};g)$ with $g$ a training (or election) task of its fold, minus $J_0(\\phi^{\\star};g)$ with $g$ a test task. Each task takes every role once across the folds, and the elected frameworks are re-run on it in each.",
      "Feedback gap at the outer iterations of Q3: $J_{\\mathrm{sel}}(\\phi^{\\star}_a(r,t);T_{\\mathrm{train}})-J_{\\mathrm{sel}}(\\phi^{\\star}_a(r,t);T_{\\mathrm{eval}})$.",
    ],
    how: ["Means, spreads and task-bootstrap 95% intervals. No p-values."],
    read: [
      "A bias is declared only if its interval excludes 0. None of these can rescue or overturn Q1.",
      "$G_{\\mathrm{IS}}-G_{\\mathrm{GS}}$ centred on 0: guided search's optimism is that of picking a maximum, not extra optimism from feedback.",
      "Positive overfit: the framework does better on tasks it was chosen on. L1* differs between folds, which limits this reading.",
    ],
    exploratory: [
      "The elected framework against the three other candidates it was elected against, all scored on D0 on the test tasks. The plan cut this before the hash for cost, and most candidates have no sealed score, so it is not available.",
    ],
  },
  {
    id: "B.7",
    locked: "B.7 (2)",
    short: "How much would an evaluation without the seals have overstated?",
    question: "Most search papers report the winner's score on the tasks it was chosen on, in a period the LLM may have seen. On the same runs, how far is that number from the sealed one?",
    role: "Reported with the same prominence whatever Q1 shows. Measurements, not tests.",
    note: "The two seals. Task seal: the score that counts comes from tasks used neither to search nor to elect (T_test). Time seal: it comes from D0, the year after the LLM's training cutoff; before the cutoff the LLM may have seen the series.",
    metrics: [
      "From the tasks (task seal removed): $J_{\\mathrm{sel}}(\\phi^{\\star};T_{\\mathrm{eval}})-J_0(\\phi^{\\star};g)$, the election score minus the sealed score; the same with the training score.",
      "Of the gap between arms: $N(g)-D(g)$, the GS − IS gap read on $g$ as an election task, minus the sealed gap. If $N$ is positive and $D$ is not, the seals change the conclusion.",
      "From the period (time seal removed): $\\Delta_{\\mathrm{time}}=[s_{\\mathrm{score}}-s_0]_{\\phi^{\\star}}-[s_{\\mathrm{score}}-s_0]_{\\mathrm{GBM}}$, on the test tasks.",
    ],
    how: ["Averaged over runs per task; task-bootstrap 95% intervals."],
    read: [
      "Positive: the unsealed number is higher than the sealed one, by that much.",
      "$\\Delta_{\\mathrm{time}}$ mixes possible memorisation with any change of regime that affects LLM-built models and the tree differently. On the 6 tasks where the tree shows the failure score, its own change is 0 by construction, so no correction applies there.",
    ],
  },
];

/** Milestones of the search and test phase, Paris time, with the changes made during or after the search. */
export const RUN_LOG: { when: string; what: string; kind: "event" | "change" | "stop" }[] = [
  { when: "23 Dec, 21:51", what: "Search starts on the corrected harness, plan v3 hashed (705fe16d…).", kind: "event" },
  { when: "24 Dec, morning", what: "Server disk full: 21 runs fail and are resumed from their saved state. No result is re-drawn.", kind: "stop" },
  { when: "24 Dec, 11:56", what: "API billing stop: the search waits; resumed 25 Dec 07:34. Calls that failed were never cached.", kind: "stop" },
  { when: "25 Dec, 10:21", what: "Search done for all three folds: 72 runs, 1,320 frameworks.", kind: "event" },
  { when: "25 Dec", what: "D-13: fold 3 is kept, after its cut-off had been passed because of the outages. Decided before any test-phase output.", kind: "change" },
  { when: "25 Dec, 20:21", what: "D-14: 32 test units hit by a sandbox permission fault were run again. Rule confirmed before the sealed scores: main analysis uses the reruns; a sensitivity counts them as failures.", kind: "change" },
  { when: "25 Dec, 22:37", what: "Sealed year scored, once, in one batch.", kind: "event" },
  { when: "25 Dec, 22:49", what: "D-15: the model drift checks ran late; the last one after the sealed batch had started.", kind: "change" },
  { when: "25 Dec, 23:00", what: "Pre-registered analysis run as hashed.", kind: "event" },
  { when: "27 Dec", what: "Raw results published, without interpretation.", kind: "event" },
];

/**
 * Kₘₐₓ chosen by L0 for every framework of the final search, by arm (1,320 frameworks), and how each
 * L1 run of the search ended (training and election tasks, 27,930 runs). From the search records.
 */
export const T1_HIST: Record<"l0" | "no_feedback" | "independent", Record<number, number>> = {
  l0: { 6: 175, 7: 17, 8: 117, 9: 11, 10: 80, 11: 5, 12: 60, 14: 4, 20: 11 },
  no_feedback: { 6: 143, 7: 24, 8: 116, 9: 13, 10: 87, 11: 5, 12: 60, 13: 4, 14: 14, 15: 3, 16: 6, 17: 1, 18: 2, 20: 2 },
  independent: { 6: 127, 7: 15, 8: 86, 10: 76, 12: 49, 14: 4, 15: 1, 16: 1, 20: 1 },
};
export const L1_STOPS: Record<"l0" | "no_feedback" | "independent", { completed: number; tokens: number; time: number }> = {
  l0: { completed: 9560, tokens: 813, time: 112 },
  no_feedback: { completed: 9745, tokens: 770, time: 90 },
  independent: { completed: 5974, tokens: 702, time: 164 },
};

/** Recent work the Overview page positions the study against. Each paper was opened and read before citing. */
export const LIT: { head: string; body: string; refs: { id: string; label: string }[] }[] = [
  {
    head: "Simple baselines often match LLM search",
    body: "Independent sampling or greedy controls, at equal cost, matched code evolution in mathematics, agent scaffolds, combinatorial heuristics and ML competitions, and matched agent-harness evolution on Terminal-Bench. On scaffolds, noisy evaluation led search to pick weaker designs, with accuracy dropping by over 10% from validation to test.",
    refs: [
      { id: "2602.16805", label: "Gideoni, Risi & Gal 2026" },
      { id: "2612.04951", label: "Tran & Hamid 2026" },
      { id: "2607.12227", label: "Wang et al. 2026" },
    ],
  },
  {
    head: "Budget accounting changes the ranking",
    body: "Counted in tokens rather than proposals, evolution leads independent sampling by 5% or less on 12 of 15 task-method pairs. Much of the reported advantage comes from how the budget is counted.",
    refs: [{ id: "2610.23977", label: "Oved et al. 2026" }],
  },
  {
    head: "Feedback sometimes helps, and not always the way assumed",
    body: "In a pre-registered token-fair study on ALE-Bench, refining one program beat best-of-N, though the lead did not separate on other benchmarks. In pre-registered runs with an arm that hides the scores, inheriting a parent drove most of the progress; feedback mostly sped up the early rounds.",
    refs: [
      { id: "2611.40326", label: "Xu et al. 2026" },
      { id: "2610.41157", label: "Yang & Shi 2026" },
    ],
  },
  {
    head: "Selecting on a noisy score overstates the winner",
    body: "In pre-registered self-improvement loops, the final selection score exceeded held-out accuracy by 13 to 20 points with 16 selection items, and by 1 to 5 with 256. For forecasters, leakage across time is a known threat to any evaluation.",
    refs: [
      { id: "2610.09239", label: "Hu & Tang 2026" },
      { id: "2506.00723", label: "Paleka et al. 2026" },
    ],
  },
];
