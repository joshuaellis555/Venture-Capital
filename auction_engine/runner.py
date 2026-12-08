"""Play one game with a list of agents and return a compact result."""
from __future__ import annotations

from .agents import make_agents, notify
from .config import GameConfig
from .engine import apply_action, describe, legal_actions, new_game

MAX_DECISIONS = 200_000   # safety net against an engine bug looping forever


def play_game(seed: int, cfg: GameConfig, agent_names: list[str], record: bool = False) -> dict:
    s = new_game(cfg, seed, record=record)
    agents = make_agents(agent_names, seed)
    decisions = 0
    while not s.done:
        a = agents[s.actor].act(s, legal_actions(s))
        apply_action(s, a)
        notify(agents, decisions, a)
        decisions += 1
        if decisions > MAX_DECISIONS:
            raise RuntimeError(f'game {seed} did not finish')
    out = dict(s.result)
    out.update(seed=seed, decisions=decisions, events=s.events,
               card_names=[d.name for d in s.cards], card_tiers=[d.tier for d in s.cards],
               card_types=[d.type for d in s.cards])
    if record:
        out['log'] = [(p, describe(s, a), forced) for p, a, forced in s.log]
    return out
