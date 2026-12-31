"""Solo ceiling test (Dec 30, Josh): one player, only the public spaces, starting with one card (or a few) and no
buying and no events, over the usual 22 rounds. The Rust engine searches each game for the highest final score
(rust_engine/src/solo.rs: nested rollout policy adaptation, several restarts). A card's lift is its best score less
the best score with no card at all, i.e. what the card adds to the spaces-only economy when nothing is in the way.

    python -m auction_engine.solo --out results\\solo_v7 [--set k=v ...] [--from-games games.jsonl]
        [--cards "Kiln, Fence"] [--pairs "Kiln+Fence, ..."] [--level 3] [--iters 60] [--restarts 4] [--workers 11]
        [--redo]

Every business card (tiers 1-3) and starting card is tested from round 1. With --from-games (a 4-player run's
games.jsonl), each business card is also tested from the round it's typically bought in (its median buy round there).
Results: solo.jsonl (one line per test, kept between runs: a test already there is skipped), solo.txt (the ranking)
and solo_lines.txt (each best game, round by round). Cards that only work with rivals or the market (auction, track
and market cards) score near the baseline; the ranking flags anything within 2 points of it."""
import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
from collections import defaultdict
from dataclasses import replace

from .config import GameConfig, PRESETS


def card_list(cfg):
    """[(name, tier)] for every business card (tier 1-3) and starting card (tier < 0) in this card set, once each."""
    from .engine import new_game
    seen, out = set(), []
    for d in new_game(replace(cfg, num_players=4), 0).cards:
        if d.tier != 0 and d.name not in seen:
            seen.add(d.name)
            out.append((d.name, d.tier))
    return out


