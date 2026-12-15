"""Headless engine for the auction board game (working title)."""
from .config import GameConfig
from .engine import new_game, legal_actions, apply_action, current_player, final_scores, describe, State

__all__ = ['GameConfig', 'new_game', 'legal_actions', 'apply_action', 'current_player',
           'final_scores', 'describe', 'State']
