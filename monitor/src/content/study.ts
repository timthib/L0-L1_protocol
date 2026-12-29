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
      "An LLM agent (L0) writes four forecasting frameworks per round for five rounds. After each round it reads how its frameworks scored and writes the next ones.",
  },
  {
    key: "no_feedback",
    name: "Search without feedback",
    role: "The mechanism control",
    sees: ["Its earlier frameworks"],
    hidden: ["Scores and failure reports"],
    body:
      "The same agent, the same rounds, the same history, with every score removed. If guided search wins and this arm does not improve over rounds, the gain comes from the feedback, not from trying more often.",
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
  { n: 2, title: "L0 writes frameworks", body: "Four per round: code, prompts and a configuration that tell L1 how to build a forecaster.", who: "agent" },
  { n: 3, title: "L1 builds models", body: "For each framework, task and seed, an inner agent writes and refines forecasting code, for up to the 6 to 20 rounds L0 set, within fixed caps.", who: "agent" },
  { n: 4, title: "Harness scores", body: "Checks every model, picks the best so far on a selection window and scores it on a later window the agents never see.", who: "harness" },
  { n: 5, title: "Report", body: "Training-task scores go back to L0 (guided arm only). Then the next round starts.", who: "harness" },
  { n: 6, title: "Election", body: "After five rounds, the top four frameworks are re-run on election tasks the search never used, and one is elected.", who: "harness" },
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
  { id: "D-4", when: "17 Dec", title: "Four frameworks per round and five rounds, the same for every arm.", href: METHOD },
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
    title: "Whether feedback helps over rounds",
    body: "The score of the framework that would have been elected after each round, guided against no-feedback.",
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
  { limit: "Tool calls", value: "30 per round", how: "Counted in the L1 harness.", told: "L0" },
  { limit: "Rounds, T₁", value: "6 to 20, set by L0", how: "Read from the framework's configuration and moved to the nearest end if outside the range; 6 if missing.", told: "L0" },
  { limit: "GPU", value: "None", how: "No GPU is visible to any run (deviation D-6), so the GPU cap never binds.", told: "—" },
  { limit: "Whole search run", value: "22.4 M tokens, 470,160 CPU core-seconds", how: "Checked before every round. Independent sampling stops as soon as its spend reaches its paired guided run's on any one resource.", told: "—" },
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
    detail: "The goal of the rebuild check is stable performance, not identical predictions: models may use randomness by design, and one rule covers every model, so nobody decides case by case which models may vary. Whether predictions are bit-identical is recorded, not required. The 5% tolerance was fixed before the study, with the rule.",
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
export type RQ = { id: string; short: string; question: string; role: string; metrics: string[]; how: string[]; read: string[] };

export const RQS: RQ[] = [
  {
    id: "RQ1",
    short: "Does guided search beat independent sampling?",
    question: "On tasks the search never used, does the framework guided search elects score higher on the sealed year than the one independent sampling elects, at the same budget?",
    role: "The one primary test, declared with its direction before the search.",
    metrics: [
      "J₀: the framework score J_sel with the sealed year D0 as the scoring window, on the test tasks.",
      "For each run r and test task g: d(r, g) = J₀ of guided's elected framework − J₀ of independent's. D(g) = the mean over the 8 runs. D̄ = the mean of D(g) over the 15 tasks.",
    ],
    how: [
      "Exact sign-flip test over all 2¹⁵ sign patterns of D(g), one-sided (guided higher), α = 0.05.",
      "Task bootstrap, 10,000 draws: 95% interval and U, its 95th percentile.",
      "Two-level bootstrap (runs within each fold, then tasks): a second interval and U_2L.",
      "The three fold means of D(g).",
      "Secondary: guided against no feedback, same rules, Holm-adjusted (a family of one).",
    ],
    read: [
      "\"Guided search is more efficient\" only if the sign-flip passes, the two-level interval excludes 0 and all three fold means are positive.",
      "Otherwise \"no gain of 5% or more\" if U and U_2L are both below δ = log 1.05.",
      "Otherwise \"unresolved\". In every case the smallest gain the design rules out, e^U − 1 in MASE, is reported.",
      "With 15 tasks the design detects an effect of about 0.65 standard deviations of D(g) at 80% power; smaller effects stay unresolved.",
    ],
  },
  {
    id: "RQ4",
    short: "Feedback, or just more tries?",
    question: "If guided search beats independent sampling, is it because of the feedback, or because a search that runs for many loops gets more tries?",
    role: "The mechanism. A plot with one pre-registered contrast, not a family of tests.",
    metrics: [
      "L1*(r, t): the framework that would be elected if the run stopped after loop t (top 4 of loops 1..t by J_sel on T_train, then the best on T_eval).",
      "Its J₀ on the test tasks at t = 1 … 5, averaged over runs, for guided search and for search without feedback.",
      "Contrast: [guided(5) − guided(1)] − [no feedback(5) − no feedback(1)].",
    ],
    how: [
      "The elections at each point are made by the harness during the search and never shown to an agent.",
      "Each point's framework is run on the test tasks in the test phase and scored on D0.",
      "The contrast gets a task-bootstrap 95% interval.",
    ],
    read: [
      "If the two curves rise together, the gain is more tries.",
      "If guided search pulls away and search without feedback does not, the gain is the feedback.",
      "If guided search does not beat independent sampling, the curves still show whether feedback did anything.",
    ],
  },
  {
    id: "RQ2",
    short: "Does the election pick well?",
    question: "When the protocol picks a model, and then a framework, does it pick a good one?",
    role: "A diagnostic: it shows whether RQ1 could be an artifact of the election.",
    metrics: [
      "(a) Model election π: the share of the other models a seed built that its picked model beats, on the window after (D1_score then D0). 0.5 is chance, 1 a perfect pick.",
      "(b) Optimism O: how much the picked model's score drops from D1_score to D0, minus the average drop of the models not picked.",
      "(c) Election gap G(r) = J_sel(L1*; T_eval) − J₀(L1*; T_test), reported as G(independent) − G(guided).",
    ],
    how: ["Means, spreads and task-bootstrap 95% intervals. No p-values."],
    read: [
      "A bias is declared only if its interval excludes 0.",
      "G(independent) − G(guided) centred on 0 means guided search's optimism is only that of picking a maximum, not extra optimism from feedback.",
    ],
  },
  {
    id: "RQ3",
    short: "Does the elected framework overfit its tasks?",
    question: "Does the elected framework score as well on tasks it never saw as on the tasks used to search or to elect it?",
    role: "A diagnostic: it shows whether RQ1 could be an artifact of the tasks.",
    metrics: [
      "Overfit to training tasks: J₀(L1*; T_train) − J₀(L1*; T_test).",
      "Overfit to election tasks: J₀(L1*; T_eval) − J₀(L1*; T_test).",
      "Feedback gap at the RQ4 points: J_sel(L1*(r, t); T_train) − J_sel(L1*(r, t); T_eval), read as guided minus no feedback.",
    ],
    how: [
      "L1* is re-run fresh on its fold's training and election tasks in the test phase and scored on D0, so only the role of the task changes.",
      "Per task, through the fold rotation (each task is training, election and test task once). Task-bootstrap 95% intervals.",
    ],
    read: [
      "Positive overfit means the framework does better on tasks it was chosen on. L1* differs between folds; that is the limit of this diagnostic.",
      "A feedback gap that grows over loops for guided search and not without feedback is overfitting through the feedback.",
    ],
  },
  {
    id: "B.7",
    short: "How much does a naive evaluation overstate?",
    question: "What would a study without the task and time seals have reported?",
    role: "Reported with the same prominence whatever RQ1 shows. Measurements, not tests.",
    metrics: [
      "From the tasks: the elected framework's score on its election (or training) tasks during the search, minus its sealed score on the test tasks.",
      "Of the arm gap: the guided − independent gap read on election tasks (the naive gap N(g)) minus the sealed gap D(g).",
      "From the period: on the test tasks, [J_score − J₀] of the elected framework minus the same difference for gradient boosting.",
    ],
    how: ["Averaged over runs per task; task-bootstrap 95% intervals."],
    read: ["Positive means the unsealed number is higher than the sealed one, by that much."],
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
