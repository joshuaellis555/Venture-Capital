# Venture Capital: Rules (v6 final)

A medium-heavy auction game for 2–4 players. Players court businesses through a slow, second-price auction on one shared bid track, run small engines from the businesses they win, and franchise them for set-scoring points.

v6 final was adopted on Dec 5, 2026, for human playtesting, and updated on Dec 16, 2026 (a new economic center after the first playtest: placing no longer moves you up the track, everyone starts on space 5, Steady growth events, White worth more at the Civic Fund, Wholesaler and Department Store, and a card pass). It is the rule set of the engine preset `v6` with the card set `card_options_v6c14.json`, balanced with bot games (the Dec 16 changes at 4 players with the strong bots). Every card is listed in CARDS.md. If this text and the engine disagree, the engine is what was tested.

## Components and card anatomy

| Component | Count |
| --- | --- |
| Business cards | 48: 8 types × 6 (3 tier 1, 2 tier 2, 1 tier 3) |
| Starting cards | 12: 8 typed (one per type) and 4 untyped |
| Public spaces | 10 cards: Broker's Desk ×2, Back Room Deal ×2, Smallholding, Grain Cart, Assayer's Yard, Wholesaler, Civic Fund, Antitrust Court |
| Event cards | 22: 10 events and 12 Steady growth |
| Per player | 8 bid tokens, a marker on the shared bid track (0–40), a warehouse for up to 15 goods |
| Supply | Money, Red, Green and White goods, ★ points |

Types: Farm, Mill, Refinery, Bank, Brokerage, Shop, Gallery, Agency. Public spaces have no type and are never bought.

| Card field | Meaning |
| --- | --- |
| Tier | 1–3 for business cards; starting cards and public spaces have none |
| Type | One of the 8 types; untyped cards score flat |
| Cost | Printed price in money |
| ★ Points | Franchise points, scored in sets by type |
| Franchise cost | Goods paid to franchise the card |
| Abilities | A Action, R Recall, S Static, E End of game |

Ability notation:

- A\[…\] fires when you place a token on the card or use it as its owner. R\[…\] fires when you Recall with a token on the card. S\[…\] is always on while the card is in your tableau (owned, not franchised; never from the market). E\[…\] scores at the end, on franchised cards only.
- X → Y is a repeatable conversion: pay X, get Y, as many times as you choose and can pay. (1x), (2x), (4x) cap the number of times per use.
- ★ points, ↑ bid track, $ money. Goods come first, then money, track and points: 1 Red $1, not $1 1 Red.
- A card's abilities resolve top to bottom. Gains are automatic; every other ability can be skipped.

Card text: CARDS.md lists every card in the final set.

## Setup

1. Shuffle the tier 1, tier 2 and tier 3 decks separately. Below 4 players, remove 2 tier 1 cards and 2 tier 2 cards face down per missing player.
2. Put the 10 public space cards in the market.
3. Shuffle the event deck face down.
4. Each player takes $6, 2 Red, 2 Green and 8 tokens, and puts their marker on space 5 of the bid track. Then add the seat bonuses below.
5. Starting cards: shuffle the 12 and deal 3 to each player. Each keeps 2 and discards 1 face down. Discards and undealt cards are out of the game, unseen.
6. Each player draws 2 tier 1 cards, keeps 1 and discards the other face down, out of the game. Each player draws 2 tier 2 cards, keeps 1 and shuffles the other back into the tier 2 deck.
7. Seeding: each player puts both kept cards into the market with one of their tokens on each (6 tokens left). Seeding doesn't move your marker.
8. In seat order, each player may take the Actions of their two seeded cards, tier 1 first.
9. Round 1 begins with the first event.

Seat bonuses make up for moving later. Seat 1 is the start player.

| Players | Seat 1 | Seat 2 | Seat 3 | Seat 4 |
| --- | --- | --- | --- | --- |
| 2 | — | +$2, +1 track (space 6), ★2 |  |  |
| 3 | — | +$1 | +$2 |  |
| 4 | — | — | — | — |

## Rounds and events

The game lasts 22 rounds, one per event card. At the start of each round, before the first turn, the start player flips the top event card. It applies to every player.

| Event | Copies | Effect |
| --- | --- | --- |
| Harvest | 2 | Each player gets 1 Red |
| Good season | 2 | Each player gets 1 Green |
| Dividend | 2 | Each player gains $3 |
| Market dip | 4 | Each player moves down 2 on the track (not below 0) |
| Steady growth | 12 | Each player moves up 1 on the track |

