from __future__ import annotations
import pandas as pd
import numpy as np
import networkx as nx
import matplotlib.pyplot as plt
import argparse
from collections import Counter
from itertools import permutations
from pathlib import Path

import matplotlib
matplotlib.use('Agg')

TARGET = '02450'
AREA_NAMES = {'Programmering': 'Programming',
              'Statistik': 'Statistics', 'Matematik': 'Mathematics'}


def args_parser():
    p = argparse.ArgumentParser(description='RQ3 outcome-aware process mining')
    p.add_argument('--input', default='fdata.xes')
    p.add_argument('--output', default='rq3_images')
    p.add_argument('--target', default=TARGET)
    return p.parse_args()


def as_bool(x):
    if x is None or pd.isna(x):
        return np.nan
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    s = str(x).strip().lower()
    if s in ('true', '1', 'yes', 'passed'):
        return True
    if s in ('false', '0', 'no', 'failed'):
        return False
    return np.nan


def first_known(series):
    for x in series:
        if x is not None and not pd.isna(x):
            return x
    return np.nan


def semester(ts):
    if pd.isna(ts):
        return 'Unknown'
    return f'{ts.year}-' + ('Spring' if ts.month <= 6 else 'Autumn')


def load_xes(path):
    try:
        import pm4py
        return pm4py.convert_to_dataframe(pm4py.read_xes(str(path)))
    except ImportError:
        # Minimal XES reader for environments without PM4Py; the user's
        # process-mining environment uses PM4Py above.
        from lxml import etree
        rows = []
        ns = '{http://www.xes-standard.org/}'
        for _, trace in etree.iterparse(str(path), events=('end',), tag=(ns+'trace', 'trace')):
            case = {}
            for child in trace:
                if child.tag.rsplit('}', 1)[-1] == 'event':
                    continue
                key = child.get('key')
                if key:
                    case['case:' + key] = child.get('value')
            for ev in trace:
                if ev.tag.rsplit('}', 1)[-1] != 'event':
                    continue
                d = case.copy()
                for attr in ev:
                    key = attr.get('key')
                    if key:
                        d[key] = attr.get('value')
                rows.append(d)
            trace.clear()
        return pd.DataFrame(rows)


def plot_dfg(counter, n_cases, title, path, positions, selected):
    g = nx.DiGraph()
    g.add_nodes_from(['START', 'Programming', 'Mathematics',
                     'Statistics', 'Machine Learning'])
    for edge in selected:
        if counter.get(edge, 0):
            g.add_edge(*edge, weight=counter[edge])
    fig, ax = plt.subplots(figsize=(12, 7))
    nx.draw_networkx_nodes(g, positions, node_size=2100,
                           node_color='#dbeafe', edgecolors='#1e40af', ax=ax)
    nx.draw_networkx_labels(g, positions, font_size=10, ax=ax)
    edges = list(g.edges())
    if edges:
        weights = [counter[e] / n_cases for e in edges]
        nx.draw_networkx_edges(g, positions, edgelist=edges, width=[1 + 5*w/max(weights) for w in weights],
                               edge_color='#64748b', arrows=True, arrowsize=20, node_size=2100,
                               connectionstyle='arc3,rad=0.12', ax=ax)
        labels = {e: f'{counter[e]/n_cases:.1%}' for e in edges}
        nx.draw_networkx_edge_labels(g, positions, edge_labels=labels, font_size=9,
                                     bbox={'facecolor': 'white', 'edgecolor': 'none', 'alpha': .85}, ax=ax)
    ax.set_title(
        title + f' (n={n_cases:,})\nEdge labels: students exhibiting transition / students in group')
    ax.axis('off')
    fig.savefig(path, dpi=175, bbox_inches='tight')
    plt.close(fig)


def subject_order(completed, cutoff):
    if pd.isna(cutoff):
        return 'Unknown cutoff', np.nan
    if 'prereq_area' not in completed:
        raise ValueError('Missing prereq_area attribute')
    c = completed.copy()
    c['area'] = c.prereq_area.map(AREA_NAMES)
    first = c.dropna(subset=['area']).groupby('area')[
        'time:timestamp'].min().sort_values()
    if first.empty:
        return 'No prior completion observed', 0
    order = 'Ambiguous tie' if first.duplicated().any() else ' → '.join(first.index)
    return order, len(first)


def plot_subject_ordering(students, figs):
    areas = list(AREA_NAMES.values())
    orders = [' → '.join(x) for x in permutations(areas)]
    full = students[students.prior_area_count == 3]

    rows = []
    for label in orders + ['Ambiguous tie']:
        sub = full[full.subject_order == label]
        row = {'group': label}
        for outcome, metric in [('final_grade', 'grade'), ('attempts_to_pass', 'attempts')]:
            values = sub[outcome].dropna()
            row.update({metric+'_n': len(values), 'mean_'+metric: values.mean()})
        rows.append(row)
    ordering = pd.DataFrame(rows)
    for metric in ['grade', 'attempts']:
        shown = ordering[ordering[metric+'_n'] > 0]
        if shown.empty:
            continue
        fig, ax = plt.subplots(figsize=(11, 5))
        ax.barh(shown.group, shown['mean_'+metric])
        ax.invert_yaxis()
        ax.set_xlabel('Mean '+metric)
        ax.set_title('Subject Ordering'+' — '+metric)
        for i, (_, r) in enumerate(shown.iterrows()):
            ax.text(r['mean_'+metric], i,
                    f" {r['mean_'+metric]:.2f} (n={r[metric+'_n']})", va='center')
        ax.margins(x=.25)
        fig.savefig(figs/f'subject_ordering_{metric}.png',
                    dpi=175, bbox_inches='tight')
        plt.close(fig)


