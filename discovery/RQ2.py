from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

TARGET = '02450'


def abstract_log(original):
    from pm4py.objects.log.obj import EventLog, Trace, Event
    result = EventLog(attributes=dict(original.attributes), extensions=dict(original.extensions),
                      classifiers=dict(original.classifiers))
    for tr in original:
        new = Trace(attributes=dict(tr.attributes))
        for e in tr:
            x = Event(dict(e))
            x['concept:name'] = ('Machine Learning (Target)' if str(x.get('course_code', '')).strip() == TARGET
                                 else str(x.get('prereq_area') or 'Unknown'))
            new.append(x)
        result.append(new)
    return result


def save_plot(plt, fig, path, dpi=190):
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)


def draw_dfg(log, out, name):
    import matplotlib.pyplot as plt
    dfg = Counter()
    for trace in log:
        seq = [str(e['concept:name']) for e in trace]
        dfg.update(zip(seq, seq[1:]))
    items = [(a, b, n) for (a, b), n in dfg.most_common(10)]
    if not items:
        return
    labels = [f'{a} → {b}' for a, b, _ in items][::-1]
    counts = [n for _, _, n in items][::-1]
    fig, ax = plt.subplots(figsize=(11, 7))
    ax.barh(range(len(items)), counts)
    ax.set_yticks(range(len(items)), labels, fontsize=9)
    ax.set_xlabel('Observed directly-follows count')
    ax.set_title(f'Most common observed transitions — {name}')
    save_plot(plt, fig, out/f'{name}_direct_follows.png', dpi=170)


def mine(pm4py, log, log_name, threshold, noise_threshold):
    model = (('inductive' if abs(noise_threshold) < 1e-10 else f'inductive_{noise_threshold:.2f}')
             if threshold is None else f'heuristics_{threshold:.2f}')
    row = dict(log=log_name, model=model, dependency_threshold=threshold,
               noise_threshold=noise_threshold, status='pending')
    try:
        if threshold is None:
            net, im, fm = pm4py.discover_petri_net_inductive(
                log, noise_threshold=noise_threshold)
        else:
            net, im, fm = pm4py.discover_petri_net_heuristics(
                log, dependency_threshold=threshold, and_threshold=0.65, loop_two_threshold=0.5)
        row.update(places=len(net.places), transitions=len(net.transitions), arcs=len(net.arcs),
                   silent_transitions=sum(t.label is None for t in net.transitions))
        try:
            row['fitness'] = float(pm4py.fitness_token_based_replay(log, net, im, fm)['log_fitness'])
        except Exception as e:
            print(f'  Fitness failed: {e!r}', file=sys.stderr)
        try:
            row['precision'] = float(pm4py.precision_token_based_replay(log, net, im, fm))
        except Exception as e:
            print(f'  Precision failed: {e!r}', file=sys.stderr)
        if 'fitness' in row and 'precision' in row:
            f, p = row['fitness'], row['precision']
            if math.isfinite(f) and math.isfinite(p) and 0 <= f <= 1 and 0 <= p <= 1:
                row['f1'] = 2*f*p/(f+p) if f+p else 0.0
                row.update(status='evaluated', petri_net=(net, im, fm))
            else:
                row['status'] = 'invalid_scores'
        else:
            row['status'] = 'incomplete'
    except Exception as e:
        row['status'] = 'mining_failed'
        print(f'  Mining failed: {e!r}', file=sys.stderr)
    return row


def evaluated(rows, log_name, hm_only=False):
    return [r for r in rows if r['log'] == log_name and r['status'] == 'evaluated' and
            (not hm_only or r['model'].startswith('heuristics_'))]

def choose(rows, tolerance):
    ranked = sorted(
        rows, key=lambda r: (-r['f1'], r['arcs'], -r['fitness'], r['dependency_threshold']))
    if not ranked:
        return None, None
    best = ranked[0]
    near = [r for r in ranked if best['f1']-r['f1'] <= tolerance + 1e-12]
    # Within a stated F1 tolerance, prefer fewer arcs; then greater fitness.
    recommended = min(near, key=lambda r: (
        r['arcs'], -r['fitness'], -r['precision'], r['dependency_threshold']))
    return best, recommended


