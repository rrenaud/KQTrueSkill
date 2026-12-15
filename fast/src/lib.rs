//! Batched progressive predictions for the Elo and Weng-Lin raters (kqtrueskill/raters.py).
//!
//! Every config runs over the same encoded game stream (kqtrueskill/fast.py builds it), in
//! parallel across configs. The arithmetic follows the Python reference operation by operation,
//! and exp/pow come from the same C libm Python uses, so predictions match it bit for bit.

use numpy::{PyReadonlyArray1, PyReadonlyArray2, PyReadonlyArray3, PyReadwriteArray2};
use pyo3::prelude::*;
use rayon::prelude::*;

unsafe extern "C" {
    fn exp(x: f64) -> f64;
    fn pow(x: f64, y: f64) -> f64;
}

/// Python's built-in sum() (3.12+), which starts from int 0: ints add exactly, the first
/// float adds plainly, and later floats are Neumaier-compensated.
#[derive(Default)]
struct Sum {
    hi: f64,
    c: f64,
    floats: bool,
}

impl Sum {
    fn add(&mut self, x: f64) {
        if !self.floats {
            self.hi += x;
            self.floats = true;
            return;
        }
        let t = self.hi + x;
        self.c += if self.hi.abs() >= x.abs() { (self.hi - t) + x } else { (x - t) + self.hi };
        self.hi = t;
    }

    /// An item that is a Python int (small, so exact as f64).
    fn add_int(&mut self, x: f64) {
        self.hi += x;
    }

    fn value(&self) -> f64 {
        if self.c != 0.0 && self.c.is_finite() { self.hi + self.c } else { self.hi }
    }
}

fn sigmoid(x: f64) -> f64 {
    1.0 / (1.0 + unsafe { exp(-x) })
}

/// Python's float ** float. black_box stops LLVM from rewriting pow(0.5, x) as exp2(-x)
/// or pow(x, 2) as x * x, which round differently from libm's pow.
fn py_pow(x: f64, y: f64) -> f64 {
    unsafe { pow(std::hint::black_box(x), std::hint::black_box(y)) }
}

// Rating slots per user: index = user * ROLES + role.
const QUEEN: usize = 0;
const DRONE: usize = 1;
const LEGACY: usize = 2;
const ANY: usize = 3;
const ROLES: usize = 4;
const KAPPA: f64 = 1e-4;

/// The encoded stream: n games, two sides (blue, gold), five seats (queen first).
struct Stream<'a> {
    day: &'a [f64],
    map: &'a [u32],
    won: &'a [f64],
    legacy: &'a [bool],
    queen_p: &'a [f64], // [n, 2]
    user: &'a [u32],    // [n, 2, 5]
    fsw: &'a [bool],    // [n, 2, 5]: this seat's user is in Game.first_sw
    roles: Option<&'a [f64]>, // [n, 6]: Game.roles, NaN where unknown; None when not passed
    partial: Option<&'a [bool]>, // [n]: Game.source == "partial"; None when not passed
    tier: Option<&'a [u8]>,      // [n]: Game.tier, 0 none, 1 local, 2 regional, 3 major; None when not passed
    n_users: usize,
    n_maps: usize,
}

impl Stream<'_> {
    fn len(&self) -> usize {
        self.day.len()
    }
}

#[derive(Clone, Copy)]
struct WengLinConfig {
    sigma0: f64,
    sigma0_queen: f64,
    tau2: f64,
    tau_day2: f64,
    w_q: f64,
    k_side: f64,
    split_roles: bool,
    legacy_queen_p: f64,
    sw_credit: f64,
    mu_halflife: f64,
    b_dwork: f64,
    b_dtime: f64,
    b_wtime: f64,
    partial_weight: f64,
    tier_weight: [f64; 4], // by Stream.tier: none (unused), local, regional, major
    // queen_weight, the queen's sigma0 and tau are all Python ints, so a new queen's
    // weight ** 2 * (sigma0 ** 2 + tau ** 2) is an int, which Python's sum() adds differently
    int_queen_var: bool,
}

