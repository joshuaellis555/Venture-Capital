//! Solo ceiling test (Dec 30, engine 30): one player with only the public spaces and the cards a job names (no
//! buying, no events, the usual 22 rounds). The game is deterministic, so a single-player search can look for the
//! highest final score. The search is Nested Rollout Policy Adaptation (Rosin 2011): random playouts drawn from a
//! learned policy over move codes, the policy nudged towards the best game found at each level. It finds a high
//! score, not a proven maximum; several restarts with different seeds show how settled the answer is.

use crate::config::Config;
use crate::data::*;
use crate::engine::*;
use crate::values::Consts;
use rayon::prelude::*;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::hash::{Hash, Hasher};
use std::io::Write;
use std::sync::{Arc, Mutex};
use std::time::Instant;

struct Fnv(u64);
impl Hasher for Fnv {
    fn finish(&self) -> u64 {
        self.0
    }
    fn write(&mut self, bytes: &[u8]) {
        for b in bytes {
            self.0 ^= *b as u64;
            self.0 = self.0.wrapping_mul(0x100000001b3);
        }
    }
}

struct Rng(u64);
impl Rng {
    fn next(&mut self) -> u64 {
        self.0 ^= self.0 >> 12;
        self.0 ^= self.0 << 25;
        self.0 ^= self.0 >> 27;
        self.0.wrapping_mul(0x2545F4914F6CDD1D)
    }
    fn unit(&mut self) -> f64 {
        (self.next() >> 11) as f64 / (1u64 << 53) as f64
    }
}

/// The move's code for the policy: the round, the decision it answers (frame kind; for an ability, which card and
/// which step) and the move itself.
fn code(s: &State, a: &Action) -> u64 {
    let mut h = Fnv(0xcbf29ce484222325);
    s.round.hash(&mut h);
    if let Some(f) = s.stack.last() {
        f.kind().hash(&mut h);
        if let Frame::Ab { uid, i, .. } = f {
            uid.hash(&mut h);
            i.hash(&mut h);
        }
    }
    a.hash(&mut h);
    h.finish()
}

type Policy = HashMap<u64, f64>;
type Step = (Vec<u64>, usize);

struct Game {
    score: f64,
    steps: Vec<Step>,
    moves: Vec<Action>,
}

fn score_of(s: &State) -> f64 {
    s.result.as_ref().map_or_else(|| s.score_player(0).total, |r| r[0].total)
}

fn playout(root: &State, pol: &Policy, rng: &mut Rng) -> Game {
    let mut s = root.clone_light();
    let mut steps = Vec::with_capacity(256);
    let mut moves = Vec::with_capacity(256);
    let mut w: Vec<f64> = Vec::new();
    while !s.done {
        let codes: Vec<u64> = s.options.iter().map(|a| code(&s, a)).collect();
        w.clear();
        let mut mx = f64::NEG_INFINITY;
        for c in &codes {
            let x = *pol.get(c).unwrap_or(&0.0);
            w.push(x);
            mx = mx.max(x);
        }
        let mut z = 0.0;
        for x in w.iter_mut() {
            *x = (*x - mx).exp();
            z += *x;
        }
        let mut r = rng.unit() * z;
        let mut k = w.len() - 1;
        for (j, x) in w.iter().enumerate() {
            if r < *x {
                k = j;
                break;
            }
            r -= x;
        }
        let a = s.options[k].clone();
        steps.push((codes, k));
        moves.push(a.clone());
        s.apply(&a);
    }
    Game { score: score_of(&s), steps, moves }
}

fn adapt(pol: &mut Policy, steps: &[Step], alpha: f64) {
    let mut delta: Vec<(u64, f64)> = Vec::with_capacity(steps.len() * 8);
    for (codes, k) in steps {
        let mx = codes.iter().map(|c| *pol.get(c).unwrap_or(&0.0)).fold(f64::NEG_INFINITY, f64::max);
        let e: Vec<f64> = codes.iter().map(|c| (*pol.get(c).unwrap_or(&0.0) - mx).exp()).collect();
        let z: f64 = e.iter().sum();
        delta.push((codes[*k], alpha));
        for (c, x) in codes.iter().zip(e) {
            delta.push((*c, -alpha * x / z));
        }
    }
    for (c, d) in delta {
        *pol.entry(c).or_insert(0.0) += d;
    }
}

fn nrpa(root: &State, level: u32, iters: u32, pol: &Policy, rng: &mut Rng, alpha: f64) -> Game {
    if level == 0 {
        return playout(root, pol, rng);
    }
    let mut pol = pol.clone();
    let mut best: Option<Game> = None;
    for _ in 0..iters {
        let g = nrpa(root, level - 1, iters, &pol, rng, alpha);
        if best.as_ref().map_or(true, |b| g.score >= b.score) {
            best = Some(g);
        }
        adapt(&mut pol, &best.as_ref().unwrap().steps, alpha);
    }
    best.unwrap()
}

/// A move as text with card names in place of card numbers.
fn describe(s: &State, a: &Action) -> String {
    let nm = |u: &Uid| s.card(*u).name.clone();
    let k = a.kind();
    match a {
        Action::Own(u) | Action::Place(u) | Action::Fran(u) | Action::Return(u) | Action::RTake(u)
        | Action::RLeave(u) | Action::Resolve(u) | Action::Pick(u) | Action::PayTok(u) | Action::KeepTok(u)
        | Action::Consult(u) | Action::PAct(u) | Action::FBid(u) => format!("{k} {}", nm(u)),
        Action::Move(x, y) => format!("move {} -> {}", nm(x), nm(y)),
        Action::N(n) => match s.stack.last() {
            Some(Frame::Ab { uid, .. }) => format!("{} x{n}", s.card(*uid).name),
            _ => format!("n {n}"),
        },
        Action::Choose(j) => match s.stack.last() {
            Some(Frame::Ab { uid, .. }) => format!("{} option {j}", s.card(*uid).name),
            _ => format!("choose {j}"),
        },
        _ => a.text(),
    }
}