def plots(rows, out, log_name, best, recommended):
    import matplotlib.pyplot as plt
    hm = sorted(evaluated(rows, log_name, True),
                key=lambda r: r['dependency_threshold'])
    im = next((r for r in evaluated(rows, log_name)
              if r['model'] == 'inductive'), None)
    if not hm:
        return
    xs = [r['dependency_threshold'] for r in hm]
    fig, ax = plt.subplots(figsize=(11, 6))
    for metric in ('fitness', 'precision', 'f1'):
        ax.plot(xs, [r[metric] for r in hm], marker='.',
                markersize=4, label=metric.capitalize())
    for r, style, label in ((best, ':', 'Best F1'), (recommended, '--', 'Recommended')):
        if r:
            ax.axvline(r['dependency_threshold'], linestyle=style,
                       linewidth=1.4, label=f'{label}: {r["dependency_threshold"]:.2f}')
    ax.set(xlabel='Heuristics Miner dependency threshold', ylabel='Score (0–1)',
           title=f'RQ2 — threshold sensitivity ({log_name})', ylim=(0, 1.03))
    ax.set_xticks([round(0.5+i*0.05, 2) for i in range(9)])
    ax.grid(alpha=.25)
    ax.legend(ncol=2)
    save_plot(plt, fig, out/f'{log_name}_threshold_graph.png')

    fig, ax = plt.subplots(figsize=(10, 6))
    for metric in ('arcs', 'places', 'transitions'):
        ax.plot(xs, [r[metric] for r in hm], label=metric.capitalize(), marker='.')
    ax.set(xlabel='Heuristics Miner dependency threshold', ylabel='Petri-net element count',
           title=f'RQ2 — structural complexity ({log_name})')
    ax.grid(alpha=.25)
    ax.legend()
    save_plot(plt, fig, out/f'{log_name}_complexity_graph.png')

    chosen = [r for r in (im, best, recommended) if r]
    unique = list({r['model']: r for r in chosen}.values())
    fig, ax = plt.subplots(figsize=(9, 5))
    indices = range(len(unique))
    for offset, key in [(-.25, 'fitness'), (0, 'precision'), (.25, 'f1')]:
        ax.bar([i+offset for i in indices], [r[key]
               for r in unique], width=.24, label=key.capitalize())
    ax.set_xticks(list(indices), [r['model'].replace(
        'heuristics_', 'HM ') for r in unique])
    ax.set_ylim(0, 1.06)
    ax.set_ylabel('Score')
    ax.set_title(f'RQ2 — Inductive vs selected Heuristics models ({log_name})')
    ax.legend()
    save_plot(plt, fig, out/f'{log_name}_model_comparison.png')


def inductive_plots(rows, out, log_name, best, recommended):
    import matplotlib.pyplot as plt
    im = sorted((r for r in evaluated(rows, log_name)
                 if r['model'] == 'inductive' or r['model'].startswith('inductive_')),
                key=lambda r: float(r.get('noise_threshold') or 0))
    if not im:
        return
    xs = [float(r.get('noise_threshold') or 0) for r in im]
    fig, ax = plt.subplots(figsize=(11, 6))
    for metric in ('fitness', 'precision', 'f1'):
        ax.plot(xs, [r[metric] for r in im], marker='o', markersize=4,
                label=metric.capitalize())
    for r, style, label in ((best, ':', 'Highest F1'), (recommended, '--', 'Recommended')):
        if r:
            ax.axvline(float(r.get('noise_threshold') or 0), linestyle=style,
                       linewidth=1.3, label=f'{label}: {float(r.get("noise_threshold") or 0):.2f}')
    ax.set(xlabel='Inductive Miner noise threshold', ylabel='Score (0–1)',
           title=f'RQ2 — Inductive Miner threshold sensitivity ({log_name})', ylim=(0, 1.03))
    ax.set_xticks(xs)
    ax.grid(alpha=.25)
    ax.legend()
    save_plot(plt, fig, out/f'{log_name}_inductive_threshold_graph.png')

    fig, ax = plt.subplots(figsize=(11, 6))
    for metric in ('arcs', 'places', 'transitions', 'silent_transitions'):
        ax.plot(xs, [r[metric] for r in im], marker='o', markersize=4,
                label=metric.replace('_', ' ').title())
    ax.set(xlabel='Inductive Miner noise threshold', ylabel='Petri-net element count',
           title=f'RQ2 — Inductive Miner structural complexity ({log_name})')
    ax.set_xticks(xs)
    ax.grid(alpha=.25)
    ax.legend()
    save_plot(plt, fig, out/f'{log_name}_inductive_complexity_graph.png')


def choose_inductive(rows, tolerance):
    if not rows:
        return None, None
    best = min(rows, key=lambda r: (-r['f1'], r['arcs'], -r['fitness'],
                                    float(r.get('noise_threshold') or 0)))
    near = [r for r in rows if best['f1'] - r['f1'] <= tolerance + 1e-12]
    recommended = min(near, key=lambda r: (r['arcs'], -r['fitness'],
                                           -r['precision'], float(r.get('noise_threshold') or 0)))
    return best, recommended


