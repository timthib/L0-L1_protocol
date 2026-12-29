/**
 * The study's notation, the same as the plan's (methodology.md and the hashed test plan, section 9).
 * TeX strings are rendered with KaTeX. Prose fields may hold inline math between $…$.
 * Framework i, model m, fold f, arm a, as in the plan.
 */

const Jsel = String.raw`J_{\mathrm{sel}}`;
const J0 = String.raw`J_{0}`;
const Dsel = String.raw`D1_{\mathrm{sel}}`;
const Dsc = String.raw`D1_{\mathrm{score}}`;
const Ttr = String.raw`T_{\mathrm{train}}`;
const Tev = String.raw`T_{\mathrm{eval}}`;
const Tte = String.raw`T_{\mathrm{test}}`;
const mean = (s: string) => String.raw`\operatorname*{mean}_{${s}}`;
const median = (s: string) => String.raw`\operatorname*{median}_{${s}}`;

export type Sym = { sym: string; meaning: string };

/** The symbol table. Same symbols as the plan (methodology.md, test plan section 9). */
export const SYMBOLS: Sym[] = [
  { sym: String.raw`L0,\ L1`, meaning: "Outer agent, which writes frameworks; inner agent, which writes forecasting code" },
  { sym: "a", meaning: "Arm: GS (guided search, L0 in the code), NF (no feedback), IS (independent sampling)" },
  { sym: "f,\\ r", meaning: "Fold (1 to 3), a full separate copy of the search; run of an arm in a fold (1 to $R=8$). Run $r$ of the three arms shares its seeds" },
  { sym: String.raw`i,\ L1^{*}_a(r),\ L1^{*}_a(r,t)`, meaning: "A framework; the framework arm $a$ elects in run $r$; the one it would elect had it stopped after loop $t$" },
  { sym: String.raw`\tau,\ g`, meaning: "A task (one series); $g$ for a test task" },
  { sym: String.raw`${Ttr},\ ${Tev},\ ${Tte}`, meaning: "The five tasks used for search, for election and for test in one fold" },
  { sym: String.raw`D1_{\mathrm{train}},\ D1_{\mathrm{eval}},\ ${Dsel},\ ${Dsc}`, meaning: "Consecutive windows of the past of each series (50/20/15/15%), separated by gaps of $H$ steps" },
  { sym: "D0", meaning: "The sealed year, 1 July 2025 to 30 June 2026" },
  { sym: String.raw`m,\ \hat m_c`, meaning: "A model written by L1; the model the harness picks at checkpoint $c$" },
  { sym: String.raw`s(m;w)`, meaning: "Score of model $m$ on window $w$: minus the log of its MASE relative to seasonal naive" },
  { sym: String.raw`${Jsel}(i;T),\ ${J0}(i;T)`, meaning: "Score of framework $i$ on task set $T$, with models scored on $D1_{\\mathrm{score}}$, or on D0" },
  { sym: "P", meaning: "As $J_0$, last checkpoint only" },
  { sym: String.raw`d(r,g),\ D(g),\ \bar D`, meaning: "Paired difference between arms for run $r$ and test task $g$; its mean over runs; its mean over tasks" },
  { sym: "N(g)", meaning: "The same difference on $g$ in its election role, scored on $D1_{\\mathrm{score}}$ (the naive gap)" },
  { sym: String.raw`U,\ U_{2\mathrm{L}}`, meaning: "One-sided 95% upper bounds on $\\bar D$: task bootstrap, two-level bootstrap" },
  { sym: String.raw`\delta`, meaning: "$\\log 1.05$, the smallest gain of interest (5% in MASE)" },
  { sym: "I,\\ n,\\ S,\\ R,\\ G", meaning: "Outer loops (5), frameworks per loop (4), seeds (3), search runs per arm and fold (8), test tasks (15)" },
  { sym: "K,\\ T_1", meaning: "Rounds an L1 run completed; the rounds its framework allows (6 to 20)" },
  { sym: "H,\\ m_{\\mathrm{s}}", meaning: "Forecast horizon; seasonal period used by seasonal naive and by MASE" },
];

