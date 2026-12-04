/**
 * Queen labels: the free backend of the site's "Who queened?" page (label.html, scripts/site_labels.py).
 *
 * A Google Sheet holds the answers; this script, deployed as a web app, appends what the page POSTs and
 * returns every answer on GET (the page shows them so people can agree; scripts/pull_queen_labels.py turns
 * them into data/known_queens.csv lines). Free, no server, and the sheet is the review log.
 *
 * Setup (once, ~5 minutes):
 *  1. Create a Google Sheet (any name). Extensions → Apps Script. Replace Code.gs with this file. Save.
 *  2. Deploy → New deployment → type "Web app". Execute as: Me. Who has access: Anyone. Deploy, authorize.
 *  3. Copy the web app URL (https://script.google.com/macros/s/…/exec) into site_src/label_config.json as
 *     "endpoint", commit and push: the site rebuilds and the page sends answers there.
 *  After editing this script, Deploy → Manage deployments → edit → Version: New version (the URL stays).
 *
 * The page posts text/plain (a CORS "simple request", so no preflight, which Apps Script can't answer).
 * Nobody signs in, so treat answers as tips: the pull script shows agreement and conflicts for review.
 */

const SHEET = "labels";
const COLUMNS = ["received", "tournament_id", "tournament", "team_id", "team", "kind", "queen_id", "queen", "note",
                 "by_id", "by_name", "client"];
const MAX_LABELS = 200;       // per request
const MAX_PER_HOUR = 400;     // labels per browser per hour
const KINDS = ["queen", "other", "switched"];

function sheet_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(SHEET);
  if (!sh) {
    sh = ss.insertSheet(SHEET);
    sh.appendRow(COLUMNS);
    sh.setFrozenRows(1);
  }
  return sh;
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

const str_ = (v, n) => String(v == null ? "" : v).replace(/[\r\n\t]+/g, " ").trim().slice(0, n || 100);
const int_ = v => (/^-?\d{1,9}$/.test(String(v)) ? Number(v) : null);
// a leading = + - @ would make the sheet read the cell as a formula
const cell_ = s => (/^[=+\-@]/.test(s) ? "'" + s : s);

function doPost(e) {
  let d;
  try { d = JSON.parse(e.postData.contents); } catch (err) { return json_({ ok: false, error: "bad json" }); }
  if (d.website) return json_({ ok: true, saved: 0 });                 // honeypot: bots fill every field
  const labels = Array.isArray(d.labels) ? d.labels.slice(0, MAX_LABELS) : [];
  const byName = str_(d.by_name, 60), client = str_(d.client, 20);
  if (!labels.length || !byName) return json_({ ok: false, error: "no labels or no name" });

  const cache = CacheService.getScriptCache(), ck = "rate:" + client;
  const used = Number(cache.get(ck) || 0);
  if (used + labels.length > MAX_PER_HOUR) return json_({ ok: false, error: "too many answers this hour" });

  const now = new Date().toISOString(), rows = [];
  for (const l of labels) {
    const tid = int_(l.tournament_id), team = int_(l.team_id), kind = str_(l.kind, 10);
    if (tid == null || team == null || KINDS.indexOf(kind) < 0) continue;
    const qid = kind === "queen" ? int_(l.queen_id) : null;
    if (kind === "queen" && qid == null) continue;
    rows.push([now, tid, cell_(str_(l.tournament)), team, cell_(str_(l.team)), kind, qid == null ? "" : qid,
               cell_(str_(l.queen, 60)), cell_(str_(l.note, 60)), int_(d.by_id) == null ? "" : int_(d.by_id),
               cell_(byName), client]);
  }
  if (!rows.length) return json_({ ok: false, error: "nothing valid to save" });
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    const sh = sheet_();
    sh.getRange(sh.getLastRow() + 1, 1, rows.length, COLUMNS.length).setValues(rows);
  } finally {
    lock.releaseLock();
  }
  cache.put(ck, String(used + rows.length), 3600);
  return json_({ ok: true, saved: rows.length });
}

// every answer, newest last; the browser id (client) stays in the sheet
function doGet() {
  const values = sheet_().getDataRange().getValues();
  const head = values.shift() || COLUMNS;
  const labels = values.map(r => {
    const o = {};
    head.forEach((h, i) => { if (h !== "client") o[h] = r[i] instanceof Date ? r[i].toISOString() : r[i]; });
    o.voter = String(r[head.indexOf("client")] || "").slice(0, 6);  // tells repeat answers from one browser apart
    return o;
  });
  return json_({ labels: labels });
}
