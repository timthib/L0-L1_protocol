/**
 * The study's notation, shared with the write-up. `plan` gives the hashed plan's symbol where it differs.
 * TeX strings are rendered with KaTeX. Prose fields may hold inline math between $…$.
 * Framework phi, model mu, fold f, arm a (GS, NF, IS), inner iteration j, K_max; plan: i, m, L1*, T_1.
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

export type Sym = { sym: string; meaning: string; plan?: string };

/** The symbol table, the same as the write-up's. `plan` gives the hashed plan's symbol where it differs. */
export const SYMBOLS: Sym[] = [
  { sym: String.raw`\mathrm{L0},\ \mathrm{L1}`, meaning: "Outer agent, which writes frameworks; inner agent, which writes forecasting code" },
  { sym: "a", meaning: "Arm: GS (guided search, with feedback), NF (no feedback), IS (independent sampling)", plan: "L0 for GS; l0, no_feedback, independent in the code" },
  { sym: String.raw`f,\ r,\ k,\ t`, meaning: "Fold (1 to 3); search run of an arm in a fold (1 to $R$); seed (1 to $S$); outer iteration (1 to $I$)" },
  { sym: String.raw`\phi`, meaning: "A framework", plan: "$i$" },
  { sym: String.raw`\mathcal{E}_r`, meaning: "The 4 frameworks run $r$ hands over to election" },
  { sym: String.raw`\phi^{\star}_a(r),\ \phi^{\star}_a(r,t)`, meaning: "Framework elected by run $r$ of arm $a$; the one it would have elected after outer iteration $t$", plan: "$L1^{*}_a(r)$, $L1^{*}_a(r,t)$" },
  { sym: String.raw`\tau,\ g`, meaning: "A task (one series); a test task", plan: "cluster" },
  { sym: String.raw`${Ttr},\ ${Tev},\ ${Tte}`, meaning: "The five tasks used for search, for election and for test in one fold" },
  { sym: String.raw`D1_{\mathrm{train}},\ D1_{\mathrm{eval}},\ ${Dsel},\ ${Dsc}`, meaning: "Consecutive windows of the past of each series (50/20/15/15%), separated by gaps of $H$ steps" },
  { sym: "D0", meaning: "The sealed year, 1 July 2025 to 30 June 2026" },
  { sym: String.raw`\mu,\ \hat\mu_c,\ M`, meaning: "A model written by L1; the model picked at checkpoint $c$; all models of one L1 run", plan: "$m$" },
  { sym: String.raw`j,\ K,\ K_{\max}`, meaning: "Inner iteration of L1; iterations completed; iterations the framework allows (6 to 20)", plan: "$T_1$ for $K_{\\max}$" },
  { sym: "c", meaning: "Checkpoint (1 to 5): the first, the last and three evenly spaced completed iterations" },
  { sym: String.raw`s(\mu;w)`, meaning: "Minus the log of the MASE of model $\\mu$ relative to seasonal naive on window $w$; $-\\log 2$ on failure" },
  { sym: String.raw`${Jsel}(\phi;T),\ ${J0}(\phi;T)`, meaning: "Framework score on task set $T$ (or one task, $T=\\{g\\}$), models scored on $D1_{\\mathrm{score}}$, or on D0" },
  { sym: "P", meaning: "As $J_0$, last checkpoint only" },
  { sym: String.raw`d(r,g),\ D(g),\ \bar D`, meaning: "Paired difference between arms for run $r$ and test task $g$; its mean over runs; its mean over the 15 test tasks" },
  { sym: "N(g)", meaning: "The same difference on $g$ in its election role, scored on $D1_{\\mathrm{score}}$ (the naive gap)" },
  { sym: String.raw`U,\ U_{2\mathrm{L}}`, meaning: "One-sided 95% upper bounds on $\\bar D$: task bootstrap, two-level bootstrap" },
  { sym: String.raw`\delta`, meaning: "$\\log 1.05$, the smallest gain of interest (5% in MASE)" },
  { sym: String.raw`\bar J_0^{a}(t),\ C`, meaning: "Mean sealed score of $\\phi^{\\star}_a(r,t)$ over runs and test tasks; the RQ4 contrast", plan: "curve" },
  { sym: String.raw`\pi,\ O,\ G(r)`, meaning: "Percentile and optimism of the picked model; election gap of a run" },
  { sym: String.raw`A_{\mathrm{train}}(g),\ A_{\mathrm{eval}}(g)`, meaning: "Overfit to search and to election tasks" },
  { sym: String.raw`\Delta_{\mathrm{time}}`, meaning: "Change from $D1_{\\mathrm{score}}$ to D0 beyond that of gradient boosting" },
  { sym: String.raw`I,\ n,\ S,\ R`, meaning: "Outer iterations (5), frameworks per iteration (4), seeds (3), search runs per arm and fold (8)" },
  { sym: String.raw`H,\ m`, meaning: "Forecast horizon; seasonal period of seasonal naive and of MASE" },
];