fn wenglin_run(s: &Stream, cfg: WengLinConfig, out: &mut [f64]) {
    let slots = s.n_users * ROLES;
    let mut mu = vec![0.0f64; slots];
    let mut var = vec![0.0f64; slots];
    let mut last = vec![0.0f64; slots];
    let mut seen = vec![false; slots];
    let mut bias = vec![0.0f64; s.n_maps];
    let var0 = |role: usize| py_pow(if role == QUEEN { cfg.sigma0_queen } else { cfg.sigma0 }, 2.0);
    let weight = |role: usize| if role == QUEEN { cfg.w_q } else { 1.0 };
    let weight2 = |role: usize| py_pow(weight(role), 2.0); // Python's weight ** 2

    let mut key = [[0usize; 5]; 2];
    let mut role = [[0usize; 5]; 2];
    let mut pmu = [[0.0f64; 5]; 2];
    let mut pvar = [[0.0f64; 5]; 2];
    for i in 0..s.len() {
        let day = s.day[i];
        let mut mean = [0.0f64; 2];
        let mut tvar = [0.0f64; 2];
        for t in 0..2 {
            let one_role = s.legacy[i] && s.queen_p[2 * i + t] < cfg.legacy_queen_p;
            for j in 0..5 {
                let u = s.user[10 * i + 5 * t + j] as usize;
                let r = if one_role { LEGACY } else if j == 0 { QUEEN } else { DRONE };
                let k = u * ROLES + if cfg.split_roles { r } else { ANY };
                role[t][j] = r;
                key[t][j] = k;
                if !seen[k] {
                    let l = u * ROLES + LEGACY;
                    pmu[t][j] = if seen[l] { mu[l] } else { 0.0 };
                    pvar[t][j] = var0(r);
                } else {
                    let gap = f64::max(0.0, day - last[k]);
                    pvar[t][j] = var[k] + cfg.tau_day2 * gap;
                    pmu[t][j] = mu[k] * py_pow(0.5, gap / cfg.mu_halflife);
                }
            }
            let (mut msum, mut vsum) = (Sum::default(), Sum::default());
            for j in 0..5 {
                msum.add(weight(role[t][j]) * pmu[t][j]);
                let x = weight2(role[t][j]) * (pvar[t][j] + cfg.tau2);
                if cfg.int_queen_var && role[t][j] == QUEEN && !seen[key[t][j]] {
                    vsum.add_int(x);
                } else {
                    vsum.add(x);
                }
            }
            mean[t] = msum.value();
            tvar[t] = vsum.value();
        }
        let m = s.map[i] as usize;
        let c = (tvar[0] + tvar[1] + 2.0).sqrt();
        let mut x = (mean[0] - mean[1]) / c + bias[m];
        // team roles: same expression and order as raters.WengLin.predict
        if cfg.b_dwork != 0.0 || cfg.b_dtime != 0.0 || cfg.b_wtime != 0.0 {
            if let Some(r) = s.roles {
                let r = &r[6 * i..6 * i + 6];
                if !r[0].is_nan() {
                    x = x + (cfg.b_dwork * (r[0] - r[3]) - cfg.b_dtime * (r[1] - r[4]) - cfg.b_wtime * (r[2] - r[5]));
                }
            }
        }
        let p = sigmoid(x);
        out[i] = p;

        let side_resid = s.won[i] - p;
        let p_blue = sigmoid((mean[0] - mean[1]) / c);
        // raters.WengLin: a partial game's omega, delta and side step are times partial_weight
        let mut pw = if s.partial.map_or(false, |a| a[i]) { cfg.partial_weight } else { 1.0 };
        // and a tournament game's times its tier's weight
        let tier = s.tier.map_or(0, |a| a[i]) as usize;
        if tier != 0 {
            pw = pw * cfg.tier_weight[tier];
        }
        for t in 0..2 {
            let (score, pt) = if t == 0 { (s.won[i], p_blue) } else { (1.0 - s.won[i], 1.0 - p_blue) };
            let team_var = tvar[t];
            let mut omega = team_var / c * (score - pt);
            let mut delta = team_var.sqrt() / c * team_var / py_pow(c, 2.0) * pt * (1.0 - pt);
            if pw != 1.0 {
                omega *= pw;
                delta *= pw;
            }
            // credit: the team's first speed warrior takes a (1 + sw_credit) larger share
            let mut f = [1.0f64; 5];
            for j in 0..5 {
                if role[t][j] == DRONE && s.fsw[10 * i + 5 * t + j] {
                    f[j] = 1.0 + cfg.sw_credit;
                }
            }
            if cfg.sw_credit != 0.0 && f.iter().any(|&x| x != 1.0) {
                let (mut tot, mut wtot) = (Sum::default(), Sum::default());
                for j in 0..5 {
                    let share = weight2(role[t][j]) * (pvar[t][j] + cfg.tau2) / team_var;
                    tot.add(share);
                    wtot.add(f[j] * share);
                }
                let z = tot.value() / wtot.value();
                for x in f.iter_mut() {
                    *x *= z;
                }
            }
            for j in 0..5 {
                let w = weight(role[t][j]);
                let v = pvar[t][j] + cfg.tau2;
                let share = w * w * v / team_var;
                let k = key[t][j];
                mu[k] = if w != 0.0 { pmu[t][j] + f[j] * share / w * omega } else { pmu[t][j] };
                var[k] = v * f64::max(1.0 - share * delta, KAPPA);
                last[k] = day;
                seen[k] = true;
            }
        }
        bias[m] += cfg.k_side * if pw != 1.0 { side_resid * pw } else { side_resid };
    }
}