The game ends after the round in which the last event card was flipped.

## Turn structure

Turns go clockwise from the start player. On your turn you take one main action. You may also take each of these free actions once, at any point in your turn (before or after the main action, in any order):

- Use an owned card: put a token from your supply on a card you own that has none of your tokens, and take its Action. You don't move up the track. You may use a card the turn you buy it. Placing a token on an owned card that has only a Recall ability marks it to fire at your next Recall.
- Recall (see below).
- Franchise one card you own (see Franchising).

Main actions:

| Action | What happens |
| --- | --- |
| Place | Put a token from your supply on a market card or public space that has none of your tokens, and take the card's Action. Placing doesn't move you up the track (Dec 16). |
| Buy | From round 2: buy one business card in the market that you're winning (see Auction rules). |
| Pass | Only when you can neither Place nor Buy. |

At the end of your turn, if you hold more than 15 goods (Red, Green and White together), discard down to 15. You choose which.

Recall: all your tokens come back to your supply, and you gain $1 for each. Then your track turns into money, $1 per space, and your marker goes to 0 (Stock Exchange lets you keep up to 3). Then the Recall abilities fire, in the order you choose, on every card that had your token: your owned cards and the market cards you were bidding on.

Out of tokens: with no tokens in supply you can't Place or use an owned card. You can still Buy, Recall and franchise.

## Auction rules

A card costs its printed price plus the highest rival track on it. You can buy it only while your track is at least as high as every rival token on it.

- Each player has one track position, and it is their bid on every card that has their token.
- Winning: you have a token on the card and no rival with a token on it is higher on the track. Tied players can buy. Floor Exchange (S: you win track ties) breaks ties: a tied rival who owns it blocks you, unless you own it too.
- Price: the printed cost plus the highest track among rivals with a token on the card. A lone bidder pays the printed cost.
- Paying: any mix of tokens, track and money. Each token is worth $1; your token on the bought card counts automatically, and you may take your tokens off any other cards to pay. Each track space is worth $1 (you move down). Tokens used to pay go back to your supply.
- Every other token on the bought card goes back to its owner, with no payout.
- The card goes into your tableau.
- Refill: after a Buy, if the market has fewer business cards than the number of players + 2, you choose a tier deck and refill one card from it. Talent Agency and Scout can change or add to this.
- Public spaces can be placed on but never bought.
- The track tops out at 40.

Antitrust Court (public space): A\[$10 → Buy a market card that has your token, even if you aren't the winning bid, using the usual payment rules (1x)\]. S\[Your token here can't be returned, moved or used to pay; it returns only when you Recall.\] It can't be used in round 1.

## Franchising

- Once per turn, at any point in it, you may franchise one card you own: pay its franchise cost in goods. The card leaves your tableau and goes face up to your franchised pile.
- A franchised card keeps only its ★ and its End abilities, which now count. It loses every other ability. Your tokens on it come back to your supply.
- Typed starting cards count toward their type's set. Untyped starting cards score their ★ flat.
- Head Office S\[whenever you franchise another card, ↑2\].

## Economy

- Money is fuel, not score: it buys cards, track and goods. Franchising needs goods, and Green is the main bottleneck.
- Money comes from Recall ($1 per token and per track space), card abilities and events.
- Goods have tiers: money → Red → Green → White → ★ (the track sits with money, since unspent track turns into $1 each at Recall). Design rule: every conversion that goes down a tier has a per-use cap, and money → track costs at least $1 per step, so no loop of conversions can grow without limit.
- Warehouse: at most 15 goods at the end of your turn.

Public spaces:

| Space | Copies | Action |
| --- | --- | --- |
| Broker's Desk | 2 | $2 → ↑1, then you may place a token on a market card that has none of yours (no Action, no ↑) |
| Back Room Deal | 2 | $3 → ↑2 (1x) |
| Smallholding | 1 | $2 → 1 Red |
| Grain Cart | 1 | 1 Red $2 → 1 Green |
| Assayer's Yard | 1 | 1 Green $10 → 1 White |
| Wholesaler | 1 | Sell all your goods of one kind (6 at most): Red $2, Green $4, White $20 each |
| Civic Fund | 1 | $10 → ★2, 6 Red → ★2, 3 Green → ★2, 1 White → ★5 |
| Antitrust Court | 1 | $10 → Buy a market card that has your token, even if you aren't winning it (1x); see Auction rules |

## Scoring and end of game

