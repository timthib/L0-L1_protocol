import { FOLDS, GROUPS, clusters, groupOf, type FoldId, type GroupId } from "../protocol/plan";
import { Shape } from "../protocol/marks";

function ProtocolSchema() {
  return (
    <figure className="schema">
      <svg viewBox="0 0 920 318" role="img" aria-labelledby="protocol-title protocol-desc">
        <title id="protocol-title">Seven-step protocol</title>
        <desc id="protocol-desc">
          Context, L0, the L1 loop, select and score, and the report, with a return to L0. After
          the last round, evaluation on T_eval elects L1 star.
        </desc>
        <defs>
          <marker id="proto-arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
            <path d="M0 0 L8 4 L0 8 Z" fill="#1c1915" />
          </marker>
        </defs>
        <rect x="16" y="18" width="136" height="92" className="box" />
        <text x="84" y="48" textAnchor="middle" className="box-title">
          Context
        </text>
        <text x="84" y="70" textAnchor="middle" className="box-sub">
          objective, task,
        </text>
        <text x="84" y="86" textAnchor="middle" className="box-sub">
          caps
        </text>

        <rect x="176" y="18" width="156" height="92" className="box" />
        <text x="254" y="44" textAnchor="middle" className="box-title">
          L0
        </text>
        <text x="254" y="62" textAnchor="middle" className="box-sub">
          writes frameworks
        </text>
        <rect x="196" y="74" width="116" height="24" className="slot-box" />
        <text x="254" y="90" textAnchor="middle" className="slot-text">
          n = 4 · I = 5
        </text>

        <rect x="356" y="18" width="176" height="92" className="box box-loop" />
        <text x="444" y="42" textAnchor="middle" className="box-title">
          L1 loop
        </text>
        <text x="444" y="60" textAnchor="middle" className="box-sub">
          framework × task × seed
        </text>
        <rect x="376" y="74" width="136" height="24" className="slot-box" />
        <text x="444" y="90" textAnchor="middle" className="slot-text">
          T_1 ∈ 6..20
        </text>

        <rect x="556" y="18" width="168" height="92" className="box" />
        <text x="640" y="46" textAnchor="middle" className="box-title">
          Select and score
        </text>
        <text x="640" y="68" textAnchor="middle" className="box-sub">
          harness
        </text>
        <text x="640" y="86" textAnchor="middle" className="box-sub">
          D1_sel · D1_score
        </text>

        <rect x="748" y="18" width="156" height="92" className="box" />
        <text x="826" y="48" textAnchor="middle" className="box-title">
          Report
        </text>
        <text x="826" y="70" textAnchor="middle" className="box-sub">
          T_train only
        </text>
        <text x="826" y="88" textAnchor="middle" className="box-sub">
          back to L0
        </text>

        <path d="M152 64 H176" className="flow" markerEnd="url(#proto-arrow)" />
        <path d="M332 64 H356" className="flow" markerEnd="url(#proto-arrow)" />
        <path d="M532 64 H556" className="flow" markerEnd="url(#proto-arrow)" />
        <path d="M724 64 H748" className="flow" markerEnd="url(#proto-arrow)" />

        <path
          d="M826 110 V132 H254 V110"
          className="flow flow-return"
          markerEnd="url(#proto-arrow)"
        />
        <text x="540" y="150" textAnchor="middle" className="flow-label">
          loop back to L0
        </text>

        <path d="M640 132 V188" className="flow" markerEnd="url(#proto-arrow)" />
        <text x="628" y="178" textAnchor="end" className="flow-label">
          after the last round · hand over n_E = 4
        </text>

        <rect x="470" y="188" width="210" height="86" className="box" />
        <text x="575" y="220" textAnchor="middle" className="box-title">
          Eval on T_eval
        </text>
        <text x="575" y="242" textAnchor="middle" className="box-sub">
          frozen shortlist
        </text>
        <text x="575" y="258" textAnchor="middle" className="box-sub">
          L0 sees nothing
        </text>

        <path d="M680 231 H712" className="flow" markerEnd="url(#proto-arrow)" />

        <rect x="712" y="188" width="192" height="86" className="box box-elect" />
        <text x="808" y="220" textAnchor="middle" className="box-title">
          Elect L1*
        </text>
        <text x="808" y="242" textAnchor="middle" className="box-sub">
          one framework
        </text>
        <text x="808" y="258" textAnchor="middle" className="box-sub">
          tie: cheaper, then earlier
        </text>
      </svg>
      <figcaption>
        <strong>Seven steps.</strong> L0 writes four frameworks in each of five outer rounds, and
        every round runs. The report loops back to L0. After the last round, four
        frameworks go to T_eval, and one L1* is elected. A difference smaller than one millionth
        is a tie, then the cheaper evaluation, then the earlier framework. L0 does not see that
        election.
      </figcaption>
    </figure>
  );
}

