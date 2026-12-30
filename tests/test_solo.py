"""The solo ceiling test (auction_engine/solo.py, Rust engine 30): runs, replays its best game, repeats with the same
seeds. Skipped when the Rust engine isn't built."""
import json
import os

import pytest

from auction_engine.overnight import rust_binary_candidates

pytestmark = pytest.mark.skipif(not any(os.path.exists(p) for p in rust_binary_candidates()),
                                reason='Rust engine not built')


def _run(tmp, monkeypatch, *extra):
    from auction_engine import solo
    monkeypatch.setenv('VC_CARD_DATA', 'card_options_v7b.json')
    solo.main(['--out', str(tmp), '--set', 'recall_pick=true', '--set', 'recall_stops=5', '--cards', 'Kiln, Errand Office',
               '--level', '1', '--iters', '30', '--restarts', '2', '--workers', '2', *extra])
    return [json.loads(l) for l in open(tmp / 'solo.jsonl', encoding='utf-8')]


def test_solo_runs_and_repeats(tmp_path, monkeypatch):
    rows = _run(tmp_path / 'a', monkeypatch)
    by = {r['id']: r for r in rows}
    assert set(by) == {'base', 'Kiln@1', 'Errand Office@1'}
    for r in rows:
        assert r['best'] == max(r['restarts'])
        assert len(r['line']) == 22                       # one line per round, 22 rounds, no early end
        assert 'buy' not in ' '.join(r['line']).split()   # nothing to buy
    again = {r['id']: r['best'] for r in _run(tmp_path / 'b', monkeypatch)}
    assert again == {k: v['best'] for k, v in by.items()}
    assert (tmp_path / 'a' / 'solo.txt').exists()
    redo = _run(tmp_path / 'a', monkeypatch, '--redo')     # new seeds, appended; the report keeps the best
    assert len(redo) == 5                                  # the two cards again (not the baseline)