The game ends after round 22, when the event deck is empty. Score:

- Franchise sets: for each type, (cards franchised) × (sum of their ★). Example: three Farms worth 1, 1 and 2 score 3 × 4 = 12. Every ★ on the cards is a whole number, and there is no multiplier.
- Franchised untyped starting cards: their ★ flat (Charter ★5, Head Office ★3, Guild Hall ★1, Showroom ★0).
- ★ gained during play: abilities, the Civic Fund, Showroom's bonus, and the starting ★ from the seat bonus.
- End abilities on franchised cards: Agri Combine ★1 per 2 Red you hold; Central Bank ★1 per $4 you hold; Holding Company ★2 per franchised type; Guild Hall ★2 per franchised type (max ★8); Head Office ★1 per card in your largest franchised type.
- Money and goods score nothing, except through End abilities.
- Ties stand: tied players share the win.

## v6 final as engine settings

Preset `v6` in `auction_engine/config.py`; the final card set is the engine's default card file (Python engine, and Rust engine version 16). Every row is also a `--set key=value` switch for `play` and `overnight`. Balance bots: normal `mcts:3000:2:own:ferg`, strong `mcts:6000:2:own:ferg`.

| Setting | v6 final | Meaning |
| --- | --- | --- |
| card\_set | sheet | Cards, public spaces and events from the card file (c14, Dec 16) |
| tokens\_per\_player | 8 | Bid tokens each |
| start\_money, start\_red, start\_green | 6, 2, 2 | Starting resources |
| start\_track, seed\_track | 5, no | Everyone starts on space 5 (Dec 16; was 2); seeding gives Actions only (Dec 4) |
| place\_track | 0 | Placing doesn't move you up the track (Dec 16; was 1) |
| seat\_money | 2:0/2 3:0/1/2 | Extra starting $ by player count and seat (Dec 5) |
| seat\_track, seat\_points | 2:0/1, 2:0/2 | 2 players: seat 2 starts one space higher with ★2 (Dec 5) |
| starter\_set, starter\_mode | v51, deal3 | 12 starting cards; deal 3, keep 2 |
| setup\_draw, setup\_seed | 2, 1 | Draw 2 tier 1, seed 1 |
| tier2\_setup, tier2\_draw | each\_choose, 2 | Draw 2 tier 2, seed 1 |
| tier1/tier2\_removed\_per\_missing\_player | 2, 2 | Face-down removals below 4 players |
| market\_min | −1 (players + 2) | Refill while below this many business cards |
| blind\_max | −1 | No blind draws |
| refill\_choice, refill\_claim | yes, no | The buyer picks the refill tier; no claim on it |
| buy\_from\_round | 2 | No buying in round 1 |
| max\_buys\_per\_action | 1 | One card per Buy action |
| no\_use\_bought | no | A card can be used the turn it's bought (Nov 28) |
| free\_franchise | yes | One franchise a turn, any time in the turn (Nov 30) |
| fran\_returns\_tokens | yes | Franchising returns your tokens on the card |
| recall\_free | yes | Recall once per turn, not a main action |
| recall\_market | yes | Recall abilities fire on market cards you have a token on |
| broker\_bid | yes | Broker's Desk also places a free bid |
| public\_spaces, white\_space | v54, yes | Grain Cart, Wholesaler, Assayer's Yard |
| down\_caps | v54d | The downward caps |
| event\_deck | x2 | Event cards from the card file, padded with Quiet rounds to 22 (the c14 deck is already 22) |
| hold\_limit | 15 | Discard down to 15 goods at the end of your turn (Nov 15) |
| max\_rounds | 22 | Matches the event deck |
| franchise\_points\_mult, franchise\_rounding | 1.0, none | No multiplier; every ★ is a whole number |
| end\_abilities | franchised | End abilities count on franchised cards only |
| money\_per\_point | none | Money doesn't score |
| tie\_can\_buy | yes | Tied bidders can buy |
| track\_max | 40 | Top of the track |

## Status

- Balance comes from bot self-play; human playtesting is the next step. The Tabletop Simulator module (see README.md) is the playtest table.
- The Dec 16 changes were balanced at 4 players with the strong bots; 2 and 3 players and their seat bonuses are from Dec 5 and still need a check on the new center.
- Seat bonuses were tuned with bots. At 2 players seat 1 wins about 50% with the bonus (58% without); at 3 players every seat is within 1.5 points of the others. Watch whether people feel the same gap.
- The 15-goods warehouse is a number; its physical layout comes later.
