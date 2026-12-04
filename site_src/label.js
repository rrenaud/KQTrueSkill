// The queen labeller (label.html, built by scripts/site_labels.py). A player picks themselves, sees the
// tournaments they played where queens are unknown (most games to gain first), names who queened, and
// sends the answers to the Google Sheet behind apps_script/queen_labels.gs; without an endpoint it hands
// back data/known_queens.csv lines to paste into a GitHub edit.
(() => {
  const app = document.getElementById("lb-app"), who = document.getElementById("lb-who");
  const KQ_EDIT = "https://github.com/rrenaud/KQTrueSkill/edit/master/data/known_queens.csv";
  const OPEN_FIRST = 3;  // tournaments shown open; the rest load when opened
  const store = {
    get: (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
    set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
  };
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const key = (tid, team) => `${tid}:${team}`;
  let idx, me = null, pending = {}, tourCache = {};
  let answers = store.get("lb-answers", {});   // key -> answer not sent yet
  let sent = store.get("lb-sent", {});         // key -> answer sent from this browser
  const client = store.get("lb-client", null) || (() => { const c = Math.random().toString(36).slice(2, 12); store.set("lb-client", c); return c; })();

  fetch("label/index.json").then(r => r.json()).then(d => {
    idx = d;
    document.getElementById("lb-players").innerHTML = d.players.map(([id, n, sc]) =>
      `<option value="${esc(n)}${sc ? ` (${esc(sc)})` : ""} #${id}">`).join("");
    const byId = Object.fromEntries(d.players.map(p => [p[0], p]));
    const pick = () => {
      const m = /#(-?\d+)$/.exec(who.value.trim());
      if (m && byId[m[1]]) choose(+m[1], true);
    };
    who.addEventListener("change", pick);
    who.addEventListener("keydown", ev => { if (ev.key === "Enter") pick(); });
    loadPending();
    const q = +new URLSearchParams(location.search).get("p") || store.get("lb-me", null);
    if (q && byId[q]) choose(q, false); else app.innerHTML = '<p class="muted">Type your name above to see your tournaments.</p>';
  }).catch(() => { app.innerHTML = '<p class="bad">Couldn\'t load the tournament list.</p>'; });

  // answers already in the sheet, from anyone: shown on each team so people can agree instead of guessing
  function loadPending() {
    if (!idx.endpoint) return;
    fetch(idx.endpoint).then(r => r.json()).then(d => {
      pending = {};
      for (const l of d.labels || []) (pending[key(l.tournament_id, l.team_id)] ??= []).push(l);
      document.querySelectorAll(".lb-team").forEach(el => renderPending(el));
    }).catch(() => {});
  }

  function choose(pid, push) {
    me = pid;
    store.set("lb-me", pid);
    const p = idx.players.find(x => x[0] === pid);
    who.value = `${p[1]}${p[2] ? ` (${p[2]})` : ""} #${pid}`;
    if (!store.get("lb-name", "")) store.set("lb-name", p[1]);
    const url = new URL(location.href); url.searchParams.set("p", pid);
    history[push ? "pushState" : "replaceState"](null, "", url);
    render();
  }

  function render() {
    const mine = {};  // tid -> my team ids there
    for (const [tid, team] of idx.of[me] || []) (mine[tid] ??= []).push(team);
    const rows = Object.keys(mine).map(tid => {
      const [name, date, gain, teams] = idx.tours[tid];
      const own = mine[tid].filter(t => teams[t]);
      return { tid, name, date, gain, own, ownSolo: own.reduce((s, t) => s + teams[t][1], 0),
               ownQ: own.reduce((s, t) => s + teams[t][0], 0), nTeams: Object.keys(teams).length };
    }).sort((a, b) => b.gain - a.gain || b.ownSolo - a.ownSolo || b.date.localeCompare(a.date));
    const gain = rows.reduce((s, r) => s + r.gain, 0), solo = rows.reduce((s, r) => s + r.ownSolo, 0);
    const nOwn = rows.filter(r => r.own.length).length;
    app.innerHTML = `<div class="lb-sum">
<div class="stat"><b>${rows.length}</b><span class="muted">tournaments of yours with queens unknown</span></div>
<div class="stat"><b>${gain.toLocaleString()}</b><span class="muted">games they could add</span></div>
${solo ? `<div class="stat"><b>${solo.toLocaleString()}</b><span class="muted">count as soon as your own ${nOwn === 1 ? "team's queen is" : "teams' queens are"} named</span></div>` : ""}
</div>
<div class="games" id="lb-tours">${rows.map((r, i) => `<details class="lb-tour" data-tid="${r.tid}" data-own="${r.own.join(",")}"${i < OPEN_FIRST ? " open" : ""}>
<summary><b>${esc(r.name)}</b><span class="muted">${esc(r.date)} · ${r.nTeams} team${r.nTeams > 1 ? "s" : ""} to name${r.own.length ? " · <b>incl. yours</b>" : ""}</span>
<span class="gain">+${r.gain} games</span></summary><div class="body"><p class="muted">Loading…</p></div></details>`).join("")}</div>
${bar()}`;
    app.querySelectorAll(".lb-tour").forEach(d => {
      if (d.open) loadTour(d);
      d.addEventListener("toggle", () => d.open && loadTour(d));
    });
    wireBar();
  }

  function loadTour(d) {
    if (d.dataset.loaded) return;
    d.dataset.loaded = 1;
    const tid = d.dataset.tid;
    (tourCache[tid] ??= fetch(`label/t/${tid}.json`).then(r => r.json())).then(t => {
      const own = d.dataset.own ? d.dataset.own.split(",") : [];
      const ownAll = (idx.of[me] || []).filter(x => String(x[0]) === tid).map(x => String(x[1]));
      const played = tm => ownAll.reduce((s, o) => s + (tm.vs[o] || 0), 0);
      const teams = t.teams.map(tm => ({ ...tm, mine: own.includes(String(tm.id)), played: played(tm) }))
        .sort((a, b) => b.mine - a.mine || b.played - a.played || b.q - a.q);
      const top = teams.filter(tm => tm.mine || tm.played), rest = teams.filter(tm => !tm.mine && !tm.played);
      const sheets = (t.sheets || []).map(s => `<a href="${esc(s.url)}">Team sheet ↗</a>`).join("");
      d.querySelector(".body").innerHTML = `<div class="links">${sheets}<a href="${esc(t.url)}">HiveMind ↗</a>
<a href="tournaments/${tid}-check.html">Data check</a></div>
${top.map(tm => teamCard(t, tm)).join("")}
${rest.length ? `<details class="more"><summary>${top.length ? "Other teams" : "Teams"} at this tournament (${rest.length})</summary>${rest.map(tm => teamCard(t, tm)).join("")}</details>` : ""}`;
      d.querySelectorAll(".lb-team").forEach(el => { wireTeam(el, t); renderPending(el); });
    }).catch(() => { d.querySelector(".body").innerHTML = '<p class="bad">Couldn\'t load this tournament.</p>'; });
  }

  function teamCard(t, tm) {
    const k = key(t.id, tm.id), a = answers[k], s = sent[k];
    const ordered = [...tm.roster].sort((x, y) => (y[0] === tm.likely) - (x[0] === tm.likely) || (y[3] - x[3]) || ((y[2] ?? -1) - (x[2] ?? -1)));
    const opt = (value, label, hint, checked) => `<label><input type="radio" name="q-${k}" value="${esc(value)}"${checked ? " checked" : ""}>${label}${hint ? ` <span class="hint">${hint}</span>` : ""}</label>`;
    const hint = m => [m[0] === tm.likely ? "best guess" : "", m[3] ? `queen login ×${m[3]} here` : "",
                       m[2] != null ? `queens ${m[2]}% of rated games` : ""].filter(Boolean).join(" · ");
    const tag = tm.mine ? '<span class="tag major">your team</span>' : tm.played ? `<span class="tag">played you ×${tm.played}</span>` : "";
    const why = tm.likely != null && tm.why ? `<span class="muted">Best guess: ${esc(tm.roster.find(m => m[0] === tm.likely)?.[1] || "")}, ${esc(tm.why)}.</span>` : "";
    return `<div class="lb-team${tm.mine ? " mine" : ""}${s ? " done" : ""}" data-k="${k}" data-team="${tm.id}">
<h3>${esc(tm.name)} ${tag} <span class="muted">${tm.q} of ${tm.games} games missing${tm.solo ? ` · <span class="good">${tm.solo} count as soon as this queen is named</span>` : ""}</span></h3>
${s ? `<div class="good">Sent: ${esc(s.kind === "queen" ? s.queen : s.kind === "other" ? `someone else (${s.note})` : "queens switched")} ✓</div>` : ""}
<div class="lb-opts">${ordered.map(m => opt(m[0], esc(m[1]), hint(m), a?.kind === "queen" && a.queen_id === m[0])).join("")}
${opt("other", `Someone else: <input type="text" maxlength="60" placeholder="name" value="${esc(a?.kind === "other" ? a.note : "")}">`, "", a?.kind === "other")}
${opt("switched", "Queens switched", "", a?.kind === "switched")}
${a ? '<button type="button" class="lb-btn ghost" data-act="clear">Clear</button>' : ""}</div>
${why}<div class="lb-pending"></div></div>`;
  }

  function wireTeam(el, t) {
    const k = el.dataset.k, tm = t.teams.find(x => String(x.id) === el.dataset.team);
    const save = () => {
      const r = el.querySelector("input[type=radio]:checked");
      if (!r) return;
      const base = { tournament_id: t.id, tournament: t.name, team_id: tm.id, team: tm.name };
      if (r.value === "other") {
        const note = el.querySelector("input[type=text]").value.trim();
        if (!note) { delete answers[k]; } else answers[k] = { ...base, kind: "other", note };
      } else if (r.value === "switched") answers[k] = { ...base, kind: "switched" };
      else {
        const m = tm.roster.find(x => String(x[0]) === r.value);
        answers[k] = { ...base, kind: "queen", queen_id: m[0], queen: m[1].split(" (HiveMind account:")[0] };
      }
      store.set("lb-answers", answers);
      if (!el.querySelector("[data-act=clear]")) el.querySelector(".lb-opts").insertAdjacentHTML("beforeend", '<button type="button" class="lb-btn ghost" data-act="clear">Clear</button>');
      updateBar();
    };
    el.querySelectorAll("input[type=radio]").forEach(r => r.addEventListener("change", save));
    const txt = el.querySelector("input[type=text]");
    txt.addEventListener("focus", () => { el.querySelector('input[value="other"]').checked = true; });
    txt.addEventListener("input", save);
    el.addEventListener("click", ev => {
      if (ev.target.dataset.act === "clear") {
        delete answers[k]; store.set("lb-answers", answers);
        el.querySelectorAll("input[type=radio]").forEach(r => { r.checked = false; });
        txt.value = ""; ev.target.remove(); updateBar();
      } else if (ev.target.dataset.agree) {
        const r = el.querySelector(`input[type=radio][value="${ev.target.dataset.agree}"]`);
        if (r) { r.checked = true; save(); }
      }
    });
  }

  function renderPending(el) {
    const box = el.querySelector(".lb-pending"), ls = pending[el.dataset.k];
    if (!box || !ls?.length) return;
    const votes = {};
    for (const l of ls) {
      const label = l.kind === "queen" ? l.queen : l.kind === "other" ? `someone else (${l.note})` : "queens switched";
      (votes[label] ??= { by: [], id: l.kind === "queen" ? l.queen_id : null }).by.push(l.by_name || "someone");
    }
    box.innerHTML = "Already answered: " + Object.entries(votes).map(([label, v]) =>
      `<b>${esc(label)}</b> <span class="muted">(${esc([...new Set(v.by)].join(", "))})</span>` +
      (v.id != null ? ` <button type="button" class="lb-btn ghost" data-agree="${esc(v.id)}">Agree</button>` : "")).join(" · ");
  }

  function bar() {
    return `<div class="lb-bar" id="lb-bar"><span id="lb-count"></span>
<label>Your name <input id="lb-name" maxlength="60" value="${esc(store.get("lb-name", ""))}"></label>
<input class="lb-hp" id="lb-hp" tabindex="-1" autocomplete="off" aria-hidden="true">
<button type="button" id="lb-send">${idx.endpoint ? "Send" : "Make CSV lines"}</button><span id="lb-status" class="muted"></span>
<div id="lb-out" style="width:100%" hidden></div></div>`;
  }

  function wireBar() {
    document.getElementById("lb-name").addEventListener("input", ev => store.set("lb-name", ev.target.value.trim()));
    document.getElementById("lb-send").addEventListener("click", send);
    updateBar();
  }

  function updateBar() {
    const n = Object.keys(answers).length, c = document.getElementById("lb-count");
    if (!c) return;
    c.innerHTML = n ? `<b>${n}</b> answer${n > 1 ? "s" : ""} ready` : '<span class="muted">Pick who queened, then send.</span>';
    document.getElementById("lb-send").disabled = !n;
  }

  function csvCell(s) { s = String(s ?? ""); return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; }

  async function send() {
    const list = Object.entries(answers), status = document.getElementById("lb-status");
    const byName = document.getElementById("lb-name").value.trim();
    if (!list.length) return;
    if (!idx.endpoint) {  // no sheet yet: hand back known_queens.csv lines
      const day = new Date().toLocaleDateString("en-CA");  // local YYYY-MM-DD
      const lines = list.filter(([, a]) => a.kind === "queen").map(([, a]) =>
        [a.tournament_id, a.tournament, a.team, "", a.queen_id, a.queen, `${byName || "label.html"} ${day}`].map(csvCell).join(","));
      const notes = list.filter(([, a]) => a.kind !== "queen").map(([, a]) => `${a.tournament} / ${a.team}: ${a.kind === "other" ? `someone else (${a.note})` : "queens switched"}`);
      const out = document.getElementById("lb-out");
      out.hidden = false;
      out.innerHTML = `<p class="muted">Add these lines to the end of <a href="${KQ_EDIT}">data/known_queens.csv ↗</a> and propose the change.</p>
<textarea readonly>${esc(lines.join("\n"))}</textarea>${notes.length ? `<p class="muted">Not a single roster player, for the maintainer: ${esc(notes.join("; "))}</p>` : ""}`;
      return;
    }
    if (!byName) { status.textContent = "Add your name so the maintainer knows who answered."; document.getElementById("lb-name").focus(); return; }
    const btn = document.getElementById("lb-send");
    btn.disabled = true; status.textContent = "Sending…";
    try {
      // text/plain keeps this a simple request (no CORS preflight), which Apps Script web apps need
      const r = await fetch(idx.endpoint, { method: "POST", headers: { "Content-Type": "text/plain;charset=utf-8" },
        body: JSON.stringify({ labels: list.map(([, a]) => a), by_id: me, by_name: byName, client,
                               website: document.getElementById("lb-hp").value }) });
      const d = await r.json();
      if (!d.ok) throw new Error(d.error || "rejected");
      for (const [k, a] of list) { sent[k] = a; delete answers[k]; }
      store.set("lb-sent", sent); store.set("lb-answers", answers);
      status.innerHTML = `<span class="good">Sent ${list.length} — thank you!</span> They count from the next ratings refresh.`;
      document.querySelectorAll(".lb-tour[data-loaded]").forEach(d => { delete d.dataset.loaded; if (d.open) loadTour(d); });
      loadPending();
    } catch (err) {
      status.innerHTML = `<span class="bad">Couldn't send (${esc(err.message)}). Your answers are kept here; try again.</span>`;
    }
    updateBar();
  }

  addEventListener("popstate", () => {
    const q = +new URLSearchParams(location.search).get("p");
    if (q && idx?.of[q]) choose(q, false);
  });
})();
