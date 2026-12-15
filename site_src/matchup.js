// Hypothetical matchups: pick a queen and four drones per side (or load a tournament team) and get the
// model's game, Bo3, Bo5 and Bo7 win chances. Uses the published Weng-Lin ratings, so it predicts
// exactly as the rating system does: team strength S = w*mu_queen + sum(mu_drones), team variance
// V = w^2*var_queen + sum(var_drones), and P(blue wins a game) = logistic((S_blue - S_gold) / c) with
// c^2 = V_blue + V_gold + 2*beta^2.
(() => {
  const root = document.getElementById('matchup');
  if (!root) return;
  const D = JSON.parse(document.getElementById('matchup-data').textContent);
  const M = D.model;
  const ROLES = ['queen', 'drone', 'drone', 'drone', 'drone'];
  const SIDES = ['blue', 'gold'];
  const PAGES = new Set(D.pages);

  // ---- data
  // players: [id, name, scene, qmu, qsig, qgames, dmu, dsig, dgames, last_played, legacy_mu]
  const players = new Map();
  for (const r of D.players) {
    players.set(r[0], {id: r[0], name: r[1], scene: r[2], last: r[9], legacy: r[10] || 0,
      queen: r[5] ? {mu: r[3], sigma: r[4], games: r[5]} : null,
      drone: r[8] ? {mu: r[6], sigma: r[7], games: r[8]} : null,
      total: (r[5] || 0) + (r[8] || 0), key: fold(r[1] + ' ' + r[2])});
  }
  // teams: [key, name, event, date, queen_id, [drone ids by games], scene]
  const teams = D.teams.map((r) => ({key: r[0], name: r[1], event: r[2], date: r[3], queen: r[4], drones: r[5],
    key2: fold(r[1] + ' ' + r[2] + ' ' + r[6] + ' ' + r[3])}));

  function fold(s) { return s.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); }
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const pct = (x) => (100 * x).toFixed(x > 0.995 || x < 0.005 ? 1 : 0) + '%';
  const sigmoid = (x) => 1 / (1 + Math.exp(-x));

  // ---- ratings at the time: matchup_history.json, fetched on first use, holds each (player, role)'s
  // rating at the end of every day they played: {"id:role": [day, mu, sigma, games, day, ...]}, day = days
  // since 1970-01-01. Role "legacy" is the one rating from 2016-2020 games that seeds a first queen or
  // drone rating.
  let HIST = null, histLoading = null;
  function loadHistory() {
    histLoading ||= fetch('matchup_history.json').then((r) => r.json()).then((h) => { HIST = h; update(); })
      .catch(() => { histLoading = null; const e = root.querySelector('.mu-time-msg'); if (e) e.textContent = 'Could not load rating history.'; });
    return histLoading;
  }
  const dayNum = (iso) => Math.floor(Date.parse(iso + 'T00:00:00Z') / 864e5);
  // the date a side's ratings are taken at, or null for today's ratings
  function asOf(side) {
    if (!timeMode || !state[side].date || state[side].date >= D.data_end) return null;
    return state[side].date;
  }

  // a player's rating in `key` at the end of their last day played before `day` (null if none)
  function before(key, day) {
    const h = HIST[key];
    let k = -1;
    for (let j = 0; h && j < h.length && h[j] < day; j += 4) k = j;
    return k < 0 ? null : {day: h[k], mu: h[k + 1], sigma: h[k + 2], games: h[k + 3]};
  }
  // the rating a player brings to a seat: their rating in that role (today's, or as it stood going into
  // `date`), else a new rating in that role, starting from their 2016-2020 rating if they have one
  function seatRating(id, role, date) {
    if (id === 0) return {mu: 0, sigma: M.avg_sigma[role], kind: 'avg'};
    const p = players.get(id);
    if (date && HIST) {
      const day = dayNum(date), x = before(`${id}:${role}`, day);
      if (x) return {mu: x.mu, sigma: Math.sqrt(x.sigma ** 2 + M.tau_day ** 2 * (day - x.day)), games: x.games, kind: 'rated'};
      const l = before(`${id}:legacy`, day);
      return {mu: l ? l.mu : 0, sigma: M.sigma0[role], games: 0, kind: p[role] ? 'notyet' : 'new'};
    }
    const r = p[role];
    return r ? {mu: r.mu, sigma: r.sigma, games: r.games, kind: 'rated'} : {mu: p.legacy, sigma: M.sigma0[role], games: 0, kind: 'new'};
  }
  const weight = (role) => (role === 'queen' ? M.queen_weight : 1);
  const seatWin = (role, mu) => sigmoid(weight(role) * mu / M.c_ref);

  // ---- state: each side is [queen, drone x4] of player ids; 0 = an average established player
  const blank = () => ({label: '', date: '', ids: [0, 0, 0, 0, 0]});
  const state = {blue: blank(), gold: blank()};
  let timeMode = false;

  function readHash() {
    const h = new URLSearchParams(location.hash.slice(1));
    for (const s of SIDES) {
      const ids = (h.get(s) || '').split(',').filter(Boolean).map(Number);
      if (ids.length === 5 && ids.every((x) => x === 0 || players.has(x))) state[s].ids = ids;
      state[s].label = h.get(s + 'name') || '';
      state[s].date = /^\d{4}-\d\d-\d\d$/.test(h.get(s + 'date') || '') ? h.get(s + 'date') : '';
    }
    timeMode = h.get('then') === '1';
  }
  function writeHash() {
    const h = new URLSearchParams();
    for (const s of SIDES) {
      h.set(s, state[s].ids.join(','));
      if (state[s].label) h.set(s + 'name', state[s].label);
      if (state[s].date) h.set(s + 'date', state[s].date);
    }
    if (timeMode) h.set('then', '1');
    history.replaceState(null, '', '#' + h.toString());
  }

  // ---- model
  function teamStrength(side) {
    let mean = 0, varr = 0;
    const date = asOf(side);
    state[side].ids.forEach((id, i) => {
      const r = seatRating(id, ROLES[i], date), w = weight(ROLES[i]);
      mean += w * r.mu; varr += w * w * r.sigma * r.sigma;
    });
    return {mean, varr};
  }
  // wins-needed n, per-game p: P(win the series) and the chance of each winning score n-k
  function series(p, n) {
    const q = 1 - p, out = [];
    let c = 1, tot = 0;
    for (let k = 0; k < n; k++) {
      if (k > 0) c = c * (n - 1 + k) / k;  // C(n-1+k, k)
      const x = c * p ** n * q ** k;
      out.push(x); tot += x;
    }
    return {win: tot, scores: out};
  }
  // A series replays the same ten players, so the rating uncertainty doesn't wash out game to game:
  // average the series odds over the plausible true skill gap d ~ N(mean gap, both teams' variance),
  // where a single game given d is logistic(d / sqrt(2 beta^2)).
  function seriesShared(gap, varr, n) {
    const sd = Math.sqrt(varr), c0 = Math.sqrt(2) * M.beta, K = 120;
    let win = 0, z = 0;
    const scores = new Array(n).fill(0), lose = new Array(n).fill(0);
    for (let i = 0; i <= K; i++) {
      const t = -6 + 12 * i / K, w = Math.exp(-t * t / 2), p = sigmoid((gap + sd * t) / c0);
      const a = series(p, n), b = series(1 - p, n);
      win += w * a.win; z += w;
      a.scores.forEach((x, k) => { scores[k] += w * x; });
      b.scores.forEach((x, k) => { lose[k] += w * x; });
    }
    return {win: win / z, scores: scores.map((x) => x / z), lose: lose.map((x) => x / z)};
  }
  function predict() {
    const b = teamStrength('blue'), g = teamStrength('gold');
    const gap = b.mean - g.mean, varr = b.varr + g.varr;
    const game = sigmoid(gap / Math.sqrt(varr + 2 * M.beta * M.beta));
    const fmt = {};
    for (const [name, n] of [['bo3', 2], ['bo5', 3], ['bo7', 4]]) {
      fmt[name] = {...seriesShared(gap, varr, n), naive: series(game, n).win};
    }
    return {game, gap, varr, b, g, fmt};
  }

  // ---- combobox: a text input whose suggestions come from search(query) -> [{html, value}]
  function combo(input, search, pick) {
    const list = document.createElement('ul');
    list.className = 'mu-list'; list.hidden = true; list.setAttribute('role', 'listbox');
    input.after(list);
    input.setAttribute('autocomplete', 'off');
    let items = [], active = -1;
    const render = () => {
      list.innerHTML = items.map((it, i) => `<li role="option" data-i="${i}"${i === active ? ' class="on" aria-selected="true"' : ''}>${it.html}</li>`).join('');
      list.hidden = !items.length;
    };
    const refresh = () => { items = search(input.value.trim()); active = items.length ? 0 : -1; render(); };
    const choose = (i) => { if (items[i]) { const v = items[i].value; close(); pick(v); } };
    const close = () => { items = []; list.hidden = true; };
    input.addEventListener('input', refresh);
    input.addEventListener('focus', () => { input.select(); refresh(); });
    input.addEventListener('blur', () => setTimeout(close, 150));
    input.addEventListener('keydown', (ev) => {
      if (list.hidden && (ev.key === 'ArrowDown' || ev.key === 'ArrowUp')) { refresh(); ev.preventDefault(); return; }
      if (ev.key === 'ArrowDown') { active = Math.min(items.length - 1, active + 1); render(); ev.preventDefault(); }
      else if (ev.key === 'ArrowUp') { active = Math.max(0, active - 1); render(); ev.preventDefault(); }
      else if (ev.key === 'Enter') { if (!list.hidden) { choose(active); ev.preventDefault(); } }
      else if (ev.key === 'Escape') { close(); input.blur(); }
    });
    list.addEventListener('mousedown', (ev) => {
      const li = ev.target.closest('li');
      if (li) { ev.preventDefault(); choose(+li.dataset.i); }
    });
  }

  function searchPlayers(q, role, date) {
    const f = fold(q), out = [];
    const avg = {html: `<b>Average player</b> <span class="muted">an established ${role} at 50% seat win</span>`, value: 0};
    if (!f) {
      // no query: the best established players in this role
      const top = [...players.values()].filter((p) => p[role] && p[role].games >= 25)
        .sort((a, b) => b[role].mu - a[role].mu).slice(0, 10);
      return [avg, ...top.map((p) => playerItem(p, role, date))];
    }
    for (const p of players.values()) {
      const at = p.key.indexOf(f);
      if (at < 0) continue;
      const word = at === 0 || /[\s(\-_./]/.test(p.key[at - 1]);
      out.push([at === 0 ? 0 : word ? 1 : 2, -(p[role] ? p[role].games + 1e5 : p.total), p]);
    }
    out.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    const res = out.slice(0, 12).map((x) => playerItem(x[2], role, date));
    if ('average'.startsWith(f)) res.unshift(avg);
    return res;
  }
  function playerItem(p, role, date) {
    const r = p[role], t = date ? seatRating(p.id, role, date) : null;
    const info = t && t.kind === 'rated' ? `${role} ${pct(seatWin(role, t.mu))} · ${t.games} games by ${date}`
      : t && r ? `no ${role} games before ${date}`
      : r ? `${role} ${pct(seatWin(role, r.mu))} · ${r.games} games`
      : `no ${role} games${p.queen || p.drone ? ` (${p.queen ? 'queen' : 'drone'} ${p.queen ? p.queen.games : p.drone.games} games)` : ''}`;
    return {html: `<b>${esc(p.name)}</b> <span class="muted">${esc(p.scene || '')} · ${info}</span>`, value: p.id};
  }
  function searchTeams(q) {
    const f = fold(q);
    const hits = f ? teams.filter((t) => t.key2.includes(f)) : teams;
    return hits.slice(0, 12).map((t) => ({
      html: `<b>${esc(t.name)}</b> <span class="muted">${esc(t.event)} · ${esc(t.date)}</span>`, value: t.key}));
  }

  // ---- UI
  const sideEls = {};
  for (const side of SIDES) {
    const el = root.querySelector(`[data-side="${side}"]`);
    const slots = [...el.querySelectorAll('.mu-slot')];
    sideEls[side] = {el, slots, label: el.querySelector('.mu-label'), strength: el.querySelector('.mu-strength')};
    combo(el.querySelector('.mu-team'), searchTeams, (key) => {
      const t = teams.find((x) => x.key === key);
      const ids = [t.queen, ...t.drones.slice(0, 4)];
      while (ids.length < 5) ids.push(0);
      state[side].ids = ids.map((x) => (players.has(x) ? x : 0));
      state[side].label = `${t.name} (${t.event})`;
      state[side].date = t.date;
      el.querySelector('.mu-team').value = '';
      update();
    });
    slots.forEach((slot, i) => {
      const input = slot.querySelector('input');
      combo(input, (q) => searchPlayers(q, ROLES[i], asOf(side)), (id) => {
        if (state[side].ids[i] === id) return;
        state[side].ids[i] = id;
        if (state[side].label && !state[side].label.endsWith(' · edited')) state[side].label += ' · edited';
        update();
      });
      input.addEventListener('blur', () => setTimeout(() => showSlot(side, i), 160));
    });
    const dateIn = el.querySelector('.mu-date input');
    dateIn.max = D.data_end;
    dateIn.addEventListener('change', () => { state[side].date = dateIn.value; update(); });
    el.querySelector('[data-act="clear"]').addEventListener('click', () => {
      state[side] = blank(); update();
    });
  }
  root.querySelector('[data-act="swap"]').addEventListener('click', () => {
    [state.blue, state.gold] = [state.gold, state.blue]; update();
  });
  root.querySelector('[data-act="copy"]').addEventListener('click', (ev) => {
    const b = ev.currentTarget;
    navigator.clipboard?.writeText(location.href).then(() => {
      b.textContent = 'Link copied'; setTimeout(() => { b.textContent = 'Copy link'; }, 1500);
    });
  });
  const timeBox = root.querySelector('[data-act="then"]');
  timeBox.addEventListener('change', () => { timeMode = timeBox.checked; if (timeMode) loadHistory(); update(); });
  let fmtSel = 'bo5';
  root.querySelectorAll('[data-fmt]').forEach((b) => b.addEventListener('click', () => {
    fmtSel = b.dataset.fmt;
    root.querySelectorAll('[data-fmt]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    update();
  }));

  function showSlot(side, i) {
    const slot = sideEls[side].slots[i], id = state[side].ids[i], role = ROLES[i];
    const input = slot.querySelector('input');
    if (document.activeElement === input) return;
    const p = players.get(id), date = asOf(side), r = seatRating(id, role, date);
    input.value = id === 0 ? '' : p.name;
    input.placeholder = 'Average player';
    const info = slot.querySelector('.mu-info');
    const sw = seatWin(role, r.mu), lo = seatWin(role, r.mu - r.sigma), hi = seatWin(role, r.mu + r.sigma);
    let html;
    if (r.kind === 'avg') html = `<span class="muted">50% seat win</span>`;
    else if (r.kind === 'new' || r.kind === 'notyet') {
      const when = r.kind === 'notyet' ? ` before ${date}` : '';
      const from = r.mu ? `, starting from their 2016–2020 rating (${pct(sw)})` : ' (average)';
      html = `<span class="bad" title="No ${role} games${when}: rated as a new ${role}${from}, with wide uncertainty">new ${role}${when ? ' then' : ''}</span>`;
    }
    else html = `<b>${pct(sw)}</b> <span class="muted" title="Seat win range (±1 sd)">${pct(lo)}–${pct(hi)} · ${r.games} g</span>`;
    const link = id > 0 && PAGES.has(id) ? ` <a class="muted" href="players/${id}.html" title="Player page">↗</a>` : '';
    info.innerHTML = html + link;
  }

  function bar(p) {
    return `<div class="mu-bar" role="img" aria-label="Blue ${pct(p)}, gold ${pct(1 - p)}">`
      + `<span class="b" style="width:${(100 * p).toFixed(1)}%"></span><span class="g"></span></div>`;
  }

  function update() {
    for (const side of SIDES) {
      const s = sideEls[side];
      for (let i = 0; i < 5; i++) showSlot(side, i);
      s.label.textContent = state[side].label || (side === 'blue' ? 'Blue team' : 'Gold team');
      const di = s.el.querySelector('.mu-date');
      di.hidden = !timeMode;
      if (document.activeElement !== di.querySelector('input')) di.querySelector('input').value = state[side].date || D.data_end;
      const t = teamStrength(side);
      s.strength.textContent = `Strength ${t.mean >= 0 ? '+' : ''}${t.mean.toFixed(2)} ± ${Math.sqrt(t.varr).toFixed(2)}`;
    }
    timeBox.checked = timeMode;
    const msg = root.querySelector('.mu-time-msg');
    msg.textContent = !timeMode ? `Today's ratings (data through ${D.data_end}).`
      : !HIST ? 'Loading rating history…'
      : 'Each side uses ratings as they stood going into its date (a loaded team\'s event day).';
    const P = predict();
    const name = (s) => esc(state[s].label ? state[s].label.replace(/ · edited$/, '').replace(/ \(.*\)$/, '') : s === 'blue' ? 'Blue' : 'Gold');
    const fav = P.game >= 0.5 ? 'blue' : 'gold';
    const rows = [['Game', P.game, null], ['Best of 3', P.fmt.bo3.win, P.fmt.bo3.naive],
                  ['Best of 5', P.fmt.bo5.win, P.fmt.bo5.naive], ['Best of 7', P.fmt.bo7.win, P.fmt.bo7.naive]];
    const out = root.querySelector('.mu-out');
    out.innerHTML = `<div class="mu-head"><span class="pill blue">${name('blue')}</span><span class="pill gold">${name('gold')}</span></div>`
      + rows.map(([label, p, naive]) => `<div class="mu-row${label === 'Game' ? ' big' : ''}">`
        + `<span class="mu-p blue-t">${pct(p)}</span><div><div class="mu-fmt">${label}</div>${bar(p)}</div><span class="mu-p gold-t">${pct(1 - p)}</span>`
        + `</div>`).join('');
    const F = P.fmt[fmtSel], n = F.scores.length;
    const sc = [];
    F.scores.forEach((x, k) => sc.push([`${n}–${k}`, x, 'blue']));
    [...F.lose].reverse().forEach((x, j) => sc.push([`${n - 1 - j}–${n}`, x, 'gold']));
    const mx = Math.max(...sc.map((x) => x[1]));
    root.querySelector('.mu-scores').innerHTML = sc.map(([lab, x, s]) =>
      `<div class="mu-sc"><span class="mu-sc-l">${lab}</span><span class="mu-sc-bar ${s}" style="width:${(100 * x / mx).toFixed(1)}%"></span><span class="mu-sc-v">${pct(x)}</span></div>`).join('');
    const naive = P.fmt[fmtSel].naive;
    root.querySelector('.mu-note').innerHTML =
      `Scores are ${name('blue')}–${name('gold')}. ${name(fav)} ${P.game === 0.5 ? 'and the other side are even' : 'is favored'}: a ${pct(Math.max(P.game, 1 - P.game))} chance per game. `
      + `Series odds count the ten players' rating uncertainty once for the whole series, not once per game; `
      + `treating every game as an independent ${pct(P.game)} coin would give ${name('blue')} ${pct(naive)} in a ${fmtSel.replace('bo', 'best of ')}.`;
    writeHash();
  }

  readHash();
  if (timeMode) loadHistory();
  update();
})();
