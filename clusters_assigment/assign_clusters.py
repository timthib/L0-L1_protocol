#!/usr/bin/env python3
"""Assign the 15 primary clusters to groups A, B and C.

Frequencies and MASE periods are locked. There is no difficulty measure, so
difficulty is not an input to the score. Contamination grade is reported and
is not a stand-in for difficulty.
"""
from collections import Counter
from itertools import combinations
import hashlib
import json
from pathlib import Path
import random

OUT = Path(__file__).resolve().parent
SEED = 20261127
GROUPS = ('A', 'B', 'C')
FREQS = ('hourly', 'daily', 'business-daily', 'weekly')

# Suggested frequency split. Counts per group. The accepted gap is that A
# has no weekly cluster. Business-daily is TREASURY and sits in A, which is
# what makes A a group of five once weekly is kept out of A.
SUGGESTED = {
    'A': {'hourly': 2, 'daily': 2, 'business-daily': 1, 'weekly': 0},
    'B': {'hourly': 1, 'daily': 3, 'business-daily': 0, 'weekly': 1},
    'C': {'hourly': 2, 'daily': 2, 'business-daily': 0, 'weekly': 1},
}

# m is the single seasonal period used by MASE. Hourly series also keep lag
# 168 as an alternative baseline and as a gradient-boosting lag. That lag is
# not the MASE period, and it is the same for every hourly series.
CLUSTERS = [
    {'id': 'ENERGINET', 'domain': 'energy', 'series': 'DK1 gross electricity consumption (MWh)', 'frequency': 'hourly', 'frequency_note': '', 'm': 24, 'alt_baseline_lag': 168, 'grade': 'borderline'},
    {'id': 'BFE', 'domain': 'energy', 'series': 'Swiss hydro reservoir energy content (GWh, Sunday 24:00)', 'frequency': 'weekly', 'frequency_note': '', 'm': 52, 'alt_baseline_lag': None, 'grade': 'clean-low'},
    {'id': 'IRCEL', 'domain': 'air', 'series': 'NO2, Brussels Arts-Loi (41B001)', 'frequency': 'hourly', 'frequency_note': '', 'm': 24, 'alt_baseline_lag': 168, 'grade': 'clean-medium'},
    {'id': 'RIVM', 'domain': 'air', 'series': 'NO2, Wekerom-Riemterdijk (NL10738)', 'frequency': 'hourly', 'frequency_note': '', 'm': 24, 'alt_baseline_lag': 168, 'grade': 'clean-medium'},
    {'id': 'GIOS', 'domain': 'air', 'series': 'PM10, Dzierżoniów ul. Piłsudskiego', 'frequency': 'hourly', 'frequency_note': '', 'm': 24, 'alt_baseline_lag': 168, 'grade': 'clean-medium'},
    {'id': 'XVPCA', 'domain': 'air', 'series': 'NO2, Manlleu, Osona (08112003)', 'frequency': 'hourly', 'frequency_note': '', 'm': 24, 'alt_baseline_lag': 168, 'grade': 'borderline'},
    {'id': 'TREASURY', 'domain': 'economics', 'series': 'Daily Treasury Statement, withheld individual/FICA taxes ($M)', 'frequency': 'business-daily', 'frequency_note': '', 'm': 5, 'alt_baseline_lag': None, 'grade': 'borderline'},
    {'id': 'STACKEX', 'domain': 'web', 'series': 'New questions on gis.stackexchange.com', 'frequency': 'daily', 'frequency_note': 'UTC day, counted from events', 'm': 7, 'alt_baseline_lag': None, 'grade': 'clean-medium'},
    {'id': 'ARXIV', 'domain': 'web', 'series': 'eess.SP submissions including cross-lists, by submission date', 'frequency': 'daily', 'frequency_note': 'UTC day, counted from events', 'm': 7, 'alt_baseline_lag': None, 'grade': 'clean-low'},
    {'id': 'ZENODO', 'domain': 'web', 'series': 'daily new records', 'frequency': 'daily', 'frequency_note': '', 'm': 7, 'alt_baseline_lag': None, 'grade': 'clean-medium'},
    {'id': 'TOR', 'domain': 'web', 'series': 'Directly connecting relay users, all countries', 'frequency': 'daily', 'frequency_note': '', 'm': 7, 'alt_baseline_lag': None, 'grade': 'borderline'},
    {'id': 'LYFT', 'domain': 'mobility', 'series': 'Divvy trips (T24)', 'frequency': 'daily', 'frequency_note': '', 'm': 7, 'alt_baseline_lag': None, 'grade': 'borderline'},
    {'id': 'MUENCHEN_RAD', 'domain': 'mobility', 'series': 'Hirschgarten bike counts', 'frequency': 'daily', 'frequency_note': '', 'm': 7, 'alt_baseline_lag': None, 'grade': 'borderline'},
    {'id': 'WATERINFO_VL', 'domain': 'hydrology', 'series': 'Gete at Budingen discharge', 'frequency': 'daily', 'frequency_note': '', 'm': 7, 'alt_baseline_lag': None, 'grade': 'clean-low'},
    {'id': 'FLUNET', 'domain': 'health', 'series': 'FluNet France (T28)', 'frequency': 'weekly', 'frequency_note': '', 'm': 52, 'alt_baseline_lag': None, 'grade': 'clean-low'},
]