def buy_rounds(path):
    """{card: median round it was bought in} from a games.jsonl (buys hold the turn number; round = turn // players + 1)."""
    by = defaultdict(list)
    with open(path, encoding='utf-8') as fh:
        for line in fh:
            g = json.loads(line)
            n = len(g['names'])
            for b in g['buys']:
                by[b[1]].append(b[4] // n + 1)
    return {c: int(statistics.median(v)) for c, v in by.items()}


def jobs_for(cfg, args, done, runs=None):
    cards = card_list(cfg)
    only = {x.strip() for x in (args.cards or '').split(',') if x.strip()}
    rounds = buy_rounds(args.from_games) if args.from_games else {}
    jobs = [] if (only and args.redo) else [{'id': 'base', 'cards': []}]
    for name, tier in cards:
        if only and name not in only:
            continue
        jobs.append({'id': f'{name}@1', 'cards': [[name, 1]]})
        r = rounds.get(name)
        if tier > 0 and r and r > 1:
            jobs.append({'id': f'{name}@{r}', 'cards': [[name, r]]})
    for pair in (args.pairs or '').split(','):
        if pair.strip():
            names = [x.strip() for x in pair.split('+')]
            jobs.append({'id': '+'.join(names) + '@1', 'cards': [[x, 1] for x in names]})
    known = {n for n, _ in cards}
    for j in jobs:
        for n, _ in j['cards']:
            if n not in known:
                raise SystemExit(f'no card named {n!r} in this card set')
    runs = runs or {}
    for i, j in enumerate(jobs):                    # a test run again gets new seeds
        j['seed'] = 1000 + i + 7919 * runs.get(j['id'], 0)
    return [j for j in jobs if j['id'] not in done]


def solo_binary():
    """The engine build with the solo search: build_rust_solo.bat's (a separate build, so a running sweep's engine is
    left alone), else the usual one (build_rust.bat builds the solo search in too from Dec 30)."""
    from .overnight import rust_binary, RUST_DIR
    exe = 'vc_engine' + ('.exe' if os.name == 'nt' else '')
    cands = [os.environ.get('VC_SOLO_BIN', '')]
    if os.environ.get('LOCALAPPDATA'):
        cands.append(os.path.join(os.environ['LOCALAPPDATA'], 'vc_engine', 'target_solo', 'release', exe))
    cands.append(os.path.join(RUST_DIR, 'target_solo', 'release', exe))
    for c in cands:
        if c and os.path.exists(c):
            return c
    return rust_binary()


def run(cfg, jobs, args, out_path):
    from . import export
    from .overnight import rust_config
    tmp = tempfile.mkdtemp(prefix='vc_solo_')
    comp, cfg_path, jobs_path = (os.path.join(tmp, x) for x in ('compiled.json', 'config.json', 'jobs.jsonl'))
    with open(comp, 'w') as fh:
        json.dump(export.compiled('', ''), fh)
    with open(cfg_path, 'w') as fh:
        json.dump(rust_config(cfg), fh)
    with open(jobs_path, 'w') as fh:
        for j in jobs:
            fh.write(json.dumps(j) + '\n')
    cmd = [solo_binary(), 'solo', comp, cfg_path, jobs_path, str(args.workers), str(args.level), str(args.iters),
           str(args.restarts)]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', bufsize=1)
    header = json.loads(proc.stdout.readline() or 'null')
    if header is None or not header.get('solo_version'):
        raise SystemExit('this build of the Rust engine has no solo search: run build_rust_solo.bat, then start this '
                         'again. ' + proc.stderr.read()[-500:])
    from .overnight import RUST_ENGINE_VERSION
    if header.get('engine_version') != RUST_ENGINE_VERSION:
        proc.kill()
        raise SystemExit(f"the solo engine build is version {header.get('engine_version')}, not {RUST_ENGINE_VERSION}: "
                         'run build_rust_solo.bat, then start this again.')
    left = len(jobs)
    with open(out_path, 'a', encoding='utf-8') as out:
        for line in proc.stdout:
            g = json.loads(line)
            out.write(json.dumps(g, ensure_ascii=False) + '\n')
            out.flush()
            left -= 1
            print(f"  {g['id']:<32} best {g['best']:6.1f}  restarts {' '.join(f'{x:.0f}' for x in g['restarts'])}"
                  f"  ({g['seconds']:.0f} s, {left} left)", flush=True)
    if proc.wait():
        raise SystemExit('the Rust engine stopped: ' + proc.stderr.read()[-2000:])


def report(out_dir, cfg):
    raw = [json.loads(l) for l in open(os.path.join(out_dir, 'solo.jsonl'), encoding='utf-8') if l.strip()]
    by = {}
    for r in raw:                                   # a test run again (--redo): keep the best game, pool the restarts
        old = by.get(r['id'])
        if old is None:
            by[r['id']] = r
        else:
            keep = dict(r if r['best'] > old['best'] else old)
            keep['restarts'] = sorted(old['restarts'] + r['restarts'], reverse=True)
            by[r['id']] = keep
    rows = list(by.values())
    if 'base' not in by:
        return
    try:
        from .tts_v7.names import NAMES
    except Exception:
        NAMES = {}
    tiers = dict(card_list(cfg))
    base = by['base']['best']
    lines = ['Solo ceiling test: one player, the public spaces only, no buying, no events, 22 rounds.',
             f'Best score with no card (baseline): {base:.0f}. Lift = best score with the card less the baseline.',
             'Spread = best restart less the worst; a big spread means the search may not have found the best line.',
             'Late = from the round the card is typically bought in (median buy round in the 4-player games given).',
             '"~0" marks a lift within 2 of the baseline: the card does little with no rivals or market.', '']

    def label(t):
        return 'S' if t < 0 else f'T{t}'
    singles = defaultdict(dict)
    for r in rows:
        if r['id'] == 'base' or len(r['cards']) != 1:
            continue
        name, rnd = r['cards'][0]
        singles[name][rnd] = r
    table = []
    for name, d in singles.items():
        r1 = d.get(1)
        late = [v for k, v in d.items() if k > 1]
        lift1 = r1['best'] - base if r1 else None
        lift_l = late[0]['best'] - base if late else None
        table.append((lift1 if lift1 is not None else -1e9, name, r1, late[0] if late else None, lift1, lift_l))
    table.sort(key=lambda x: -x[0])
    lines.append(f"{'#':>3}  {'Card':<26} {'Tier':<4} {'Lift':>6} {'Late':>10} {'Best':>6} {'Spread':>6}  Score parts")
    for i, (_, name, r1, rl, l1, ll) in enumerate(table, 1):
        shown = NAMES.get(name, name)
        nm = shown if shown == name else f'{shown} ({name})'
        late = f"{ll:+.0f} @R{rl['cards'][0][1]}" if rl else ''
        sp = (max(r1['restarts']) - min(r1['restarts'])) if r1 else 0
        sc = r1['score'] if r1 else {}
        keys = ('franchise', 'recall_pts', 'space_pts', 'end', 'money')
        parts = ', '.join(f'{k} {sc[k]:g}' for k in keys if isinstance(sc.get(k), (int, float)) and sc.get(k))
        flag = '  ~0' if l1 is not None and abs(l1) < 2 else ''
        lines.append(f"{i:>3}  {nm[:26]:<26} {label(tiers.get(name, 0)):<4} {l1:+6.0f} {late:>10} "
                     f"{r1['best'] if r1 else 0:6.0f} {sp:6.0f}  {parts}{flag}")
    pairs = [r for r in rows if len(r['cards']) > 1]
    if pairs:
        lines += ['', 'Pairs (synergy = pair lift less the two single lifts):']
        for r in sorted(pairs, key=lambda r: -r['best']):
            lift = r['best'] - base
            sl = [singles.get(n, {}).get(1) for n, _ in r['cards']]
            syn = lift - sum(x['best'] - base for x in sl) if all(sl) else None
            syn_t = f'{syn:+.0f}' if syn is not None else 'n/a'
            lines.append(f"  {' + '.join(n for n, _ in r['cards']):<44} lift {lift:+.0f}  synergy {syn_t}")
    open(os.path.join(out_dir, 'solo.txt'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    with open(os.path.join(out_dir, 'solo_lines.txt'), 'w', encoding='utf-8') as fh:
        for r in sorted(rows, key=lambda r: (r['id'] != 'base', -r['best'])):
            fh.write(f"== {r['id']}: {r['best']:.0f} (restarts {', '.join(f'{x:.0f}' for x in r['restarts'])})\n")
            fh.write('\n'.join(r['line']) + '\n\n')
    print('\n'.join(lines))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--out', required=True)
    ap.add_argument('--preset', default='v7')
    ap.add_argument('--set', action='append', default=[], help='config key=value (as overnight --set)')
    ap.add_argument('--cards', default='', help='only these cards (comma-separated); default every card')
    ap.add_argument('--pairs', default='', help='extra tests with two or more cards: "A+B, C+D"')
    ap.add_argument('--from-games', default='', help="a games.jsonl: also test each card from its median buy round")
    ap.add_argument('--redo', action='store_true',
                    help='run the tests again even if done (with --cards: those cards); the best game is kept')
    ap.add_argument('--level', type=int, default=3)
    ap.add_argument('--iters', type=int, default=60)
    ap.add_argument('--restarts', type=int, default=4)
    ap.add_argument('--workers', type=int, default=11)
    ap.add_argument('--report-only', action='store_true')
    args = ap.parse_args(argv)
    cfg = GameConfig.from_strings(args.set, **PRESETS[args.preset])
    cfg = replace(cfg, num_players=1)
    os.makedirs(args.out, exist_ok=True)
    out_path = os.path.join(args.out, 'solo.jsonl')
    if not args.report_only:
        done, runs = set(), defaultdict(int)
        if os.path.exists(out_path):
            for l in open(out_path, encoding='utf-8'):
                if l.strip():
                    runs[json.loads(l)['id']] += 1
            done = set() if args.redo else set(runs)
        jobs = jobs_for(cfg, args, done, runs)
        print(f'{len(jobs)} tests to run ({len(done)} already done), level {args.level} x {args.iters} iterations, '
              f'{args.restarts} restarts, {args.workers} workers')
        if jobs:
            run(cfg, jobs, args, out_path)
    report(args.out, cfg)
    return 0


if __name__ == '__main__':
    sys.exit(main())