#[derive(Clone, Copy)]
struct EloConfig {
    k_drone: f64,
    k_queen: f64,
    k_side: f64,
    split_roles: bool,
}

fn elo_run(s: &Stream, cfg: EloConfig, out: &mut [f64]) {
    let mut r = vec![0.0f64; s.n_users * ROLES];
    let mut bias = vec![0.0f64; s.n_maps];
    let key = |i: usize, t: usize, j: usize| {
        let u = s.user[10 * i + 5 * t + j] as usize;
        u * ROLES + if !cfg.split_roles { ANY } else if j == 0 { QUEEN } else { DRONE }
    };
    for i in 0..s.len() {
        let mut strength = [0.0f64; 2];
        for t in 0..2 {
            let mut sum = Sum::default();
            for j in 0..5 {
                sum.add(r[key(i, t, j)]);
            }
            strength[t] = sum.value();
        }
        let m = s.map[i] as usize;
        let p = sigmoid(strength[0] - strength[1] + bias[m]);
        out[i] = p;
        let resid = s.won[i] - p;
        for t in 0..2 {
            let sign = if t == 0 { 1.0 } else { -1.0 };
            for j in 0..5 {
                let k = if j == 0 { cfg.k_queen } else { cfg.k_drone };
                r[key(i, t, j)] += sign * k * resid;
            }
        }
        bias[m] += cfg.k_side * resid;
    }
}

#[allow(clippy::too_many_arguments)]
fn stream<'a>(
    day: &'a PyReadonlyArray1<f64>,
    map: &'a PyReadonlyArray1<u32>,
    won: &'a PyReadonlyArray1<f64>,
    legacy: &'a PyReadonlyArray1<bool>,
    queen_p: &'a PyReadonlyArray2<f64>,
    user: &'a PyReadonlyArray3<u32>,
    fsw: &'a PyReadonlyArray3<bool>,
    roles: Option<&'a PyReadonlyArray2<f64>>,
    partial: Option<&'a PyReadonlyArray1<bool>>,
    tier: Option<&'a PyReadonlyArray1<u8>>,
) -> PyResult<Stream<'a>> {
    let s = Stream {
        day: day.as_slice()?,
        map: map.as_slice()?,
        won: won.as_slice()?,
        legacy: legacy.as_slice()?,
        queen_p: queen_p.as_slice()?,
        user: user.as_slice()?,
        fsw: fsw.as_slice()?,
        roles: match roles {
            Some(r) => Some(r.as_slice()?),
            None => None,
        },
        partial: match partial {
            Some(a) => Some(a.as_slice()?),
            None => None,
        },
        tier: match tier {
            Some(a) => Some(a.as_slice()?),
            None => None,
        },
        n_users: user.as_slice()?.iter().map(|&u| u as usize + 1).max().unwrap_or(0),
        n_maps: map.as_slice()?.iter().map(|&m| m as usize + 1).max().unwrap_or(0),
    };
    let n = s.len();
    let ok = s.map.len() == n && s.won.len() == n && s.legacy.len() == n && s.queen_p.len() == 2 * n
        && s.user.len() == 10 * n && s.fsw.len() == 10 * n && s.roles.map_or(true, |r| r.len() == 6 * n)
        && s.partial.map_or(true, |a| a.len() == n)
        && s.tier.map_or(true, |a| a.len() == n && a.iter().all(|&x| x < 4));
    if !ok {
        return Err(pyo3::exceptions::PyValueError::new_err("stream arrays have inconsistent shapes"));
    }
    Ok(s)
}

