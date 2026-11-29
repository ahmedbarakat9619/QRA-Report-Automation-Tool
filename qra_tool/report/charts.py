"""Charts for the report (PNG, 200 dpi) made from the computed results."""
import os
from collections import defaultdict

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

from ..risk import criteria as C  # noqa: E402

BLUE, ORANGE, GREY, RED, GREEN = '#009FDA', '#F28E2B', '#7F7F7F', '#C00000', '#2E7D32'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9, 'axes.spines.top': False,
                     'axes.spines.right': False, 'axes.grid': True, 'grid.alpha': 0.3})


def _save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return path


def _bars(ax, labels, series, colors):
    n = len(series)
    w = 0.8 / n
    for i, (name, vals) in enumerate(series.items()):
        xs = [k + (i - (n - 1) / 2) * w for k in range(len(labels))]
        ax.bar(xs, [v if v and v > 0 else 0 for v in vals], w, label=name, color=colors[i % len(colors)])
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=30, ha='right')


def irpa_chart(people, path, population='worker'):
    rows = [r for r in people if 'error' not in r]
    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(8, 4.2))
    _bars(ax, [r['Work group'] for r in rows],
          {'Outdoor': [r['IRPA outdoor'] for r in rows], 'Indoor': [r['IRPA indoor'] for r in rows],
           'Total': [r['IRPA total'] for r in rows]}, [BLUE, ORANGE, GREY])
    ax.set_yscale('log')
    c = C.INDIVIDUAL_RISK[population]
    ax.axhline(c['intolerable'], color=RED, ls='--', lw=1.2, label=f"Intolerable ({c['intolerable']:.0E}/yr)")
    ax.axhline(c['broadly_acceptable'], color=GREEN, ls='--', lw=1.2, label=f"Broadly acceptable ({c['broadly_acceptable']:.0E}/yr)")
    ax.set_ylabel('IRPA [per year]')
    ax.set_title('Individual risk per annum for each worker group')
    ax.legend(fontsize=7, ncol=2)
    return _save(fig, path)


def lsir_chart(people, path):
    rows = [r for r in people if 'error' not in r]
    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(8, 4.2))
    _bars(ax, [r['Work group'] for r in rows],
          {'Outdoor': [r['LSIR outdoor'] for r in rows], 'Indoor': [r['LSIR indoor'] for r in rows]}, [BLUE, ORANGE])
    ax.set_yscale('log')
    ax.set_ylabel('LSIR [per year]')
    ax.set_title('Location specific individual risk at the risk ranking points')
    ax.legend(fontsize=7)
    return _save(fig, path)


def exceedance_chart(exceed, path):
    if not exceed:
        return None
    levels = sorted({r['Effect level'] for r in exceed})
    rrps = list(dict.fromkeys(r['RRP'] for r in exceed))
    data = {lv: [next((r['Exceedance frequency [/yr]'] for r in exceed if r['RRP'] == p and r['Effect level'] == lv), 0)
                 for p in rrps] for lv in levels}
    fig, ax = plt.subplots(figsize=(9, 4.5))
    cmap = plt.get_cmap('Blues')
    _bars(ax, rrps, {lv[:45]: v for lv, v in data.items()}, [cmap(0.35 + 0.6 * i / max(1, len(levels) - 1)) for i in range(len(levels))])
    ax.set_yscale('log')
    ax.axhline(1e-4, color=RED, ls='--', lw=1.2, label='1E-04 /yr (onsite buildings)')
    ax.set_ylabel('Exceedance frequency [per year]')
    ax.set_title('Frequency of exceeding the defined effect levels at buildings')
    ax.legend(fontsize=6, ncol=2)
    return _save(fig, path)


def contributors_chart(contrib, path, section_name=lambda s: s):
    rows = [r for r in contrib if 'outdoor' in r['Vulnerability'].lower()]
    if not rows:
        return None
    rrps = list(dict.fromkeys(r['RRP'] for r in rows))
    groups = list(dict.fromkeys(f"{section_name(r['Section'])} / {r['Scenario']}" for r in rows))
    share = defaultdict(lambda: [0.0] * len(rrps))
    for r in rows:
        share[f"{section_name(r['Section'])} / {r['Scenario']}"][rrps.index(r['RRP'])] += r['Share [%]']
    fig, ax = plt.subplots(figsize=(9, 4.5))
    bottom = [0.0] * len(rrps)
    cmap = plt.get_cmap('tab20')
    for i, g in enumerate(groups):
        ax.barh(rrps, share[g], left=bottom, label=g[:40], color=cmap(i % 20))
        bottom = [b + s for b, s in zip(bottom, share[g])]
    ax.set_xlabel('Share of outdoor LSIR [%] (top contributors)')
    ax.set_title('Major risk contributors')
    ax.legend(fontsize=6, bbox_to_anchor=(1.01, 1), loc='upper left')
    return _save(fig, path)


def make_all(out_dir, people, exceed, contrib, section_name=lambda s: s):
    os.makedirs(out_dir, exist_ok=True)
    charts = {
        'IRPA for each worker group': irpa_chart(people, os.path.join(out_dir, 'IRPA chart.png')),
        'LSIR at risk ranking points': lsir_chart(people, os.path.join(out_dir, 'LSIR chart.png')),
        'Exceedance frequency at buildings': exceedance_chart(exceed, os.path.join(out_dir, 'Exceedance chart.png')),
        'Major risk contributors': contributors_chart(contrib, os.path.join(out_dir, 'Contributors chart.png'), section_name),
    }
    return {k: v for k, v in charts.items() if v}
