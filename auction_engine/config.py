"""Rule settings. Every undecided rule from the design discussion is a flag here,
so A/B tests are a command-line switch, not a code change."""
from __future__ import annotations
from dataclasses import dataclass, fields, replace


@dataclass(frozen=True)
class GameConfig:
    num_players: int = 4
    tokens_per_player: int = 10           # guess from the design chat (10 at 4p)

    # Starting resources: enough for any tier 1 action (Assay Office needs 2 Green + $6)
    start_money: int = 6
    start_red: int = 2
    start_green: int = 2
    start_white: int = 0

    # Setup: each player draws setup_draw tier 1 cards, seeds setup_seed (with markers), discards the rest
    setup_draw: int = 3
    setup_seed: int = 2
    tier1_removed_per_missing_player: int = 2   # extra face-down removals below 4 players
    tier2_removed_per_missing_player: int = 0   # v5 final: 2 (Josh, Nov 15); a v6 setting
    franchise_rounding: str = 'half_even'       # 'half_even' (v5: total x multiplier rounded once) or 'none' (v6
                                                # testing: the multiplier is a knob and fractional points are allowed;
                                                # the final game has no multiplier and integer points)

    # Auction rules
    tie_can_buy: bool = True              # A/B: tied top bidders may buy
    loser_payout: bool = False            # A/B: losers' tokens pay $1 each when a card sells
    allow_stacking: bool = False          # extra tokens on a card you already marked (no action)
    back_room_variant: str = 'cost'       # A/B: 'cost' = $3 → ↑2 (1x); 'reduce' = −$3, ↑2
    track_max: int = 40
    max_buys_per_action: int = 1          # A/B: cards one Buy action may purchase (0 = no limit), one at a time
    refill_on_buy: bool = False           # A/B: a bought market card is replaced from its tier's deck
    blind_max: int = 0                    # A/B: blind draws only while fewer typed market cards than this
                                          # (0 = always, -1 = never)
    market_min: int = 0                   # A/B: after a purchase, refill only while fewer typed cards than this
                                          # (-1 = market slots by player count: players + 2, i.e. 6 / 5 / 4)
    token_value: int = 1                  # A/B: what one bid token is worth when paying or at Recall
    place_track: int = 1                  # A/B: track spaces gained per placement on a market card
    event_track: int = 0                  # Dec 15 test: every event card also gives each player this much ↑ (first)
    turn_start_track: int = 0             # Dec 15 test: track spaces every player gains at the start of each of their turns

    starting_buildings: bool = False      # each player starts owning Counting House (A[$2]) and Garden Plot (A[1 Red])
    goods_as_money: str = 'none'          # 'none' or 'purchase': goods pay $1 each toward a purchase (Red, then Green, then White)
    start_tier2: int = 0                  # tier 2 cards dealt face up into the market at setup
    tier0_buyable: bool = True            # False = tier 0 cards are permanent public action spaces
    smallholding: str = 'gain'            # 'gain' = A[1 Red]; 'buy' = A[$2 → 1 Red] (repeatable)
    starter_franchise_points: int = 0     # >0: starting buildings can be franchised for this many flat ★
    starter_franchise_green: int = 1      #     ...at a cost of this many Green
    end_abilities: str = 'owned'          # 'owned' = End abilities score while unfranchised;
                                          # 'franchised' = they score only once the card is franchised
    franchise_points_mult: float = 1.0    # multiplies the franchise set score (count × sum of points)
    franchise_blocks: str = ''            # v7 (Dec 18): '' = one set per type (count × sum); 'T1,T2,T3' slot caps, e.g.
                                          # '2,1,1': franchised cards score in Blocks of up to 2 T1, 1 T2, 1 T3
                                          # (each Block count × sum), arranged for the best total at any moment;
                                          # one number, e.g. '4', caps a Block's size only (no tier limits)
    wild_type: str = ''                   # v7: with franchise_blocks, this type's cards (Admin) may join a Block of
                                          # any one other type (or form Blocks of their own)
    franchise_commit: bool = False        # v7 (Dec 18), with franchise_blocks: an ordinary card joins a Block when it is
                                          # franchised and stays there; only Admins are placed at the end (blocks.py)
    # v5 switches
    starter_draft: bool = False           # 10 typed starting cards dealt into random pairs, picked in reverse seat order
    starter_pairs: int = 5                # pairs offered in the draft
    refill_choice: bool = False           # after a purchase, the buyer chooses which tier refills the market
    card_cleanup: bool = False            # Messenger $2 → ↑2 (1x), Glassworks $7 → 1 White (1x) (no reductions)
    tier2_setup: str = 'face_up'          # starting tier 2 cards: 'face_up' | 'after_round1' (revealed at end of round 1)
                                          # | 'last_seats' (seeded by the last seats' tokens) | 'each_player' (one seeded per player)
    white_space: bool = False             # public space: $8 + 1 Green → 1 White (repeatable)
    tier3_points_bonus: int = 0           # added to every tier 3 card's points
    assay_variant: str = 'old'            # 'old' = 2 Green $6 → 1 White; 'cheap' = 1 Green $7 → 1 White
    goods_mix: str = 'none'               # extra-goods card mix from cards.GOODS_MIXES ('none' or 'r8g6')
    # v5.1 switches
    tier2_draw: int = 2                   # tier2_setup='each_choose': each player draws this many tier 2 and seeds 1
                                          # (unchosen ones are shuffled back into the tier 2 deck)
    starter_set: str = 'v5'               # 'v5' = 10 starting cards; 'v51' = 12 (adds Showroom, Head Office)
    starter_mode: str = 'pairs'           # 'pairs' = v5 pair draft in reverse seat order;
                                          # 'deal3' = each player is dealt starter_hand cards and keeps 2, all at once;
                                          # 'swap' = each player is dealt a pair, 2 pairs lie face up in the middle,
                                          #          and in reverse seat order each keeps their pair or swaps it
    starter_hand: int = 3                 # cards dealt per player in 'deal3'
    random_starters: float = 0.0          # Dec 19, 'deal3': each player, with this chance, keeps a random 2 of the dealt
                                          # cards instead of choosing (drawn at setup from Random(seed*7927+13), so both
                                          # engines and every bot agree); the game record lists them as random_keeps
    card_updates: bool = False            # v5.1: Studio/Sketch Studio capped at 2 conversions, Corner Shop buffed
    refill_claim: bool = False            # v5.1: the refilling player may put a token from supply on the new card
                                          # (no track, no action); Talent Agency's draw 2 / keep 1 applies to refills
    franchise_space: bool = False         # v5.1: public space; franchise any number of extra cards for cost + $2/$4/$6
    # v5.2 switches
    buy_from_round: int = 1               # v5.2: no Buy actions before this round (2 = no buying in round 1)
    recall_stops: str = ''                # Dec 27 (Josh): extra stops on the track at Recall, e.g. '5': your marker
                                          # drops to 0 or to any stop at or below it, $1 per step it moves; '' = 0 only.
                                          # A card's Static "Recall stop at N" adds a stop for its owner.
    recall_pick: bool = False             # Dec 27 (Josh): at Recall you choose which of your tokens to take back (at
                                          # least one; all of yours on a card go together); only those cards' Recalls
                                          # fire and pay $1 a token; the rest stay. The track drops as usual.
    recall_stay_below: int = 0            # Dec 28 (Josh): at Recall you may also leave your marker where it is if
                                          # it's below this (5 = "move to 0, 5, or stay if below 5"); 0 = off
    return_pay: bool = False              # Dec 28 (Josh): $1 (token_value) for every stake token that comes back to
                                          # your supply: also losers' tokens on a bought card, tokens home from an
                                          # incorporated card, return effects, tokens the Court frees (Recall and
                                          # paying with tokens already give $1; a move isn't a return)
    public_spaces: str = 'v5'             # 'v5' = Grain Cart 2 Red -> 1 Green;
                                          # 'v54' = Grain Cart $2 1 Red -> 1 Green, plus Wholesaler: choose one,
                                          #         sell all your Red at $1 / all your Green at $2 / all your White at $10
    space_copies_scale: bool = True       # True = public space copies scale with player count (2 Broker's Desks at 3-4
                                          # players, 1 at 2); False = the same copies at every player count
    fran_returns_tokens: bool = False     # v5.3: franchising a card returns your tokens on it to your supply
                                          # (no money; the card is out of play like a discard)
    recall_free: bool = False             # v5.4 test: Recall is not a main action; once per turn you may Recall at any
                                          # point (before or after your own-card action, before or after your main action)
    broker_bid: bool = False              # v5.4 test: Broker's Desk A[$2 -> up1, then you may place a token on a market card
                                          # (no action, no track)]
    recall_market: bool = False           # v5.4: at a Recall, Recall abilities also fire on market cards you had a token on
                                          # (not only on cards you own)
    no_use_bought: bool = False           # v5.3: a card you buy can't be used (own-card action) the turn you buy it
    points_space: str = 'none'            # v5.4 test: a public space that turns money and goods into points
                                          # ('none', 'base' = $10/6 Red/3 Green/1 White per *1, 'generous' = $8/5/2/1)
    event_deck: str = 'none'              # v5.4 test: one event card flipped at the start of each round; the deck is
                                          # the round counter ('none', 'x2' = 2 of each of 6 events, 'x2w' = plus 1 White)
    down_caps: str = 'none'               # v5.4d: caps on conversions that go down a tier (cards.DOWN_CAPS)
    card_set: str = 'builtin'             # v6: 'sheet' = cards, starting cards, public spaces and events from the
                                          # Card Options sheet (data/card_options_v6c14.json); the card switches above
                                          # (down_caps, goods_mix, public_spaces, points_space, ...) then don't apply
    card_tunings: str = ''                # v6, with card_set='sheet': 'Concept=Tuning, ...' (default: tuning A)
    type_adjust: str = ''                 # v6 test, sheet cards: per-type change to every tier 1-3 business card,
                                          # e.g. 'Agency pts+1, Gallery cost+1 pts-1' (cardtext.parse_type_adjust)
    card_adjust: str = ''                 # v6 test, sheet cards: the same per card, e.g. 'General Store=pts+1'
    drop_weights: str = ''                # Dec 17 leave-out test, sheet cards: 'Kiln=Refinery:1.23, ...' (each typed
                                          # card's ★ x franchise rate in a baseline run, dropweights.py). When a game
                                          # leaves cards out (tuning OUT), the rest of their type get ★ scaled up
                                          # so the type keeps its franchise value (cardtext.drop_scales)
    hold_limit: int = 0                   # v5.4d test: at the end of your turn, discard goods down to this many
                                          # (Red, Green and White together; 0 = no limit)
    own_before_only: bool = False         # v5.2 test: your own card can be used only before the main action
    claim_forced: bool = False            # v5.2 test: with refill_claim, the token goes on the new card
                                          # automatically whenever the refilling player has one in supply

    # Franchising: 'recall'            = any number during Recall only
    #              'turn_plus_recall'  = also one free franchise at the end of each of your turns
    #              'turn_only'         = only the one per turn
    franchise_mode: str = 'recall'
    court_fee: int = 0                    # Antitrust Court test (Dec 1): added to the price of a court purchase

    # Starting track and seat bonuses (v12, Dec 4)
    start_track: int = 0                  # where every track marker starts
    seed_track: bool = True               # seeding a card at setup moves its owner up 1 (False: Actions only)
    seat_track: str = ''                  # extra starting track by seat, e.g. '0/1' = seat 2 starts 1 higher
    seat_money: str = ''                  # extra starting $ by seat, e.g. '0/0/2'
    seat_red: str = ''                    # extra starting Red by seat
    seat_green: str = ''                  # extra starting Green by seat
    seat_points: str = ''                 # starting ★ by seat (v13, Dec 5), e.g. '2:0/3'

    def seat_extra(self, key: str, p: int) -> int:
        """Seat p's (0-based) bonus from one of the seat_* settings: '0/1/2' (or commas); missing seats get 0."""
        return seat_list(getattr(self, key), self.num_players)[p]
    free_franchise: bool = False          # v6 test (Nov 29), with turn_only: the one franchise a turn is a free action,
                                          # taken any time in your turn (before, between or after the main action
                                          # and the other free actions); no end-of-turn franchise step

    # End of game: PLACEHOLDER, not decided in the design yet
    max_rounds: int = 20                  # game ends after this many full rounds...
    end_on_tier3_empty: bool = True       # ...or at the end of the round in which tier 3 runs out
    final_recall: bool = False            # everyone takes one last Recall (and can franchise) before scoring

    # Scoring
    money_per_point: int = 2              # leftover money scores 2:1
    goods_to_money: int = 1               # leftover goods become $1 each first

    @classmethod
    def preset(cls, name: str, **kw) -> 'GameConfig':
        return cls(**{**PRESETS[name], **kw})

    def with_overrides(self, **kw) -> 'GameConfig':
        return replace(self, **kw)

    @classmethod
    def from_strings(cls, pairs: list[str], **base) -> 'GameConfig':
        """Parse ['tie_can_buy=false', 'max_rounds=25'] from the command line."""
        types = {f.name: f.type for f in fields(cls)}
        kw = dict(base)
        for pair in pairs:
            k, v = pair.split('=', 1)
            if k not in types:
                raise SystemExit(f'unknown config key: {k}')
            t = types[k]
            if t in ('bool', bool):
                kw[k] = v.lower() in ('1', 'true', 'yes', 'y')
            elif t in ('int', int):
                kw[k] = int(v)
            elif t in ('float', float):
                kw[k] = float(v)
            else:
                kw[k] = v
        return cls(**kw)


