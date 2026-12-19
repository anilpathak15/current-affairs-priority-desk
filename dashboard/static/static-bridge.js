/* Static (GitHub Pages) bridge: answers /api/* requests from JSON snapshot files
   in dashboard/data/static/. Loaded before app.js only by the static root index.html. */
(() => {
  "use strict";
  const BASE = "dashboard/data/static/";
  const EXAMS = ["cgl", "chsl", "bpsc", "bssc"];
  const cache = new Map();

  // Snapshot articles keep only fields the UI reads; cues and noise live in breakdown.
  function hydrate(it) {
    const b = it.breakdown || {};
    if (!it.cues) it.cues = b.cues || [];
    if (!it.noise) it.noise = b.penalties || [];
    return it;
  }

  async function getJson(name) {
    if (!cache.has(name)) {
      const res = await fetch(BASE + name, { cache: "no-cache" });
      if (!res.ok) throw new Error(`Missing snapshot file ${name} (${res.status})`);
      const data = await res.json();
      if (data && data.items) data.items.forEach(hydrate);
      cache.set(name, data);
    }
    return cache.get(name);
  }

  const num = (v, d) => {
    const n = parseInt(v, 10);
    return Number.isFinite(n) ? n : d;
  };
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(v, hi));
  const json = (data, status = 200) => ({
    ok: status >= 200 && status < 300,
    status,
    json: async () => data,
  });

  function filterArticles(items, p, exam, exportedAt) {
    const q = (p.get("q") || "").trim().toLowerCase().slice(0, 120);
    const topic = (p.get("topic") || "").trim();
    const source = (p.get("source") || "").trim();
    const band = (p.get("band") || "").trim().toLowerCase();
    const sort = (p.get("sort") || "").toLowerCase() === "latest" ? "latest" : "priority";
    const archive = ["1", "true", "yes"].includes((p.get("archive") || "").toLowerCase());
    const hours = clamp(num(p.get("hours"), 0), 0, 336);
    const limit = clamp(num(p.get("limit"), 30), 1, 100);
    const offset = Math.max(0, num(p.get("offset"), 0));

    const ranges = { must: [72, null], high: [55, 72], medium: [40, 55], low: [26, 40] };
    let minScore = null;
    let maxScore = null;
    let includeArchive = archive;
    if (band in ranges) [minScore, maxScore] = ranges[band];
    else if (band === "all") includeArchive = true;
    if (minScore === null && !includeArchive) minScore = 26;

    const nowTs = exportedAt ? Date.parse(exportedAt) / 1000 : Date.now() / 1000;
    const cutoff = hours > 0 ? nowTs - hours * 3600 : null;

    let rows = items.filter((it) => {
      const score = Number(it.score || 0);
      if (minScore !== null && score < minScore) return false;
      if (maxScore !== null && score >= maxScore) return false;
      if (topic && it.topic !== topic) return false;
      if (source && it.publisher !== source) return false;
      if (cutoff !== null && Number(it.published_ts || 0) < cutoff) return false;
      if (q) {
        const hay = `${it.title || ""}\n${it.summary || ""}\n${JSON.stringify(it.entities || [])}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    rows = rows.slice().sort((a, b) => {
      if (sort === "latest") return b.published_ts - a.published_ts || b.score - a.score;
      return b.score - a.score || b.published_ts - a.published_ts;
    });
    const total = rows.length;
    const page = rows.slice(offset, offset + limit);
    return json({
      exam,
      total,
      count: page.length,
      limit,
      offset,
      sort,
      filters: { q, topic, source, band, hours },
      items: page,
      generated_at: exportedAt || new Date().toISOString(),
    });
  }

  function buildOverview(ov, items, hours) {
    const nowTs = Date.parse(ov.exported_at) / 1000;
    const inWin = items.filter((it) => it.published_ts >= nowTs - hours * 3600);
    const eligible = inWin.filter((it) => it.score >= 26);
    const freshCut = nowTs - 86400;
    const stats = {
      active: eligible.length,
      must_read: eligible.filter((r) => r.score >= 72).length,
      high_plus: eligible.filter((r) => r.score >= 55).length,
      eligible: eligible.length,
      must_read_24h: eligible.filter((r) => r.score >= 72 && r.published_ts >= freshCut).length,
      avg_score: eligible.length ? eligible.reduce((a, r) => a + r.score, 0) / eligible.length : 0,
      top_score: eligible.length ? Math.max(...eligible.map((r) => r.score)) : 0,
      fresh_24h: eligible.filter((r) => r.published_ts >= freshCut).length,
      window_hours: hours,
    };
    const counts = {};
    for (const r of eligible) counts[r.topic] = (counts[r.topic] || 0) + 1;
    const topics = Object.entries(counts)
      .map(([topic, count]) => ({ topic, count, pct: eligible.length ? (100 * count) / eligible.length : 0 }))
      .sort((a, b) => b.count - a.count)
      .slice(0, 14);
    const top = eligible.slice().sort((a, b) => b.score - a.score || b.published_ts - a.published_ts).slice(0, 5);
    const filters = {
      topics: [...new Set(eligible.map((r) => r.topic).filter(Boolean))].sort(),
      sources: [...new Set(eligible.map((r) => r.publisher).filter(Boolean))].sort(),
    };
    return {
      ...ov,
      generated_at: ov.exported_at,
      window_hours: hours,
      stats,
      top,
      topics,
      filters,
      sources: [],
      source_health: { total: 0, ok: 0, errors: 0 },
    };
  }

  window.CA_STATIC = true;
  const realFetch = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    const url = typeof input === "string" ? input : (input && input.url) || "";
    if (!url.startsWith("/api/")) return realFetch(input, init);

    const u = new URL(url, location.href);
    const p = u.searchParams;
    const path = u.pathname;

    try {
      if (path === "/api/config") return json(await getJson("config.json"));

      if (path === "/api/sources") {
        const src = await getJson("sources.json");
        return json({ sources: src.sources, health: src.health, generated_at: new Date().toISOString() });
      }

      if (path === "/api/refresh/status") {
        const cfg = await getJson("config.json");
        return json({
          collection: { running: false, run_id: null, trigger: null, started_at: null, last_pipeline_error: null },
          last_run: cfg.last_run || null,
          refresh_minutes: cfg.refresh_minutes || 30,
          server_time: new Date().toISOString(),
        });
      }

      if (path === "/api/refresh") {
        return json(
          {
            started: false,
            reason: "static_snapshot",
            message: "This is a static GitHub Pages snapshot. Refresh works in the local app.",
            collection: { running: false },
            last_run: (await getJson("config.json")).last_run || null,
          },
          429
        );
      }

      if (path === "/api/overview") {
        const exam = EXAMS.includes(p.get("exam") || "") ? p.get("exam") : "cgl";
        const hours = clamp(num(p.get("hours"), 168), 1, 336);
        const [ov, arts, src] = await Promise.all([
          getJson(`overview-${exam}.json`),
          getJson(`articles-${exam}.json`),
          getJson("sources.json"),
        ]);
        const out = buildOverview(ov, arts.items, hours);
        out.sources = src.sources;
        out.source_health = src.health;
        return json(out);
      }

      if (path === "/api/articles") {
        const exam = EXAMS.includes(p.get("exam") || "") ? p.get("exam") : "cgl";
        const arts = await getJson(`articles-${exam}.json`);
        return filterArticles(arts.items, p, exam, arts.exported_at);
      }

      if (path === "/api/top") {
        const exam = EXAMS.includes(p.get("exam") || "") ? p.get("exam") : "cgl";
        const limit = clamp(num(p.get("limit"), 5), 1, 20);
        const hours = clamp(num(p.get("hours"), 168), 1, 336);
        const arts = await getJson(`articles-${exam}.json`);
        const items = buildOverview({ exported_at: arts.exported_at }, arts.items, hours).top.slice(0, limit);
        return json({ exam, items, window_hours: hours });
      }

      return json({ error: "not available in the static snapshot" }, 404);
    } catch (err) {
      return json({ error: String(err && err.message ? err.message : err) }, 500);
    }
  };
})();