def render_frequency(out_path, log, row, timeout):
    """Draw the unchanged net with observed log counts (not replay counts)."""
    events, cases, starts, ends, pairs = (Counter() for _ in range(5))
    for trace in log:
        seq = [str(e['concept:name']) for e in trace]
        events.update(seq)
        cases.update(set(seq))
        if seq:
            starts[seq[0]] += 1
            ends[seq[-1]] += 1
        pairs.update(zip(seq, seq[1:]))
    return draw_frequency_net(out_path, events, cases, starts, ends, pairs, len(log), row, timeout)


def draw_frequency_net(out_path, events, cases, starts, ends, pairs, total, row, timeout):
    from pm4py.objects.petri_net.exporter import exporter

    def q(x):
        return json.dumps(str(x), ensure_ascii=False)
    root = ET.fromstring(exporter.serialize(*row['petri_net']))
    for e in root.iter():
        e.tag = e.tag.rsplit('}', 1)[-1]
    page = root.find('.//page')
    places = {e.get('id'): e for e in page.findall('place')}
    trans = {e.get('id'): e for e in page.findall('transition')}
    arcs = page.findall('arc')
    incoming, outgoing = defaultdict(list), defaultdict(list)
    for a in arcs:
        incoming[a.get('target')].append(a.get('source'))
        outgoing[a.get('source')].append(a.get('target'))
    visible = {k: e.findtext('name/text', k) for k, e in trans.items()
               if not any(t.get('activity') == '$invisible$' for t in e.findall('toolspecific'))}
    title = f"{row['log']} / {row['model']} | {total:,} cases | {row.get('event_total', sum(events.values())):,} events"
    title += f"\nFitness {row['fitness']:.4f} | Precision {row['precision']:.4f} | F1 {row['f1']:.4f}"
    lines = ['digraph G {', 'graph [rankdir=LR, bgcolor=white, dpi=180, labelloc=t, fontsize=18, fontname=Arial, label=' +
             q(title)+'];', 'node [fontname=Arial, fontsize=10];', 'edge [fontname=Arial, fontsize=10, arrowsize=0.6];']
    for k, e in places.items():
        mark = e.findtext('initialMarking/text')
        final = root.find(
            f".//finalmarkings/marking/place[@idref='{k}']") is not None
        label = 'START' if mark else ('END' if final else '')
        lines.append(q(k)+' [shape=circle, width=0.42, label='+q(label)+'];')
    for k in trans:
        if k in visible:
            a = visible[k]
            n = cases.get(a)
            label = a + (f'\nEvents: {events[a]:,}' if a in events else '')
            if n is not None:
                label += f'\nStudents: {n:,} ({100*n/max(total, 1):.1f}%)'
            if a in starts:
                label += f'\nStarts: {starts[a]:,}'
            if a in ends:
                label += f' | Ends: {ends[a]:,}'
            lines.append(
                q(k)+' [shape=box, style=filled, fillcolor="#dbeafe", label='+q(label)+'];')
        else:
            lines.append(
                q(k)+' [shape=box, width=0.16, height=0.25, style=filled, fillcolor="#444444", label=""];')
    # Label only unambiguous single-input/single-output routing transitions.
    for a in arcs:
        u, v = a.get('source'), a.get('target')
        attrs = []
        if u in trans and u not in visible and len(incoming[u]) == 1 and len(outgoing[u]) == 1:
            before = incoming[incoming[u][0]]
            after = outgoing[v]
            if len(before) == 1 and len(after) == 1 and before[0] in visible and after[0] in visible:
                pair = (visible[before[0]], visible[after[0]])
                if pair in pairs:
                    attrs.append('label='+q(f'{pairs[pair]:,} obs.'))
        weight = a.findtext('inscription/text', '1')
        if weight != '1':
            attrs.append('xlabel='+q('weight '+weight))
        lines.append(q(u)+' -> '+q(v)+' ['+','.join(attrs)+'];')
    lines.append('}')
    if not shutil.which('dot'):
        return 'Graphviz unavailable'
    subprocess.run(['dot', '-Tpng', '-o', str(out_path)], input='\n'.join(lines).encode('utf-8'),
                   check=True, timeout=timeout, capture_output=True)
    return 'PNG saved'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input', type=Path, default=Path('fdata.xes'))
    ap.add_argument('--output', type=Path,
                    default=Path('rq2_images'))
    ap.add_argument('--logs', choices=['original', 'abstracted', 'both'], default='both')
    ap.add_argument('--im-thresholds', type=float, nargs='+',
                    default=[0, .05, .10, .15, .20, .25, .30, .40, .50],
                    help='Inductive Miner noise thresholds (0 <= threshold < 1)')
    ap.add_argument('--step', type=float, default=.01,
                    help='Threshold step from 0.50 to 0.90 inclusive')
    ap.add_argument('--f1-tolerance', type=float, default=.001,
                    help='Near-best F1 tolerance used to recommend simpler model')
    ap.add_argument('--no-render', action='store_true',
                    help='Skip frequency diagrams; analysis plots still generated')
    ap.add_argument('--render-timeout', type=int, default=45,
                    help='Graphviz dot timeout per model in seconds')
    args = ap.parse_args()
    if not args.input.is_file():
        ap.error(f'XES not found: {args.input}')
    if not 0 < args.step <= .4:
        ap.error('--step must be >0 and <=0.4')
    if any(not 0 <= x < 1 for x in args.im_thresholds):
        ap.error('--im-thresholds values must be between 0 inclusive and 1 exclusive')
    args.im_thresholds = sorted(set(round(x, 8) for x in args.im_thresholds))
    if len({f'{x:.2f}' for x in args.im_thresholds}) != len(args.im_thresholds):
        ap.error('Inductive thresholds must be distinct at two decimal places')
    if args.f1_tolerance < 0:
        ap.error('--f1-tolerance must be >=0')
    args.output.mkdir(parents=True, exist_ok=True)
    try:
        import pm4py
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError as e:
        ap.error(
            f'Missing package: {e}. Run: python -m pip install pm4py pandas matplotlib graphviz')
    original = pm4py.read_xes(str(args.input), return_legacy_log_object=True)
    print(f'Cases: {len(original)} | Events: {sum(map(len, original))}', flush=True)
    logs = {'original': original}
    if args.logs in ('abstracted', 'both'):
        logs['abstracted'] = abstract_log(original)
    selected_names = ['original', 'abstracted'] if args.logs == 'both' else [args.logs]
    thresholds = []
    i = 0
    while 0.5+i*args.step <= 0.9000000001:
        thresholds.append(round(0.5+i*args.step, 8))
        i += 1
    if abs(thresholds[-1]-.9) > 1e-8:
        thresholds.append(.9)
    thresholds = sorted(set(thresholds))
    print(
        f'Testing {len(thresholds)} thresholds from {thresholds[0]:.2f} to {thresholds[-1]:.2f} per log.', flush=True)
    configurations = [(None, x) for x in args.im_thresholds] + [(x, 0.0) for x in thresholds]
    for name in selected_names:
        log = logs[name]
        draw_dfg(log, args.output, name)
        rows = []
        for dep, noise in configurations:
            row = mine(pm4py, log, name, dep, noise)
            rows.append(row)
            print(f'{name}/{row["model"]}: {row["status"]}', flush=True)
        best, rec = choose(evaluated(rows, name, True), args.f1_tolerance)
        im_rows = [r for r in evaluated(
            rows, name) if r['model'] == 'inductive' or r['model'].startswith('inductive_')]
        im_best, im_rec = choose_inductive(im_rows, args.f1_tolerance)
        if im_best:
            inductive_plots(rows, args.output, name, im_best, im_rec)
            print(f'{name}: best F1 IM noise {float(im_best.get("noise_threshold") or 0):.2f}; recommended IM noise {float(im_rec.get("noise_threshold") or 0):.2f}', flush=True)
        if best:
            plots(rows, args.output, name, best, rec)
            print(
                f'\n{name}: best F1 HM {best["dependency_threshold"]:.2f}; recommended HM {rec["dependency_threshold"]:.2f}', flush=True)
        if not args.no_render:
            models = ['inductive', *(r['model'] for r in (im_best, im_rec, best, rec) if r)]
            # Always render HM 0.70, even if the automatic recommendation is HM 0.71.
            if any(r['model'] == 'heuristics_0.70' for r in evaluated(rows, name, True)):
                models.append('heuristics_0.70')
            for model in dict.fromkeys(models):
                stem = f'{name}_{model}'
                row = next((r for r in evaluated(rows, name)
                           if r['model'] == model), None)
                if row:
                    try:
                        print(f'  Frequency render {stem}:', render_frequency(
                            args.output/f'{stem}_frequency.png', log, row, args.render_timeout), flush=True)
                    except Exception as e:
                        print(f'  Frequency render failed: {e!r}', flush=True)
    print(f'\nDONE. Images saved to {args.output}', flush=True)


if __name__ == '__main__':
    main()
