"""The games.jsonl records the Rust engine produces must equal the Python engine's (timings aside).

    python rust_engine/tests_py/record_parity.py GAMES AGENTS [key=value ...]
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from auction_engine.config import GameConfig
from auction_engine.overnight import play_one, rust_games

TIMING = {'seconds', 'mcts_seconds', 'mix', 'engine'}   # timings, and labels only one side adds


def diff(a, b, path=''):
    if isinstance(a, dict) and isinstance(b, dict):
        if list(a) != list(b):
            return f'{path}: keys {list(a)} vs {list(b)}'
        for k in a:
            d = diff(a[k], b[k], f'{path}.{k}')
            if d:
                return d
        return None
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f'{path}: length {len(a)} vs {len(b)}'
        for i, (x, y) in enumerate(zip(a, b)):
            d = diff(x, y, f'{path}[{i}]')
            if d:
                return d
        return None
    if isinstance(a, bool) != isinstance(b, bool) or a != b:
        return f'{path}: {a!r} vs {b!r}'
    return None


def main():
    n = int(sys.argv[1])
    names = sys.argv[2].split(',')
    kw = {}
    for a in sys.argv[3:]:
        k, _, v = a.partition('=')
        cur = getattr(GameConfig(), k)
        kw[k] = type(cur)(v) if not isinstance(cur, bool) else v.lower() in ('1', 'true', 'yes')
    kw.setdefault('num_players', len(names))
    cfg = GameConfig.preset('v6', **kw)
    rs = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(n)], 4)}
    bad = 0
    for seed in range(n):
        py = json.loads(json.dumps(play_one(seed, cfg, names)))
        r = json.loads(json.dumps(rs[seed]))
        for k in TIMING:
            py.pop(k, None); r.pop(k, None)
        d = diff(py, r)
        if d:
            print(f'seed {seed}: {d}')
            bad += 1
    print(f'{n - bad}/{n} records identical')
    return bad


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