/** The definitions every result builds on, in build order. */
export const CORE: { name: string; tex: string; how: string }[] = [
  {
    name: "Model score",
    tex: String.raw`s(m;w)=-\log\frac{\mathrm{MASE}(m;w)}{\mathrm{MASE}(\text{seasonal naive};w)},\qquad s=-\log 2\ \text{if }m\text{ fails}`,
    how: "0 is seasonal naive; $+0.05$ is about 5% less error. A model that fails a check scores as if its error were twice the naive one.",
  },
  {
    name: "Checkpoints",
    tex: String.raw`t_c=1+\operatorname{round}\!\Big(\tfrac{c\,(K-1)}{4}\Big),\quad c=0,\dots,4;\qquad \hat m_c=\arg\min_{m\ \text{built by round } t_c}\mathrm{MASE}(m;${Dsel})`,
    how: "With $K=8$ rounds the checkpoints are rounds 1, 3, 5, 6 and 8. At each one the harness picks the best model so far on $D1_{\\mathrm{sel}}$.",
  },
  {
    name: "Framework score",
    tex: String.raw`${Jsel}(i;T)=${mean(String.raw`\tau\in T`)}\ ${median("k\\le 3")}\ ${mean("c")}\ s\big(\hat m_c(i,\tau,k);${Dsc}\big)`,
    how: "Mean over the 5 checkpoints of one L1 run, median over its 3 seeds, mean over the tasks of $T$.",
  },
  {
    name: "Sealed score",
    tex: String.raw`${J0}(i;g)=${median("k\\le 3")}\ ${mean("c")}\ s\big(\hat m_c(i,g,k);D0\big)`,
    how: "The same quantity on one test task $g$, from fresh L1 runs, with the picks still made on $D1_{\\mathrm{sel}}$ and the scores taken on the sealed year.",
  },
  {
    name: "Hand-over and election",
    tex: String.raw`\mathcal H_r=\operatorname{top}_4\big\{${Jsel}(i;${Ttr}): i\in\text{all 20 frameworks of run } r\big\},\qquad L1^{*}(r)=\arg\max_{i\in\mathcal H_r}${Jsel}(i;${Tev})`,
    how: "The same rule in every arm. Only the elected framework $L1^*(r)$ is tested.",
  },
];

export type MetricId =
  | "dbar"
  | "tests"
  | "Dg"
  | "j0arm"
  | "gbm"
  | "curve"
  | "contrast"
  | "pi"
  | "optimism"
  | "gdiff"
  | "overfit"
  | "fgap"
  | "level"
  | "armgap"
  | "period"
  | "j0mean"
  | "P"
  | "loggap"
  | "failshare"
  | "drop"
  | "origin"
  | "distance"
  | "families"
  | "short"
  | "runrow";