def seat_list(text: str, n: int) -> list:
    """A seat setting -> one value per seat, padded with 0 to n seats.
    '0/1/2' (or '0,1,2'): the same for any player count. '3:0/1/2' or '2:0/1 3:0/1/2' (groups split by spaces
    or ';'): by player count; a count not listed gets 0 for every seat (v13, Dec 5)."""
    import re
    text = (text or '').strip()
    if ':' in text:
        groups = {}
        for g in re.split(r'[;\s]+', text):
            if g:
                k, _, v = g.partition(':')
                groups[int(k.rstrip('pP'))] = v
        text = groups.get(n, '')
        vals = [int(x) for x in re.split(r'[/,]+', text) if x]
    else:
        vals = [int(x) for x in re.split(r'[/,;\s]+', text) if x]
    if len(vals) > n:
        raise ValueError(f'seat setting {text!r} lists {len(vals)} seats for a {n}-player game')
    return vals + [0] * (n - len(vals))


# Named rule sets. 'candidate' = the best combination from the pacing experiments (Nov 2026).
PRESETS = {
    'default': {},
    'candidate': dict(max_rounds=22, end_on_tier3_empty=False, final_recall=True,
                      franchise_mode='turn_plus_recall', max_buys_per_action=0,
                      market_min=4, blind_max=5, goods_mix='r8g6'),
    # v3: after the overnight money sweep (money 4:1) plus the starting buildings
    'v3': dict(max_rounds=22, end_on_tier3_empty=False, final_recall=True,
               franchise_mode='turn_plus_recall', max_buys_per_action=0,
               market_min=4, blind_max=5, goods_mix='r8g6',
               money_per_point=4, starting_buildings=True),
    # v4: v3 without money scoring, plus the package from the Nov 7 discussion
    'v4': dict(max_rounds=22, end_on_tier3_empty=False, final_recall=True,
               franchise_mode='turn_plus_recall', max_buys_per_action=0,
               market_min=4, blind_max=6, goods_mix='r8g6', starting_buildings=True,
               money_per_point=1_000_000_000,
               start_tier2=2, end_abilities='franchised', franchise_points_mult=1.5,
               tier0_buyable=False, starter_franchise_points=3, starter_franchise_green=1,
               smallholding='buy'),
    # v5: v4 + drafted typed starting cards (replacing the starting buildings), refill choice,
    # card cleanups. (The MCTS position-estimate fix is in the agent, not a rule.)
    'v5': dict(max_rounds=22, end_on_tier3_empty=False, final_recall=True,
               franchise_mode='turn_plus_recall', max_buys_per_action=0,
               market_min=4, blind_max=6, goods_mix='r8g6',
               money_per_point=1_000_000_000,
               start_tier2=2, end_abilities='franchised', franchise_points_mult=1.5,
               tier0_buyable=False, smallholding='buy',
               starting_buildings=False, starter_draft=True, refill_choice=True, card_cleanup=True),
    # v5.1 baseline (control): v5 + 8 tokens, fixed market with slots by player count (no blind draws),
    # no final Recall, public White space, seeding 2 tier 1 + 2 tier 2 (seed one of each),
    # 12 starting cards in the v5 pair draft, card updates. The tested changes are switches on top:
    # refill_claim, starter_mode=deal3|swap, franchise_mode=turn_only, franchise_space.
    'v51': dict(max_rounds=22, end_on_tier3_empty=False, final_recall=False,
                franchise_mode='turn_plus_recall', max_buys_per_action=0,
                market_min=-1, blind_max=-1, goods_mix='r8g6', tokens_per_player=8,
                money_per_point=1_000_000_000,
                end_abilities='franchised', franchise_points_mult=1.5,
                tier0_buyable=False, smallholding='buy',
                starting_buildings=False, starter_draft=True, refill_choice=True, card_cleanup=True,
                white_space=True, setup_draw=2, setup_seed=1, tier2_setup='each_choose', tier2_draw=2,
                start_tier2=0, starter_set='v51', starter_mode='pairs', card_updates=True),
}
# v5.2 (the phase 2 rule set): v5.1 + deal 3 keep 2 starting cards, no buying in round 1,
# one free franchise per turn (none at Recall), claim on refill. Chamber of Commerce stays off.
PRESETS['v52'] = {**PRESETS['v51'], 'starter_mode': 'deal3', 'buy_from_round': 2,
                  'franchise_mode': 'turn_only', 'refill_claim': True}