PAIRS = (('IRCEL', 'RIVM'), ('ZENODO', 'ARXIV'))
SINGLETON_DOMAINS = ('economics', 'health', 'hydrology')
# Score uses only what B.2a asks to balance. Grade is contamination risk.
# No baseline MASE and no difficulty proxy exist, so neither enters the score.
SCORE_DIMS = ('domain', 'frequency')


def locked_inputs():
    """Reject the run if a locked frequency or period has been edited."""
    byid = {c['id']: c for c in CLUSTERS}
    errors = []
    if len(CLUSTERS) != 15 or len(byid) != 15:
        errors.append('expected 15 distinct clusters')
    counts = Counter(c['frequency'] for c in CLUSTERS)
    if dict(counts) != {'hourly': 5, 'daily': 7, 'business-daily': 1, 'weekly': 2}:
        errors.append(f'frequency totals {dict(counts)}')
    hourly = [c['id'] for c in CLUSTERS if c['frequency'] == 'hourly']
    if any(byid[i]['m'] != 24 or byid[i]['alt_baseline_lag'] != 168 for i in hourly):
        errors.append('every hourly series needs m = 24 and alt lag 168')
    if byid['TREASURY']['frequency'] != 'business-daily' or byid['TREASURY']['m'] != 5:
        errors.append('TREASURY must be business-daily with m = 5')
    for i in ('STACKEX', 'ARXIV', 'TOR', 'ZENODO', 'LYFT', 'MUENCHEN_RAD', 'WATERINFO_VL'):
        if byid[i]['frequency'] != 'daily' or byid[i]['m'] != 7:
            errors.append(f'{i} must be daily with m = 7')
    for i in ('BFE', 'FLUNET'):
        if byid[i]['frequency'] != 'weekly' or byid[i]['m'] != 52:
            errors.append(f'{i} must be weekly with m = 52')
    if any(c['frequency'] not in FREQS or not isinstance(c['m'], int) for c in CLUSTERS):
        errors.append('a cluster is missing frequency or m')
    return errors


def score(groups):
    """Sum of squared deviations from equal shares, domain and frequency."""
    byid = {c['id']: c for c in CLUSTERS}
    total = 0.0
    details = {}
    for dim in SCORE_DIMS:
        cats = sorted({c[dim] for c in CLUSTERS})
        expected = {cat: sum(c[dim] == cat for c in CLUSTERS) / 3 for cat in cats}
        dimscore = 0.0
        counts = {}
        for g, ids in groups.items():
            cc = Counter(byid[x][dim] for x in ids)
            counts[g] = {cat: cc[cat] for cat in cats}
            for cat in cats:
                dimscore += (cc[cat] - expected[cat]) ** 2
        details[dim] = {
            'counts': counts,
            'expected_per_group': expected,
            'sum_squared_deviation': dimscore,
        }
        total += dimscore
    return total, details