/** One entry per measure shown on the results page. */
export const METRICS: Record<MetricId, { name: string; tex: string; how: string }> = {
  dbar: {
    name: "Mean paired difference $\\bar D$",
    tex: String.raw`d(r,g)=${J0}(L1^{*}_{\mathrm{GS}}(r);g)-${J0}(L1^{*}_{\mathrm{IS}}(r);g),\quad D(g)=\frac1R\sum_{r=1}^{R}d(r,g),\quad \bar D=\frac1G\sum_{g=1}^{G}D(g)`,
    how: "Run $r$ of guided search is paired with run $r$ of the other arm in the same fold. $g$ runs over the 15 test tasks: each fold tests its own 5 tasks, so the three folds together test all 15. $R=8$, $G=15$. The no-feedback row uses the same formula with NF in place of IS. $1-e^{-\\bar D}$ is the average relative reduction in MASE.",
  },
  tests: {
    name: "Test and bounds",
    tex: String.raw`p=\frac{1}{2^{G}}\#\Big\{\varepsilon\in\{\pm1\}^{G}:\tfrac1G\textstyle\sum_g\varepsilon_g D(g)\ge\bar D\Big\},\qquad U=q_{0.95}\big(\bar D^{*}\big)`,
    how: "Sign-flip: all $2^{15}=32{,}768$ sign patterns. $\\bar D^*$: $\\bar D$ recomputed on 10,000 bootstrap draws of the tasks; $U_{2\\mathrm{L}}$ the same with runs resampled within folds first. $e^{U}-1$ is the smallest gain in MASE the data rule out. Holm adjusts the secondary comparison; its family has one member.",
  },
  Dg: {
    name: "Per task: $D(g)$ and the naive gap $N(g)$",
    tex: String.raw`N(g)=\frac1R\sum_r\Big[${Jsel}(L1^{*}_{\mathrm{GS}}(r);\{g\})-${Jsel}(L1^{*}_{\mathrm{IS}}(r);\{g\})\Big],\qquad g\in${Tev}\ \text{of another fold}`,
    how: "Solid dot: $D(g)$ as above, $g$ in its test role, scored on D0. Hollow dot: $N(g)$, the same difference read when $g$ served for election, scored on $D1_{\\mathrm{score}}$: what a study without seals would report.",
  },
  j0arm: {
    name: "Sealed score of one arm on one task",
    tex: String.raw`\bar J_0^{a}(g)=\frac1R\sum_{r=1}^{R}${J0}(L1^{*}_{a}(r);g)`,
    how: "For arm $a$, the mean over the 8 runs of the fold that tests $g$.",
  },
  gbm: {
    name: "Gradient-boosting reference",
    tex: String.raw`s(m_{\mathrm{GBM}};D0)`,
    how: "One fixed LightGBM pipeline per task, grid point chosen on $D1_{\\mathrm{eval}}$, refit and scored by the harness like any model. Not an arm and not in any test.",
  },
  curve: {
    name: "Sealed score over loops",
    tex: String.raw`\bar J_0^{a}(t)=\frac1G\sum_g\frac1R\sum_r ${J0}\big(L1^{*}_{a}(r,t);g\big),\quad t=1,\dots,5`,
    how: "$L1^*_a(r,t)$ is the framework run $r$ would have elected had it stopped after loop $t$: hand-over and election applied to the frameworks of loops 1 to $t$. Guided and no-feedback only.",
  },
  contrast: {
    name: "RQ4 contrast $C$",
    tex: String.raw`C=\big[\bar J_0^{\mathrm{GS}}(5)-\bar J_0^{\mathrm{GS}}(1)\big]-\big[\bar J_0^{\mathrm{NF}}(5)-\bar J_0^{\mathrm{NF}}(1)\big]`,
    how: "Computed per task, then averaged over the 15 test tasks, with a task-bootstrap 95% interval.",
  },
  pi: {
    name: "Model-election percentile $\\pi$",
    tex: String.raw`\pi=\frac{\#\{m\in M:e(m)>e(\hat m)\}}{|M|-1}`,
    how: "$M$: all models of one L1 run (at least two). $\\hat\m$: the one picked at the last checkpoint. $e$: MASE on $D1_{\\mathrm{score}}$ and D0 pooled. 0.5 is chance, 1 a perfect pick. Mean over runs per task, then over tasks.",
  },
  optimism: {
    name: "Optimism of the pick $O$",
    tex: String.raw`O=\big[s(\hat m;${Dsc})-s(\hat m;D0)\big]-\frac{1}{|M|-1}\sum_{m\ne\hat m}\big[s(m;${Dsc})-s(m;D0)\big]`,
    how: "How much better the pick looked than it was, net of the change of period that every model of the run goes through.",
  },
  gdiff: {
    name: "Election gap $G(r)$",
    tex: String.raw`G(r)=${Jsel}(L1^{*}(r);${Tev})-${J0}(L1^{*}(r);${Tte}),\qquad G(\mathrm{IS},r)-G(\mathrm{GS},r)`,
    how: "The same optimism at the level of frameworks. One dot per paired run; the forest row is its task-bootstrap mean.",
  },
  overfit: {
    name: "Overfit to search and election tasks",
    tex: String.raw`O_{\mathrm{train}}(g)=${J0}(L1^{*};g)\big|_{g\in${Ttr}}-${J0}(L1^{*};g)\big|_{g\in${Tte}},\qquad O_{\mathrm{eval}}(g)=${J0}(L1^{*};g)\big|_{g\in${Tev}}-${J0}(L1^{*};g)\big|_{g\in${Tte}}`,
    how: "Each task is a training, an election and a test task once across the three folds, and the elected frameworks are re-run on it in every role, all scored on D0. Positive: better on the tasks it was chosen on. The elected framework differs between folds, which limits this reading.",
  },
  fgap: {
    name: "Feedback gap over loops",
    tex: String.raw`F^{a}(t)=\frac1R\sum_r\Big[${Jsel}\big(L1^{*}_{a}(r,t);${Ttr}\big)-${Jsel}\big(L1^{*}_{a}(r,t);${Tev}\big)\Big]`,
    how: "The training-task score of the framework elected after loop $t$ minus its election-task score, mean over runs.",
  },
  level: {
    name: "Overstatement from the tasks (level)",
    tex: String.raw`${Jsel}(L1^{*};${Tev})-${J0}(L1^{*};g),\qquad ${Jsel}(L1^{*};${Ttr})-${J0}(L1^{*};g)`,
    how: "The score a study would report from the election (or training) tasks, minus the sealed score on each test task $g$. Mean over runs per task, then over tasks.",
  },
  armgap: {
    name: "Overstatement of the gap between arms",
    tex: String.raw`N(g)-D(g)`,
    how: "The naive gap between arms minus the sealed one, per task, then averaged.",
  },
  period: {
    name: "Overstatement from the period",
    tex: String.raw`\Delta_{\mathrm{time}}=\big[s_{\mathrm{score}}-s_{0}\big]_{L1^{*}}-\big[s_{\mathrm{score}}-s_{0}\big]_{\mathrm{GBM}}`,
    how: "On test tasks: the drop from the last D1 window to the sealed year, beyond the drop of gradient boosting on the same task.",
  },
  j0mean: {
    name: "Sealed score of an arm",
    tex: String.raw`\bar J_0^{a}=\frac1G\sum_g\bar J_0^{a}(g)`,
    how: "Mean over the 15 test tasks of the arm's per-task sealed score.",
  },
  P: {
    name: "Last checkpoint only, $P$",
    tex: String.raw`P(i;g)=${median("k\\le3")}\ s\big(\hat m_4(i,g,k);D0\big)`,
    how: "As $J_0$, but with only the model picked at the last round.",
  },
  loggap: {
    name: "Share of the gap to gradient boosting",
    tex: String.raw`\frac{s(L1^{*};D0)}{s(m_{\mathrm{GBM}};D0)}\quad\text{on tasks with}\ \mathrm{MASE}(m_{\mathrm{GBM}})\le0.95\,\mathrm{MASE}(\text{naive})`,
    how: "0 is seasonal naive, 1 is as good as the tree. Tasks where the tree is not 5% better than naive are counted and left out.",
  },
  failshare: {
    name: "Failure share",
    tex: String.raw`\frac{\#\{\text{picked checkpoints scoring }-\log 2\text{ on D0}\}}{\#\{\text{picked checkpoints}\}}`,
    how: "Over the checkpoints that enter $J_0$: the elected framework of every run, on its fold's test tasks.",
  },
  drop: {
    name: "Hand-over drop",
    tex: String.raw`\frac14\sum_{i\in\mathcal H_r}\Big[${Jsel}(i;${Ttr})-${Jsel}(i;${Tev})\Big]`,
    how: "Mixes winner's bias with the change of tasks, so it is read only between arms.",
  },
  origin: {
    name: "Loop of origin",
    tex: String.raw`\frac14\sum_{i\in\mathcal H_r}\mathrm{loop}(i)`,
    how: "Mean loop (1 to 5) the four handed-over frameworks came from.",
  },
  distance: {
    name: "Framework distance",
    tex: String.raw`\operatorname*{mean}_{i\ne i'}\Big(1-\frac{|\mathrm{tok}(i)\cap\mathrm{tok}(i')|}{|\mathrm{tok}(i)\cup\mathrm{tok}(i')|}\Big)`,
    how: "Over pairs of frameworks of one run, on the tokens of code and prompts.",
  },
  families: {
    name: "Model families",
    tex: String.raw`\big|\{\mathrm{family}(i):i\in\text{run } r\}\big|`,
    how: "Families from the estimator classes the code uses, over nine fixed ones: naive, exponential smoothing, ARIMA, Theta, linear, tree boosting, neural network, ensemble, other.",
  },
  short: {
    name: "Runs with fewer than 5 loops",
    tex: String.raw`\#\{r:\ I_r<5\}`,
    how: "Runs whose outer loop stopped before its fifth round of frameworks.",
  },
  runrow: {
    name: "One run",
    tex: String.raw`${Jsel}(L1^{*}(r);${Ttr}),\quad ${Jsel}(L1^{*}(r);${Tev}),\quad \frac15\sum_{g\in${Tte}}${J0}(L1^{*}(r);g),\quad \frac15\sum_{g\in${Tte}}d(r,g)`,
    how: "For each run: its elected framework's score on the training tasks, on the election tasks, its sealed score averaged over the fold's 5 test tasks, and for guided runs the paired difference.",
  },
};