fn holding(s: &State) -> String {
    let p = &s.players[0];
    format!("${} {}R {}G {}W track {} tokens {} pts {}", p.money, p.r, p.g, p.w, p.track, p.supply, score_of(s))
}

/// The best game again, recorded, as one line per round (the moves, then what the player holds at the round's end).
fn replay(root: &State, moves: &[Action]) -> (State, Vec<String>) {
    let mut s = root.clone_light();
    let mut lines = Vec::new();
    let mut cur: Vec<String> = Vec::new();
    let mut round = s.round;
    for a in moves {
        if s.round != round {
            lines.push(format!("R{round}: {}  [{}]", cur.join("; "), holding(&s)));
            cur.clear();
            round = s.round;
        }
        cur.push(describe(&s, a));
        s.apply(a);
    }
    lines.push(format!("R{round}: {}  [{}]", cur.join("; "), holding(&s)));
    (s, lines)
}

pub struct Job {
    pub id: String,
    pub cards: Vec<(String, i32)>,
    pub seed: u64,
}

/// solo COMPILED CONFIG JOBS THREADS LEVEL ITERS RESTARTS: JOBS has one {"id": .., "cards": [[name, round], ..],
/// "seed": ..} per line. Each job is searched RESTARTS times (seeds seed, seed+1, ..) in parallel; one JSON line
/// per job as it finishes: the best score, every restart's score, the best game's score breakdown and its moves.
pub fn run(comp: &Compiled, cfg: Config, consts: Consts, jobs_path: &str, threads: usize, level: u32, iters: u32, restarts: u32) {
    let jobs: Vec<Job> = std::fs::read_to_string(jobs_path)
        .expect("jobs file")
        .lines()
        .filter(|l| !l.trim().is_empty())
        .map(|l| {
            let v: Value = serde_json::from_str(l).unwrap();
            let cards = v["cards"].as_array().unwrap().iter()
                .map(|c| (c[0].as_str().unwrap().to_string(), c[1].as_i64().unwrap() as i32)).collect();
            Job { id: v["id"].as_str().unwrap().to_string(), cards, seed: v["seed"].as_u64().unwrap_or(1) }
        })
        .collect();
    let set = card_set(comp, &parse_tunings(&cfg.card_tunings), &consts, &cfg.drop_weights);
    let (st, first) = Static::new(cfg, &set);
    let st = Arc::new(st);
    let blank = set.blank;
    let out = Mutex::new(std::io::stdout());
    {
        let mut o = out.lock().unwrap();
        let cards: Vec<Value> = st.cards.iter().map(|d| json!([d.name, d.tier, d.typ])).collect();
        writeln!(o, "{}", json!({ "cards": cards, "engine_version": crate::play::ENGINE_VERSION, "solo_version": 1 })).unwrap();
        o.flush().unwrap();
    }
    if threads > 0 {
        rayon::ThreadPoolBuilder::new().num_threads(threads).build_global().ok();
    }
    let roots: Vec<State> = jobs
        .iter()
        .map(|j| {
            let uids: Vec<(Uid, i32)> = j.cards.iter().map(|(n, r)| {
                let u = st.cards.iter().position(|d| d.name == *n && d.tier != 0)
                    .unwrap_or_else(|| panic!("no card named {n}"));
                (u, *r)
            }).collect();
            State::new_solo(st.clone(), first, blank, &uids, false)
        })
        .collect();
    let tasks: Vec<(usize, u32)> = (0..jobs.len()).flat_map(|i| (0..restarts).map(move |r| (i, r))).collect();
    let results: Mutex<HashMap<usize, Vec<(f64, Vec<Action>, f64)>>> = Mutex::new(HashMap::new());
    tasks.par_iter().with_max_len(1).for_each(|&(i, r)| {
        let t0 = Instant::now();
        let mut rng = Rng(jobs[i].seed.wrapping_mul(0x9E3779B97F4A7C15).wrapping_add(r as u64 * 7919 + 1) | 1);
        let g = nrpa(&roots[i], level, iters, &Policy::new(), &mut rng, 1.0);
        let secs = t0.elapsed().as_secs_f64();
        let done = {
            let mut m = results.lock().unwrap();
            let e = m.entry(i).or_default();
            e.push((g.score, g.moves, secs));
            if e.len() == restarts as usize { Some(m.remove(&i).unwrap()) } else { None }
        };
        if let Some(mut all) = done {
            all.sort_by(|a, b| b.0.partial_cmp(&a.0).unwrap());
            let (s, lines) = replay(&roots[i], &all[0].1);
            let sc = s.result.as_ref().unwrap()[0].clone();
            if (sc.total - all[0].0).abs() > 1e-9 {
                panic!("job {}: the best game replays to {} not {}", jobs[i].id, sc.total, all[0].0);
            }
            let line = json!({
                "id": jobs[i].id, "cards": jobs[i].cards.iter().map(|(n, r)| json!([n, r])).collect::<Vec<_>>(),
                "best": all[0].0, "restarts": all.iter().map(|x| x.0).collect::<Vec<_>>(),
                "seconds": all.iter().map(|x| x.2).sum::<f64>(),
                "score": s.score_json(0, &sc), "line": lines,
            });
            let mut o = out.lock().unwrap();
            writeln!(o, "{line}").unwrap();
            o.flush().unwrap();
        }
    });
}