def valid(groups):
    if any(len(groups[g]) != 5 for g in GROUPS):
        return False
    loc = {x: g for g, ids in groups.items() for x in ids}
    if any(loc[a] != loc[b] for a, b in PAIRS):
        return False
    homes = []
    for domain in SINGLETON_DOMAINS:
        only = next(c['id'] for c in CLUSTERS if c['domain'] == domain)
        homes.append(loc[only])
    return len(set(homes)) == len(SINGLETON_DOMAINS)


def matches_suggested(groups):
    byid = {c['id']: c for c in CLUSTERS}
    for g, ids in groups.items():
        cc = Counter(byid[x]['frequency'] for x in ids)
        if any(cc[k] != SUGGESTED[g][k] for k in FREQS):
            return False
    return True


def enumerate_assignments():
    ids = [c['id'] for c in CLUSTERS]
    for aa in combinations(ids, 5):
        aset = set(aa)
        rem = [x for x in ids if x not in aset]
        for bb in combinations(rem, 5):
            bset = set(bb)
            groups = {
                'A': sorted(aset),
                'B': sorted(bset),
                'C': sorted(set(rem) - bset),
            }
            if valid(groups):
                yield groups


def freq_label(c):
    if c['frequency_note']:
        return f"{c['frequency']} ({c['frequency_note']})"
    return c['frequency']


def make_doc(data, digest):
    lines = [
        '# Cluster assignment for the three-fold rotation design',
        '',
        'Valid. Frequencies and MASE periods are filled for all 15 clusters. No difficulty measure exists, and none was used.',
        '',
        '## Assignment',
        '',
        '| Cluster | Domain | Series | Frequency | m | Grade | Group |',
        '|---|---|---|---|---:|---|---|',
    ]
    for c in data['clusters']:
        lines.append(
            f"| {c['id']} | {c['domain']} | {c['series']} | {freq_label(c)} | {c['m']} | {c['grade']} | {data['assignment'][c['id']]} |"
        )
    lines += [
        '',
        'Hourly MASE uses m = 24 on all five hourly series. Lag 168 is an alternative baseline only. TREASURY is business-daily, so m = 5.',
        '',
        '## Rules',
        '',
        '- Five clusters in each of A, B and C.',
        '- IRCEL with RIVM, and ZENODO with ARXIV, in the same group.',
        '- TREASURY, FLUNET and WATERINFO_VL in three different groups.',
        '- Balance score is domain plus frequency only. Contamination grade is reported and is not in the score. There is no difficulty measure.',
        '- Among assignments at the minimum score, keep those with the suggested frequency split: hourly 2/1/2, daily 2/3/2, weekly 0/1/1 across A/B/C. A has no weekly cluster. TREASURY (business-daily) is in A.',
        '',
        '## Balance',
        '',
        f"Score **{data['chosen_score']:.6f}** (minimum **{data['best_score']:.6f}**). "
        f"Valid assignments **{data['valid_assignments']}**. "
        f"At the minimum **{data['optimal_assignments']}**, of which **{data['suggested_optimal']}** match the suggested frequency split. "
        f"Draw uniform with `random.Random({data['seed']})` after sorting those candidates.",
        '',
    ]
    for dim, info in data['balance'].items():
        title = 'Domain' if dim == 'domain' else 'Frequency'
        lines += [f'### {title}', '', '| Group | Counts |', '|---|---|']
        for g in GROUPS:
            counts = info['counts'][g]
            shown = ', '.join(f'{k}: {v}' for k, v in counts.items() if v)
            lines.append(f'| {g} | {shown} |')
        lines.append(f"\nSum of squared deviations: {info['sum_squared_deviation']:.6f}.\n")
    lines += [
        '## Checks',
        '',
        'All passed before the files were written.',
        '',
        '- 15 clusters, each with a frequency and an integer m.',
        '- Totals: 5 hourly, 7 daily, 1 business-daily, 2 weekly.',
        '- Every hourly series has m = 24 and alternative lag 168. TREASURY has m = 5. Both weekly series have m = 52. Every daily series has m = 7.',
        '- No cluster has a baseline MASE or a difficulty value. The score dimensions are domain and frequency.',
        '- Chosen groups have size 5, the two pairs share a group, and the three singleton domains are separated.',
        '- Chosen frequency counts equal the suggested split.',
        f"- SHA-256 of `cluster_assignment.json`: `{digest}`.",
        '',
        '## Reproducibility',
        '',
        '- Exhaustive enumeration of labelled 5/5/5 partitions. No series file is read and there is no network call.',
        f"- Seed **{data['seed']}**. Candidates sorted by the member tuples of A, B, C before the draw, so the seed picks an index and not a hash order.",
        f"- Groups: A = {', '.join(data['groups']['A'])}; B = {', '.join(data['groups']['B'])}; C = {', '.join(data['groups']['C'])}.",
        '',
    ]
    return '\n'.join(lines)