def main():
    args = args_parser()
    out = Path(args.output)
    figs = out / 'figures'
    figs.mkdir(parents=True, exist_ok=True)
    events = load_xes(args.input)
    for col in ['case:concept:name', 'concept:name', 'course_code', 'time:timestamp']:
        if col not in events:
            raise ValueError(f'Missing required XES attribute: {col}')
    events['course_code'] = events.course_code.astype(str).str.strip()
    events['time:timestamp'] = pd.to_datetime(
        events['time:timestamp'], errors='coerce', utc=True)
    events['_passed'] = events['passed'].map(
        as_bool) if 'passed' in events else np.nan
    events['_attempt'] = pd.to_numeric(
        events['attempt_no'], errors='coerce') if 'attempt_no' in events else np.nan
    events['_grade'] = pd.to_numeric(
        events['grade'], errors='coerce') if 'grade' in events else np.nan
    events['_order'] = np.arange(len(events))
    events.sort_values(['case:concept:name', 'time:timestamp',
                       '_order'], inplace=True, kind='stable')
    rows, case_edges = [], {}
    print(
        f'Loaded {len(events):,} events from {events["case:concept:name"].nunique():,} cases.')

    for cid, case in events.groupby('case:concept:name', sort=False):
        target = case[case.course_code == args.target].copy()
        if target.empty:
            continue
        cutoff = target.iloc[0]['time:timestamp']
        prior = case[(case.course_code != args.target) & (
            case['time:timestamp'] < cutoff)].copy() if pd.notna(cutoff) else case.iloc[:0].copy()
        completed = prior[prior._passed == True]
        def cv(col): return first_known(case[col]) if col in case else np.nan
        passed = as_bool(cv('case:passed_02450'))
        if pd.isna(passed):
            if (target._passed == True).any():
                passed = True
            elif (target._passed == False).any():
                passed = False
        grade = pd.to_numeric(cv('case:final_grade_02450'), errors='coerce')
        if pd.isna(grade):
            grade = first_known(target['_grade'].iloc[::-1])

        attempts = np.nan
        pass_events = target[target._passed == True]
        if len(pass_events):
            attempts = first_known(pass_events._attempt)
        if pd.isna(attempts) and passed is True:
            attempts = pd.to_numeric(
                cv('case:attempts_02450'), errors='coerce')
        # Never use the number of target events as a substitute for attempt_no.
        seq = [AREA_NAMES[str(x)] for x in prior.get(
            'prereq_area', pd.Series(dtype=str)).dropna() if str(x) in AREA_NAMES]
        seq = ['START'] + seq + ['Machine Learning']
        case_edges[cid] = set(zip(seq, seq[1:]))
        order, coverage = subject_order(completed, cutoff)
        rows.append(dict(case_id=cid, target_semester=semester(cutoff), target_passed=passed,
                         final_grade=grade, attempts_to_pass=attempts,
                         subject_order=order, prior_area_count=coverage))

    students = pd.DataFrame(rows)
    if students.empty:
        raise ValueError(f'No cases with target course {args.target}.')
    known = students[students.target_passed.notna()]
    n_pass = int((known.target_passed == True).sum())
    n_fail = int((known.target_passed == False).sum())
    print(
        f'Target cases: {len(students):,}; passed: {n_pass:,}; not passed: {n_fail:,}')
    # Case-level DFG prevalence: each edge counts at most once per case.
    all_edges = sorted(set().union(*case_edges.values()))
    transitions = pd.DataFrame(
        [(a, b, sum((a, b) in edges for edges in case_edges.values())) for a, b in all_edges],
        columns=['source', 'destination', 'n_all_cases'],
    ).sort_values('n_all_cases', ascending=False)

    # Same positions and edges for both outcome groups, enabling visual comparison.
    positions = {'START': (-2, 0), 'Programming': (-.9, 1.2), 'Mathematics': (-.9, -1.2),
                 'Statistics': (.45, 0), 'Machine Learning': (2, 0)}
    selected = [tuple(x) for x in transitions.head(
        13)[['source', 'destination']].to_numpy()]
    if n_fail:
        failed = students[students.target_passed == False]
        prevalence = Counter(edge for cid in failed.case_id for edge in case_edges[cid])
        plot_dfg(prevalence, n_fail, 'RQ3 — Failed (normalized DFG)',
                 figs/'dfg_normalized_failed.png', positions, selected)

    semesters = (students.groupby('target_semester')
                 .agg(cases=('case_id', 'size'), pass_rate=('target_passed', 'mean'))
                 .reset_index().sort_values('target_semester'))
    major = semesters[semesters.cases >= 30]
    if len(major):
        fig, ax = plt.subplots(figsize=(10, 5))
        ax.bar(major.target_semester, major.pass_rate*100)
        ax.set_ylim(0, 100)
        ax.set_ylabel('Pass rate (%)')
        ax.set_title('RQ3 — Pass rate by inferred semester (n ≥ 30)')
        fig.savefig(figs/'semester_pass_rates.png',
                    dpi=175, bbox_inches='tight')
        plt.close(fig)

    plot_subject_ordering(students, figs)
    print(f'Images saved to {figs.resolve()}')
if __name__ == '__main__':
    main()
