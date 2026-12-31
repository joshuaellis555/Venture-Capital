"""Long MCTS runs with self-calibration, resume, and sweeps.

    # four MCTS seats (self-play), 3000 iterations, carry the tree forward per agent:
    python -m auction_engine.overnight --mode all --iters 3000 --reuse own --games 600 --out results/v3

    # compare rule sets: games are split evenly across the values, one sub-folder each
    python -m auction_engine.overnight --mode all --iters 3000 --games 900 \
        --sweep starting_buildings=true,false --out results/v3_sweep

    # one MCTS seat (rotating) against three greedy bots, search size picked to fit 7 hours
    python -m auction_engine.overnight --mode one --hours 7 --games 1000 --out results/one

    python -m auction_engine.overnight --summarize results/v3          # print the summary again

    # v5.2 head-to-head: one agent per seat, seat order cycled through all 24 orders
    python -m auction_engine.overnight --mode mix --agents mcts:3000:2:own,mcts:3000:2:own:f,mcts:3000:2:own:e,mcts:3000:2:own:fe \
        --preset v52 --games 240 --out results_v52/tune_eval

Each finished game is appended to games.jsonl immediately; rerun the same command to resume.
Keep the computer awake and run from a plain terminal (not the VS Code debugger).
"""
from __future__ import annotations
import argparse
import json
import os
import statistics as st
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed

from .agents import make_agents, notify
from .config import GameConfig, PRESETS
from .engine import apply_action, new_game, score_player
from .mcts import estimate
from itertools import permutations

MID_ROUND = 12   # leader check: estimated leader at the start of this round


def seat_names(mode: str, seed: int, n: int, spec: str) -> list[str]:
    """mode 'all': spec in every seat; 'one': spec in one rotating seat, greedy elsewhere;
    'mix': spec is a comma-separated list of n agents, seated in one of the n! orders (seed mod n!)."""
    if mode == 'all':
        return [spec] * n
    if mode == 'mix':
        specs = spec.split(',')
        if len(specs) != n:
            raise SystemExit(f'--agents needs {n} agents, got {len(specs)}')
        orders = list(permutations(range(n)))
        return [specs[i] for i in orders[seed % len(orders)]]
    return [spec if q == seed % n else 'greedy' for q in range(n)]


def play_one(seed: int, cfg: GameConfig, names: list[str]) -> dict:
    s = new_game(cfg, seed)
    agents = make_agents(names, seed)
    t0 = time.time()
    step, mid = 0, None
    by_round, last_round = [], s.round

    def snap():                       # per player [franchise points, ability points, End points]
        return [[(x := score_player(s, q))['franchise'] + x['starter'], x['recall_pts'], x['end']]
                for q in range(cfg.num_players)]
    while not s.done:
        if mid is None and s.round >= MID_ROUND:
            mid = [round(estimate(s, p), 1) for p in range(cfg.num_players)]
        a = agents[s.actor].act(s, s.options)
        apply_action(s, a)
        notify(agents, step, a)
        step += 1
        if s.round != last_round:
            by_round.append(snap())
            last_round = s.round
    by_round.append(snap())
    mcts = [q for q, ag in enumerate(agents) if hasattr(ag, 'iterations')]
    timing = {'mcts_seats': mcts, 'seconds': round(time.time() - t0, 2),
              'mcts_decisions': sum(agents[q].decisions for q in mcts),
              'mcts_iterations': sum(agents[q].iterations for q in mcts),
              'mcts_seconds': round(sum(agents[q].seconds for q in mcts), 2)}
    return record_from(seed, names, cfg.num_players, s.events, s.result, by_round, mid,
                       [d.name for d in s.cards], [d.tier for d in s.cards], timing)


def record_from(seed, names, n, ev, result, by_round, mid, card_names, card_tiers, timing) -> dict:
    """One games.jsonl record from a finished game's events (shared by the Python and Rust engines)."""
    nm = lambda u: card_names[u]
    tier = lambda u: card_tiers[u]
    return {
        'seed': seed, 'names': names, 'mcts_seats': timing['mcts_seats'],
        'seconds': timing['seconds'],
        'mcts_decisions': timing['mcts_decisions'],
        'mcts_iterations': timing['mcts_iterations'],
        'mcts_seconds': timing['mcts_seconds'],
        'winners': result['winners'], 'rounds': result['rounds'], 'scores': result['scores'],
        'mid_estimate': mid,
        'buys': [[e[1], nm(e[2]), e[3], e[4], e[6], e[7] if len(e) > 7 else None, tier(e[2])]
                 for e in ev if e[0] == 'buy'],
        'starter_picks': [[e[1], [nm(u) for u in e[2]], e[3]] for e in ev if e[0] == 'spick'],
        'refills': [[e[1], e[2], e[3] if len(e) > 3 else None] for e in ev if e[0] == 'refill'],
        'claims': [[e[1], nm(e[2]), tier(e[2]), e[3]] for e in ev if e[0] == 'claim'],
        'mains': [[e[1], e[3], e[4]] for e in ev if e[0] == 'main'],
        'tfran_opts': [[e[1], e[2], e[3]] for e in ev if e[0] == 'tfran_opts'],
        'starter_deals': [[e[1], [nm(u) for u in e[2]]] for e in ev if e[0] == 'sdeal'],
        'random_keeps': [e[1] for e in ev if e[0] == 'srandom'],
        'swaps': [[e[1], e[2]] for e in ev if e[0] == 'sswap'],
        'bonuses': [sum(1 for e in ev if e[0] == 'bonus' and e[1] == q) for q in range(n)],
        'places': [[e[1], nm(e[2])] for e in ev if e[0] == 'place'],
        'owns': [[e[1], nm(e[2])] for e in ev if e[0] == 'own'],
        'franchised': [[e[1], nm(e[2]), e[3]] + ([e[4], tier(e[2])] if len(e) > 4 else [])
                       for e in ev if e[0] == 'fran'],
        'effects': [[e[1], nm(e[2]), e[3], e[4]] for e in ev if e[0] == 'eff'],
        'recalls': [sum(1 for e in ev if e[0] == 'recall' and e[1] == q) for q in range(n)],
        'blind_draws': [sum(1 for e in ev if e[0] == 'blind' and e[1] == q) for q in range(n)],
        'by_round': by_round,
        'sales': [[e[1], e[2], e[3], e[4]] for e in ev if e[0] == 'sold'],
        'free_bids': [[e[1], nm(e[2]), e[3]] for e in ev if e[0] == 'fbid'],
        'free_recalls': [[e[1], e[2], e[3]] for e in ev if e[0] == 'frecall'],
        'space_uses': [[e[1], e[2], e[3], e[4]] for e in ev if e[0] == 'space'],
        'events_flipped': [[e[1], e[2]] for e in ev if e[0] == 'event'],
        'event_offers': [[e[1], e[2], e[3]] for e in ev if e[0] == 'evmay'],
        'held': [list(e[1:8]) for e in ev if e[0] == 'held'],   # end of each turn: p, R, G, W, $, round, track (v28)
        'drops': [[e[1], e[2], e[3]] for e in ev if e[0] == 'hdrop'],
        'recall_keeps': [[e[1], e[2], e[3], e[4]] for e in ev if e[0] == 'rkeep'],      # Dec 27: track kept, track
        'recall_picks': [[e[1], e[2], e[3], e[4], e[5]] for e in ev if e[0] == 'rpick'],  # cards taken, left, tokens left
        'table_peak': result.get('table_peak'),
        'card_pts': card_pts(ev, result, nm),
    }


def card_pts(ev, result, nm) -> list:
    """[[player, card, ability ★, franchise points, End points]] per card that scored for its player (engine
    version 7, Nov 30): ability ★ from the 'pts' events (Showroom's bonuses credited to Showroom), the franchise
    share (★ x set size) and End points from the result's card_shares. Sorted by player, then card."""
    out = {}
    for e in ev:
        if e[0] == 'pts':
            out.setdefault((e[1], e[2]), [0, 0, 0])[0] += e[3]
    for p, u, share, end in result.get('card_shares', []):
        x = out.setdefault((p, u), [0, 0, 0])
        x[1], x[2] = share, end
    return [[p, nm(u)] + v for (p, u), v in sorted(out.items())]


# ---------------------------------------------------------------- the Rust engine (v6)

RUST_ENGINE_VERSION = 30      # must match rust_engine/src/play.rs ENGINE_VERSION; a mismatch means "rebuild"
RUST_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'rust_engine')


def rust_binary_candidates() -> list:
    """Where a build of the Rust engine may be, newest location first. build_rust.bat builds outside the project
    folder on Windows (%LOCALAPPDATA%\\vc_engine\\target), because Dropbox locks files in a synced folder mid-build."""
    exe = 'vc_engine' + ('.exe' if os.name == 'nt' else '')
    out = []
    if os.environ.get('VC_ENGINE_BIN'):
        out.append(os.environ['VC_ENGINE_BIN'])
    if os.environ.get('LOCALAPPDATA'):
        out.append(os.path.join(os.environ['LOCALAPPDATA'], 'vc_engine', 'target', 'release', exe))
    out.append(os.path.join(RUST_DIR, 'target', 'release', exe))
    return out


def rust_binary() -> str:
    for path in rust_binary_candidates():
        if os.path.exists(path):
            return path
    raise SystemExit('the Rust engine is not built (looked in ' + ', '.join(rust_binary_candidates()) +
                     '): run build_rust.bat first')


