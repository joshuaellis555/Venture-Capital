"""Rust-vs-Python parity with bots: the same seed and agents must make the same move at every decision
and end with the same scores.

    python rust_engine/tests_py/game_parity.py GAMES AGENTS [key=value ...]
    e.g. python rust_engine/tests_py/game_parity.py 5 mcts:50:2:own:fer,greedy,greedy,greedy
"""
import json, os, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from auction_engine.overnight import rust_config
from auction_engine.agents import make_agents, notify
from auction_engine.config import GameConfig
from auction_engine.engine import new_game, apply_action, legal_actions
from parity import BIN, COMPILED, text, norm


def py_game(cfg, seed, names):
    s = new_game(cfg, seed)
    agents = make_agents(names, seed)
    lines, step = [], 0
    while not s.done:
        p = s.actor
        a = agents[p].act(s, legal_actions(s))
        lines.append(f'{p}|{text(a)}')
        apply_action(s, a)
        notify(agents, step, a)
        step += 1
    lines.append('scores ' + ' '.join(str(x['total']) for x in s.result['scores']))
    return lines


def rs_game(cfg, seed, names):
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(rust_config(cfg), f)
        path = f.name
    out = subprocess.run([BIN, 'game', COMPILED, path, str(seed), ','.join(names)], capture_output=True, text=True)
    os.unlink(path)
    if out.returncode:
        raise SystemExit(out.stderr)
    return out.stdout.strip().split('\n')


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
    bad, steps, tp, tr = 0, 0, 0.0, 0.0
    for seed in range(n):
        t0 = time.perf_counter(); a = py_game(cfg, seed, names); t1 = time.perf_counter()
        b = rs_game(cfg, seed, names); t2 = time.perf_counter()
        tp += t1 - t0; tr += t2 - t1
        steps += len(a)
        for i, (x, y) in enumerate(zip(a, b)):
            if norm(x) != norm(y):
                print(f'seed {seed}: first difference at step {i}\n  python: {x[:300]}\n  rust:   {y[:300]}')
                bad += 1
                break
        else:
            if len(a) != len(b):
                print(f'seed {seed}: lengths differ {len(a)} {len(b)}')
                bad += 1
    print(f'{n - bad}/{n} games identical ({steps} decisions); python {tp:.1f}s, rust {tr:.1f}s')
    return bad


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
