/* Current Affairs Priority Desk — vanilla JS front-end */
(() => {
"use strict";
const EXAMS = ["cgl", "chsl", "bpsc", "bssc"];
const PAGE = 30;
const BAND_CLASS = { "Must read": "must", High: "high", Medium: "medium", Low: "low", Archive: "archive" };
const ICON_REFRESH = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 3v6h-6"/></svg>';
const state = {
config: null,
exam: localStorage.getItem("ca_exam") || "cgl",
overview: null,
top: [],
items: [],
total: 0,
offset: 0,
listSeq: 0,
loadingList: false,
loadingMore: false,
byId: new Map(),
expanded: new Set(),
modalId: null,
read: new Set(JSON.parse(localStorage.getItem("ca_read") || "[]").map(String)),
lastRunKey: null,
pollTimer: null,
refreshTimer: null,
refreshing: false,
filters: { q: "", topic: "", source: "", band: "", hours: "0", sort: "priority", unread: false },
};
if (!EXAMS.includes(state.exam)) state.exam = "cgl";
const $ = (id) => document.getElementById(id);
const esc = (v) =>
String(v == null ? "" : v)
.replace(/&/g, "&amp;")
.replace(/</g, "&lt;")
.replace(/>/g, "&gt;")
.replace(/"/g, "&quot;")
.replace(/'/g, "&#39;");
function toast(msg, ms = 3000) {
const el = $("toast");
el.textContent = msg;
el.classList.add("show");
clearTimeout(toast._t);
toast._t = setTimeout(() => el.classList.remove("show"), ms);
}
function saveRead() {
localStorage.setItem("ca_read", JSON.stringify([...state.read]));
}
function timeAgo(ts) {
if (!ts) return "unknown time";
const s = Math.max(0, Math.floor(Date.now() / 1000 - ts));
if (s < 90) return "just now";
if (s < 3600) return Math.round(s / 60) + "m ago";
if (s < 86400) return Math.round(s / 3600) + "h ago";
if (s < 86400 * 7) return Math.round(s / 86400) + "d ago";
return new Date(ts * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}
function fmtPct(v) {
const n = Number(v || 0);
return (Math.round(n * 10) / 10).toFixed(1) + "%";
}
function fmtPts(v) {
const n = Number(v || 0);
const r = Math.round(n * 10) / 10;
return (r > 0 ? "+" : "") + (Number.isInteger(r) ? r.toFixed(0) : r.toFixed(1));
}
async function api(path, opts) {
const res = await fetch(path, opts);
let data = null;
try { data = await res.json(); } catch (e) { data = null; }
if (!res.ok) {
const err = new Error((data && data.message) || `Request failed (${res.status})`);
err.status = res.status;
err.data = data;
throw err;
}
return data;
}
function examMeta() {
return (state.config && state.config.exams.find((e) => e.key === state.exam)) || { label: state.exam, color: "#5b8cff" };
}
function overviewHours() {
const h = parseInt(state.filters.hours, 10);
return h > 0 ? h : 336;
}
function windowLabel(hours) {
const h = Number(hours || 0);
if (h >= 336) return "14 days";
if (h >= 168) return "7 days";
return h + " hours";
}
function renderTabs() {
const tabs = $("tabs");
tabs.innerHTML = state.config.exams
.map(
(e) =>
`<button class="tab${e.key === state.exam ? " active" : ""}" role="tab" aria-selected="${e.key === state.exam}" data-exam="${esc(e.key)}" title="${esc(e.subtitle || "")}">${esc(e.label)}</button>`
)
.join("");
tabs.querySelectorAll(".tab").forEach((btn) => {
btn.addEventListener("click", () => selectExam(btn.dataset.exam));
});
}
function selectExam(exam) {
if (!EXAMS.includes(exam) || exam === state.exam) return;
state.exam = exam;
localStorage.setItem("ca_exam", exam);
state.expanded.clear();
state.filters.topic = "";
state.filters.source = "";
closeModal();
renderTabs();
loadAll();
}
function updateSyncUI(collection, lastRun) {
const note = $("syncNote");
const running = !!(collection && collection.running);
const mins = (state.config && state.config.refresh_minutes) || 30;
if (running) {
const started = collection.started_at ? new Date(collection.started_at) : null;
const secs = started ? Math.max(0, Math.round((Date.now() - started.getTime()) / 1000)) : 0;
note.innerHTML = `<strong>Refreshing feeds</strong><br>${esc(collection.trigger || "manual")} run, ${secs}s elapsed`;
return;
}
if (lastRun && lastRun.finished_at) {
const fin = new Date(lastRun.finished_at);
const ageMin = Math.max(0, Math.round((Date.now() - fin.getTime()) / 60000));
const ageTxt = ageMin < 1 ? "just now" : ageMin < 60 ? `${ageMin} min ago` : `${Math.round(ageMin / 60)} h ago`;
const stats = lastRun.status === "ok" ? `${lastRun.new_items} new items from ${lastRun.ok_sources} of ${lastRun.total_sources} feeds` : `run status: ${lastRun.status}`;
note.innerHTML = `<strong>Synced ${esc(ageTxt)}</strong><br>${esc(stats)}, auto every ${mins} min`;
} else {
note.innerHTML = `<strong>Not synced yet</strong><br>auto every ${mins} min`;
}
const btn = $("refreshBtn");
btn.disabled = running;
$("refreshIcon").innerHTML = running ? '<span class="spinner"></span>' : ICON_REFRESH;
$("refreshLabel").textContent = running ? "Refreshing" : "Refresh feeds";
}
function renderHero(ov) {
const m = ov.meta;
$("heroTitle").textContent = m.label;
$("heroTagline").textContent = [m.tagline, m.strategy].filter(Boolean).join(" ").trim();
$("heroWindow").textContent = windowLabel(ov.window_hours) + " window";
document.title = `${m.label}: CA Priority Desk`;
}
function renderStats(ov) {
const s = ov.stats || {};
const g = ov.global || {};
$("statMust").textContent = s.must_read ?? 0;
$("statMustSub").textContent = `72 or more, ${s.must_read_24h ?? 0} in the last 24h`;
$("statHigh").textContent = s.high_plus ?? 0;
$("statHighSub").textContent = "55 or more, includes must read";
$("statFresh").textContent = s.fresh_24h ?? 0;
$("statFreshSub").textContent = "score 26 or more, last 24h";
$("statTracked").textContent = s.active ?? 0;
$("statTrackedSub").textContent = `unique stories in ${windowLabel(ov.window_hours)}`;
$("statAvg").textContent = s.avg_score != null ? Number(s.avg_score).toFixed(1) : "–";
$("statTop").textContent = s.top_score != null ? Number(s.top_score).toFixed(1) : "–";
$("statTopSub").textContent = `${g.reps ?? 0} stories tracked across ${g.publishers ?? 0} publishers`;
}
function bars(items, opts = {}) {
const max = Math.max(...items.map((i) => i.pct || 0), 1);
return `<div class="bars">${items
      .map((i) => {
        const w = Math.max(2, Math.round(((i.pct || 0) / max) * 100));
        const delta = i.delta == null ? "" : i.delta >= 0 ? `<span class="delta-up">▲ ${Math.abs(i.delta).toFixed(1)}</span>` : `<span class="delta-down">▼ ${Math.abs(i.delta).toFixed(1)}</span>`;
        return `<div class="bar-row"><div class="bar-top"><b title="${esc(i.topic)}">${esc(i.topic)}</b><span class="pct">${fmtPct(i.pct)}${delta}</span></div><div class="bar-track"><div class="bar-fill ${opts.cls || ""}" style="width:${w}%"></div></div></div>`;
      })
      .join("")}</div>`;
}
function renderSnapshot(ov) {
const s = ov.snapshot;
const m = s.meta;
const weights = s.ranking_weights || [];
const rec = (s.recent && s.recent.items) || [];
const arch = s.archetypes || [];
const ents = s.top_entities || [];
const lag = s.lag || {};
const entRows = ents
.slice(0, 7)
.map(
(e) =>
`<div class="ent-row"><span class="en" title="${esc(e.name)}">${esc(e.name)}</span><span class="ec" title="${esc(e.count)} distinct PYQs, ${e.rows} rows, ${e.distinct_years} years">${esc(e.count)} Qs</span><span class="er">${e.distinct_years} yrs</span></div>`
)
.join("");
const strat = String(m.strategy || "")
.split(/(?<=\.)\s+/)
.filter(Boolean)
.map((x) => `<li>${esc(x)}</li>`)
.join("");
$("snapshotPanel").innerHTML = `
      <div class="panel">
        <h3>PYQ evidence: ${esc(m.short)}</h3>
        <p class="sub">${esc(s.weights_note || "")}</p>
        <details open>
          <summary>Topic weights in the ranking</summary>
          ${bars(weights.slice(0, 8))}
          <p class="sub" style="margin:8px 0 0">Each exam's top topic maps to 50 points, so all four exams stay on one 0 to 100 scale.</p>
        </details>
        <details open>
          <summary>Top recurring PYQ entities</summary>
          <div class="ent-list">${entRows || '<p class="lag-note">No entity data.</p>'}</div>
          <p class="sub" style="margin:8px 0 0">Qs = distinct CA questions naming the entity${state.exam === "bssc" ? " (blended prior: BSSC sample plus BPSC and CHSL)" : ""}.</p>
        </details>
        <details>
          <summary>Recent cycle mix (${esc(s.recent.phase)})</summary>
          ${bars(rec, { cls: "alt" })}
          <p class="sub" style="margin:8px 0 0">${s.recent.n} parsed CA questions in the latest cycle for this exam.</p>
        </details>
        <details>
          <summary>Recency lag of PYQ events</summary>
          <div class="lag-big">${fmtPct(lag.pct_01)}</div>
          <p class="lag-note">of dated question references point to events 0 to 1 year before the exam (${lag.within_01 || 0} of ${lag.dated || 0} dated Qs${state.exam === "bssc" ? ", shared group profile" : ""}; all-exam average ${fmtPct(lag.overall_pct_01)}).</p>
          <div class="pill-row"><span class="mini-pill">Previous calendar year is the biggest block</span><span class="mini-pill">News 24 to 48h old gets 10 to 8.5 points</span></div>
        </details>
        <details>
          <summary>Question archetypes</summary>
          ${bars(arch.map((a) => ({ topic: a.name, pct: a.pct })), { cls: "good" })}
          <p class="sub" style="margin:8px 0 0">Format mix of asked CA questions, pooled by exam group.</p>
        </details>
        <details>
          <summary>Exam strategy notes</summary>
          <ul class="strategy">${strat}</ul>
          <p class="sub" style="margin:8px 0 0">Coverage: ${esc(m.coverage_note || "")}</p>
        </details>
      </div>`;
}
function renderSources(ov) {
const h = ov.source_health || { total: 0, ok: 0, errors: 0 };
const sources = (ov.sources || []).slice().sort((a, b) => {
const rank = (s) => (s.status === "error" ? 0 : s.status === "ok" ? 1 : 2);
return rank(a) - rank(b) || (b.item_count || 0) - (a.item_count || 0);
});
const stateOf = (s) => (s.status === "ok" ? "ok" : s.status === "error" ? "error" : s.status === "empty" ? "empty" : "pending");
$("sourceSub").textContent = `${h.ok} of ${h.total} feeds returned items in the last run${h.errors ? `, ${h.errors} failing` : ""}. Each bubble is one feed.`;
$("sourceHealth").innerHTML = `<div class="omr" role="img" aria-label="${esc(h.ok + " of " + h.total + " feeds healthy")}">${sources
      .map((s) => {
        const st = stateOf(s);
        const note = s.error ? `${s.name}: ${s.error}` : `${s.name}: ${s.item_count} items fetched, ${s.new_count} new, ${s.duration_s}s`;
        return `<span class="omr-cell ${st}" title="${esc(note)}"></span>`;
      })
      .join("")}</div>`;
$("sourceList").innerHTML = sources
.map((s) => {
const st = stateOf(s);
const note = s.error ? `${s.name}: error, ${s.error}` : `${s.name}: ${s.item_count} items fetched, ${s.new_count} new, ${s.duration_s}s`;
return `<div class="src-row ${st === "error" ? "err" : ""}" title="${esc(note)}"><i class="dot ${st}"></i><span class="sn">${esc(s.name)}</span><span class="sc">${st === "error" ? "error" : s.item_count + " items"}</span></div>`;
})
.join("");
}
function renderFilterOptions(ov) {
const f = ov.filters || { topics: [], sources: [] };
const topicSel = $("topicSelect");
const sourceSel = $("sourceSelect");
const keepT = state.filters.topic;
const keepS = state.filters.source;
const topics = f.topics.slice();
if (keepT && !topics.includes(keepT)) topics.push(keepT);
const sources = f.sources.slice();
if (keepS && !sources.includes(keepS)) sources.push(keepS);
topicSel.innerHTML = `<option value="">All topics</option>` + topics.map((t) => `<option value="${esc(t)}">${esc(t)}</option>`).join("");
sourceSel.innerHTML = `<option value="">All sources</option>` + sources.map((t) => `<option value="${esc(t)}">${esc(t)}</option>`).join("");
topicSel.value = keepT;
sourceSel.value = keepS;
}
function renderFoot(ov) {
const lr = ov.last_run;
const when = lr && lr.finished_at ? new Date(lr.finished_at).toLocaleString() : "—";
const gen = new Date(ov.generated_at).toLocaleTimeString();
$("footNote").innerHTML = `Scores recomputed from PYQ findings on every collection. Last collection: ${esc(when)}. Page rendered ${esc(gen)}. Not affiliated with any exam body; headlines link to original publishers.`;
}
function remember(items) {
for (const it of items || []) state.byId.set(String(it.id), it);
}
function shortEnt(name) {
const s = String(name || "");
const cut = s.search(/\s*\(/);
return cut > 0 && s.length > 26 ? s.slice(0, cut) : s;
}
function chipsHtml(it, opts = {}) {
const b = it.breakdown || {};
const maxEnt = opts.compact ? 3 : 5;
const ents = (it.entities || []).filter((e) => !e.includes("(state-specific)" ));
const out = [];
if (it.topic) out.push(`<span class="chip topic" title="Topic: ${esc(it.topic)}">${esc(it.topic)}</span>`);
for (const e of ents.slice(0, maxEnt)) {
const info = ((b.entities || []).find((x) => x.name === e)) || null;
const tip = info ? `PYQ: ${info.pyq_count} Qs, ${info.pyq_rows} rows${info.in_title ? " · in headline" : " · summary only"}` : "PYQ entity";
out.push(`<span class="chip ent" title="${esc(e + " — " + tip)}">${esc(shortEnt(e))}</span>`);
}
if (ents.length > maxEnt) out.push(`<span class="chip more">+${ents.length - maxEnt}</span>`);
if (!opts.compact) {
for (const c of (it.cues || []).slice(0, 2)) out.push(`<span class="chip cue" title="Fact-trap cue worth ${fmtPts(c.points)} pts">${esc(c.label)}</span>`);
const pens = (it.noise || []).length;
if (pens) out.push(`<span class="chip pen" title="${esc(it.noise.map((n) => n.label).join("; "))}">noise −${Math.abs(Number(b.penalty_points || 0)).toFixed(0)}</span>`);
}
return out.join("");
}
function breakdownHtml(it) {
const b = it.breakdown || {};
const topic = b.topic || {};
const r = b.recency || {};
const src = b.source || {};
const row = (k, d, v, cls = "") => `<div class="scheme-row ${cls}"><span class="sk">${k}</span><span class="sd">${d}</span><span class="sv">${v}</span></div>`;
const rows = [];
const entNames = (b.entities || []).map((e) => `${esc(e.name)}${e.in_title ? "" : " (summary only)"}`).join(", ");
const cueNames = (b.cues || []).map((c) => esc(c.label)).join(", ");
const bonusNames = (b.bonuses || []).map((x) => esc(x.label)).join(", ");
const penNames = (b.penalties || []).map((x) => `${esc(x.label)} (${fmtPts(x.points)})`).join(", ");
rows.push(row("Topic", `${esc(topic.name || it.topic || "None")}, ${fmtPct(topic.weight_pct)} of PYQ topic weight${b.second_topic ? `, plus ${esc(b.second_topic.name)} (${fmtPts(b.second_topic.points)})` : ""}`, fmtPts(topic.points), "pos"));
rows.push(row("Past-question matches", entNames || "None matched", `${fmtPts(b.entity_points)} / 20`, (b.entities || []).length ? "pos" : "zero"));
rows.push(row("Question cues", cueNames || "None", `${fmtPts(b.cue_points)} / 12`, (b.cues || []).length ? "pos" : "zero"));
rows.push(row("Recency", esc(timeAgo(it.published_ts)), fmtPts(r.points), Number(r.points || 0) >= 0 ? "pos" : "neg"));
rows.push(row("Source authority", `${esc(it.publisher || "Unknown")}, ${esc(src.authority ?? "—")} of 10`, `${fmtPts(src.points)} / 8`, "pos"));
rows.push(row(`Exam bonus: ${esc(examMeta().label)}`, bonusNames || "None", fmtPts(b.bonus_points), (b.bonuses || []).length ? "pos" : "zero"));
rows.push(row("Noise penalties", penNames || "None", fmtPts(b.penalty_points), (b.penalties || []).length ? "neg" : "zero"));
const detail = (b.entities || [])
.map((e) =>
`<div class="bd-line"><span><b>${esc(e.name)}</b> appears in ${e.pyq_count} past question${Math.abs(e.pyq_count - 1) < 0.05 ? "" : "s"} for ${esc(examMeta().short)}${e.basis === "blended prior" ? " (blended prior)" : ""}, ${e.pyq_rows} rows${e.in_title ? "" : ", summary only ×0.45"}</span><span class="pts">${fmtPts(e.points)}</span></div>`
)
.join("");
const sum = [topic.points, b.entity_points, b.cue_points, r.points, src.points, b.bonus_points, b.penalty_points].map((x) => Number(x || 0)).reduce((a, x) => a + x, 0);
const raw = Number(b.raw_score ?? sum);
const totalNote = `topic ${fmtPts(topic.points)} + past questions ${fmtPts(b.entity_points)} + cues ${fmtPts(b.cue_points)} + recency ${fmtPts(r.points)} + source ${fmtPts(src.points)} + bonus ${fmtPts(b.bonus_points)} + penalties ${fmtPts(b.penalty_points)}${b.capped ? ", capped at 100" : ""}`;
return `<div class="scheme">
      <div class="scheme-row head"><span class="sk">Marking scheme</span><span class="sd">How the ${Number(it.score).toFixed(1)} was awarded</span><span class="sv">Marks</span></div>
      ${rows.join("")}
      ${row("Total", totalNote, raw.toFixed(1), "total")}
      ${detail ? `<div class="bd-lines">${detail}</div>` : ""}
    </div>`;
}
function whyText(it) {
const b = it.breakdown || {};
const bits = [];
if (b.topic) bits.push(`${b.topic.name} is ${fmtPct(b.topic.weight_pct)} of this exam's PYQ topic mix`);
const ents = b.entities || [];
if (ents.length) bits.push(`matches ${ents[0].name}${ents[0].pyq_count >= 1 ? ` (${ents[0].pyq_count} past Q${ents[0].pyq_count === 1 ? "" : "s"})` : ""}`);
if ((it.cues || []).length) bits.push(`contains fact-trap cue “${it.cues[0].label}”`);
if ((b.penalties || []).length) bits.push(`held back by ${b.penalties[0].label}`);
return bits.join("; ") + ".";
}
function renderTop(items) {
const grid = $("topGrid");
if (!items.length) {
grid.innerHTML = `<div class="empty" style="grid-column:1/-1;border:0"><strong>No scored stories yet.</strong>Use Refresh feeds to collect stories for this exam.</div>`;
return;
}
grid.innerHTML = items
.map((it, i) => {
const b = it.breakdown || {};
const bandCls = BAND_CLASS[it.band] || "archive";
const why = [];
if (b.topic) why.push(`<span class="mark topic">${esc(shortEnt(b.topic.name))}</span>`);
if ((b.entities || []).length) why.push(`<span class="mark ent">${esc(shortEnt(b.entities[0].name))}</span>`);
if ((b.penalties || []).length) why.push(`<span class="mark pen">noise ${fmtPts(b.penalty_points)}</span>`);
if (i === 0) {
return `<div class="pick lead band-${bandCls}" role="button" tabindex="0" data-band="${esc(it.band)}" data-id="${esc(it.id)}" aria-label="Open details: ${esc(it.title)}">
            <div class="pick-margin"><span class="pick-score">${Number(it.score).toFixed(1)}</span><span class="band-tag">${esc(it.band)}</span></div>
            <div class="pick-lead-body">
              <div class="pick-top"><span class="pick-rank">Top pick for ${esc(examMeta().short)}</span></div>
              <div class="pick-title">${esc(it.title)}</div>
              ${it.summary ? `<p class="pick-summary">${esc(it.summary)}</p>` : ""}
              <div class="pick-why">${why.join("")}</div>
              <div class="pick-meta"><span class="src">${esc(it.publisher || "Unknown source")}</span><span class="time">${esc(timeAgo(it.published_ts))}</span></div>
            </div>
          </div>`;
}
return `<div class="pick band-${bandCls}" role="button" tabindex="0" data-band="${esc(it.band)}" data-id="${esc(it.id)}" aria-label="Open details: ${esc(it.title)}">
          <span class="pick-rank">${i + 1}</span>
          <div class="pick-body">
            <div class="pick-title">${esc(it.title)}</div>
            <div class="pick-meta"><span class="src">${esc(it.publisher || "Unknown source")}</span><span class="time">${esc(timeAgo(it.published_ts))}</span></div>
          </div>
          <span class="pick-score">${Number(it.score).toFixed(1)}</span>
        </div>`;
})
.join("");
}
function cardHtml(it, expanded) {
const isRead = state.read.has(String(it.id));
const bandCls = BAND_CLASS[it.band] || "archive";
const also = (it.also_sources || []).length ? `<span class="also" title="Also covered by: ${esc(it.also_sources.join(", "))}">also covered by ${esc(it.also_sources.slice(0, 2).join(", "))}${it.also_sources.length > 2 ? ` and ${it.also_sources.length - 2} more` : ""}</span>` : "";
const summary = (it.summary || "").trim();
return `<article class="card band-${bandCls}${isRead ? " read" : ""}" data-id="${esc(it.id)}">
      <div class="card-main">
        <div class="score-col"><div class="score-num" title="Priority score ${Number(it.score).toFixed(1)} of 100">${Number(it.score).toFixed(1)}</div><span class="band-tag">${esc(it.band)}</span></div>
        <div class="card-body">
          <h3 class="card-title"><a href="${esc(it.url)}" target="_blank" rel="noopener noreferrer">${esc(it.title)}</a></h3>
          ${summary ? `<p class="card-summary">${esc(summary)}</p>` : ""}
          <div class="chips">${chipsHtml(it)}</div>
          <div class="card-meta"><span class="pub">${esc(it.publisher || "Unknown source")}</span><span class="time">${esc(timeAgo(it.published_ts))}</span>${also}</div>
        </div>
        <div class="card-actions">
          <button class="icon-btn${isRead ? " read-on" : ""}" type="button" data-act="read" aria-pressed="${isRead}" title="${isRead ? "Mark this story as unread" : "Mark this story as read"}">${isRead ? "Read ✓" : "Mark read"}</button>
          <button class="icon-btn" type="button" data-act="why" aria-expanded="${expanded}" title="Show the marking scheme for this score">${expanded ? "Hide marking scheme" : "Why this score"}</button>
        </div>
      </div>
      ${expanded ? `<div class="disclosure"><p class="why">${esc(whyText(it))}</p>${breakdownHtml(it)}</div>` : ""}
    </article>`;
}
function visibleItems() {
if (!state.filters.unread) return state.items;
return state.items.filter((it) => !state.read.has(String(it.id)));
}
function renderList() {
const list = $("list");
if (state.loadingList && !state.items.length) {
list.innerHTML = Array.from({ length: 6 }, () => '<div class="skeleton"></div>').join("");
$("loadMoreWrap").classList.add("hidden");
return;
}
const items = visibleItems();
if (!items.length) {
list.innerHTML = `<div class="empty"><strong>No stories match these filters.</strong>Clear the search, widen the time window, or switch the band to Everything.</div>`;
$("loadMoreWrap").classList.add("hidden");
updateResultNote();
return;
}
list.innerHTML = items.map((it) => cardHtml(it, state.expanded.has(String(it.id)))).join("");
const moreServer = state.items.length < state.total;
$("loadMoreWrap").classList.toggle("hidden", !moreServer);
$("loadMoreBtn").disabled = state.loadingMore;
$("loadMoreBtn").textContent = state.loadingMore ? "Loading…" : `Load more stories (${Math.max(0, state.total - state.items.length)} left)`;
updateResultNote();
}
function updateResultNote() {
const shown = visibleItems().length;
const loaded = state.items.length;
const hiddenRead = loaded - shown;
let txt = state.total > loaded ? `${shown} shown, ${loaded} loaded of ${state.total} matching` : `${shown} of ${state.total} matching`;
if (hiddenRead > 0) txt += `, ${hiddenRead} read hidden`;
$("resultNote").textContent = txt;
const h = parseInt(state.filters.hours, 10);
$("windowNote").textContent = h > 0 ? `Time window: last ${h < 48 ? h + " hours" : Math.round(h / 24) + " days"}` : "Time window: full 14-day retention";
$("listHint").textContent = `${examMeta().label}, ${state.filters.sort === "latest" ? "newest first" : "score order"}`;
$("topHint").textContent = `${windowLabel(overviewHours())} window, sorted by ${examMeta().short} score`;
}
function openModal(id) {
id = String(id);
const it = state.byId.get(id);
if (!it) return;
state.modalId = id;
const isRead = state.read.has(id);
const also = (it.also_sources || []).length ? `<span class="also">also covered by ${esc(it.also_sources.join(", "))}</span>` : "";
const bandCls = BAND_CLASS[it.band] || "archive";
$("modalRoot").innerHTML = `<div class="modal-backdrop" data-close="1">
      <div class="modal band-${bandCls}" role="dialog" aria-modal="true" aria-labelledby="modalTitle">
        <div class="modal-head">
          <div class="modal-score"><div class="n">${Number(it.score).toFixed(1)}</div><span class="band-tag">${esc(it.band)}</span></div>
          <div>
            <h2 id="modalTitle">${esc(it.title)}</h2>
            <div class="modal-meta"><span class="pub">${esc(it.publisher || "Unknown source")}</span><span>${esc(timeAgo(it.published_ts))}</span><span>${esc(it.topic || "Uncategorised")}</span>${also}</div>
          </div>
        </div>
        ${it.summary ? `<p class="modal-summary">${esc(it.summary)}</p>` : ""}
        <p class="why">${esc(whyText(it))}</p>
        ${breakdownHtml(it)}
        <div class="modal-actions">
          <a class="btn ink" href="${esc(it.url)}" target="_blank" rel="noopener noreferrer">Open article</a>
          <button class="btn" type="button" id="modalReadBtn" data-act="modal-read">${isRead ? "Read ✓" : "Mark as read"}</button>
          <button class="btn ghost modal-close" type="button" data-close="1">Close</button>
        </div>
      </div>
    </div>`;
document.body.style.overflow = "hidden";
const btn = $("modalReadBtn");
if (btn) btn.addEventListener("click", () => { toggleRead(id); });
}
function closeModal() {
state.modalId = null;
$("modalRoot").innerHTML = "";
document.body.style.overflow = "";
}
function toggleRead(id) {
if (state.read.has(id)) state.read.delete(id);
else state.read.add(id);
saveRead();
renderList();
const item = state.byId.get(id);
if (state.modalId === id && item) openModal(id);
toast(state.read.has(id) ? "Marked as read" : "Marked as unread", 1500);
}
async function loadOverview() {
const ov = await api(`/api/overview?exam=${encodeURIComponent(state.exam)}&hours=${overviewHours()}`);
if (ov.exam !== state.exam) return;
state.overview = ov;
state.top = ov.top || [];
remember(ov.top);
renderHero(ov);
renderStats(ov);
renderTop(state.top);
renderFilterOptions(ov);
renderSnapshot(ov);
renderSources(ov);
renderFoot(ov);
updateSyncUI(ov.collection, ov.last_run);
updateResultNote();
if (ov.last_run && ov.last_run.id) state.lastRunKey = ov.last_run.id;
if (ov.collection && ov.collection.running) {
state.refreshing = true;
startPolling();
}
}
async function loadList(reset = true) {
const seq = ++state.listSeq;
if (reset) {
state.items = [];
state.offset = 0;
state.loadingList = true;
state.loadingMore = false;
renderList();
} else {
state.loadingMore = true;
renderList();
}
const p = new URLSearchParams();
p.set("exam", state.exam);
p.set("limit", String(PAGE));
p.set("offset", String(reset ? 0 : state.offset));
p.set("sort", state.filters.sort);
if (state.filters.q) p.set("q", state.filters.q);
if (state.filters.topic) p.set("topic", state.filters.topic);
if (state.filters.source) p.set("source", state.filters.source);
if (state.filters.band) p.set("band", state.filters.band);
if (state.filters.hours && state.filters.hours !== "0") p.set("hours", state.filters.hours);
try {
const data = await api("/api/articles?" + p.toString());
if (seq !== state.listSeq) return;
const items = data.items || [];
remember(items);
state.items = reset ? items : state.items.concat(items);
state.total = items.length ? data.total : state.items.length;
state.offset = state.items.length;
state.loadingList = false;
state.loadingMore = false;
renderList();
} catch (err) {
if (seq !== state.listSeq) return;
state.loadingList = false;
state.loadingMore = false;
$("list").innerHTML = `<div class="empty"><strong>Could not load stories.</strong>${esc(err.message)}</div>`;
$("loadMoreWrap").classList.add("hidden");
toast("List error: " + err.message, 4000);
}
}
async function loadAll() {
try {
await Promise.all([loadOverview(), loadList(true)]);
} catch (err) {
toast("Could not reach dashboard server: " + err.message, 5000);
}
}
function startPolling() {
if (state.pollTimer) return;
state.pollTimer = setInterval(pollStatus, 2000);
}
function stopPolling() {
if (state.pollTimer) clearInterval(state.pollTimer);
state.pollTimer = null;
}
function showRunningUI(col) {
const btn = $("refreshBtn");
btn.disabled = true;
btn.classList.remove("primary");
$("refreshIcon").innerHTML = '<span class="spinner"></span>';
$("refreshLabel").textContent = "Refreshing…";
const started = col && col.started_at ? new Date(col.started_at) : null;
const secs = started ? Math.max(0, Math.round((Date.now() - started.getTime()) / 1000)) : 0;
$("syncNote").innerHTML = `<strong>Refreshing feeds…</strong><br>${esc((col && col.trigger) || "manual")} run · ${secs}s elapsed`;
}
async function doRefresh() {
if (state.refreshing) {
toast("A refresh is already running — hang tight.");
return;
}
try {
const r = await api("/api/refresh", { method: "POST" });
toast(r.message || "Refresh started.");
state.refreshing = true;
showRunningUI(r.collection || {});
startPolling();
} catch (err) {
if (err.status === 409) {
state.refreshing = true;
showRunningUI((err.data && err.data.collection) || {});
startPolling();
toast("A refresh is already running — waiting for it to finish.");
} else if (err.status === 429) {
const ra = (err.data && err.data.retry_after) || 5;
toast(`Feeds were refreshed moments ago. Reloading in ${Math.ceil(ra)}s…`);
setTimeout(() => loadAll(), ra * 1000 + 400);
} else {
toast("Refresh failed: " + err.message, 4500);
}
}
}
async function pollStatus() {
let s;
try {
s = await api("/api/refresh/status");
} catch (e) {
return;
}
const running = !!(s.collection && s.collection.running);
if (running) {
state.refreshing = true;
showRunningUI(s.collection);
return;
}
updateSyncUI(s.collection, s.last_run);
if (state.refreshing) {
state.refreshing = false;
stopPolling();
const lr = s.last_run;
const changed = lr && lr.id && lr.id !== state.lastRunKey;
if (changed) state.lastRunKey = lr.id;
if (changed) {
toast(
lr.status === "ok"
? `Feeds updated — ${lr.new_items} new items from ${lr.ok_sources}/${lr.total_sources} sources in ${Math.round(lr.duration_s || 0)}s.`
: `Refresh finished with status: ${lr.status}.`,
3800
);
}
await loadAll();
}
}
let bgBusy = false;
async function backgroundCheck() {
if (bgBusy || state.refreshing) return;
bgBusy = true;
try {
const s = await api("/api/refresh/status");
const running = !!(s.collection && s.collection.running);
if (running) {
state.refreshing = true;
showRunningUI(s.collection);
startPolling();
} else {
updateSyncUI(s.collection, s.last_run);
if (s.last_run && s.last_run.id && s.last_run.id !== state.lastRunKey) {
state.lastRunKey = s.last_run.id;
toast("Scheduled sync finished — reloading scores.", 2600);
await loadAll();
}
}
} catch (e) {
} finally {
bgBusy = false;
}
}
function syncControls() {
$("topicSelect").value = state.filters.topic;
$("sourceSelect").value = state.filters.source;
$("bandSelect").value = state.filters.band;
$("hoursSelect").value = state.filters.hours;
$("sortSelect").value = state.filters.sort;
$("unreadToggle").checked = state.filters.unread;
$("searchInput").value = state.filters.q;
$("searchWrap").classList.toggle("has-value", !!state.filters.q);
}
function wireEvents() {
let searchTimer = null;
$("searchInput").addEventListener("input", (e) => {
const v = e.target.value;
$("searchWrap").classList.toggle("has-value", !!v.trim());
clearTimeout(searchTimer);
searchTimer = setTimeout(() => {
state.filters.q = v.trim().slice(0, 120);
loadList(true);
}, 280);
});
$("searchClear").addEventListener("click", () => {
clearTimeout(searchTimer);
state.filters.q = "";
syncControls();
$("searchInput").focus();
loadList(true);
});
$("topicSelect").addEventListener("change", (e) => { state.filters.topic = e.target.value; loadList(true); });
$("sourceSelect").addEventListener("change", (e) => { state.filters.source = e.target.value; loadList(true); });
$("bandSelect").addEventListener("change", (e) => { state.filters.band = e.target.value; loadList(true); });
$("sortSelect").addEventListener("change", (e) => { state.filters.sort = e.target.value; loadList(true); });
$("hoursSelect").addEventListener("change", (e) => {
state.filters.hours = e.target.value;
loadOverview().catch((err) => toast("Overview error: " + err.message, 4000));
loadList(true);
if (state.overview) updateResultNote();
});
$("unreadToggle").addEventListener("change", (e) => { state.filters.unread = e.target.checked; renderList(); });
$("resetFilters").addEventListener("click", () => {
state.filters = { q: "", topic: "", source: "", band: "", hours: "0", sort: "priority", unread: false };
syncControls();
loadAll();
});
$("loadMoreBtn").addEventListener("click", () => {
if (!state.loadingMore) loadList(false);
});
$("refreshBtn").addEventListener("click", doRefresh);
$("topGrid").addEventListener("click", (e) => {
const pick = e.target.closest(".pick");
if (pick) openModal(pick.dataset.id);
});
$("topGrid").addEventListener("keydown", (e) => {
if (e.key !== "Enter" && e.key !== " ") return;
const pick = e.target.closest(".pick");
if (pick) { e.preventDefault(); openModal(pick.dataset.id); }
});
$("list").addEventListener("click", (e) => {
const card = e.target.closest(".card");
if (!card) return;
const id = card.dataset.id;
const btn = e.target.closest("button[data-act]");
if (btn) {
if (btn.dataset.act === "read") toggleRead(id);
else if (btn.dataset.act === "why") {
if (state.expanded.has(id)) state.expanded.delete(id);
else state.expanded.add(id);
renderList();
}
return;
}
const link = e.target.closest("a");
if (link && !state.read.has(id)) {
setTimeout(() => toggleRead(id), 0);
}
});
$("modalRoot").addEventListener("click", (e) => {
const backdrop = e.target.classList && e.target.classList.contains("modal-backdrop");
if (backdrop || e.target.closest(".modal-close")) closeModal();
});
document.addEventListener("keydown", (e) => {
if (e.key === "Escape" && state.modalId) closeModal();
});
document.addEventListener("visibilitychange", () => {
if (!document.hidden && !state.refreshing) backgroundCheck();
});
}
async function init() {
syncControls();
wireEvents();
try {
state.config = await api("/api/config");
if (!state.config.exams.some((e) => e.key === state.exam)) state.exam = state.config.exams[0].key;
renderTabs();
updateSyncUI(state.config.collection, state.config.last_run);
if (state.config.last_run && state.config.last_run.id) state.lastRunKey = state.config.last_run.id;
await loadAll();
if (state.config.collection && state.config.collection.running) {
state.refreshing = true;
startPolling();
}
setInterval(backgroundCheck, 30000);
} catch (err) {
$("heroTitle").textContent = "Cannot reach the dashboard server";
$("heroTagline").textContent = "Start it with `python dashboard/server.py`, then reload this page. (" + err.message + ")";
toast("Server unreachable: " + err.message, 6000);
}
}
init();
})();
