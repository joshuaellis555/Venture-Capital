"""Rust-vs-Python parity: random playouts with the same seed must offer the same options and make the same
moves at every decision, and end with the same scores.

    python rust_engine/tests_py/parity.py SEEDS [--set key=value ...]
"""
import json, os, random, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from auction_engine.config import GameConfig
from auction_engine.engine import new_game, apply_action, legal_actions

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from auction_engine.overnight import rust_binary, rust_config
BIN = rust_binary()
COMPILED = os.path.join(HERE, 'data', 'compiled.json')

def _export():
    # Fresh from the Python package every run, so this never tests stale card data.
    from auction_engine import export
    os.makedirs(os.path.dirname(COMPILED), exist_ok=True)
    with open(COMPILED, 'w') as fh:
        json.dump(export.compiled(_ADJUST), fh)


_ADJUST = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('type_adjust=')), '')
_export()


def text(a):
    out = []
    for x in a:
        out.extend(x if isinstance(x, tuple) else [x])
    return ' '.join(str(x) for x in out)


def py_trace(cfg, seed):
    s = new_game(cfg, seed)
    rng = random.Random(seed)
    lines = []
    while not s.done:
        opts = legal_actions(s)
        a = rng.choice(opts)
        lines.append(','.join(text(o) for o in opts) + '|' + text(a))
        apply_action(s, a)
    lines.append('scores ' + ' '.join(str(x['total']) for x in s.result['scores']))
    return lines


def rs_trace(cfg, seed):
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(rust_config(cfg), f)
        path = f.name
    out = subprocess.run([BIN, 'trace', COMPILED, path, str(seed)], capture_output=True, text=True)
    os.unlink(path)
    if out.returncode:
        raise SystemExit(out.stderr)
    return out.stdout.strip().split('\n')


def norm(line):
    if line.startswith('scores '):
        return 'scores ' + ' '.join(str(float(x)) for x in line.split()[1:])
    return line


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    kw = {}
    for a in sys.argv[2:]:
        if a.startswith('--set'):
            continue
        k, _, v = a.partition('=')
        cur = getattr(GameConfig(), k)
        kw[k] = type(cur)(v) if not isinstance(cur, bool) else v.lower() in ('1', 'true', 'yes')
    cfg = GameConfig.preset('v6', **kw)
    bad = 0
    steps = 0
    for seed in range(n):
        a, b = py_trace(cfg, seed), rs_trace(cfg, seed)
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
    print(f'{n - bad}/{n} games identical ({steps} decisions)')
    return bad


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