/** The definitions every result builds on, in build order. */
export const CORE: { name: string; tex: string; how: string }[] = [
  {
    name: "Model score",
    tex: String.raw`s(\mu;w)=-\log\frac{\mathrm{MASE}(\mu;w)}{\mathrm{MASE}(\text{seasonal naive};w)},\qquad s=-\log 2\ \text{if }\mu\text{ fails}`,
    how: "0 is seasonal naive; $+0.05$ is about 5% less error. A model that fails a check scores as if its error were twice the naive one.",
  },
  {
    name: "Checkpoints",
    tex: String.raw`\begin{gathered}j_c=1+\operatorname{round}\!\Big(\tfrac{(c-1)(K-1)}{4}\Big)\quad (c=1,\dots,5)\\ \hat\mu_c=\arg\min_{\mu\ \text{built by } j_c}\mathrm{MASE}(\mu;${Dsel})\end{gathered}`,
    how: "With $K=8$ completed iterations the checkpoints are iterations 1, 3, 5, 6 and 8. At each one the harness picks the best model so far on $D1_{\\mathrm{sel}}$.",
  },
  {
    name: "Framework score",
    tex: String.raw`${Jsel}(\phi;T)=${mean(String.raw`\tau\in T`)}\ ${median("k\\le 3")}\ ${mean("c")}\ s\big(\hat\mu_c(\phi,\tau,k);${Dsc}\big)`,
    how: "Mean over the 5 checkpoints of one L1 run, median over its 3 seeds, mean over the tasks of $T$.",
  },
  {
    name: "Sealed score",
    tex: String.raw`${J0}(\phi;g)=${median("k\\le 3")}\ ${mean("c")}\ s\big(\hat\mu_c(\phi,g,k);D0\big)`,
    how: "The same quantity on one test task $g$, from fresh L1 runs, with the picks still made on $D1_{\\mathrm{sel}}$ and the scores taken on the sealed year.",
  },
  {
    name: "Hand-over and election",
    tex: String.raw`\begin{gathered}\mathcal{E}_r=\operatorname{top}_4\big\{${Jsel}(\phi;${Ttr}): \phi\in\text{all 20 frameworks of run } r\big\}\\ \phi^{\star}(r)=\arg\max_{\phi\in\mathcal{E}_r}${Jsel}(\phi;${Tev})\end{gathered}`,
    how: "The same rule in every arm. Only the elected framework $\\phi^{\\star}(r)$ is tested.",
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
    tex: String.raw`d(r,g)=${J0}(\phi^{\star}_{\mathrm{GS}}(r);g)-${J0}(\phi^{\star}_{\mathrm{IS}}(r);g),\quad D(g)=\frac1R\sum_{r=1}^{R}d(r,g),\quad \bar D=\frac1{15}\sum_{g}D(g)`,
    how: "Run $r$ of guided search is paired with run $r$ of the other arm in the same fold. $g$ runs over the 15 test tasks: each fold tests its own 5 tasks, so the three folds together test all 15. $R=8$. The no-feedback row uses the same formula with NF in place of IS. $1-e^{-\\bar D}$ is the average relative reduction in MASE.",
  },
  tests: {
    name: "Test and bounds",
    tex: String.raw`p=\frac{1}{2^{15}}\#\Big\{\varepsilon\in\{\pm1\}^{15}:\tfrac1{15}\textstyle\sum_g\varepsilon_g D(g)\ge\bar D\Big\},\qquad U=q_{0.95}\big(\bar D^{*}\big)`,
    how: "Sign-flip: all $2^{15}=32{,}768$ sign patterns. $\\bar D^*$: $\\bar D$ recomputed on 10,000 bootstrap draws of the tasks; $U_{2\\mathrm{L}}$ the same with runs resampled within folds first. $e^{U}-1$ is the smallest gain in MASE the data rule out. Holm adjusts the secondary comparison; its family has one member.",
  },
  Dg: {
    name: "Per task: $D(g)$ and the naive gap $N(g)$",
    tex: String.raw`N(g)=\frac1R\sum_r\Big[${Jsel}(\phi^{\star}_{\mathrm{GS}}(r);\{g\})-${Jsel}(\phi^{\star}_{\mathrm{IS}}(r);\{g\})\Big],\qquad g\in${Tev}\ \text{of another fold}`,
    how: "Solid dot: $D(g)$ as above, $g$ in its test role, scored on D0. Hollow dot: $N(g)$, the same difference read when $g$ served for election, scored on $D1_{\\mathrm{score}}$: what a study without seals would report.",
  },
  j0arm: {
    name: "Sealed score of one arm on one task",
    tex: String.raw`\bar J_0^{a}(g)=\frac1R\sum_{r=1}^{R}${J0}(\phi^{\star}_{a}(r);g)`,
    how: "For arm $a$, the mean over the 8 runs of the fold that tests $g$.",
  },
  gbm: {
    name: "Gradient-boosting reference",
    tex: String.raw`s(\mu_{\mathrm{GBM}};D0)`,
    how: "One fixed LightGBM pipeline per task, grid point chosen on $D1_{\\mathrm{eval}}$, refit and scored by the harness like any model. Not an arm and not in any test.",
  },
  curve: {
    name: "Sealed score over outer iterations",
    tex: String.raw`\bar J_0^{a}(t)=\operatorname*{mean}_{g}\ \operatorname*{mean}_{r}\  ${J0}\big(\phi^{\star}_{a}(r,t);g\big),\quad t=1,\dots,5`,
    how: "$\\phi^{\\star}_a(r,t)$ is the framework run $r$ would have elected had it stopped after outer iteration $t$: hand-over and election applied to the frameworks of outer iterations 1 to $t$. Guided and no-feedback only.",
  },
  contrast: {
    name: "RQ4 contrast $C$",
    tex: String.raw`C=\big[\bar J_0^{\mathrm{GS}}(5)-\bar J_0^{\mathrm{GS}}(1)\big]-\big[\bar J_0^{\mathrm{NF}}(5)-\bar J_0^{\mathrm{NF}}(1)\big]`,
    how: "Computed per task, then averaged over the 15 test tasks, with a task-bootstrap 95% interval.",
  },
  pi: {
    name: "Model-election percentile $\\pi$",
    tex: String.raw`\pi=\frac{\#\{\mu\in M:e(\mu)>e(\hat\mu)\}}{|M|-1}`,
    how: "$M$: all models of one L1 run (at least two). $\\hat\m$: the one picked at the last checkpoint. $e$: MASE on $D1_{\\mathrm{score}}$ and D0 pooled. 0.5 is chance, 1 a perfect pick. Mean over runs per task, then over tasks.",
  },
  optimism: {
    name: "Optimism of the pick $O$",
    tex: String.raw`O=\big[s(\hat\mu;${Dsc})-s(\hat\mu;D0)\big]-\frac{1}{|M|-1}\sum_{\mu\ne\hat\mu}\big[s(\mu;${Dsc})-s(\mu;D0)\big]`,
    how: "How much better the pick looked than it was, net of the change of period that every model of the run goes through.",
  },
  gdiff: {
    name: "Election gap $G(r)$",
    tex: String.raw`G(r)=${Jsel}(\phi^{\star}(r);${Tev})-${J0}(\phi^{\star}(r);${Tte}),\qquad G(\mathrm{IS},r)-G(\mathrm{GS},r)`,
    how: "The same optimism at the level of frameworks. One dot per paired run; the forest row is its task-bootstrap mean.",
  },
  overfit: {
    name: "Overfit to search and election tasks",
    tex: String.raw`A_{\mathrm{train}}(g)=${J0}(\phi^{\star};g)\big|_{g\in${Ttr}}-${J0}(\phi^{\star};g)\big|_{g\in${Tte}},\qquad A_{\mathrm{eval}}(g)=${J0}(\phi^{\star};g)\big|_{g\in${Tev}}-${J0}(\phi^{\star};g)\big|_{g\in${Tte}}`,
    how: "Each task is a training, an election and a test task once across the three folds, and the elected frameworks are re-run on it in every role, all scored on D0. Positive: better on the tasks it was chosen on. The elected framework differs between folds, which limits this reading.",
  },
  fgap: {
    name: "Feedback gap over outer iterations",
    tex: String.raw`F^{a}(t)=\frac1R\sum_r\Big[${Jsel}\big(\phi^{\star}_{a}(r,t);${Ttr}\big)-${Jsel}\big(\phi^{\star}_{a}(r,t);${Tev}\big)\Big]`,
    how: "The training-task score of the framework elected after outer iteration $t$ minus its election-task score, mean over runs.",
  },
  level: {
    name: "Overstatement from the tasks (level)",
    tex: String.raw`${Jsel}(\phi^{\star};${Tev})-${J0}(\phi^{\star};g),\qquad ${Jsel}(\phi^{\star};${Ttr})-${J0}(\phi^{\star};g)`,
    how: "The score a study would report from the election (or training) tasks, minus the sealed score on each test task $g$. Mean over runs per task, then over tasks.",
  },
  armgap: {
    name: "Overstatement of the gap between arms",
    tex: String.raw`N(g)-D(g)`,
    how: "The naive gap between arms minus the sealed one, per task, then averaged.",
  },
  period: {
    name: "Overstatement from the period",
    tex: String.raw`\Delta_{\mathrm{time}}=\big[s_{\mathrm{score}}-s_{0}\big]_{\phi^{\star}}-\big[s_{\mathrm{score}}-s_{0}\big]_{\mathrm{GBM}}`,
    how: "On test tasks: the drop from the last D1 window to the sealed year, beyond the drop of gradient boosting on the same task.",
  },
  j0mean: {
    name: "Sealed score of an arm",
    tex: String.raw`\bar J_0^{a}=\operatorname*{mean}_{g}\ \bar J_0^{a}(g)`,
    how: "Mean over the 15 test tasks of the arm's per-task sealed score.",
  },
  P: {
    name: "Last checkpoint only, $P$",
    tex: String.raw`P(\phi;g)=${median("k\\le3")}\ s\big(\hat\mu_5(\phi,g,k);D0\big)`,
    how: "As $J_0$, but with only the model picked at the last iteration.",
  },
  loggap: {
    name: "Share of the gap to gradient boosting",
    tex: String.raw`\frac{s(\phi^{\star};D0)}{s(\mu_{\mathrm{GBM}};D0)}\quad\text{on tasks with}\ \mathrm{MASE}(\mu_{\mathrm{GBM}})\le0.95\,\mathrm{MASE}(\text{naive})`,
    how: "0 is seasonal naive, 1 is as good as the tree. Tasks where the tree is not 5% better than naive are counted and left out.",
  },
  failshare: {
    name: "Failure share",
    tex: String.raw`\frac{\#\{\text{picked checkpoints scoring }-\log 2\text{ on D0}\}}{\#\{\text{picked checkpoints}\}}`,
    how: "Over the checkpoints that enter $J_0$: the elected framework of every run, on its fold's test tasks.",
  },
  drop: {
    name: "Hand-over drop",
    tex: String.raw`\frac14\sum_{\phi\in\mathcal{E}_r}\Big[${Jsel}(\phi;${Ttr})-${Jsel}(\phi;${Tev})\Big]`,
    how: "Mixes winner's bias with the change of tasks, so it is read only between arms.",
  },
  origin: {
    name: "Iteration of origin",
    tex: String.raw`\frac14\sum_{\phi\in\mathcal{E}_r}\mathrm{iter}(\phi)`,
    how: "Mean outer iteration (1 to 5) the four handed-over frameworks came from.",
  },
  distance: {
    name: "Framework distance",
    tex: String.raw`\operatorname*{mean}_{\phi\ne\phi'}\Big(1-\frac{|\mathrm{tok}(\phi)\cap\mathrm{tok}(\phi')|}{|\mathrm{tok}(\phi)\cup\mathrm{tok}(\phi')|}\Big)`,
    how: "Over pairs of frameworks of one run, on the tokens of code and prompts.",
  },
  families: {
    name: "Model families",
    tex: String.raw`\big|\{\mathrm{family}(\phi):\phi\in\text{run } r\}\big|`,
    how: "Families from the estimator classes the code uses, over nine fixed ones: naive, exponential smoothing, ARIMA, Theta, linear, tree boosting, neural network, ensemble, other.",
  },
  short: {
    name: "Runs with fewer than 5 outer iterations",
    tex: String.raw`\#\{r:\ \text{outer iterations of } r<5\}`,
    how: "Runs that stopped before their fifth outer iteration.",
  },
  runrow: {
    name: "One run",
    tex: String.raw`${Jsel}(\phi^{\star}(r);${Ttr}),\quad ${Jsel}(\phi^{\star}(r);${Tev}),\quad \frac15\sum_{g\in${Tte}}${J0}(\phi^{\star}(r);g),\quad \frac15\sum_{g\in${Tte}}d(r,g)`,
    how: "For each run: its elected framework's score on the training tasks, on the election tasks, its sealed score averaged over the fold's 5 test tasks, and for guided runs the paired difference.",
  },
};
