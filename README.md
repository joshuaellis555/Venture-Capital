# Venture Capital v6 final

Venture Capital is a medium-heavy auction game for 2–4 players. Players court businesses through a slow, second-price auction on one shared bid track, run small engines from the businesses they win, and franchise them for set-scoring points.

This package is the finished v6 rule set (Dec 5, 2026) with everything needed to play and test it:

- **RULES.md**: the full rules. **CARDS.md**: every card in the final set.
- A text version of the game to play in a terminal against search bots (or hot seat with friends).
- A Tabletop Simulator module, built from the card data, for playing with people.
- The rules engine in Python and Rust, the search bots used to balance the game, and a test suite.

## About this repository

This repository holds the game's source of record, starting from the v6 final package. Where the design stands:

- **v5** froze the core rules as a milestone (Nov 2026).
- **v6** tuned settings and card numbers, added the Rust engine, and was adopted as final on Dec 5, 2026. After the first human playtest it was updated on Dec 16, 2026 to a new economic center (leap_s5b: no ↑1 for placing, start on track 5, Steady growth events, White worth more, and a card pass). The final card set is `auction_engine/data/card_options_v6c14.json`; the Dec 5 version is preset `v6dec5` with `card_options_v6c13.json`.
- **Next, if picked up:** an AlphaZero-style (or better-suited) AI for a final balance pass, and human playtesting.

The design document and decision log are kept outside this repository; RULES.md is the v6 final rules section from it. The experiment history (old batch files, logs and results) stays in the local working folder and is not included here.

## Quick start (Windows)

| To | Run | Needs |
| --- | --- | --- |
| Play against the bots in a terminal | `play_v6_final.bat` | Python |
| Play v7 final against the tune's bots in a terminal | `play_v7_final.bat` | Python |
| Test public spaces with Recall abilities (v7 final vs four Recall spaces) | `run_exp_spacerecall.bat` | Rust |
| Version sweep round 4: alternates judged by balance + closeness + strategy balance | `run_exp_v7sweep4.bat`, `report_v7sweep4.bat` | Rust |
| Build the Tabletop Simulator module | `build_tts.bat` | Python, Pillow, Tabletop Simulator |
| Update the cards in a TTS save you've customized | `update_tts.bat` | Python, Pillow |
| Keep your uploaded TTS images and layout for later builds | `adopt_tts.bat` | Python, Pillow |
| Build the Rust engine and check it against Python | `build_rust.bat` | Python, Rust |
| Run the test suite | `run_tests.bat` | Python, pytest, Pillow, lupa (Rust for the Rust tests) |
| Let the bots play each other and summarize by seat | `run_bot_games.bat` | Python, Rust |

Double-click a batch file, or run it from a command prompt opened in this folder. Each file's first lines explain its options.

## Setup

1. **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). During install, tick "Add python.exe to PATH". Anaconda or Miniconda works too.
2. Open a new command prompt and install the helper libraries:

   ```
   pip install pytest pillow lupa
   ```

   The game and bots themselves need nothing beyond Python. Pillow draws the Tabletop Simulator images; pytest runs the tests, and lupa lets them run the module's Lua setup script.