fn run_all<C: Copy + Send + Sync>(
    py: Python<'_>,
    s: &Stream,
    configs: Vec<C>,
    out: &mut PyReadwriteArray2<f64>,
    f: fn(&Stream, C, &mut [f64]),
) -> PyResult<()> {
    let n = s.len();
    let out = out.as_slice_mut()?;
    if out.len() != configs.len() * n {
        return Err(pyo3::exceptions::PyValueError::new_err("out must have shape (configs, games)"));
    }
    py.detach(|| {
        out.par_chunks_mut(n.max(1)).zip(configs.par_iter()).for_each(|(row, &cfg)| f(s, cfg, row));
    });
    Ok(())
}

/// Weng-Lin predictions for every config; config arrays are per-config hyperparameters.
/// `roles` ([n, 6], NaN rows where unknown) is optional so older callers keep working, and so
/// are config rows without the three team-role columns (their betas are then 0). `partial` ([n],
/// Game.source == "partial") goes with column 14, partial_weight (1 when the column is missing), and
/// `tier` ([n], 0-3) with columns 15-17, the local, regional and major weights (1 when missing).
#[pyfunction]
#[pyo3(signature = (day, map, won, legacy, queen_p, user, fsw, configs, out, roles=None, partial=None, tier=None))]
#[allow(clippy::too_many_arguments)]
fn wenglin_grid(
    py: Python<'_>,
    day: PyReadonlyArray1<f64>,
    map: PyReadonlyArray1<u32>,
    won: PyReadonlyArray1<f64>,
    legacy: PyReadonlyArray1<bool>,
    queen_p: PyReadonlyArray2<f64>,
    user: PyReadonlyArray3<u32>,
    fsw: PyReadonlyArray3<bool>,
    configs: PyReadonlyArray2<f64>, // [C, 11, 14, 15 or 18]: columns as in kqtrueskill/fast.py
    mut out: PyReadwriteArray2<f64>,
    roles: Option<PyReadonlyArray2<f64>>,
    partial: Option<PyReadonlyArray1<bool>>,
    tier: Option<PyReadonlyArray1<u8>>,
) -> PyResult<()> {
    let s = stream(&day, &map, &won, &legacy, &queen_p, &user, &fsw, roles.as_ref(), partial.as_ref(), tier.as_ref())?;
    let cfgs = configs
        .as_array()
        .rows()
        .into_iter()
        .map(|c| WengLinConfig {
            sigma0: c[0],
            sigma0_queen: c[1],
            tau2: c[2] * c[2],
            tau_day2: c[3] * c[3],
            w_q: c[4],
            k_side: c[5],
            split_roles: c[6] != 0.0,
            legacy_queen_p: c[7],
            sw_credit: c[8],
            mu_halflife: c[9],
            int_queen_var: c[10] != 0.0,
            b_dwork: if c.len() > 13 { c[11] } else { 0.0 },
            b_dtime: if c.len() > 13 { c[12] } else { 0.0 },
            b_wtime: if c.len() > 13 { c[13] } else { 0.0 },
            partial_weight: if c.len() > 14 { c[14] } else { 1.0 },
            tier_weight: if c.len() > 17 { [1.0, c[15], c[16], c[17]] } else { [1.0; 4] },
        })
        .collect();
    run_all(py, &s, cfgs, &mut out, wenglin_run)
}

/// Elo predictions for every config; configs is [C, 4]: k_drone, k_queen, k_side, split_roles.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn elo_grid(
    py: Python<'_>,
    day: PyReadonlyArray1<f64>,
    map: PyReadonlyArray1<u32>,
    won: PyReadonlyArray1<f64>,
    legacy: PyReadonlyArray1<bool>,
    queen_p: PyReadonlyArray2<f64>,
    user: PyReadonlyArray3<u32>,
    fsw: PyReadonlyArray3<bool>,
    configs: PyReadonlyArray2<f64>,
    mut out: PyReadwriteArray2<f64>,
) -> PyResult<()> {
    let s = stream(&day, &map, &won, &legacy, &queen_p, &user, &fsw, None, None, None)?;
    let cfgs = configs
        .as_array()
        .rows()
        .into_iter()
        .map(|c| EloConfig { k_drone: c[0], k_queen: c[1], k_side: c[2], split_roles: c[3] != 0.0 })
        .collect();
    run_all(py, &s, cfgs, &mut out, elo_run)
}

#[pymodule]
fn kqfast(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(wenglin_grid, m)?)?;
    m.add_function(wrap_pyfunction!(elo_grid, m)?)?;
    Ok(())
}