function WindowsSchema() {
  return (
    <figure className="schema">
      <svg viewBox="0 0 920 196" role="img" aria-labelledby="windows-title windows-desc">
        <title id="windows-title">Five windows on one timeline</title>
        <desc id="windows-desc">
          D1_train and D1_eval are visible to L1. D1_sel and D1_score are harness-only. D0 is
          sealed and nobody sees it during the search.
        </desc>
        <defs>
          <pattern id="win-hatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="7" height="7" fill="#d7dee6" />
            <line x1="0" y1="0" x2="0" y2="7" stroke="#3e4c5e" strokeWidth="2" />
          </pattern>
        </defs>
        <text x="16" y="28" className="axis-label">
          pre-test period
        </text>
        <text x="760" y="28" className="axis-label">
          sealed year
        </text>

        <rect x="16" y="70" width="350" height="78" fill="#1f6b45" />
        <text x="191" y="100" textAnchor="middle" className="win-title light">
          D1_train
        </text>
        <text x="191" y="122" textAnchor="middle" className="win-sub light">
          L1 may see · fitting
        </text>

        <rect x="366" y="70" width="140" height="78" fill="#2f8a5b" />
        <text x="436" y="100" textAnchor="middle" className="win-title light">
          D1_eval
        </text>
        <text x="436" y="122" textAnchor="middle" className="win-sub light">
          L1 may see · own checks
        </text>

        <rect x="506" y="70" width="105" height="78" fill="url(#win-hatch)" stroke="#3e4c5e" />
        <text x="558" y="100" textAnchor="middle" className="win-title">
          D1_sel
        </text>
        <text x="558" y="122" textAnchor="middle" className="win-sub">
          harness only
        </text>

        <rect x="611" y="70" width="105" height="78" fill="url(#win-hatch)" stroke="#3e4c5e" />
        <text x="663" y="100" textAnchor="middle" className="win-title">
          D1_score
        </text>
        <text x="663" y="122" textAnchor="middle" className="win-sub">
          harness only
        </text>

        <path d="M724 86 V132" stroke="#6b3f1f" strokeWidth="3" />
        <circle cx="724" cy="109" r="11" fill="#6b3f1f" />
        <path d="M724 103 V116" stroke="#f6f3ec" strokeWidth="2" />
        <circle cx="724" cy="103" r="3.2" fill="none" stroke="#f6f3ec" strokeWidth="1.6" />

        <rect x="748" y="70" width="156" height="78" fill="#6b3f1f" />
        <text x="826" y="100" textAnchor="middle" className="win-title light">
          D0
        </text>
        <text x="826" y="122" textAnchor="middle" className="win-sub light">
          nobody · sealed
        </text>

        <text x="191" y="172" textAnchor="middle" className="axis-note">
          first half
        </text>
        <text x="436" y="172" textAnchor="middle" className="axis-note">
          next fifth
        </text>
        <text x="611" y="172" textAnchor="middle" className="axis-note">
          15 % · 15 %
        </text>
        <text x="826" y="172" textAnchor="middle" className="axis-note">
          1 July 2025 – 30 June 2026
        </text>
      </svg>
      <figcaption>
        <strong>Five windows, one timeline.</strong> D1 is cut in time order into 50, 20, 15 and
        15 %, with a gap of one horizon between windows. D1_sel, D1_score, and D0 are harness-only
        or nobody. D0 is sealed: twelve monthly origins, scored once, in one batch.
      </figcaption>
    </figure>
  );
}

function GroupCard({ id }: { id: GroupId }) {
  return (
    <div className={`group-card group-${id}`}>
      <strong>{id}</strong>
      <ul>
        {GROUPS[id].map((name) => (
          <li key={name}>{name}</li>
        ))}
      </ul>
    </div>
  );
}

function FoldBlock({ fold, bank }: { fold: FoldId; bank: "train" | "eval" | "test" }) {
  const group = groupOf(fold, bank);
  const locked = bank !== "train";
  return (
    <div className={`fold-block group-${group}`} data-bank={bank}>
      <span className="fold-block-id">
        {group}
        {locked ? <Shape state="locked" /> : null}
      </span>
      <span className="fold-block-names">{clusters(fold, bank).join(" · ")}</span>
      {bank === "test" ? <span className="fold-lock">locked · no score</span> : null}
      {bank === "eval" ? <span className="fold-lock">L0 sees nothing</span> : null}
      {bank === "train" ? <span className="fold-lock">L0 sees its report</span> : null}
    </div>
  );
}

function FoldsSchema() {
  return (
    <figure className="schema">
      <div className="fold-diagram">
        <div className="group-key">
          <GroupCard id="A" />
          <GroupCard id="B" />
          <GroupCard id="C" />
        </div>
        <div className="rotation" aria-label="Fold rotation">
          <span />
          {FOLDS.map((fold) => (
            <strong key={fold.id} className="fold-col-title">
              Fold {fold.id}
            </strong>
          ))}
          <span className="role-label">T_train</span>
          {FOLDS.map((fold) => (
            <FoldBlock key={`train-${fold.id}`} fold={fold.id} bank="train" />
          ))}
          <span className="role-label">T_eval</span>
          {FOLDS.map((fold) => (
            <FoldBlock key={`eval-${fold.id}`} fold={fold.id} bank="eval" />
          ))}
          <span className="role-label">T_test</span>
          {FOLDS.map((fold) => (
            <FoldBlock key={`test-${fold.id}`} fold={fold.id} bank="test" />
          ))}
        </div>
      </div>
      <figcaption>
        <strong>Three folds.</strong> Fold 1 searches on A, fold 2 on B, fold 3 on C. A group of
        five stays together, and every cluster is a test cluster exactly once. Nothing is carried
        across folds. T_test is locked. The folds run one after another (D-7).
      </figcaption>
    </figure>
  );
}

export function Schemas() {
  return (
    <div className="schemas">
      <ProtocolSchema />
      <WindowsSchema />
      <FoldsSchema />
    </div>
  );
}