# v5.3 (base for v6, decided Nov 12): v5.2 with one card per Buy action and no claim on refill.
# Identical to the v52_onebuy_noclaim run. own_before_only is the switch still under test.
PRESETS['v53'] = {**PRESETS['v52'], 'max_buys_per_action': 1, 'refill_claim': False,
                  'fran_returns_tokens': True, 'space_copies_scale': False,
                  'no_use_bought': True}   # added Nov 12 (decided after v53_base; a small change, about 1 use per player)   # added Nov 12: the intended rule, never implemented before

# v5.4 candidate (Nov 12): v5.3 + the reworked public spaces (Grain Cart $2 1 Red -> 1 Green, Wholesaler).
PRESETS['v54spaces'] = {**PRESETS['v53'], 'public_spaces': 'v54'}
# v5.4 (Nov 12, Josh's play setup): + free Recall (once per turn, any point, not a main action),
# Broker's Desk also places a free bid, and Recall abilities fire on market cards you have a token on.
PRESETS['v54'] = {**PRESETS['v54spaces'], 'recall_free': True, 'broker_bid': True, 'recall_market': True}
# v5.4d (Nov 14): v5.4 + caps on every conversion that goes down a tier (Fixer (1x), shop sales (4x)/(3x),
# Department Store's White (1x), Wholesaler sells up to 6). Closes the goods and money loops.
PRESETS['v54d'] = {**PRESETS['v54'], 'down_caps': 'v54d'}
# v5 final (Nov 15, the v5 milestone and the base for v6): v5.4d + the event deck as the round counter, the
# points space (Civic Fund) at base rates, and a hold limit of 20 goods. The rulebook in the Design Document
# describes exactly this preset.
PRESETS['v5final'] = {**PRESETS['v54d'], 'event_deck': 'x2', 'points_space': 'base', 'hold_limit': 20,
                      'tier2_removed_per_missing_player': 2}