3. **Rust** (optional) from [rustup.rs](https://rustup.rs), only for `build_rust.bat`, `run_bot_games.bat` and the Rust tests. Open a new command prompt after installing it, then run `build_rust.bat` once.
4. **Tabletop Simulator** (optional) on Steam, for the module.

If you use a conda environment, set its name once and every batch file activates it, for example `setx VC_CONDA_ENV myenv`, then open a new prompt.

## Playing in the terminal

`play_v6_final.bat` starts a 4-player game: you are P0 and three bots take the other seats. The screen shows what happened since your last decision, the board, and a numbered list of your options; type a number and press Enter.

```
play_v6_final.bat --seed 42                                                    replay the deal with seed 42
play_v6_final.bat --players 2                                                  you and one bot
play_v6_final.bat --players 3                                                  you and two bots
play_v6_final.bat --agents human,human,mcts:1000:2:own:ferg,mcts:1000:2:own:ferg          hot seat for two people
play_v6_final.bat --agents human,mcts:3000:2:own:ferg,mcts:3000:2:own:ferg,mcts:3000:2:own:ferg   stronger bots
```

Every game with a person in it is saved to `played_games\`: a transcript as you play, and the full decision log and scores at the end.

**Bot strength.** A bot is written `mcts:STEPS:HORIZON:REUSE:FLAGS`. The play batch uses `mcts:1000:2:own:ferg`, about a second per move. The balance runs used `mcts:3000:2:own:ferg` (normal) and `mcts:6000:2:own:ferg` (strong, several seconds per move). Weaker opponents: `greedy` or `random`. The flags are f (judges which cards it can still afford to franchise), e (plays the last rounds out), r (builds Recall engines) and g (keeps playing for second place when it can't win).

## Tabletop Simulator

`build_tts.bat` draws every card, the player mats and the tokens from the final card set. It writes the module into your Tabletop Simulator Saves folder as "Venture Capital v6".

1. In Tabletop Simulator: Create > Singleplayer > Games > Save & Load > "Venture Capital v6".
2. Press **Set up 2/3/4 players** (top right). It seats everyone, shuffles, removes cards for missing players, deals each hand, and sets everyone's money, goods, track marker and seat bonuses.
3. Finish setup and play by hand, following RULES.md. Money and ★ are counters on each player mat (left click +1, right click −1). Hover over a card for its full text.

New images are linked as files on your computer, so only you can see them at first. To play online: load the save, Modding > Cloud Manager > Upload all loaded files, save over it, then run `adopt_tts.bat`. Later builds then reuse the uploaded images and your layout.

If you already have a "Venture Capital v6" save you've arranged yourself, `build_tts.bat` stops rather than replace it. Use `update_tts.bat` to redraw only the cards that changed, or `build_tts.bat --replace` for a fresh build (the old save is backed up).

### v7 module

`build_tts_v7.bat` (Dec 19) builds a separate "Venture Capital v7" save from `auction_engine/tts_v7/` (the v6 module in `auction_engine/tts/` is untouched). It plays v7 (c70): committed franchise Blocks of up to 2 tier I, 1 tier II, 1 tier III cards of one type, Admins wild, tier 3 ★ x0.7, with the card file's Kept rows (v7 final since Dec 20; `V7_PICKS` in `tts_v7/build.py` is now empty) and Josh's printed names (`tts_v7/names.py`). The board is Josh's with its quick reference brought up to v7; the franchise tile beside each mat shows the Block shape. The layout (`tts_v7/layout_v7.json`, made by `python -m auction_engine.tts_v7.layout` from the v6 table) centres the board's snap points and adds 4 token snap points under every market card and public space and 8 on each mat. With 2 players each player has 7 bid tokens and the second seat starts with $7 (no ★, no track step). After uploading the images and saving, run `adopt_tts_v7.bat`. `build_tts_v7_tune.bat [RUN_DIR]` (Dec 20) rebuilds it from a balance tune's latest batch (`results\v7tune_4p\tune.json` by default): every card at its tuned cost and ★, and the tune's 4-player seat money in the setup. The build also takes `--picks "Card=Letter,..."` and `--adjust "Card=cost+1 pts-1,..."`. `update_tts_v7.bat` (Dec 20) is the v7 counterpart of `update_tts.bat`: it changes only the cards whose text differs in your existing v7 save (one patch image per deck with an `update_link_...` placeholder to replace after uploading), keeping the layout and every other image; it takes the same `--tune`, `--picks` and `--adjust`.

### Playing the new v7 (Dec 26)

The text game, the v7 TTS module and the print sheets all read `card_options_v7b.json`'s Kept rows, which are the new v7 of Dec 26, so they always show the same cards.

- `play_v7_final.bat`: you against three `mcts:6000:2:own:fergk` bots in the terminal, with the same options as the v6 batch (`--seed`, `--players`, `--agents`). The text game uses the card file's names (Floor Exchange, Fence, Talent Admin).
- `update_tts_v7.bat`: redraws only the cards that changed in your existing "Venture Capital v7" save. From the Dec 20 v7 that is 25 cards plus the public spaces (all of them are redrawn together). It also adds rule 6 to the rules note: at your Recall, every card and public space with your token fires its Recall. Space faces now show their Recall (they showed only the Action and Static before).
- Printed names (Dec 26, Josh): the TTS module and the print sheets use the names in `auction_engine/tts_v7/names.py` (Administration, Factory, Atelier and Outlet types; Incorporate for Franchise and Inc. for End; Investments Track and stake tokens; Curator for Fence, Savings Bank for Strongbox, Craft Brewery for Brewery, Boutique for Assayer's Yard, Local Manufacturer for Grain Cart, Good Harvest / New model / Dividends, and so on). The board is Josh's Dec 26 board (`tts_v7/board_josh.png`, ten space slots), with the track name and the Incorporate lines drawn over it. The card file, the engines, the text game and every experiment keep the old names, so results stay comparable. The sheet uses the printed names, with "(file name: ...)" in its Used in v7 column where they differ. `update_tts_v7.bat` renames the cards in an existing save (the renamed spaces keep their places on the table); the board, mats and Corporation tiles (Dec 26: Block became Corporation; tier badges are a circle for S and I, a square for II, a hexagon for III) get the new wording only from a fresh `build_tts_v7.bat --replace`.
- `print_cards_v7.bat` (`python -m auction_engine.tts_v7.printsheets`): print sheets for all 95 cards (51 business cards, 12 starting cards, 10 public spaces counting both copies of Back Room Deal and Broker's Desk, and the 22-card event deck). They come 9 to a page at 2.5 x 3.5 in on 13 letter pages (`--paper a4` for A4), with cut marks. The faces are the TTS faces with square corners. It writes `print_v7\Venture Capital v7 cards.pdf` (faces), `... (duplex).pdf` (each page followed by its backs, for double-sided printing flipped on the long edge), `card list.txt`, and `print_v7\cards\`: one PNG of each unique card (76) in a folder per deck, plus the six backs. Print at 100%.

## Running the tests

`run_tests.bat` runs the whole suite of 214 tests (about 5 to 10 minutes): rules, determinism, the Tabletop Simulator tools and setup script, and (after `build_rust.bat`) move-by-move agreement between the Rust and Python engines. Without the Rust engine those tests are skipped, and without lupa the Tabletop Simulator tests are.

## Bots against bots

`run_bot_games.bat` plays games with search bots in every seat on the Rust engine and prints a summary by seat.

```
run_bot_games.bat                  4 players, 200 games, normal bots
run_bot_games.bat 2 1000           2 players, 1,000 games
run_bot_games.bat 3 500 strong     3 players, 500 games, strong bots
```

Results go to `results\v6_<players>p_<games>_<bots>\`: `games.jsonl` (every game, saved as it finishes), `summary.json`, `cards.csv`, `meta.json` and `seats.txt`. A stopped run picks up where it left off when started again with the same arguments.

`run_exp_up1.bat` (Dec 15 experiment) plays v6 final against four versions without the ↑1 on Place: `no_up1` drops it, `turn_up1` gives every player ↑1 at the start of each of their turns, `event_up1` turns the Quiet rounds into ↑1 events (Market rally), and `event_all` adds ↑1 to every event card. All five play the same seeds, and the side-by-side and paired report goes to `results\up1_<players>p_<games>\report.txt`. It needs engine version 16, so run `build_rust.bat` first.

```
run_exp_up1.bat                    4 players, 300 games per rule set
run_exp_up1.bat all 200            2, 3 and 4 players, 200 games per rule set each
```

`run_exp_dec15.bat` (Dec 15 experiments) tests three changes one at a time against v6 final, each with a sweep of versions: Civic Fund's White rate (★3 to ★6), taking Surplus sale and Processing deal out of the event deck, and the Business Registry in place of the Antitrust Court. It reads `card_options_v6c13_dec15.json` (the final cards plus the test rows) and writes `results\dec15_<players>p_<games>\report_<group>.txt`.

```
run_exp_dec15.bat                  4 players, 300 games per run, all three groups
run_exp_dec15.bat 4 300 registry   only the base and the Business Registry runs
```

`run_exp_leap.bat` (Dec 15) tests a new center for the economy against v6 final with the strong bots (`mcts:6000`): Civic Fund 1 White → ★5, Assayer's Yard 1 Green $10 → 1 White, White sells for $20 at the Wholesaler and the Department Store. It runs three versions: base, leap_s5 (the leap plus Steady growth s5: no ↑1 on Place, 12 Steady growth events, start track 5) and the leap alone, and writes `results\leap_<players>p_<games>\report.txt` and `cardcompare.txt`.

```
run_exp_leap.bat          4 players, 1000 games per run
run_exp_leap.bat 4 600    4 players, 600 games per run
```

`run_exp_leap_sweep.bat` (Dec 16) is a card sweep on the leap_s5 center: each game turns on 8 of 16 cost and ★ changes for the cards that were too strong or too weak in leap_s5. `python -m auction_engine.sweepreport RUN_DIR` compares each changed card in the games with the change on against the games with it off (saved as `sweepreport.txt`).

`run_exp_leap_b.bat` (Dec 16) plays leap_s5b, the leap_s5 center plus the card changes picked from that sweep (Refinery goes to $9), on the same seeds as leap_s5, then a sweep on top of it where each game turns on one of Kiln (★3, or $6) and Middleman ★4. A concept can list several options in `--changes` (`Kiln=G|H`), and sweepreport gives each option its own line.

`run_verify_v6.bat` (Dec 16) checks the new v6 final with the engine's defaults and no settings: 1000 games at 4 players from seed 1000 (seeds 0 to 999 are the leap_s5b games already played, which the new defaults replay exactly), or `run_verify_v6.bat all` for 4, 3 and 2 players. `--first-seed N` makes any run play seeds N to N+games−1.

`run_exp_v7.bat` (Dec 17) tests v7: six types instead of eight (`card_options_v7.json`, preset `v7types`, was `v7`). Agency and Mill are gone: Cannery and Textile Mill become Farms; Gristmill, Brewery and Mill Trust Refineries; Fixer and Bakery Shops; Middleman and Talent Agency Banks; Scout and Consultancy Brokerages; Holding Company a Gallery; Hand Mill and Errand Office untyped starting cards. It runs v7 at several franchise point scales (`franchise_points_mult`: 1.0, 0.65, 0.8, 0.5, 0.35 by default) and reports them against the v6 final (leap_s5b). `python -m auction_engine.mixreport RUN_DIR ...` shows each run's franchise and in-game points and the win rate of players by their own franchise share. Preset `v7types` has `franchise_points_mult` 0.8 (Dec 17). The Dec 18 v7 (Blocks) took the name `v7`.

`run_exp_dropout.bat` (Dec 17) is a leave-out sweep on the v6 final: every game leaves 4 random business and starting cards out (tuning `OUT`; at most one starting card, which deals a random seat 2 starting cards instead of 3), and the rest of each left-out card's type get their ★ scaled so the type keeps its franchise value (`drop_weights`: each typed card's ★ × franchise rate in the baseline games). `overnight --drop N --drop-base DIRS` runs any such sweep; `python -m auction_engine.dropreport RUN_DIR` fits every card at once and shows what its absence does to last/winner, the gap, the average and winner's scores, the score spread and the franchise share, and which other cards' owners gain or lose. Needs Rust engine 17.

`run_exp_v7blocks.bat` (Dec 18) tests v7 (preset `v7`, card file `card_options_v7b.json`): Agency is renamed Admin (decks of 4 T1 / 3 T2 / 2 T3, lower ★, new Fence, Lobbying Firm and Shadow Broker, whose static makes the Antitrust Court cost $0), and franchised cards score in Blocks (`franchise_blocks`: slot caps T1,T2,T3; `2,1,1` = up to 2 T1 + 1 T2 + 1 T3, `1,1,1` = one of each; a single number such as `4` caps a Block's size with no tier limits). Each Block holds one type and scores count × ★ sum; a typed starting card fills a T1 slot; cards of `wild_type` (Admin) can join a Block of any one other type or make their own, with no limit. The score at any moment is the best arrangement (`auction_engine/blocks.py`, the same search in `rust_engine/src/blocks.rs`), and the bots plan with it. Admin still counts as its own type for "per franchised type". The battery plays s4 (`4`), s3 (`3`), b4 (`2,1,1`), b3 (`1,1,1`) and sets (the v7 cards with v6 franchising), 1000 games each with 6000-iteration bots on the v6 final's seeds; `python -m auction_engine.closereport RUN_DIR ...` compares how close the finishes are (gap, last/winner, leader after rounds 8/15/18, win rate by buys, points-heavy players, Admins). `report_v7blocks.bat` reads it mid-run. Needs Rust engine 18.

`run_exp_v7t3.bat` (Dec 18) replays b4 with committed Blocks (`franchise_commit`; Rust engine 19): an ordinary card joins a Block when it is franchised and stays there, in the Block of its type with a free slot where it adds the most (in practice the largest that can hold it), or starts a new one; only Admins are placed at the end, wherever they score best (`blocks.commit_blocks`, `blocks.place_admins`). It plays T3 ★ × 1 (`c100`), × 0.85 (`c85`) and × 0.7 (`c70`), rounded half up, through `card_adjust` (Trading Company 11 / 9, Stock Exchange 9 / 8, Mill Trust 9 / 7, Agri Combine and Smelting Trust 8 / 6, Central Bank and Museum 6 / 5, Shadow Broker 4 / 4, Holding Company 3 / 3); `t85` and `t70` are the same scales with free Blocks. 1000 games each on the same seeds as b4 (the free-Block × 1 base); reports go to `results\v7t3_4p_1000\`.

v7 is now c70 (Dec 19): preset `v7` = committed b4 Blocks, and `card_options_v7b.json`'s Kept rows carry the tier 3 ★ × 0.7 (Trading Company L ★9, Stock Exchange E ★8, Mill Trust E ★7, Agri Combine G ★6, Smelting Trust I ★6, Central Bank E ★5, Museum H ★5, Shadow Broker B ★4, Holding Company H ★3; it plays the same games as the c70 run). Preset `v7b4` is the Dec 18 b4 with free Blocks; the Dec 18 batteries now name the old T3 rows themselves, so they still replay their own games. `run_exp_v7court.bat` plays v7 with Antitrust Court E ($5 instead of $10, a Test row), 1000 games on c70's seeds, into `results\v7court_4p_1000\`.

`run_exp_v7sweep.bat` (Dec 19) is an annealing card sweep on v7 (`overnight --changes ... --n 4 --anneal 1000,220`, `auction_engine/anneal.py`). Each of the 14 listed cards (the rows marked open for testing in the v7 cards sheet) has a current best version, at first its v7 version. Every game plays each card at its current best except 4 random cards, which play a random version other than their best. After the 1000-game warmup, before each batch of 220 games, each card's best is re-chosen from all earlier games: the version whose buyer (or starter owner) win rate is closest to the average, with at least 40 buys, and only if it beats the current best by more than its own standard error. Choices use only lower seeds, so a stopped run resumes identically. Each player also keeps a random 2 of their 3 dealt starting cards 1 time in 4 (`random_starters=0.25`, Rust engine 20; recorded as `random_keeps`). 4000 games by default, into `results\v7anneal_4p_4000\`. `anneal.txt` (`python -m auction_engine.annealreport RUN_DIR [PHASE_GAMES]`) lists the choices, each version's win rate / points, and how every card's win rate, the balance and the closeness moved phase by phase (also `annealtrack.csv`); `randstart.txt` shows each starting card's win rate when kept vs given up by a random keeper. `report_v7sweep.bat` writes the reports mid-run.

`run_exp_v7sweep2.bat` (Dec 19 evening) is round 2: 25 cards (Josh's new sheet rows plus Claude's cost/★ rows; round 1's clear losers dropped), 6 off-best cards per game, and a looser rule: `--anneal 0,220,0.25,30` = no warmup, batches of 220, a version takes over when closer to the average by more than 0.25 of its SE, with 30+ buys or keeps (round 1 is `1000,220` = 1 SE and 40). With the 4-number form the off-best version is drawn by weight 1 / (its count + 50), so new versions catch up. `--anneal-prior results\v7anneal_4p_4000` counts round 1's games (all below its first missing seed when round 2 starts, stored in meta.json) in every choice; a card round 1 didn't sweep counts there as its default, and `--anneal-prior-skip "Trading Company=N|O"` leaves out versions whose text changed since. `anneal.txt` shows round 1 as the phase "prior". Into `results\v7anneal2_4p_4000\`; `report_v7sweep2.bat` writes the reports mid-run.

`run_exp_v7sweep3.bat` (Dec 20) is round 3: 31 cards (round 2's plus Josh's Clearing House E/F and Claude's Clearing House G/H, Museum K, Gallery F, Cannery G, Teller Window B, Stock Exchange G, Trust Company H, Refinery G/I), 7 off-best cards per game, and decayed stats: `--anneal 0,220,0.25,30,1500` weights each game by 0.5 ^ (games played after it / 1500), so a card's numbers follow how it does now that the other cards have moved. Win rates and pars are weighted means; the SE, the 30+ rule and the weighted draws use the effective number of games, (sum of weights)² / sum of squares. Nothing is dropped, so an overshot version can come back. `--anneal-prior results\v7anneal_4p_4000,results\v7anneal2_4p_4000` puts round 1 then round 2 before this run's games, and `--anneal-prior-skip "1:Trading Company=N|O, 2:Clearing House=F"` names each run's changed versions (an `N:` prefix = that prior run only). 10,000 games by default (about 23 hours), meant to be stopped with Ctrl+C; `report_v7sweep3.bat` writes the reports, and `anneal.txt`'s NOW section shows the decayed numbers the run steers by. Stock Exchange's "keep up to N track at Recall" can now be a Static (Dec 20, Josh; Rust engine 21, rebuild with `build_rust.bat`): it works at every Recall, token or not. Round 3 starts Stock Exchange at H (Static keep 5, ★8) via `--set "card_tunings=Stock Exchange=H"`, sweeps G/I/J/K, and leaves the earlier rounds' Stock Exchange games (Recall version) out.

`run_exp_v7tune.bat` (Dec 20) is the long balance-and-closeness tune (`overnight --tune`, `auction_engine/tune.py`, Rust engine 22; 23 since the Block-aware playouts). Starting from v7 final, every game nudges each of the 51 business cards' cost and ★ and the 12 starting cards' ★ by a random -1/0/+1 around the card's center, and seats 2-4's starting money the same way. The random nudges give, per tier, the change in win rate per ★ and per $1, and per card the change in last / winner per step (shrunk toward 0 by its noise). Every 500 games each card with 100+ effective buys may move its center one step if that lowers |distance from par| / typical distance - 0.5 x closeness gain / typical gain by more than 0.25; within 1.5 points of par a move may not leave that band; a card that moved sits out 2 batches; centers stay within ±2 ★ and ±$2 of the printed card. Old games' weight halves every 5000 games. Strategy balance (Dec 21, Josh): players scoring 40%+ of their points outside franchising (Recall + End points) should win as often as the rest; each card's effect on that gap per step is measured like closeness, and J also subtracts style (0.5) x how far the step brings the gap toward 0 / the typical effect (`style`, `style_cut` in `--tune`; tune.txt shows heavy/rest win % by phase and each card's style/★). Effect levers (Dec 21, Josh; Rust engine 24): cards whose conversions make ★ also get a random ±1 on the ★ each conversion makes (`rpts`, moved like ★, with one pooled win-rate slope), and the five baseline public spaces one lever each (Civic Fund ★ per White `ptsW`, Wholesaler $ per White `sellW` in $2 steps, the $ price `in$` of Smallholding, Grain Cart and Assayer's Yard), moved only for closeness and strategy balance (`levers`, `lim_lever` in `--tune`). `card_adjust` reads the same words (`Gallery=rpts+1, Civic Fund=ptsW-1`), and the TTS build writes them into the card text. It is meant to run for about a week and be stopped with Ctrl+C; `report_v7tune.bat` writes `tune.txt` (closeness and balance by phase, slopes, each card's center and numbers, seats, and the card list as `card_adjust` text and sheet changes) and `tunecards.csv`. `run_exp_botcheck.bat` first checks whether deeper bots (mcts 18000 iterations, 2- or 3-round rollouts) beat the 6000-iteration bots at mixed tables (`botcheck.py`); set ITERS and HORIZON in run_exp_v7tune.bat from it. `config.card_adjust` entries now also apply to starting cards (★ only).

Block-aware playouts (Dec 20, MCTS flag `k`, Rust engine 23): the greedy bot that plays out each search iteration used to buy and franchise by printed ★ and place at random. With `k` (`GreedyAgent(blocks=True)`) a card is worth what it adds to the best v7 Block arrangement of the cards the player holds and has franchised (`agents.block_gain`, Admins wild); it buys and franchises by that, places on the market card with the most held value + Block gain (a quarter of the gain where a rival's track is higher on that card), and keeps some randomness (a random placement 25% of the time, a random buy or franchise 10%). In the container it costs about 1.4x per game at the same iterations. The bot checks: `run_exp_botcheck2.bat` (6000 iterations at horizon 3, 10000 at horizon 4) and `run_exp_botcheck3.bat` (`k` alone at 6000:2, and the tune's new bot `mcts:8000:3:own:fergk`). `run_exp_v7tune.bat` now uses `mcts:8000:3:own:fergk` (Josh, Dec 20). Bot check 3 (Dec 21): `k` at 6000:2 won 28.2% (+2.1 ± 0.7 score vs table) and 8000:3:fergk 29.1% (+1.0 ± 0.7) against the old bot, equal within noise; 6000:2:fergk takes about half the time per game, so `run_exp_v7tune6k.bat` runs the same tune with it into `results\v7tune6k_4p` (`report_v7tune6k.bat`).

Tune noise gates (Dec 21): the first night (1429 games) moved 60 of 68 cards, nearly all on noise: the balance term counted any distance from par (a card's SE was 2-4 points after 500 games) and the closeness and strategy terms, each scaled by its own typical size, turned effects of 1-1.5 SE into full-size reasons to move. Now the balance term counts a card's distance from par less `noise` (1) x its SE, never below 0, and a closeness or strategy effect counts only past `gain_t` (2) SEs (x (1 - (gain_t/t)^2)). On the first night's numbers that leaves 17 of 68 moves, each for a clear outlier or a clear effect. `noise=0,gain_t=1` is the old rule. A run started before these settings resumes with them on; its games keep what they played (the numbers use each game's recorded offsets), and tune.json re-chooses the earlier batches under the new rule. The report batch files now write tune.txt as UTF-8 (★ no longer shows as ?).

Public-space Recall (Dec 21, Rust engine 25): spaces sit in the market, so with `recall_market` a space with your token already fired its Recall ability at your Recall (each copy you hold fires). Now a space's Recall that is a plain gain (no choice, no cost) fires on its own, before you order your other Recall abilities (Josh's rule; no v7 final space has a Recall, so v7 final games are unchanged). Card file test rows (letters as in Josh's sheet since Dec 22): Smallholding C (R[1 Red]), Grain Cart C (R[1 Green]), Assayer's Yard G (R[★1]), Back Room Deal B (R[↑1]), and Showroom L (franchise 1 Green, no Recall) and M (A[1 Red]). `run_exp_spacerecall.bat` plays v7 final and v7 final with the four Recall spaces on the same seeds (`mcts:6000:2:own:fergk`, 500 games each by default) into `results\spacerecall_4p_<games>`; `spacereport.py` shows tokens per game on each space, the Yard's Recall ★ and points by source.

Version sweep round 4 (Dec 22, Josh: keep the tune's objectives, but go back to alternate versions instead of nudging numbers; the cost/★/lever tune, seat money and a franchise multiplier are set aside): `overnight --anneal W,B,K,MIN_N,HALF --anneal-score "close=0.5,style=0.5,noise=1,gain_t=2,cut=0.4"`. Each version's score J = balance (distance of its win rate from par less `noise` SEs) / spread - close x closeness gain / spread - style x strategy gain / spread, with the gains (last / winner, and how much closer to 0 the strategy gap is, in the games where the version was in play, against the card's current best) counted only past `gain_t` SEs; public spaces have no balance term. K is the margin a new version must beat the current best's J by. `annealreport.py` adds a SCORE section and the strategy gap by phase. `run_exp_v7sweep4.bat`: v7 final with the spaces' Recall versions (Smallholding C, Grain Cart C, Assayer's Yard G, Back Room Deal B to start; no-Recall versions out), random starting keeps 1 in 4, 50 cards with 107 alternates (the sheet's "Open for testing" Yes), 12 off-best per game, batches of 250, 60+ buys/keeps/games, half-life 5,000 games; `results\spacerecall_4p_500\recall4` counts as earlier games when present. Josh's sheet (Dec 22): new rows got the next free letters (Messenger E; Ticker Office E/I/J; Grange E/F/G; Bakery D/E/F; Cannery H; Brewery J/K; Kiln G/I/J; Glassworks F/G; Refinery J/K; spaces Assayer's Yard E R[1 Green], F R[★2], G R[★1]; Back Room Deal C R[↑2]; Grain Cart B R[1 Red], C R[1 Green]; Smallholding B R[$2], C R[1 Red]); "Used in v7" marks exactly v7 final.

Evidence rules for the round 4 sweep (Dec 22, Josh: steer what gets played by what is still unknown without biasing what is learned): `--anneal-score` settings `rule=2` (balance = sqrt(distance from par² + SE²), the expected distance, so a version with few games can't take over on its uncertainty; rule 1's "distance less 1 SE" favoured it) and `explore=1` (before each batch every alternate gets p = the chance it truly beats its card's best on the score, from 400 draws of each estimate's normal; the 12 off-best cards are drawn by weight 1 - Π(1 - p) and each card's alternate by p, never below `floor`=0.05). `--anneal-update "rule=2,explore=1"` adds them to a running sweep on restart, from the first batch not yet started (saved as `from` in meta.json; earlier batches replay exactly; passing it again changes nothing). `run_exp_v7sweep4.bat` passes it. annealreport's SCORE then shows p; close.txt's "points-heavy" lines are now "40%+ outside franchising" (anything but franchising), to keep them apart from the sweeps' strategy gap (40%+ from Recall and End).

`--anneal-add "Card=V|W, ..."` (Dec 22) puts new versions into a running sweep on restart: they join its changes from the first batch not yet started (saved as `anneal_added` in meta.json; earlier batches replay without them; passing it again changes nothing). `run_exp_v7sweep4.bat` adds Josh's Brewery L/M, Crucible L, Messenger F and Stock Exchange L this way (Dec 22), then Crucible M/N, Messenger G/H and Stock Exchange M/N (Dec 23), then 17 more versions from Josh's sheet that evening, some for cards new to the sweep (Curator, Hand Mill, Charter, Interest Office, Curio Shop, Salon, Mill Trust): a card new to the sweep joins from the same batch, at its v7 version.

`--anneal-drop "Card=V|W, ..."` (Dec 24) cuts versions from a sweep, also on restart: from the first batch not yet started they are never drawn or chosen (saved as `anneal_dropped`; their games still count; a v7 version can be cut too, and a card whose best is cut moves to its lowest-score other version). The newcomer weight, `--anneal-update "new_n=200,new_w=0.5"`, starts at its own batch (`new_from` in the score settings; `from` is left alone): an off-best version with under new_n recent (decayed) games is drawn with weight at least new_w × (1 − n / new_n), so new versions get games fast. `run_exp_v7sweep4.bat` cuts 25 versions Josh marked No and adds 10 more from his sheet (Dec 24); anneal.txt marks cut versions x. Later that day it also settles three spaces by cutting their other versions (Assayer's Yard F, Grain Cart C, Smallholding B, Back Room Deal B) and adds Wholesaler G and Civic Fund I and J. On Dec 25 Wholesaler is settled on G and Civic Fund on J.

`run_exp_v7battery.bat` (Dec 25) ends sweep 4 with three runs on the same seeds (2,000 games each by default, no random starter keeps): `v7final` (v7 as of Dec 20, spaces without Recall), `sweep` (each card at sweep 4's best before game 22,000, plus Josh's settled spaces) and `alts` (sweep with Textile Mill H, Holding Company K, Shadow Broker C, Cannery I, Messenger F, Runner F, Estate Farm I). Since Dec 26 the v7final run names its Dec 20 versions, because the card file's Kept rows are now the new v7. `report_v7battery.bat` writes close.txt, balance.txt (new `balancereport`: spread of card win rates from par, the part noise explains, and cards over 2 SE), report.txt, cardcompare.txt, spaces.txt, mix.txt and seats.txt.

`run_exp_v7recall.bat` (Dec 27, Josh; Rust engine 26) tests two Recall rules, three runs (1,000 games each by default; Josh dropped a 0 / 3 stops run) paired game for game with the Dec 26 battery's `alts` run (the base; the runs use its cards, Shadow Broker C included, so nothing is replayed): `stops5` (config `recall_stops=5`: at Recall your marker drops to 0 or to any stop at or below it, $1 per step it moves; Stock Exchange O's Static "Recall stop at 10" adds a stop for its owner), `pick` (`recall_pick`: you choose which cards to take your tokens back from, at least one, all your tokens on a card together; only those cards' Recalls fire and pay; the track drops as usual) and `pick_stops5` (both). Games record each stop choice (`recall_keeps`: player, round, kept, track) and each partial Recall (`recall_picks`: player, round, cards taken, cards left, tokens left). `report_v7recall.bat` writes report.txt, close.txt, balance.txt, cardcompare.txt, seats.txt and recall.txt (new `recallreport`: Recalls per player, stops offered and taken by round, money given up, tokens left out, win rates by behaviour).

`run_exp_v7sweep5.bat` (Dec 28, Josh; Rust engine 27) is an annealing sweep (as in round 4) of only the reworked cards and spaces, under the pick_stops5 Recall rules (`recall_pick=true`, `recall_stops=5`), 10,000 games by default into `results\v7sweep5_4p`; every other card plays the Dec 26 v7 version. The board has 10 spaces, one copy each (Back Room Deal D = B at 1 copy; alternate E: $4 → ↑3 (1x), Recall ↑1, Josh Dec 28). Start → alternates: Salon D → F/G/H, Central Bank G → I/J/K, Agri Combine J → L/M/N (incorporate 2 Red 1 Green 1 White, no End), Stock Exchange G → O/P/Q (Recall stop at 10, ★7/8/9), R/S (stop at 15, ★7/8), T (keep any track, ★7), Broker's Desk B ("Pay $3, $1 → ↑1, then a free token", i.e. $(3+X) → ↑X) → C (the old $2 → ↑1 text), Business Meeting B ("$2 → ↑1, then you may place a token on a market card and take its action"; like any conversion with no (Nx), as many times as you can pay) → A (not in the game), Referral C (reveal the top card of a deck of your choice for $2, then you may put a token on it; the existing Business Registry mechanic) → B ($2, then you may place a token on it and take its action), D (tier 1 $2, tier 2 $3, tier 3 $4, then the token), E ($2, no token), A (not in the game); Josh's Dec 28 revision. 3 of the 8 go off their best each game. New card text (Dec 28: the free-token wording drops "no ↑", since placing gives no track in v7; the old wording still reads): an entry fee "Pay X" as the first piece of a space's Action (you can place there only if you can pay it; reached by a move without it, the ability does nothing), "then you may place a token on a market card and take its action", and an End cap "★1 per $3 you hold (max ★8)". Dec 28 at about game 1,750 (Josh): Referral F ($5 any tier) and G ($4/$7/$10), both reveal only, join and B/C/D are cut; Fence C/D, Curio Shop H ($2 ★4) / I ($3 ★5) and Kiln G/I/J join (the cards furthest off par in the sweep); new `--anneal-n 4` (overnight: changes per game from the next batch, saved as meta `anneal_n`) puts 4 cards off their best per game. `report_v7sweep5.bat` writes anneal.txt, close.txt, recall.txt, spaces.txt and seats.txt.

`report_goals.bat [DIR ...]` (Dec 28, Josh; new `goalreport`) measures Josh's four goals on any finished or running runs (default: sweep 5, the pick_stops5 Recall run, the battery's alts run) into `results\goals.txt`: (1) the share of winners with 40%+ of their points from abilities (Actions, spaces, Recall, End; target about 53%); (2) the distance from the median, per game Σ|score − median| / median (with 4 players (winner − last) + (2nd − 3rd) over the median), next to last / winner; (3) win rate by peak track; (4) win rate by rounds ended at track 20+ (Rust engine 28 adds the track to each end-of-turn `held` record; games are otherwise unchanged). By 1000-game phase too. `report_v7sweep5.bat` also writes goals.txt.

`run_exp_v7rules.bat [G]` (Dec 28, Josh; Rust engine 29) is the rules battery for after sweep 5: four paired runs of G games (default 1000) on sweep 5's final cards under the pick_stops5 rules, into `results\v7rules_4p_<G>`: `base`; `ret` (new config `return_pay`: $1 for every stake token that comes back to your supply, i.e. a losing bidder's tokens on a bought card, tokens home from an incorporated card, return effects and tokens the Antitrust Court frees; Recall and paying with tokens already pay, moves don't count; with Errand Office D, "…, $1", and Middleman G, no money); `stay5` (new config `recall_stay_below=5`: at Recall move the marker to 0, 5, or stay if below 5); `both`. The cards come from `python -m auction_engine.sweepbest results\v7sweep5_4p` (the run's base cards with each swept card at its last batch's version) and are saved in the output folder as `cards.txt` so restarts play the same cards. `report_v7rules.bat [G]` writes report, close, balance, cardcompare, recall, seats and goals against base. Both new configs are off by default: old games replay unchanged.

For other experiments, run the runner directly; every rule is a switch:

```
python -m auction_engine.overnight --engine rust --preset v6 --mode all --iters 3000 --reuse own --flags ferg --set num_players=3 --set hold_limit=12 --games 500 --out results\my_test
python -m auction_engine.overnight --summarize results\my_test
python -m auction_engine.seatreport results\my_test
```

## Mac and Linux

The batch files are for Windows. The same steps from a terminal in this folder:

```bash
pip install pytest pillow lupa
# play against the bots
python -m auction_engine.play --seed 7 --preset v6 --agents human,mcts:1000:2:own:ferg,mcts:1000:2:own:ferg,mcts:1000:2:own:ferg
# build the Rust engine and check it against Python
(cd rust_engine && cargo build --release)
python -m auction_engine.export
python rust_engine/tests_py/parity.py 10
python rust_engine/tests_py/game_parity.py 3 mcts:25:2:own:fer,mcts:25:2:own:fer,mcts:25:2:own:fer,greedy
# tests
python -m pytest -q tests
# Tabletop Simulator module (written to TTS's Saves folder; --saves DIR to choose another)
python -m auction_engine.tts.build
python -m auction_engine.tts.update          # or: redraw only the cards in an existing save
# bots against bots
python -m auction_engine.overnight --engine rust --preset v6 --mode all --iters 3000 --reuse own --flags ferg --set num_players=4 --games 200 --out results/v6_4p
python -m auction_engine.seatreport results/v6_4p
```

## What's in the folder

| Path | Contents |
| --- | --- |
| `RULES.md`, `CARDS.md` | The rules and the card list |
| `auction_engine/` | The Python rules engine, bots, text interface, runner and reports |
| `auction_engine/config.py` | Every rule as a setting; `PRESETS['v6']` is v6 final, and the earlier rule sets (v3 to v5 final) are kept as presets |
| `auction_engine/data/card_options_v6c14.json` | The final card set (Dec 16); the engine's default |
| `auction_engine/data/card_options_v6c13.json` | The Dec 5 final card set (Card Options sheet, revision 721) |
| `auction_engine/tts/` | Tabletop Simulator build and update tools, the table layout, the setup script and fonts |
| `rust_engine/` | The Rust port of the engine and the search bot (engine version 16), with parity checks in `tests_py/` |
| `tests/` | The test suite; `tests/data/` holds the older card sets some tests replay |
| `*.bat` | The Windows shortcuts in the table above |

**Card data.** `CARDS.md` is generated from `auction_engine/data/card_options_v6c14.json`, which the engine, the bots and the Tabletop Simulator build all read. To try another version of a card from the full Card Options sheet, use `--set "card_tunings=Concept=Tuning"`; to run with a whole different card file, set `VC_CARD_DATA` to its path.

**How the engine is shaped.** A turn is a series of small decisions, each with a handful of options; forced moves are applied automatically; randomness happens only at setup, so the same seed replays the same game; actions are small tuples such as `('buy', uid)`. The Rust engine plays exactly the same games as the Python engine (checked by `build_rust.bat` and the tests) and is what makes thousands of bot games practical.

New v7 (Dec 26, Josh): the battery's alts run with Shadow Broker back on B. Card file Kept rows changed for 31 cards and spaces (the Dec 20 Kept rows are marked "v7 final (Dec 20)"): Assay Office E, Assayer's Yard F, Back Room Deal B, Brewery L, Cannery I, Civic Fund J, Clearing House C, Crucible D, Errand Office C, Gallery G, Glassworks G, Grain Cart C, Grange F, Head Office B, Holding Company K, Investment House E, Lobbying Firm B, Market Garden F, Messenger F, Refinery L, Runner F, Savings & Loan F, Showroom M, Sketch Studio E, Smallholding B, Smelting Trust I, Talent Admin J, Textile Mill H, Ticker Office J, Trading Company M, Wholesaler G. The v7 preset, play_v7_final.bat and the v7 TTS build/update now use these. Battery (2,000 games each, paired with Dec 20 v7): last / winner 70.0% → 72.1%, card win-rate spread beyond noise 2.0 → 1.6 (business) and 1.5 → 1.3 (starting), seat spread 5.2 → 3.5 points.