def assignment_checks(groups, val, best, suggested_pool):
    errors = []
    errors.extend(locked_inputs())
    if SCORE_DIMS != ('domain', 'frequency'):
        errors.append('score dimensions changed')
    if not valid(groups):
        errors.append('chosen assignment fails a hard constraint')
    if abs(val - best) > 1e-9:
        errors.append('chosen assignment is not at the minimum score')
    if not suggested_pool:
        errors.append('suggested frequency split is not among the minimum-score assignments')
    elif not matches_suggested(groups):
        errors.append('chosen assignment misses the suggested frequency split')
    byid = {c['id']: c for c in CLUSTERS}
    for c in CLUSTERS:
        if 'baseline_mase' in c or 'difficulty' in c:
            errors.append(f"{c['id']} carries a difficulty field")
    # Grade must not affect the ranking: rescoring without it is the score itself.
    if any(c['grade'] not in ('borderline', 'clean-low', 'clean-medium') for c in CLUSTERS):
        errors.append('unexpected grade label')
    loc = {x: g for g, ids in groups.items() for x in ids}
    if len(loc) != 15:
        errors.append('assignment does not cover 15 clusters')
    return errors


def main():
    errors = locked_inputs()
    if errors:
        raise SystemExit('locked inputs failed: ' + '; '.join(errors))
    scored = []
    for groups in enumerate_assignments():
        val, _ = score(groups)
        key = tuple(tuple(groups[g]) for g in GROUPS)
        scored.append((val, key, groups))
    if not scored:
        raise SystemExit('no assignment meets the hard constraints')
    best = min(v for v, _, _ in scored)
    optimal = [x for x in scored if abs(x[0] - best) < 1e-9]
    suggested_pool = [x for x in optimal if matches_suggested(x[2])]
    pool = sorted(suggested_pool if suggested_pool else optimal, key=lambda x: x[1])
    chosen_score, _, chosen_groups = pool[random.Random(SEED).randrange(len(pool))]
    errors = assignment_checks(chosen_groups, chosen_score, best, suggested_pool)
    if errors:
        raise SystemExit('validity checks failed: ' + '; '.join(errors))
    assignment = {cluster: g for g, ids in chosen_groups.items() for cluster in ids}
    _, balance = score(chosen_groups)
    data = {
        'seed': SEED,
        'valid_assignments': len(scored),
        'optimal_assignments': len(optimal),
        'suggested_optimal': len(suggested_pool),
        'best_score': best,
        'chosen_score': chosen_score,
        'groups': chosen_groups,
        'assignment': assignment,
        'clusters': CLUSTERS,
        'balance': balance,
        'score_dimensions': list(SCORE_DIMS),
        'difficulty': 'not available; not used',
        'suggested_frequency_split': SUGGESTED,
        'm_rule': {
            'hourly': 24,
            'hourly_alt_baseline_lag': 168,
            'daily': 7,
            'business-daily': 5,
            'weekly': 52,
        },
    }
    jpath = OUT / 'cluster_assignment.json'
    payload = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + '\n'
    jpath.write_text(payload, encoding='utf-8')
    digest = hashlib.sha256(jpath.read_bytes()).hexdigest()
    (OUT / 'cluster_assignment.md').write_text(make_doc(data, digest), encoding='utf-8')
    print(json.dumps({
        'valid_assignments': len(scored),
        'optimal_assignments': len(optimal),
        'suggested_optimal': len(suggested_pool),
        'best_score': best,
        'chosen_score': chosen_score,
        'groups': chosen_groups,
        'balance': balance,
        'json_sha256': digest,
        'checks': 'passed',
    }, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