# v6 (Nov 15): v5 final with the cards read from the Card Options sheet. Cards show the ★ they actually score
# (typed cards = v5 ★ x 1.5), so the multiplier is 1.0 and fractional points are allowed while testing.
# Hold limit 15 (Josh, Nov 15): a number, not a board shape; 12-20 tested with little effect on balance.
PRESETS['v6'] = {**PRESETS['v5final'], 'card_set': 'sheet', 'franchise_points_mult': 1.0,
                 'franchise_rounding': 'none', 'hold_limit': 15,
                 'no_use_bought': False,  # Nov 28: a card may be used the turn it's bought (v6f_usebought: no effect on scores)
                 'free_franchise': True,  # Nov 30: franchising is a free action, once a turn, any time in the turn
                 'start_track': 2, 'seed_track': False,  # Dec 4: seeding gives Actions only; everyone starts on 2 (same game)
                 'seat_money': '2:0/2 3:0/1/2',  # Dec 5 (Josh): 3 players start with $6 / $7 / $8 by seat;
                 'seat_track': '2:0/1', 'seat_points': '2:0/2'}  # 2 players: seat 2 starts $8, track 3, ★2 (Dec 5 v6 final)
# The Dec 5 v6 final, kept to replay the earlier runs (with VC_CARD_DATA=card_options_v6c13.json).
PRESETS['v6dec5'] = dict(PRESETS['v6'])
# v6 final (Dec 16, leap_s5b): placing on a market card no longer moves you up the track and everyone starts on 5
# (the Steady growth ↑1 events in the card file take its place). The rest of the new center is in the card file
# (card_options_v6c14.json): Civic Fund 1 White → ★5, Assayer's Yard 1 Green $10, White $20 at the Wholesaler and
# Department Store, Steady growth, and the card changes from the leap_s5 sweep.
PRESETS['v6'] = {**PRESETS['v6dec5'], 'place_track': 0, 'start_track': 5}
# v7 (Dec 17, test): the v6 final rules with 6 types (Agency and Mill spread over the others); the types come from the
# card file, so run it with VC_CARD_DATA=card_options_v7.json. franchise_points_mult scales every set's points.
PRESETS['v7types'] = {**PRESETS['v6'], 'franchise_points_mult': 0.8}   # Dec 17 test; types from card_options_v7.json; x0.8 picked Dec 17
# v7 (Dec 18, replaces the six-type test above): franchise Blocks with Admin wild, card file card_options_v7b.json
# (run it with VC_CARD_DATA=card_options_v7b.json). Blocks of up to 2 T1, 1 T2, 1 T3; '1,1,1' is the 3-card test.
PRESETS['v7b4'] = {**PRESETS['v6'], 'franchise_blocks': '2,1,1', 'wild_type': 'Admin'}
# v7 (Dec 19, c70): committed Blocks (franchise_commit: ordinary cards join a Block when franchised, Admins are placed
# at the end); card_options_v7b.json's Kept rows carry the tier 3 ★ x0.7. v7b4 is the Dec 18 b4 (free Blocks).
PRESETS['v7'] = {**PRESETS['v7b4'], 'franchise_commit': True}