def rust_games(cfg, jobs, workers):
    """Play (seed, names) or (seed, names, tunings) jobs with the Rust engine; yields games.jsonl records as games
    finish. The card data is exported fresh from this Python package every run, so both engines read the same
    cards. A job's tunings (a {concept: tuning} dict, from --sample cards) replace cfg.card_tunings for that game
    and are kept in its record."""
    import subprocess
    import tempfile
    from . import export
    from .engine import new_game as _ng
    from .cardtext import parse_tunings, with_defaults as _with_defaults
    tmp = tempfile.mkdtemp(prefix='vc_rust_')
    comp, cfg_path, jobs_path = (os.path.join(tmp, x) for x in ('compiled.json', 'config.json', 'jobs.jsonl'))
    with open(comp, 'w') as fh:
        sheet = cfg.card_set == 'sheet'
        json.dump(export.compiled(getattr(cfg, 'type_adjust', '') if sheet else '',
                                  getattr(cfg, 'card_adjust', '') if sheet else ''), fh)
    full = cfg.card_set == 'sheet'
    with open(cfg_path, 'w') as fh:
        json.dump(rust_config(cfg), fh)
    with open(jobs_path, 'w') as fh:
        for job in jobs:
            seed, names = job[0], job[1]
            j = {'seed': seed, 'names': names}
            if len(job) > 2 and job[2] is not None:
                j['tunings'] = _tunings_text(_with_defaults(job[2]) if full else job[2])
            if len(job) > 3 and job[3]:                # overnight --tune: this game's cost/★ offsets and seat $
                if job[3].get('adjust'):
                    j['adjust'] = job[3]['adjust']
                if job[3].get('seat_money') is not None:
                    j['seat_money'] = job[3]['seat_money']
            fh.write(json.dumps(j) + '\n')
    tun_of = {job[0]: job[2] for job in jobs if len(job) > 2 and job[2] is not None}
    card_lists = {}

    def py_cards(tunings):                         # Python's card list for a mix, to check Rust's against
        key = _tunings_text(tunings)
        if key not in card_lists:
            from dataclasses import replace
            card_lists[key] = [[d.name, d.tier] for d in _ng(replace(cfg, card_tunings=key), 0).cards]
        return card_lists[key]
    s0 = _ng(cfg, 0)
    want = [[d.name, d.tier] for d in s0.cards]
    proc = subprocess.Popen([rust_binary(), 'play', comp, cfg_path, jobs_path, str(workers)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
    try:
        header = json.loads(proc.stdout.readline() or 'null')
        if header is None:
            raise SystemExit('the Rust engine stopped: ' + proc.stderr.read())
        if header.get('engine_version') != RUST_ENGINE_VERSION:
            raise SystemExit(f"the Rust engine is out of date (version {header.get('engine_version')}, this code needs "
                             f"{RUST_ENGINE_VERSION}): run build_rust.bat, then start the run again")
        got = [c[:2] for c in header['cards']]
        if got != want:
            raise SystemExit('the Rust engine built a different card list from Python; rebuild it (build_rust.bat)')
        names_ = [c[0] for c in header['cards']]
        tiers = [c[1] for c in header['cards']]
        n = cfg.num_players
        for line in proc.stdout:
            g = json.loads(line)
            mid = None if g['mid_estimate'] is None else [round(x, 1) for x in g['mid_estimate']]
            timing = {'mcts_seats': g['mcts_seats'], 'seconds': round(g['seconds'], 2),
                      'mcts_decisions': g['mcts_decisions'], 'mcts_iterations': g['mcts_iterations'],
                      'mcts_seconds': round(g['mcts_seconds'], 2)}
            nm_, tr_ = names_, tiers
            if g['seed'] in tun_of and 'cards' not in g:
                raise SystemExit('the Rust engine ignored this game\'s card mix: it was built before per-game mixes '
                                 'were added. Run build_rust.bat, then start this run again in a new folder.')
            if 'cards' in g:                        # a sampled mix: this game's own card list
                if [c[:2] for c in g['cards']] != py_cards(tun_of[g['seed']]):
                    raise SystemExit(f"the Rust engine built a different card list from Python for game {g['seed']}")
                nm_, tr_ = [c[0] for c in g['cards']], [c[1] for c in g['cards']]
            rec = record_from(g['seed'], g['names'], n, g['events'], g['result'], g['by_round'], mid,
                              nm_, tr_, timing)
            if g['seed'] in tun_of:
                rec['tunings'] = tun_of[g['seed']]
            rec['mix'] = mix_id(cfg, tun_of.get(g['seed']))
            rec['engine'] = f'rust:{RUST_ENGINE_VERSION}'
            yield rec
        if proc.wait():
            raise SystemExit('the Rust engine stopped: ' + proc.stderr.read()[-2000:])
    finally:
        if proc.poll() is None:
            proc.kill()


def rust_config(cfg) -> dict:
    """The config as the Rust engine reads it. Rust takes tuning A for any concept the config doesn't name, so
    every concept's tuning is named (a Kept tuning is the default: cardtext.defaults)."""
    d = dict(cfg.__dict__)
    if cfg.card_set == 'sheet':
        from .cardtext import parse_tunings, with_defaults
        d['card_tunings'] = _tunings_text(with_defaults(parse_tunings(cfg.card_tunings)))
    return d


def _tunings_text(t: dict) -> str:
    from .sampler import tunings_text
    return tunings_text(t)


def mix_id(cfg, tunings=None) -> str:
    """A short label for the exact card set a game played: a hash of every card's tuning (sheet cards; the
    config's card_tunings, overridden by a sampled game's own). Games with the same mix share the label."""
    import hashlib
    from .cardtext import parse_tunings, defaults
    t = {**defaults(), **parse_tunings(cfg.card_tunings)} if cfg.card_set == 'sheet' else {}
    t.update(tunings or {})
    text = _tunings_text({c: v for c, v in t.items() if v != 'A'}) if cfg.card_set == 'sheet' else 'builtin'
    if cfg.card_set == 'sheet' and getattr(cfg, 'type_adjust', ''):
        text += ' | ' + ' '.join(cfg.type_adjust.split())
    if cfg.card_set == 'sheet' and getattr(cfg, 'card_adjust', ''):
        text += ' || ' + ' '.join(cfg.card_adjust.split())
    return hashlib.sha1(text.encode()).hexdigest()[:8]


def job_cfg(cfg, extra):
    """cfg with a --tune game's own cost/★ offsets ({'adjust': {name: [cost +, ★ +]}}) and seat money."""
    from dataclasses import replace
    if not extra:
        return cfg
    ch = {}
    if extra.get('adjust'):
        ch['card_adjust'] = adjust_text(extra['adjust'])
    if extra.get('seat_money') is not None:
        ch['seat_money'] = '/'.join(str(x) for x in extra['seat_money'])
    return replace(cfg, **ch)


def adjust_text(adj: dict) -> str:
    """{name: [cost +, ★ +, (rpts, in$, ptsW, sellW amounts)]} -> config.card_adjust text
    ('Kiln=cost+1 pts-1 rpts+1, ...')."""
    from .cardtext import LEVERS
    parts = []
    for name, v in sorted(adj.items()):
        dc, dp = v[0], v[1]
        ops = ([f'cost{dc:+d}'] if dc else []) + ([f'pts{dp:+g}'] if dp else [])
        ops += [f'{lv}{x:+d}' for lv, x in zip(LEVERS, v[2:]) if x]
        if ops:
            parts.append(f'{name}=' + ' '.join(ops))
    return ', '.join(parts)


def _job(args):
    seed, cfg, names, tunings = args[:4]
    cfg = job_cfg(cfg, args[4] if len(args) > 4 else None)
    if tunings is None:
        rec = play_one(seed, cfg, names)
    else:
        from dataclasses import replace
        rec = play_one(seed, replace(cfg, card_tunings=_tunings_text(tunings)), names)
        rec['tunings'] = tunings
    rec['mix'] = mix_id(cfg, tunings)
    rec['engine'] = 'python'
    return rec


def game_tunings(cfg, seeds, sample, changes=None, n=None):
    """{seed: tunings or None}: --sample cards (or cards+spaces) draws a card mix per game; --changes draws which
    of the listed changes each game turns on (n of them, or a uniform count with n=None) (sampler.py)."""
    from . import sampler
    from .cardtext import parse_tunings
    if sample == 'changes':
        ch, base = parse_tunings(changes), parse_tunings(cfg.card_tunings)
        return {s: sampler.draw_changes(s, ch, n, base) for s in seeds}
    if sample == 'drops':
        cands, starters = sampler.drop_candidates(cfg)
        base = parse_tunings(cfg.card_tunings)
        return {s: sampler.draw_drops(s, cands, n, starters, base) for s in seeds}
    if sample in (None, 'none'):
        return {s: None for s in seeds}
    opts, base = sampler.options(mode=sample), parse_tunings(cfg.card_tunings)
    return {s: sampler.draw(s, opts, base) for s in seeds}


# ---------------------------------------------------------------- calibration

def calibrate(cfg, mode, spec_for, probe_iters=60, games=2, engine='python'):
    its = secs = other = 0.0
    if engine == 'rust':
        probe_iters *= 10                    # the Rust engine is far faster; probe with a size it notices
        jobs = [(10_000_000 + g, seat_names(mode, g, cfg.num_players, spec_for(probe_iters))) for g in range(games)]
        played = list(rust_games(cfg, jobs, 1))
    else:
        played = (play_one(10_000_000 + g, cfg, seat_names(mode, g, cfg.num_players, spec_for(probe_iters)))
                  for g in range(games))
    for r in played:
        its += r['mcts_iterations']
        secs += r['mcts_seconds']
        other += r['seconds'] - r['mcts_seconds']
    return secs / its, its / games / probe_iters, other / games


def pick_iters(hours, games, workers, cfg, mode, spec_for, parallel_eff=0.6, margin=0.75, engine='python'):
    spi, mult, base = calibrate(cfg, mode, spec_for, engine=engine)
    budget = hours * 3600 * workers * parallel_eff * margin / games
    nice = max(50, min(20000, int((budget - base) / (mult * spi)) // 50 * 50))
    est = games * (base + mult * nice * spi) / (workers * parallel_eff)
    print(f'calibration: {spi * 1000:.3f} ms per iteration, ~{mult:.0f} x iters iterations per game')
    print(f'chosen: {nice} iterations per decision; estimated {est / 3600:.1f} h for {games} games')
    return nice


# ---------------------------------------------------------------- summaries

def card_stats(rows: list) -> list:
    G = len(rows)
    c = defaultdict(Counter)
    prices = defaultdict(list)
    for r in rows:
        win = set(r['winners'])
        for b in r['buys']:
            p, name, cost, second = b[:4]
            c[name]['bought'] += 1
            c[name]['contested'] += second > 0
            c[name]['buyer_won'] += p in win
            prices[name].append(cost)
        for p, name in r['places']:
            c[name]['placed'] += 1
        for p, name in r['owns']:
            c[name]['own_used'] += 1
        for p, name, *_ in r['franchised']:
            c[name]['franchised'] += 1
        for p, name, kind, amount in r.get('effects', []):
            c[name]['choices'] += 1
            c[name]['used'] += amount > 0
            if kind == 'conv':
                c[name]['conv_runs'] += amount
                c[name]['conv_choices'] += 1
    out = []
    for name, x in c.items():
        b = x['bought']
        out.append({'card': name, 'bought': round(b / G, 3), 'placed': round(x['placed'] / G, 3),
                    'own_used': round(x['own_used'] / G, 3), 'franchised': round(x['franchised'] / G, 3),
                    'avg_price': round(st.mean(prices[name]), 2) if b else None,
                    'contested': round(x['contested'] / b, 3) if b else None,
                    'buyer_win': round(x['buyer_won'] / b, 3) if b else None,
                    'choice_used_rate': round(x['used'] / x['choices'], 3) if x['choices'] else None,
                    'avg_conversions': round(x['conv_runs'] / x['conv_choices'], 2) if x['conv_choices'] else None})
    return sorted(out, key=lambda d: d['card'])


def summarize(rows: list) -> dict:
    G = len(rows)
    if not G:
        return {'games': 0}
    n = len(rows[0]['scores'])
    focus = lambda r: r['mcts_seats'] if len(r['mcts_seats']) < n else list(range(n))
    others = lambda r: [q for q in range(n) if q not in r['mcts_seats']]
    parts = ['total', 'franchise', 'recall_pts', 'end', 'money', 'starter', 'n_franchised', 'largest_set']

    def mean_over(seats_fn, key):
        vals = [r['scores'][q].get(key, 0) for r in rows for q in seats_fn(r)]
        return round(st.mean(vals), 2) if vals else None

    wins = Counter()
    for r in rows:
        for w in r['winners']:
            wins[w] += 1 / len(r['winners'])
    lead = [r for r in rows if r['mid_estimate']]
    leader_won = sum(max(range(n), key=lambda q: r['mid_estimate'][q]) in r['winners'] for r in lead)
    margins = [sorted((x['total'] for x in r['scores']), reverse=True) for r in rows]
    contested = [b[3] > 0 for r in rows for b in r['buys']]
    per_action = Counter()
    for r in rows:
        for k, v in Counter((b[0], b[4]) for b in r['buys']).items():
            per_action[v] += 1
    summ = {
        'games': G, 'agents': Counter(rows[0]['names']),
        'seat_win_rate': [round(wins[q] / G, 3) for q in range(n)],
        'scores_focus': {k: mean_over(focus, k) for k in parts},
        'scores_others': {k: mean_over(others, k) for k in parts} if len(rows[0]['mcts_seats']) < n else None,
        'focus_win_rate': round(sum(sum(q in r['winners'] for q in focus(r)) / len(r['winners'])
                                    for r in rows) / G, 3),
        'winning_score': round(st.mean(m[0] for m in margins), 2),
        'win_margin': round(st.mean(m[0] - m[1] for m in margins), 2),
        'midgame_leader_wins': round(leader_won / len(lead), 3) if lead else None,
        'buys_per_player': round(sum(len(r['buys']) for r in rows) / G / n, 2),
        'contested_buy_rate': round(sum(contested) / len(contested), 3) if contested else None,
        'buy_actions_by_cards_bought': dict(sorted(per_action.items())),
        'recalls_per_player': round(st.mean(x for r in rows for x in r['recalls']), 2),
        'blind_draws_per_player': round(st.mean(x for r in rows for x in r['blind_draws']), 2),
        'last_place_share_of_winner': round(st.mean(m[-1] / m[0] for m in margins if m[0] > 0), 3),
        'players_buying_0_or_1_cards': round(st.mean(
            sum(1 for q in range(n) if sum(1 for b in r['buys'] if b[0] == q) <= 1) for r in rows) / n, 3),
        'max_track': _track_stats(rows),
        'tied_purchases': _tie_stats(rows, n),
        'goods': _goods_stats(rows),
        'refill_tiers': _refill_stats(rows),
        'starting_pairs': _starter_stats(rows),
        'starting_hands': _deal_stats(rows),
        'franchise_timing': _fran_timing(rows),
        'rush_players': _rush_stats(rows, n),
        'franchises_per_player': _dist_with_wins(rows, n, lambda x: x['n_franchised'] + x.get('starters_franchised', 0),
                                                 lambda v: str(min(v, 10)) if v < 10 else '10+'),
        'non_franchise_score_share': _dist_with_wins(
            rows, n, lambda x: (x['recall_pts'] + x['end']) / max(1, x['total']),
            lambda v: '<10%' if v < .1 else '10-25%' if v < .25 else '25-40%' if v < .4 else '40%+'),
        'franchise_limit': _limit_stats(rows, n),
        'rhythm': _rhythm_stats(rows, n),
        'tier3': _tier3_stats(rows, n),
        'claims_per_player': round(sum(len(r.get('claims', [])) for r in rows) / G / n, 2)
        if any('claims' in r for r in rows) else None,
        'white_per_player': {'made': round(st.mean(x.get('made_W', 0) for r in rows for x in r['scores']), 2),
                             'spent': round(st.mean(x.get('spent_W', 0) for r in rows for x in r['scores']), 2)},
        'public_spaces': _space_stats(rows, n),
        'free_bids_per_player': round(sum(len(r.get('free_bids', [])) for r in rows) / G / n, 2)
        if any(r.get('free_bids') for r in rows) else None,
        'free_recall_timing': _free_recall_stats(rows),
        'points_space': _points_space_stats(rows, n),
        'event_offers_taken': _event_stats(rows, n),
        'holdings': _holding_stats(rows),
        'points_by_round': _round_stats(rows, n),
        'race': _race_stats(rows, n),
        'by_agent': _agent_stats(rows, n),
        'seconds_per_game': round(st.mean(r['seconds'] for r in rows), 1),
        'iters_per_decision': round(st.mean(r['mcts_iterations'] / max(1, r['mcts_decisions']) for r in rows)),
    }
    return summ


def _track_stats(rows):
    tops = [x['max_track'] for r in rows for x in r['scores'] if 'max_track' in x]
    if not tops:
        return None
    game_tops = [max(x['max_track'] for x in r['scores']) for r in rows if 'max_track' in r['scores'][0]]
    return {'mean_player_max': round(st.mean(tops), 1), 'mean_game_max': round(st.mean(game_tops), 1),
            'highest': max(tops),
            'games_reaching': {k: round(sum(g >= k for g in game_tops) / len(game_tops), 3)
                               for k in (15, 20, 25, 30)}}


def _tie_stats(rows, n):
    buys = [(r, b) for r in rows for b in r['buys'] if len(b) > 5 and b[5] is not None and b[3] > 0]
    if not buys:
        return None
    tied = [(r, b) for r, b in buys if b[5] == b[3]]
    return {'share_of_contested': round(len(tied) / len(buys), 3),
            'per_game_by_seat': [round(sum(1 for r, b in tied if b[0] == q) / len(rows), 2) for q in range(n)]}


def _goods_stats(rows):
    xs = [x for r in rows for x in r['scores'] if 'max_goods' in x]
    if not xs:
        return None
    m = lambda k: round(st.mean(x[k] for x in xs), 2)
    return {'peak_total': m('max_goods'), 'peak_R': m('max_R'), 'peak_G': m('max_G'), 'peak_W': m('max_W'),
            'peak_total_90th_pct': sorted(x['max_goods'] for x in xs)[int(0.9 * len(xs))],
            'left_at_end_R': m('end_R'), 'left_at_end_G': m('end_G'), 'left_at_end_W': m('end_W')}


def _refill_stats(rows):
    c = Counter(x[1] for r in rows for x in r.get('refills', []))
    tot = sum(c.values())
    return {f'tier{t}': round(c[t] / tot, 3) for t in (1, 2, 3)} if tot else None


def _starter_stats(rows):
    picks = [(r, p, tuple(names), order) for r in rows for p, names, order in r.get('starter_picks', [])]
    if not picks:
        return None
    by_card = defaultdict(lambda: Counter())
    for r, p, names, order in picks:
        won = p in r['winners']
        for nm in names:
            by_card[nm]['picks'] += 1
            by_card[nm]['order_sum'] += order
            by_card[nm]['won'] += won
            sc = r['scores'][p]
            by_card[nm]['score_vs_avg'] += sc['total'] - st.mean(x['total'] for x in r['scores'])
    G = len(rows)
    out = {}
    for nm, c in sorted(by_card.items()):
        out[nm] = {'offered_and_taken_per_game': round(c['picks'] / G, 2),
                   'avg_pick_order': round(c['order_sum'] / c['picks'], 2),
                   'owner_win_rate': round(c['won'] / c['picks'], 3),
                   'owner_score_vs_avg': round(c['score_vs_avg'] / c['picks'], 2)}
    return out


def _wins_share(r, q):
    return (q in r['winners']) / len(r['winners'])


def _dist_with_wins(rows, n, value, bucket):
    c, w = Counter(), Counter()
    for r in rows:
        for q in range(n):
            b = bucket(value(r['scores'][q]))
            c[b] += 1
            w[b] += _wins_share(r, q)
    tot = sum(c.values())
    key = lambda b: (len(b), b)
    return {b: {'share': round(c[b] / tot, 3), 'win_rate': round(w[b] / c[b], 3)} for b in sorted(c, key=key)}


def _fran_timing(rows):
    fr = [f for r in rows for f in r['franchised']]
    if not fr:
        return None
    last = max(r['rounds'] for r in rows)
    buckets = [('rounds 1-6', 1, 6), ('rounds 7-12', 7, 12), ('rounds 13-18', 13, 18), (f'rounds 19-{last}', 19, last)]
    out = {name: round(sum(lo <= f[2] <= hi for f in fr) / len(fr), 3) for name, lo, hi in buckets}
    out['last 3 rounds'] = round(sum(f[2] > last - 3 for f in fr) / len(fr), 3)
    how = Counter(f[3] for f in fr if len(f) > 3)
    if how:
        out['how'] = {k: round(v / sum(how.values()), 3) for k, v in sorted(how.items())}
    by_tier = defaultdict(list)
    for f in fr:
        if len(f) > 4:
            by_tier[f[4]].append(f[2] > last - 3)
    if by_tier:
        out['last 3 rounds by tier'] = {('starting' if t < 0 else f'tier {t}'): round(sum(v) / len(v), 3)
                                        for t, v in sorted(by_tier.items())}
    return out


def _rush_stats(rows, n):
    """Per player: share of their franchises made in the last 3 rounds, with win rates."""
    c, w = Counter(), Counter()
    for r in rows:
        last = r['rounds']
        for q in range(n):
            mine = [f for f in r['franchised'] if f[0] == q]
            if not mine:
                b = 'none'
            else:
                share = sum(f[2] > last - 3 for f in mine) / len(mine)
                b = 'steady (<25% late)' if share < .25 else 'mixed (25-50%)' if share < .5 else 'rusher (50%+ late)'
            c[b] += 1
            w[b] += _wins_share(r, q)
    tot = sum(c.values())
    return {b: {'share': round(c[b] / tot, 3), 'win_rate': round(w[b] / c[b], 3)} for b in sorted(c)}


def _limit_stats(rows, n):
    xs = [x for r in rows for x in r.get('tfran_opts', [])]
    if not xs:
        return None
    G = len(rows)
    return {'turns_with_a_franchise_option_per_player': round(len(xs) / G / n, 2),
            'share_where_2_or_more_affordable': round(sum(x[2] >= 2 for x in xs) / len(xs), 3),
            'binding_turns_per_player': round(sum(x[2] >= 2 for x in xs) / G / n, 2),
            'binding_turns_per_player_last_3_rounds': round(sum(x[2] >= 2 and x[1] > rows[0]['rounds'] - 3
                                                                for x in xs) / G / n, 2)}


def _rhythm_stats(rows, n):
    ms = [r.get('mains') for r in rows if r.get('mains')]
    if not ms:
        return None
    kinds = Counter(m[2] for g in ms for m in g)
    tot = sum(kinds.values())
    runs = []
    for g in ms:
        for q in range(n):
            run = 0
            for m in (m for m in g if m[0] == q):
                if m[2] in ('place', 'blind'):
                    run += 1
                else:
                    runs.append(run)
                    run = 0
            runs.append(run)
    runs.sort()
    return {'share_of_turns': {k: round(v / tot, 3) for k, v in sorted(kinds.items())},
            'placements_between_buys_or_recalls': {'mean': round(st.mean(runs), 2),
                                                   'median': runs[len(runs) // 2],
                                                   '90th_pct': runs[int(.9 * len(runs))]}}


def _tier3_stats(rows, n):
    G = len(rows)
    tier = {}
    for r in rows:
        for f in r['franchised']:
            if len(f) > 4:
                tier[f[1]] = f[4]
    t3_buys = sum(1 for r in rows for b in r['buys'] if (b[6] if len(b) > 6 else tier.get(b[1])) == 3)
    return {'refills_from_tier3_per_game': round(sum(1 for r in rows for x in r.get('refills', []) if x[1] == 3) / G, 2),
            'claims_on_tier3_per_game': round(sum(1 for r in rows for c in r.get('claims', []) if c[2] == 3) / G, 2),
            'tier3_franchises_per_game': round(sum(1 for r in rows for f in r['franchised']
                                                   if len(f) > 4 and f[4] == 3) / G, 2),
            'tier3_buys_per_game': round(t3_buys / G, 2)}


def _deal_stats(rows):
    """Hand draft (deal 3, keep 2): how often each starting card is kept when dealt."""
    deals = [(r, p, names) for r in rows for p, names in r.get('starter_deals', [])]
    if not deals:
        sw = [x for r in rows for x in r.get('swaps', [])]
        return {'swap_rate': round(sum(1 for _, v in sw if v) / len(sw), 3)} if sw else None
    kept = {(id(r), p): set(names) for r in rows for p, names, _ in r.get('starter_picks', [])}
    c = defaultdict(Counter)
    for r, p, names in deals:
        k = kept.get((id(r), p), set())
        for nm in names:
            c[nm]['dealt'] += 1
            c[nm]['kept'] += nm in k
    return {nm: {'dealt_per_game': round(x['dealt'] / len(rows), 2), 'keep_rate': round(x['kept'] / x['dealt'], 3)}
            for nm, x in sorted(c.items())}


def _free_recall_stats(rows):
    xs = [x for r in rows for x in r.get('free_recalls', [])]
    if not xs:
        return None
    names = {'pre': 'before own-card action', 'mid': 'after own-card action, before main', 'post': 'after main action'}
    c = Counter(names.get(x[2], x[2]) for x in xs)
    return {k: round(v / len(xs), 3) for k, v in c.most_common()}


def _points_space_stats(rows, n):
    """config.points_space: ★ per player from the space, by kind converted and by final placing."""
    if not any(r.get('space_uses') for r in rows) and not any('space_pts' in x for r in rows for x in r['scores']):
        return None
    G = len(rows)
    kinds = Counter()
    uses = 0
    for r in rows:
        for p, kind, n_pts, rnd in r.get('space_uses', []):
            kinds[kind] += n_pts
        uses += len({(u[0], u[3]) for u in r.get('space_uses', [])})
    by_place = [[] for _ in range(n)]
    for r in rows:
        order = sorted(range(n), key=lambda q: -r['scores'][q]['total'])
        for i, q in enumerate(order):
            by_place[i].append(r['scores'][q].get('space_pts', 0))
    return {'points_per_player': round(sum(kinds.values()) / G / n, 2),
            'visits_per_player': round(uses / G / n, 2),
            'points_by_kind_per_player': {k: round(v / G / n, 2) for k, v in kinds.items()},
            'points_by_placing': [round(st.mean(v), 2) for v in by_place]}


def _holding_stats(rows):
    """Goods and money held at the end of turns (component needs and the hold limit; added Nov 14)."""
    if not any(r.get('held') for r in rows):
        return None
    def pct(v):
        v = sorted(v)
        out = {q: v[min(len(v) - 1, int(f * len(v)))] for q, f in (('p50', .5), ('p90', .9), ('p99', .99))}
        out['max'] = v[-1]
        return out
    turns = [h[1] + h[2] + h[3] for r in rows for h in r['held']]
    peak = [x['max_end_goods'] for r in rows for x in r['scores']]
    out = {'goods_at_turn_end': pct(turns),
           'player_peak_goods_at_turn_end': pct(peak),
           'player_peak_money': pct([x['max_money'] for r in rows for x in r['scores']]),
           'share_of_players_ever_over': {c: round(sum(v > c for v in peak) / len(peak), 3) for c in (20, 25, 30)},
           'goods_discarded_per_player': round(st.mean(x.get('dropped', 0) for r in rows for x in r['scores']), 2)}
    tp = [r['table_peak'] for r in rows if r.get('table_peak')]
    if tp:
        out['table_peak'] = {k: pct([t[k] for t in tp]) for k in ('R', 'G', 'W', '$')}
    return out


def _event_stats(rows, n):
    """config.event_deck: share of 'may' event offers each player took."""
    flips = Counter(k for r in rows for k, rnd in r.get('events_flipped', []))
    if not flips:
        return None
    taken = Counter(k for r in rows for p, k, rnd in r.get('event_offers', []))
    keys = ['buy_red', 'buy_green'] + sorted(k for k in taken if k not in ('buy_red', 'buy_green'))
    return {k: round(taken[k] / (flips[k] * n), 2) for k in keys if flips[k]}   # v6: events go by sheet name


def _space_stats(rows, n):
    """Placements per player per game on each public space, and goods sold at the Wholesaler."""
    names = sorted({p[1] for r in rows for p in r['places']} & {"Broker's Desk", 'Back Room Deal', 'Smallholding',
                                                                 'Grain Cart', "Assayer's Yard", 'Wholesaler',
                                                                 'Chamber of Commerce', 'Civic Fund'})
    G = len(rows)
    out = {nm: round(sum(1 for r in rows for p in r['places'] if p[1] == nm) / G / n, 2) for nm in names}
    if any(r.get('sales') for r in rows):
        sold = Counter()
        visits = Counter()
        for r in rows:
            for p, good, amount, rnd in r['sales']:
                sold[good] += amount
                visits[good] += 1
        out['wholesaler_sales_per_player'] = {g: {'visits': round(visits[g] / G / n, 2),
                                                  'goods_sold': round(sold[g] / G / n, 2)} for g in ('R', 'G', 'W')}
    return out


def _round_stats(rows, n):
    """Mean points per player at the end of each round (franchise incl. starting cards, ability ★,
    End), for all players and for the eventual winner."""
    rs = [r for r in rows if r.get('by_round')]
    if not rs:
        return None
    R = min(len(r['by_round']) for r in rs)
    pick = (4, 8, 12, 16, 18, 20, R)
    out = {}
    for who, seats in (('all players', lambda r: range(n)), ('winner', lambda r: r['winners'][:1])):
        d = {}
        for k in sorted(set(x for x in pick if x <= R)):
            vals = [r['by_round'][k - 1][q] for r in rs for q in seats(r)]
            d[f'round {k}'] = {'franchise': round(st.mean(v[0] for v in vals), 1),
                               'ability': round(st.mean(v[1] for v in vals), 1),
                               'end': round(st.mean(v[2] for v in vals), 1)}
        out[who] = d
    return out


def _race_stats(rows, n):
    """For a race ending: in what share of games someone reaches a target, the median round the
    first player gets there, and how often that player went on to win under the fixed-round ending.
    Franchises include starting cards; ability points are ★ from Actions and Recalls only."""
    out = {}
    for k in (6, 7, 8):
        firsts = []
        for r in rows:
            cnt, hit = Counter(), None
            for f in sorted(r['franchised'], key=lambda f: f[2]):
                cnt[f[0]] += 1
                if cnt[f[0]] >= k:
                    hit = (f[2], f[0])
                    break
            if hit:
                firsts.append((hit, r))
        out[f'{k} franchises'] = _race_row(firsts, len(rows))
    rs = [r for r in rows if r.get('by_round')]
    for x in (6, 9, 12, 15):
        firsts = []
        for r in rs:
            for i, rnd in enumerate(r['by_round']):
                lead = [q for q in range(n) if rnd[q][1] >= x]
                if lead:
                    firsts.append(((i + 1, max(lead, key=lambda q: rnd[q][1])), r))
                    break
        out[f'{x} ability points'] = _race_row(firsts, len(rs)) if rs else None
    return out


def _race_row(firsts, G):
    if not firsts:
        return {'games_reaching': 0.0}
    rounds = sorted(h[0] for h, _ in firsts)
    return {'games_reaching': round(len(firsts) / G, 3), 'median_round': rounds[len(rounds) // 2],
            'first_there_wins': round(sum(_wins_share(r, h[1]) for h, r in firsts) / len(firsts), 3)}


def _agent_stats(rows, n):
    """Mixed tables: per agent spec, win rate and points vs the table average (± standard error)."""
    if all(len(set(r['names'])) == 1 for r in rows):
        return None
    c = defaultdict(lambda: {'games': 0, 'wins': 0.0, 'score': [], 'vs_avg': [], 'ability': [], 'franchise': []})
    for r in rows:
        avg = st.mean(x['total'] for x in r['scores'])
        for q, nm in enumerate(r['names']):
            x = c[nm]
            x['games'] += 1
            x['wins'] += _wins_share(r, q)
            x['score'].append(r['scores'][q]['total'])
            x['vs_avg'].append(r['scores'][q]['total'] - avg)
            x['ability'].append(r['scores'][q].get('recall_pts', 0))
            x['franchise'].append(r['scores'][q].get('franchise', 0))
    out = {}
    for nm, x in sorted(c.items()):
        se = st.stdev(x['vs_avg']) / len(x['vs_avg']) ** .5 if len(x['vs_avg']) > 1 else None
        out[nm] = {'games': x['games'], 'win_rate': round(x['wins'] / x['games'], 3),
                   'score': round(st.mean(x['score']), 2), 'vs_table_avg': round(st.mean(x['vs_avg']), 2),
                   'vs_table_avg_se': round(se, 2) if se is not None else None,
                   'ability_points': round(st.mean(x['ability']), 2),
                   'franchise_points': round(st.mean(x['franchise']), 2)}
    return out


def load(path):
    rows = []
    if os.path.exists(path):
        with open(path) as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
    return rows


def write_outputs(out, rows):
    summ = summarize(rows)
    with open(os.path.join(out, 'summary.json'), 'w') as fh:
        json.dump(summ, fh, indent=2)
    cards = card_stats(rows)
    if cards:
        import csv
        with open(os.path.join(out, 'cards.csv'), 'w', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=list(cards[0]))
            w.writeheader()
            w.writerows(cards)
    if any(r.get('tunings') for r in rows):        # --sample cards: per-tuning effects (sampler.py)
        from . import sampler
        sampler.write(out, rows)
    return summ


def sweep_table(out):
    hdr = f'{"setting":<30}{"games":>6}{"win(focus)":>11}{"score":>7}{"franch":>7}{"fr pts":>7}' \
          f'{"$ pts":>6}{"end":>5}{"set":>5}{"buys":>6}{"contest":>8}{"leader":>7}{"seats":>22}'
    print(hdr)
    for d in sorted(os.listdir(out)):
        path = os.path.join(out, d, 'games.jsonl')
        if not os.path.exists(path):
            continue
        j = summarize(load(path))
        f = j['scores_focus']
        print(f'{d:<30}{j["games"]:>6}{j["focus_win_rate"]:>11.0%}{f["total"]:>7.1f}{f["n_franchised"]:>7.1f}'
              f'{f["franchise"]:>7.1f}{f["money"]:>6.1f}{f["end"]:>5.1f}{f["largest_set"]:>5.1f}'
              f'{j["buys_per_player"]:>6.1f}{j["contested_buy_rate"]:>8.0%}{j["midgame_leader_wins"]:>7.0%}'
              f'{str(j["seat_win_rate"]):>22}')


# ---------------------------------------------------------------- running

def run_games(cfg, out, games, mode, spec, workers, engine='python', sample='none', changes=None, n=None, first_seed=0,
              anneal=None, anneal_prior=None, anneal_skip=None, anneal_score=None, anneal_added=None,
              anneal_dropped=None, anneal_n=None):
    if anneal:
        return run_anneal(cfg, out, games, mode, spec, workers, engine, changes, n, first_seed, anneal, anneal_prior,
                          anneal_skip, anneal_score, anneal_added, anneal_dropped, anneal_n)
    os.makedirs(out, exist_ok=True)
    jsonl = os.path.join(out, 'games.jsonl')
    done = {r['seed'] for r in load(jsonl)}
    todo = [s for s in range(first_seed, first_seed + games) if s not in done]
    print(f'{len(done)} games already done, {len(todo)} to go, {workers} workers, {engine} engine', flush=True)
    t0 = time.time()
    finished = 0

    def progress():
        if finished % 10 == 0 or finished == len(todo):
            el = time.time() - t0
            rate = finished / el
            left = (len(todo) - finished) / rate if finished >= workers else float('nan')
            print(f'{len(done) + finished}/{games} games, {el / 60:.0f} min elapsed, '
                  f'~{left / 60:.0f} min left for this setting', flush=True)
    tun = game_tunings(cfg, todo, sample, changes, n)
    cnt = [0]

    def progress2():
        nonlocal finished
        finished = cnt[0]
        progress()
    _play(cfg, jsonl, todo, tun, mode, spec, workers, engine, cnt, progress2)
    summ = write_outputs(out, load(jsonl))
    print(json.dumps(summ, indent=2))


def _play(cfg, jsonl, todo, tun, mode, spec, workers, engine, counter, progress=None, extras=None, stamp=None):
    """Play the seeds in todo with the given per-seed tunings, appending records to jsonl. extras = {seed: {'adjust':
    {name: [cost +, ★ +]}, 'seat_money': [..]}} (overnight --tune); stamp = {seed: {field: value}} added to records."""
    extras, stamp = extras or {}, stamp or {}

    def write(fh, rec):
        rec.update(stamp.get(rec['seed'], {}))
        fh.write(json.dumps(rec) + '\n')
        fh.flush()
        counter[0] += 1
        if progress:
            progress()
    if todo and engine == 'rust':
        jobs = [(seed, seat_names(mode, seed, cfg.num_players, spec), tun[seed], extras.get(seed)) for seed in todo]
        with open(jsonl, 'a') as fh:
            for rec in rust_games(cfg, jobs, workers):
                write(fh, rec)
    elif todo:
        with ProcessPoolExecutor(max_workers=workers) as ex, open(jsonl, 'a') as fh:
            futs = [ex.submit(_job, (seed, cfg, seat_names(mode, seed, cfg.num_players, spec), tun[seed],
                                     extras.get(seed)))
                    for seed in todo]
            for fut in as_completed(futs):
                write(fh, fut.result())


def args_keys(text: str) -> list:
    """The setting names in "k=v,k=v"."""
    return [p.partition('=')[0].strip() for p in text.split(',') if p.strip()]


def _anneal_update(out: str, meta: dict, score, text: str):
    """Merge --anneal-update into a resumed run's score settings: new or changed settings apply from the first whole
    batch not yet started (saved as 'from' in meta.json); nothing changes if the run already has them all."""
    from . import anneal as an
    if not score:
        raise SystemExit('--anneal-update needs a run started with --anneal-score')
    try:
        new = an.score_settings(text)
    except ValueError as e:
        raise SystemExit(str(e))
    score = an.score_settings(score)
    keys = [k for k in args_keys(text) if k not in ('from', 'new_from')]
    if all(score.get(k) == new[k] for k in keys):
        return score
    first, games = meta.get('first_seed', 0), meta['games']
    batch = int(meta['anneal'][1])
    done = {r['seed'] for r in load(os.path.join(out, 'games.jsonl'))}
    miss = next((s for s in range(first, first + games) if s not in done), first + games)
    frm = first + -(-(miss - first) // batch) * batch
    changed = [k for k in keys if score.get(k) != new[k]]
    for k in keys:
        score[k] = new[k]
    if any(k not in an.NEW_KEYS for k in changed):
        score['from'] = float(frm)
    if any(k in an.NEW_KEYS for k in changed):      # the newcomer weight keeps its own start: 'from' is left alone
        score['new_from'] = float(frm)
    meta['anneal_score'] = score
    json.dump(meta, open(os.path.join(out, 'meta.json'), 'w'), indent=2)
    print(f'anneal score settings updated ({", ".join(f"{k}={new[k]:g}" for k in keys)}), from game {frm}',
          flush=True)
    return score


def n_at(n, anneal_n, seed: int):
    """Changes per game at a batch starting at `seed`: the run's n, or the last --anneal-n change from before it."""
    for frm, v in anneal_n or []:
        if frm <= seed:
            n = v
    return n


def _anneal_n(out: str, meta: dict, n: int):
    """Change a resumed sweep's changes per game (--anneal-n, Dec 28) from the first whole batch not yet started;
    saved in meta.json as anneal_n ([from seed, n] pairs). Passing the current value again changes nothing."""
    if not meta.get('anneal'):
        raise SystemExit('--anneal-n needs a run started with --anneal')
    if n < 1:
        raise SystemExit('--anneal-n must be 1 or more')
    if n_at(meta.get('n'), meta.get('anneal_n'), 10 ** 12) == n:
        return
    frm = _next_batch(out, meta)
    meta['anneal_n'] = (meta.get('anneal_n') or []) + [[frm, n]]
    json.dump(meta, open(os.path.join(out, 'meta.json'), 'w'), indent=2)
    print(f'changes per game: {n}, from game {frm}', flush=True)


def _next_batch(out: str, meta: dict) -> int:
    """The first seed of the first whole batch not yet started."""
    first, games = meta.get('first_seed', 0), meta['games']
    batch = int(meta['anneal'][1])
    done = {r['seed'] for r in load(os.path.join(out, 'games.jsonl'))}
    miss = next((s for s in range(first, first + games) if s not in done), first + games)
    return first + -(-(miss - first) // batch) * batch


def _anneal_drop(out: str | None, meta: dict, text: str):
    """Cut versions from a sweep (--anneal-drop): from the first whole batch not yet started (the first seed, on a
    new run) they are never drawn or chosen; saved in meta.json as anneal_dropped. Versions already cut are skipped;
    a version the sweep doesn't have stops the run."""
    from .cardtext import parse_tunings, defaults
    from .sampler import options_of
    if not meta.get('anneal'):
        raise SystemExit('--anneal-drop goes with --anneal')
    cur = {c: list(options_of(t)) for c, t in parse_tunings(meta['changes']).items()}
    base = parse_tunings(meta['config'].get('card_tunings') or '')
    dflt = defaults()
    have = {(c, v) for f, x in meta.get('anneal_dropped') or [] for c, t in parse_tunings(x).items()
            for v in options_of(t)}
    new = []
    for c, t in parse_tunings(text).items():
        for v in options_of(t):
            if v not in cur.get(c, []) and v != base.get(c, dflt.get(c)):
                raise SystemExit(f'--anneal-drop: the sweep has no {c}={v}')
            if (c, v) not in have and (c, v) not in new:
                new.append((c, v))
    if not new:
        return
    frm = _next_batch(out, meta) if out else meta.get('first_seed', 0)
    by = {}
    for c, v in new:
        by.setdefault(c, []).append(v)
    text = ', '.join(f'{c}={"|".join(vs)}' for c, vs in sorted(by.items()))
    meta['anneal_dropped'] = (meta.get('anneal_dropped') or []) + [[frm, text]]
    if out:
        json.dump(meta, open(os.path.join(out, 'meta.json'), 'w'), indent=2)
    print(f'versions cut from the sweep: {text}, from game {frm}', flush=True)


def _anneal_add(out: str, meta: dict, text: str):
    """Add versions to a resumed sweep's changes (--anneal-add), from the first whole batch not yet started; saved
    in meta.json as changes and anneal_added. Versions the sweep already has are skipped."""
    from .cardtext import parse_tunings, card_set
    from .sampler import options_of
    if not meta.get('anneal'):
        raise SystemExit('--anneal-add needs a run started with --anneal')
    cur = {c: list(options_of(t)) for c, t in parse_tunings(meta['changes']).items()}
    base = parse_tunings(meta['config'].get('card_tunings') or '')
    from .cardtext import defaults
    dflt = defaults()
    new = []
    for c, t in parse_tunings(text).items():
        for v in options_of(t):
            if v in cur.get(c, []) or v == base.get(c, dflt.get(c)):
                continue
            try:
                card_set({c: v})
            except Exception as e:
                raise SystemExit(f'--anneal-add: {c}={v}: {e}')
            cur.setdefault(c, []).append(v)
            new.append((c, v))
    if not new:
        return
    frm = _next_batch(out, meta)
    by = {}
    for c, v in new:
        by.setdefault(c, []).append(v)
    added_text = ', '.join(f'{c}={"|".join(vs)}' for c, vs in sorted(by.items()))
    meta['changes'] = ', '.join(f'{c}={"|".join(vs)}' for c, vs in sorted(cur.items()))
    meta['anneal_added'] = (meta.get('anneal_added') or []) + [[frm, added_text]]
    json.dump(meta, open(os.path.join(out, 'meta.json'), 'w'), indent=2)
    print(f'versions added to the sweep: {added_text}, from game {frm}', flush=True)


def run_anneal(cfg, out, games, mode, spec, workers, engine, changes, n, first_seed, anneal, anneal_prior=None,
               anneal_skip=None, anneal_score=None, anneal_added=None, anneal_dropped=None, anneal_n=None):
    """An annealing change sweep (anneal.py): batches of games, each card's default moving to its most balanced
    version between batches once the warmup is over."""
    from . import anneal as an
    from .cardtext import parse_tunings
    os.makedirs(out, exist_ok=True)
    jsonl = os.path.join(out, 'games.jsonl')
    warmup, batch, k, min_n, weighted, half = an.settings(anneal)
    prior = an.prior_games(anneal_prior, anneal_skip)
    if prior:
        print(f'with {len(prior)} games of earlier runs: '
              + ', '.join(f'{d} (seeds below {s})' for d, s in anneal_prior)
              + (f'; their games of {anneal_skip} left out' if anneal_skip else ''), flush=True)
    if half:
        print(f'old games count less: weight halves every {half:g} games', flush=True)
    score = an.score_settings(anneal_score)
    if score:
        print(f'versions chosen by the tune score {score}, margin {k:g}', flush=True)
    base = parse_tunings(cfg.card_tunings)
    vers = an.versions(parse_tunings(changes), base)
    starters = an.starter_names()
    added = an.added_map(anneal_added)
    if added:
        print('versions added mid-run: ' + '; '.join(f'{x} from game {f}' for f, x in anneal_added), flush=True)
    dropped = an.added_map(anneal_dropped)
    if dropped:
        print('versions cut: ' + '; '.join(f'{x} from game {f}' for f, x in anneal_dropped), flush=True)
    t0 = time.time()
    while True:
        by_seed = {r['seed']: r for r in load(jsonl)}
        sched = an.schedule(by_seed, vers, starters, first_seed, games, warmup, batch, k, min_n, prior, half, score,
                            added=added, dropped=dropped)
        an.write_log(out, sched, vers)
        todo_batch = next(((a, b, best, nums) for a, b, best, nums in sched
                           if any(s not in by_seed for s in range(a, b))), None)
        if todo_batch is None:
            break
        a, b, best, nums = todo_batch
        todo = [s for s in range(a, b) if s not in by_seed]
        moved = {c: t for c, t in best.items() if t != vers[c][0]}
        print(f'{len(by_seed)}/{games} games done, {(time.time() - t0) / 60:.0f} min; batch {a}-{b - 1}: '
              f'{len(todo)} to play; best versions off default: {moved or "none"}', flush=True)
        counts = an.counts_of(nums) if weighted else None
        expl = (nums or {}).get('explore')
        floor = (score or {}).get('floor', 0.05)
        va = an.drawable(an.active(vers, added, a), best, dropped, a)
        n_now = n_at(n, anneal_n, a)
        tun = {s: an.draw(s, va, n_now or 1, best, base, counts, expl, floor) for s in todo}
        _play(cfg, jsonl, todo, tun, mode, spec, workers, engine, [0])
    summ = write_outputs(out, load(jsonl))
    print(json.dumps(summ, indent=2))


def run_tune(cfg, out, games, mode, spec, workers, engine, first_seed, tune, tune_cards=None):
    """The balance-and-closeness tune (tune.py): batches of games, every card's cost and ★ nudged at random around its
    center, the centers moved between batches."""
    from . import tune as tn
    from .config import seat_list
    from .cardtext import parse_tunings
    os.makedirs(out, exist_ok=True)
    jsonl = os.path.join(out, 'games.jsonl')
    info = tn.card_info(cfg, tune_cards, bool(tune['levers']))
    base_seat = list(seat_list(cfg.seat_money, cfg.num_players))
    base_tun = parse_tunings(cfg.card_tunings)
    t0 = time.time()
    print(f'tuning {len(info)} cards ({sum(v[0] == "business" for v in info.values())} business), settings {tune}',
          flush=True)
    while True:
        games_c = tn.load_compact(jsonl)
        sched = tn.schedule(games_c, info, first_seed, games, tune, base_seat)
        tn.write_log(out, sched, info, tune)
        todo_batch = next((x for x in sched if any(s not in games_c for s in range(x[0], x[1]))), None)
        if todo_batch is None:
            break
        a, b, centers, seat_c, moves, smoves, nums = todo_batch
        todo = [s for s in range(a, b) if s not in games_c]
        off_now = {c: v for c, v in centers.items() if tuple(v) != (0, 0, 0)}
        print(f'{len(games_c)}/{games} games done, {(time.time() - t0) / 60:.0f} min; batch {a}-{b - 1}: {len(todo)} to '
              f'play; {len(off_now)} cards off their printed cost/★' + (f'; moved now: {moves}' if moves else '')
              + (f'; seat money {seat_c}' if any(seat_c) else ''), flush=True)
        tun, extras, stamp = {}, {}, {}
        for s in todo:
            off, jit, money, mj = tn.draw(s, info, centers, seat_c, base_seat, tune['seats'])
            tun[s] = dict(base_tun)
            extras[s] = {'adjust': tn.engine_adjust(off, info), 'seat_money': money}
            stamp[s] = {'tune': {'off': off, 'jit': jit, 'seat': money, 'seat_jit': mj}}
        _play(cfg, jsonl, todo, tun, mode, spec, workers, engine, [0], extras=extras, stamp=stamp)
    print(f'all {games} games done')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--mode', choices=['all', 'one', 'mix'], default='all',
                    help='all = MCTS in every seat; one = one MCTS seat (rotating) vs greedy; '
                         'mix = the --agents list, one per seat, seat order cycled')
    ap.add_argument('--agents', default=None, help="mix mode: comma-separated agent specs, one per seat")
    ap.add_argument('--flags', default='', help="MCTS upgrade flags for all/one modes (any of 'feolbr')")
    ap.add_argument('--games', type=int, default=None)  # 600 for a new run
    ap.add_argument('--iters', type=int, default=None, help='iterations per decision (default: calibrate to --hours)')
    ap.add_argument('--hours', type=float, default=7.0)
    ap.add_argument('--horizon', type=int, default=2, help='rollout length in rounds before estimating')
    ap.add_argument('--reuse', choices=['none', 'own', 'shared'], default='own')
    ap.add_argument('--workers', type=int, default=None, help='default: all cores but one')
    ap.add_argument('--preset', default='v53')
    ap.add_argument('--sample', choices=['none', 'cards', 'cards+spaces'], default='none',
                    help='cards: every game draws a random mix of the card tunings in the sheet (v6 sweep; sampler.py); '
                         'cards+spaces: the public spaces too')
    ap.add_argument('--changes', default=None, metavar='"Concept=T, ..."',
                    help='a change sweep: each game turns on --n of these tunings (the rest stay at their defaults)')
    ap.add_argument('--anneal', default=None, metavar='WARMUP,BATCH[,K,MIN_N[,HALF]]',
                    help='with --changes: an annealing sweep (anneal.py): after WARMUP games, each card\'s default moves '
                         'to its most balanced version before every batch of BATCH games (a new version must be closer '
                         'by K SEs, default 1, and have MIN_N buys, default 40; with HALF, a game\'s weight halves '
                         'every HALF games played after it)')
    ap.add_argument('--tune', default=None, metavar='"batch=500,half=5000,close=0.5,..."',
                    help='a long balance-and-closeness tune (tune.py): every card\'s cost and ★ nudged at random each '
                         'game, centers moved toward balance and closer finishes between batches ("" = defaults)')
    ap.add_argument('--tune-cards', default=None, metavar='"Card, Card, ..."',
                    help='with --tune: only these cards (default: every business and starting card)')
    ap.add_argument('--anneal-score', default=None, metavar='"close=0.5,style=0.5,noise=1,gain_t=2,cut=0.4"',
                    help='with --anneal: choose versions by the tune\'s score (balance, closeness, strategy balance; '
                         'anneal.py); K is then the margin in score units')
    ap.add_argument('--anneal-update', default=None, metavar='"rule=2,explore=1"',
                    help='score settings to add to an --anneal-score run, also on a resume: they apply from the next '
                         'whole batch not yet started (earlier batches replay as played); settings the run already '
                         'has are left alone, so passing it on every start is safe')
    ap.add_argument('--anneal-add', default=None, metavar='"Card=V|W, ..."',
                    help='on a resumed --anneal sweep: versions to add to its changes; they join from the next whole '
                         'batch not yet started (earlier batches replay as played); versions it already has are left '
                         'alone, so passing it on every start is safe')
    ap.add_argument('--anneal-drop', default=None, metavar='"Card=V|W, ..."',
                    help='with --anneal --anneal-score, also on a resume: versions cut from the sweep; from the next '
                         'whole batch not yet started they are never drawn or chosen (a best that is cut gives way to '
                         'the card\'s best other version); versions already cut are left alone, so passing it on '
                         'every start is safe')
    ap.add_argument('--anneal-n', type=int, default=None, metavar='N',
                    help='on a resumed --anneal sweep: changes per game from the next whole batch not yet started '
                         '(earlier batches replay as played); passing the current value is safe')
    ap.add_argument('--anneal-prior', default=None, metavar='DIR[,DIR]',
                    help='with --anneal: earlier sweeps whose games count in every choice')
    ap.add_argument('--anneal-prior-skip', default=None, metavar='"Card=V|W, ..."',
                    help='with --anneal-prior: versions whose text changed since the earlier sweeps (their buys there '
                         'are left out; an entry starting "N:" is for the Nth prior run only)')
    ap.add_argument('--n', default='none', help='with --changes: changes per game, or none = a uniform count from 1 '
                                                 'to the number of changes (default)')
    ap.add_argument('--drop', type=int, default=None, metavar='N',
                    help='a leave-out sweep (Dec 17): each game leaves out N of the business and starting cards (at '
                         'most one starting card), and the rest of each left-out card\'s type get ★ scaled to keep its '
                         'franchise value (needs --drop-base)')
    ap.add_argument('--drop-base', default=None, metavar='DIR[,DIR]',
                    help='with --drop: baseline runs (same rules, no cards left out) for the franchise rates')
    ap.add_argument('--engine', choices=['python', 'rust'], default='python',
                    help='rust: play the games with the Rust engine (v6 rules only; build it with build_rust.bat)')
    ap.add_argument('--set', action='append', default=[], metavar='KEY=VALUE')
    ap.add_argument('--sweep', metavar='KEY=V1,V2,...', help='split the games across values of one config key')
    ap.add_argument('--first-seed', type=int, default=0, help='play seeds FIRST to FIRST+games-1 (Dec 16: new games '
                    'for a run whose settings already have games 0 to N-1 elsewhere; same seeds = the same games)')
    ap.add_argument('--out', default='results/overnight')
    ap.add_argument('--summarize', metavar='DIR', help='only print the summary of an existing run')
    args = ap.parse_args(argv)

    if args.summarize:
        jl = os.path.join(args.summarize, 'games.jsonl')
        if os.path.exists(jl):
            print(json.dumps(write_outputs(args.summarize, load(jl)), indent=2))
        else:
            for d in sorted(os.listdir(args.summarize)):
                sub = os.path.join(args.summarize, d, 'games.jsonl')
                if os.path.exists(sub):
                    write_outputs(os.path.join(args.summarize, d), load(sub))
            sweep_table(args.summarize)
        return

    cfg = GameConfig.from_strings(args.set, **PRESETS[args.preset])
    workers = args.workers or max(1, (os.cpu_count() or 2) - 1)
    os.makedirs(args.out, exist_ok=True)
    meta_path = os.path.join(args.out, 'meta.json')
    if os.path.exists(meta_path):
        meta = json.load(open(meta_path))
        print(f'resuming {args.out} with its saved settings')
        mode, spec, sweep, games = meta['mode'], meta['spec'], meta['sweep'], meta['games']
        if args.games and args.games > games:         # Dec 29: a larger --games extends a resumed run (smaller ones are ignored)
            print(f'extending {args.out} from {games} to {args.games} games', flush=True)
            games = meta['games'] = args.games
            json.dump(meta, open(meta_path, 'w'), indent=2)
        engine = meta.get('engine', 'python')
        sample = meta.get('sample', 'none')
        changes, n_changes = meta.get('changes'), meta.get('n')
        anneal = meta.get('anneal')
        anneal_prior = meta.get('anneal_prior')
        anneal_skip = meta.get('anneal_prior_skip')
        anneal_score = meta.get('anneal_score')
        if args.anneal_update:
            anneal_score = _anneal_update(args.out, meta, anneal_score, args.anneal_update)
        if args.anneal_add:
            _anneal_add(args.out, meta, args.anneal_add)
        if args.anneal_n:
            _anneal_n(args.out, meta, args.anneal_n)
        if args.anneal_drop:
            if not anneal_score:
                raise SystemExit('--anneal-drop needs a run started with --anneal-score')
            _anneal_drop(args.out, meta, args.anneal_drop)
        changes = meta.get('changes')
        anneal_added = meta.get('anneal_added')
        anneal_dropped = meta.get('anneal_dropped')
        anneal_n = meta.get('anneal_n')
        tune, tune_cards = meta.get('tune'), meta.get('tune_cards')
        if tune:                       # settings added since the run started take their defaults (Dec 21: noise, gain_t)
            from . import tune as _tn
            tune = _tn.settings(tune)
        first_seed = meta.get('first_seed', 0)
        cfg = GameConfig(**meta['config'])
        from .cardtext import data_source
        was, now = meta.get('card_data', {}).get('file'), data_source()['file']
        if was and was != now:
            raise SystemExit(f'{args.out} was started with card file {was}, but this run reads {now} '
                             f'(set VC_CARD_DATA to match, or use a new --out folder)')
    else:
        mode, sweep, games, engine, sample = args.mode, args.sweep, args.games or 600, args.engine, args.sample
        changes, n_changes, first_seed = args.changes, None, args.first_seed
        tune, tune_cards = None, None
        anneal_added, anneal_dropped, anneal_n = None, None, None
        if args.anneal_add:                    # a new sweep: the versions simply join its changes
            if not changes or not args.anneal:
                raise SystemExit('--anneal-add goes with --changes and --anneal')
            from .cardtext import parse_tunings as _pt
            from .sampler import options_of as _oo
            cur = {c: list(_oo(t)) for c, t in _pt(changes).items()}
            for c, t in _pt(args.anneal_add).items():
                for v in _oo(t):
                    if v not in cur.setdefault(c, []):
                        cur[c].append(v)
            changes = ', '.join(f'{c}={"|".join(vs)}' for c, vs in cur.items())
        if args.tune is not None:
            from . import tune as _tn
            if changes or args.anneal or args.drop or sample not in (None, 'none') or sweep:
                raise SystemExit('use --tune alone (not with --changes, --anneal, --drop, --sample or --sweep)')
            try:
                tune = _tn.settings(args.tune)
                tune_cards = [c.strip() for c in args.tune_cards.split(',') if c.strip()] if args.tune_cards else None
                _tn.card_info(cfg, tune_cards)
            except ValueError as e:
                raise SystemExit(str(e))
            sample = 'tune'
        anneal = ([float(x) if i in (2, 4) else int(x) for i, x in enumerate(args.anneal.split(','))]
                  if args.anneal else None)
        if anneal and (not changes or len(anneal) not in (2, 4, 5) or anneal[1] < 1
                       or (len(anneal) == 5 and anneal[4] <= 0)):
            raise SystemExit('--anneal WARMUP,BATCH[,K,MIN_N[,HALF]] goes with --changes (HALF > 0)')
        anneal_prior, anneal_skip = None, args.anneal_prior_skip
        anneal_score = None
        if args.anneal_score:
            if not anneal:
                raise SystemExit('--anneal-score goes with --anneal')
            from .anneal import score_settings
            try:
                anneal_score = score_settings(args.anneal_score)
            except ValueError as e:
                raise SystemExit(str(e))
        if args.anneal_update:
            if not anneal_score:
                raise SystemExit('--anneal-update goes with --anneal-score')
            from .anneal import score_settings
            try:
                new = score_settings(args.anneal_update)
            except ValueError as e:
                raise SystemExit(str(e))
            for k in args_keys(args.anneal_update):
                anneal_score[k] = new[k]
            anneal_score['from'] = float(first_seed)
            anneal_score['new_from'] = float(first_seed)
        if anneal_skip and not args.anneal_prior:
            raise SystemExit('--anneal-prior-skip goes with --anneal-prior')
        if args.anneal_prior:
            if not anneal:
                raise SystemExit('--anneal-prior goes with --anneal')
            from .anneal import seeds_below
            anneal_prior = []
            for d in [x.strip() for x in args.anneal_prior.split(',') if x.strip()]:
                if not os.path.exists(os.path.join(d, 'games.jsonl')):
                    raise SystemExit(f'--anneal-prior: no games.jsonl in {d}')
                anneal_prior.append([d, seeds_below(d)])
            from .anneal import skip_sets
            try:
                skip_sets(anneal_skip, len(anneal_prior))
            except ValueError as e:
                raise SystemExit(str(e))
        if args.drop:
            if changes or sample not in (None, 'none'):
                raise SystemExit('use --drop alone (not with --changes or --sample)')
            from . import sampler as _sm
            if not args.drop_base:
                raise SystemExit('--drop needs --drop-base (baseline runs for the franchise rates)')
            dirs = [d for d in args.drop_base.split(',') if d.strip()]
            missing = [d for d in dirs if not os.path.exists(os.path.join(d, 'games.jsonl'))]
            if missing:
                print(f'note: no games.jsonl in {", ".join(missing)}; using the rest')
            from dataclasses import replace as _replace
            cfg = _replace(cfg, drop_weights=_sm.drop_weights_from([d for d in dirs if d not in missing], cfg))
            sample, n_changes = 'drops', args.drop
            changes = ', '.join(f'{c}=OUT' for c in _sm.drop_candidates(cfg)[0])
        elif changes:
            from .sampler import parse_n
            from .cardtext import parse_tunings, card_set
            if sample not in (None, 'none'):
                raise SystemExit('use --changes or --sample, not both')
            sample, n_changes = 'changes', parse_n(args.n)
            if args.anneal_n and args.anneal:      # a new sweep: --anneal-n is just its n
                n_changes = args.anneal_n
            from .sampler import options_of
            for c, t in parse_tunings(changes).items():         # every listed tuning must exist
                for opt in options_of(t):
                    card_set({c: opt})
        if mode == 'mix':
            if not args.agents:
                raise SystemExit('--mode mix needs --agents')
            spec = args.agents
            seat_names(mode, 0, cfg.num_players, spec)          # check the count early
        else:
            fl = f':{args.flags}' if args.flags else ''
            spec_for = lambda it: f'mcts:{it}:{args.horizon}:{args.reuse}{fl}'
            iters = args.iters or pick_iters(args.hours, games, workers, cfg, mode, spec_for, engine=engine)
            spec = spec_for(iters)
        if args.anneal_drop:
            if not anneal_score:
                raise SystemExit('--anneal-drop goes with --anneal-score')
            tmp = {'anneal': anneal, 'changes': changes, 'config': cfg.__dict__, 'first_seed': first_seed}
            _anneal_drop(None, tmp, args.anneal_drop)
            anneal_dropped = tmp.get('anneal_dropped')
        from .cardtext import data_source
        json.dump({'mode': mode, 'spec': spec, 'sweep': sweep, 'games': games, 'engine': engine, 'sample': sample,
                   'changes': changes, 'n': n_changes, 'anneal': anneal, 'anneal_prior': anneal_prior,
                   'anneal_prior_skip': anneal_skip, 'anneal_score': anneal_score, 'anneal_dropped': anneal_dropped,
                   'tune': tune, 'tune_cards': tune_cards,
                   'first_seed': first_seed,
                   'config': cfg.__dict__,
                   'card_data': data_source(), 'started': time.ctime()}, open(meta_path, 'w'), indent=2)
    print(f'mode {mode}, agent {spec}, {engine} engine'
          + (f', leave-out sweep: {n_changes} cards out per game' if sample == 'drops'
             else f', change sweep (n={n_changes or "1 to m"}): {changes}' if sample == 'changes'
             else f', balance-and-closeness tune {tune}' if sample == 'tune'
             else f', random card mixes ({sample})' if sample not in (None, 'none') else ''))

    if tune:
        run_tune(cfg, args.out, games, mode, spec, workers, engine, first_seed, tune, tune_cards)
        return
    if not sweep:
        run_games(cfg, args.out, games, mode, spec, workers, engine, sample, changes, n_changes, first_seed, anneal,
                  anneal_prior, anneal_skip, anneal_score, anneal_added, anneal_dropped, anneal_n)
        return
    key, vals = sweep.split('=', 1)
    vals = vals.split(',')
    for v in vals:
        sub_cfg = GameConfig.from_strings([f'{key}={v}'], **cfg.__dict__)
        print(f'=== {key}={v}: {games // len(vals)} games ===', flush=True)
        run_games(sub_cfg, os.path.join(args.out, f'{key}={v}'), games // len(vals), mode, spec, workers, engine, sample,
                  changes, n_changes, first_seed)
    sweep_table(args.out)


if __name__ == '__main__':
    main()


def check_rust():
    """Stop with a message unless the Rust engine is built and up to date (batch files call this first)."""
    list(rust_games(GameConfig.preset('v6'), [], 1))
    print(f'Rust engine OK (version {RUST_ENGINE_VERSION}, {rust_binary()})')
