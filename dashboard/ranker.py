"""
PYQ-driven ranking engine for the Current Affairs Priority Desk.

Every news item is scored separately for each exam (SSC CGL, SSC CHSL, BPSC, BSSC)
using signals learned from the previous-year question analysis in /extracted:

  * topic weights taken from the exam's actual CA questions (blended with its latest
    available cycle so recent pattern shifts, e.g. SSC's sports surge, are reflected);
  * recurring PYQ entities (ISRO, Padma Awards, ICC events, ...) weighted by how often
    they appeared in that exam and across how many cycles;
  * classic CA question cues ("won", "appointed", "launched", "report", ...);
  * recency (the PYQ study showed 85-98% of dated CA comes from 0-1 years before the exam);
  * source authority;
  * exam-specific focus bonuses (Bihar/defence for BPSC & BSSC, budget/economy for CGL, etc.);
  * penalties for crime, celebrity gossip, political rhetoric, live blogs, listicles, etc.

The module is pure/stateless so both the collector and the API server can reuse it.
"""
from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ROOT = BASE_DIR.parent
EXTRACTED = ROOT / "extracted"
DATA_DIR = BASE_DIR / "data"

EXAM_ORDER = ["cgl", "chsl", "bpsc", "bssc"]

EXAMS = {
    "cgl": {
        "key": "cgl",
        "label": "SSC CGL",
        "short": "CGL",
        "subtitle": "Tier 1 · General Awareness",
        "tagline": "Sports, awards and budget numbers decide the CA edge.",
        "color": "#f59e0b",
        "group": "SSC CGL",
        "phase": "SSC CGL | 2023-24",
        "papers": 140,
        "gk": 3431,
        "ca": 502,
        "share": 14.6,
        "cycles": "2016, 2017, 2018, 2019, 2020, 2021, 2023, 2024",
        "coverage_note": "8 cycles parsed · 2022 scanned / missing",
        "strategy": "Sports + awards are ~47% of CGL CA. Budget, Economic Survey and report numbers are unusually important here.",
    },
    "chsl": {
        "key": "chsl",
        "label": "SSC CHSL",
        "short": "CHSL",
        "subtitle": "Tier 1 · General Awareness",
        "tagline": "The most 'fact-tracker' exam — awards and sports dominate.",
        "color": "#8b5cf6",
        "group": "SSC CHSL",
        "phase": "SSC CHSL | 2023-24",
        "papers": 205,
        "gk": 4532,
        "ca": 909,
        "share": 20.1,
        "cycles": "2017, 2018, 2019, 2020, 2021, 2023, 2024",
        "coverage_note": "7 cycles parsed · 2023 recovered via OCR",
        "strategy": "Awards + sports = ~47% of CHSL CA. Up to 12% of CA repeats across shifts, so solve all shifts of recent cycles.",
    },
    "bpsc": {
        "key": "bpsc",
        "label": "BPSC",
        "short": "BPSC",
        "subtitle": "CCE Prelims + TRE",
        "tagline": "Polity, defence/space and a distinct Bihar layer.",
        "color": "#10b981",
        "group": "BPSC",
        "phase": "BPSC | TRE (2023-24)",
        "papers": 152,
        "gk": 12871,
        "ca": 730,
        "share": 5.7,
        "cycles": "CCE 60–62 (2017), CCE 69th (2023), TRE 2023–24",
        "coverage_note": "TRE = 15 sittings; row counts include subject variants",
        "strategy": "Defence/space and science-tech are 2–3× more common than in SSC. 'Which ministry/organisation' and host/venue formats are heavy. Add 6 distinct Bihar CA facts + Bihar static GK.",
    },
    "bssc": {
        "key": "bssc",
        "label": "BSSC",
        "short": "BSSC",
        "subtitle": "Inter Level + CGL",
        "tagline": "SSC-style CA plus Bihar-specific facts.",
        "color": "#fb7185",
        "group": "BSSC",
        "phase": "BSSC | 2022",
        "papers": 3,
        "gk": 302,
        "ca": 11,
        "share": 3.6,
        "cycles": "Inter Level 2017, CGL 2022",
        "coverage_note": "Tiny parsed sample (3 papers, 11 CA Qs) — profile blended with SSC/BPSC priors",
        "strategy": "Use SSC national material + BPSC's Bihar layer together. The BSSC sample is too small to trust percentages alone, so the ranker uses a prior-blended profile.",
    },
}

EXAM_BY_GROUP = {v["group"]: k for k, v in EXAMS.items()}

# ---------------------------------------------------------------------------
# Load the PYQ analysis artifacts
# ---------------------------------------------------------------------------
_SUMMARY = json.loads((EXTRACTED / "ca_summary.json").read_text(encoding="utf-8"))
_PHASES = _SUMMARY.get("topics_by_phase", {})
_TOPICS_BY_GROUP = _SUMMARY.get("topics_by_group", {})
_ARCH_BY_GROUP = _SUMMARY.get("archetypes_by_group", {})
_LAG_BY_GROUP = _SUMMARY.get("lag_by_group", {})
_ARCH_OVERALL = _SUMMARY.get("archetypes", [])
_LAG_OVERALL = _SUMMARY.get("lag", {})

_ALL_TOPICS = sorted({t for items in _TOPICS_BY_GROUP.values() for t, _ in items})


def _share_map(pairs):
    total = sum(v for _, v in pairs) or 1
    return {k: 100.0 * v / total for k, v in pairs}


def _count_map(pairs):
    return {k: int(v) for k, v in pairs}


def _blend(weighted_profiles, smooth=0.35):
    """weighted_profiles: list of (share_dict, weight). Returns normalized % map."""
    out = {}
    for topic in _ALL_TOPICS:
        val = sum(w * prof.get(topic, 0.0) for prof, w in weighted_profiles)
        out[topic] = val + smooth
    total = sum(out.values())
    return {k: 100.0 * v / total for k, v in out.items()}


ALL_TIME = {}
RECENT = {}
RANK_WEIGHTS = {}

for _key in EXAM_ORDER:
    _meta = EXAMS[_key]
    ALL_TIME[_key] = _share_map(_TOPICS_BY_GROUP.get(_meta["group"], []))
    RECENT[_key] = _share_map(_PHASES.get(_meta["phase"], []))

RANK_WEIGHTS["cgl"] = _blend([(RECENT["cgl"], 0.55), (ALL_TIME["cgl"], 0.45)])
RANK_WEIGHTS["chsl"] = _blend([(RECENT["chsl"], 0.55), (ALL_TIME["chsl"], 0.45)])
RANK_WEIGHTS["bpsc"] = _blend([(RECENT["bpsc"], 0.70), (ALL_TIME["bpsc"], 0.30)])
# BSSC: too few questions; blend CHSL recent + BPSC recent + BSSC observed prior
RANK_WEIGHTS["bssc"] = _blend(
    [(RECENT["chsl"], 0.45), (RECENT["bpsc"], 0.25), (ALL_TIME["bssc"], 0.30)],
    smooth=0.5,
)

_EXAM_MAX_WEIGHT = {k: max(v.values()) for k, v in RANK_WEIGHTS.items()}

# ---------------------------------------------------------------------------
# Entity counts + patterns
# ---------------------------------------------------------------------------
ENTITY_COUNTS = {}
with (EXTRACTED / "ca_entities.csv").open(encoding="utf-8-sig", newline="") as _fh:
    for _row in csv.DictReader(_fh):
        ENTITY_COUNTS[_row["entity"]] = {
            "total": int(_row["ca_questions"] or 0),
            "cgl": int(_row["ssc_cgl"] or 0),
            "chsl": int(_row["ssc_chsl"] or 0),
            "bpsc": int(_row["bpsc"] or 0),
            "bssc": int(_row["bssc"] or 0),
            "distinct_years": int(_row["distinct_years"] or 0),
            "years": _row.get("years", ""),
        }

_ENTITY_PATTERNS = json.loads((DATA_DIR / "entity_patterns.json").read_text(encoding="utf-8"))
ENTITY_RX = [(e["name"], re.compile(e["pattern"], re.I)) for e in _ENTITY_PATTERNS]

# entities that are strongly defence / space themed (for the BPSC/BSSC focus bonus)
_DEFENCE_ENT_RE = re.compile(
    r"(ISRO|DRDO|Chandrayaan|Aditya|Gaganyaan|Mangalyaan|XPoSat|NavIC|BrahMos|Agni|Tejas|Rafale|Akash|Divyastra|Deep Ocean|PSLV|GSLV|DefExpo|Malabar|Agnipath|Arihant|INS Vikrant|Mission Shakti)",
    re.I,
)
_BUDGET_ENT_RE = re.compile(
    r"(Union Budget|Economic Survey|GST|RBI|SEBI|NITI Aayog|Human Development|Global Hunger|Global Innovation|Gender Gap|Multidimensional Poverty|Periodic Labour|Purchasing Managers|IMF|Disinvestment|Poverty)",
    re.I,
)


# distinct-question counts per entity/exam (from the de-duplicated CA corpus)
_PYQ_COUNTS = json.loads((DATA_DIR / "entity_pyq_counts.json").read_text(encoding="utf-8"))


def entity_exam_count(name, exam):
    """Effective PYQ entity weight-count used for scoring/display.

    Primary basis is DISTINCT CA questions (clusters) rather than raw rows, because
    BPSC TRE subject variants repeat the same question 10-30 times. A small row factor
    is added in _entity_points(). BSSC has only 11 CA questions, so we use a smoothed
    SSC + BPSC prior for BSSC.
    Returns (float count, basis_label)."""
    d = _PYQ_COUNTS.get(name)
    if not d:
        return 0.0, "unseen"
    if exam == "bssc":
        q = d.get("bssc_q", 0) + 0.30 * d.get("bpsc_q", 0) + 0.30 * d.get("chsl_q", 0)
        return q, "blended prior"
    return float(d.get(exam + "_q", 0)), "distinct Qs"


def _entity_rows(name, exam):
    d = _PYQ_COUNTS.get(name, {})
    if exam == "bssc":
        return d.get("bssc_rows", 0) + 0.30 * d.get("bpsc_rows", 0) + 0.30 * d.get("chsl_rows", 0)
    return d.get(exam + "_rows", 0)


def _entity_points(name, exam):
    count, _ = entity_exam_count(name, exam)
    d = _PYQ_COUNTS.get(name, {})
    years = d.get("distinct_years", 0)
    rows = _entity_rows(name, exam)
    if count > 0:
        return min(
            9.0,
            1.15 * math.log2(1.0 + count)
            + 0.35 * math.log2(1.0 + rows)
            + 0.45 * math.log2(1.0 + years)
            + 0.8,
        )
    # matched an entity with PYQ presence in other exams / known entity
    return 0.45 if d.get("total_rows", 0) > 0 else 0.25


from rank_patterns import (  # noqa: E402
    TOPIC_PRIORITY, _TOPIC_PATTERN_SRC, TOPIC_RX, CUE_RULES, NOISE_CRIME_HARD, NOISE_CRIME_SOFT, NOISE_ENTERTAINMENT, NOISE_RHETORIC, NOISE_COURT_PROCEDURE, NOISE_US_LOCAL, NOISE_LIVE, NOISE_LISTICLE, NOISE_OPINION, NOISE_ENT_FLUFF, NOISE_CORPORATE, NOISE_SPORT_LIVE, SPORT_RESULT, SPORT_PREVIEW,
)


def _clean(s):
    return re.sub(r"\s+", " ", (s or "")).strip()


# ---------------------------------------------------------------------------
# Feature extraction
# ---------------------------------------------------------------------------
def extract_features(title, summary=""):
    title = _clean(title)
    summary = _clean(summary)
    if summary.lower() == title.lower():
        summary = ""
    text = f"{title} {summary}".strip()

    hits = {}
    for topic, rx in TOPIC_RX.items():
        th = len(rx.findall(title))
        sh = len(rx.findall(summary)) if summary else 0
        if topic == "Bihar Current Affairs" and not th:
            # incidental Bihar mentions in a summary should not reclassify the story
            continue
        if th or sh:
            hits[topic] = 2.0 * min(th, 3) + 1.0 * min(sh, 3)
    if not hits:
        hits = {"General / Other": 0.1}
    ranked_topics = sorted(
        hits.items(),
        key=lambda kv: (-kv[1], TOPIC_PRIORITY.index(kv[0]) if kv[0] in TOPIC_PRIORITY else 99),
    )
    top_topic = ranked_topics[0][0]
    max_hit = ranked_topics[0][1] or 1.0
    topics = [
        {"name": t, "raw": round(v, 2), "rel": round(v / max_hit, 3)}
        for t, v in ranked_topics[:4]
    ]

    entities = []
    title_entities = []
    for name, rx in ENTITY_RX:
        if rx.search(text):
            entities.append(name)
            if rx.search(title):
                title_entities.append(name)
    entities = entities[:14]
    title_entities = title_entities[:14]

    cues = []
    cue_text = text
    for label, rx, pts in CUE_RULES:
        if rx.search(cue_text):
            cues.append({"label": label, "points": pts, "raw_points": pts})

    # Noise / penalty cues
    noise = []
    if NOISE_CRIME_HARD.search(text):
        noise.append({"label": "local crime / accident / court-crime story", "points": -22})
    elif NOISE_CRIME_SOFT.search(text):
        noise.append({"label": "policing / protest / disturbance", "points": -7})
    if NOISE_ENTERTAINMENT.search(text):
        fluff_title = bool(NOISE_ENT_FLUFF.search(title))
        if top_topic in ("Awards & Honours", "Books, Days & Themes", "Obituaries & Persons"):
            if fluff_title and top_topic != "Obituaries & Persons":
                noise.append({"label": "entertainment / celebrity angle", "points": -13})
            else:
                noise.append({"label": "entertainment / celebrity angle", "points": -3})
        else:
            noise.append({"label": "entertainment / celebrity news", "points": -18 if fluff_title else -10})
    if NOISE_CORPORATE.search(text):
        noise.append({"label": "corporate / PR / market story", "points": -7})
    if NOISE_RHETORIC.search(text):
        strong_event = any(
            k in text.lower()
            for k in ("appointed", "launched", "inaugurated", "bill passed", "verdict", "budget", "election result", "wins", "won")
        )
        noise.append({"label": "political rhetoric / reaction", "points": -2 if strong_event else -8})
    if NOISE_LIVE.search(text):
        noise.append({"label": "live blog / rolling updates", "points": -6})
    if NOISE_LISTICLE.search(text):
        noise.append({"label": "listicle / how-to / affiliate-style", "points": -9})
    if NOISE_OPINION.search(text):
        noise.append({"label": "opinion / commentary", "points": -4})
    if NOISE_COURT_PROCEDURE.search(text) and top_topic in ("National / Polity / Governance", "Elections & Polity"):
        noise.append({"label": "court procedure / adjournment / plea", "points": -7})
    if NOISE_US_LOCAL.search(text) and top_topic != "Bihar Current Affairs":
        noise.append({"label": "US / foreign local story", "points": -8})
    # sports previews / quotes / features (no result or hard fact in the headline)
    if top_topic == "Sports" or (len(topics) > 1 and topics[1]["name"] == "Sports" and topics[1]["rel"] >= 0.8):
        title_strong = SPORT_RESULT.search(title)
        fluff_title = bool(
            SPORT_PREVIEW.search(title)
            or re.search(r"\?\s*$", title)
            or re.match(r"^\s*[\"“”'‘’]", title)
        )
        fluff_text = bool(SPORT_PREVIEW.search(text))
        if not title_strong:
            if fluff_title or fluff_text:
                noise.append({"label": "sports preview / quote / feature (no exam fact)", "points": -12})
            else:
                noise.append({"label": "sports colour piece (no result/fact cue)", "points": -6})
        elif fluff_title and re.search(
            r"\b(says?|said|praises?|masterclass|lights up|looks? forward|ahead of|preview|opportunity|awaits?|decider|feel|feels|confident)\b",
            title,
            re.I,
        ) and not re.search(r"\b(won|wins|beat|beats|defeated|lifted|clinched|crushed|thrashed|retained|regained|crowned|medals?)\b", title, re.I):
            noise.append({"label": "sports quote / feature around a soft peg", "points": -8})
        if NOISE_SPORT_LIVE.search(title) and not re.search(
            r"\b(won|wins|beat|beats|defeated|clinch(?:ed|es)?|lift(?:ed|s)?|crowned|"
            r"win the series|wins? the (?:series|title|trophy)|level the series|series (?:win|level|drawn)|champions?)\b",
            title,
            re.I,
        ):
            noise.append({"label": "live match update / session report", "points": -8})
    if top_topic == "General / Other" and not entities:
        noise.append({"label": "off-syllabus / general news", "points": -8})

    return {
        "title": title,
        "summary": summary,
        "topics": topics,
        "top_topic": top_topic,
        "entities": entities,
        "title_entities": title_entities,
        "cues": cues,
        "noise": noise,
        "has_topic_signal": hits != {"General / Other": 0.1},
    }


# ---------------------------------------------------------------------------
# Individual exam scoring
# ---------------------------------------------------------------------------
def score_article(features, exam, published_ts, authority, now_ts):
    """Return dict(score, raw_score, band, breakdown) for one article/exam."""
    weights = RANK_WEIGHTS[exam]
    topics = features["topics"]
    top = topics[0]
    second = topics[1] if len(topics) > 1 else None

    max_w = _EXAM_MAX_WEIGHT.get(exam) or 1.0
    top_weight = weights.get(top["name"], 0.15)
    # The exam's highest-weighted topic always maps to 50 points, keeping CGL
    # (top topic ~25%) and BPSC (top topic ~16% but spread wider) on one scale.
    second_pts = 0.0
    if second and second["rel"] >= 0.34:
        sw = weights.get(second["name"], 0.0)
        second_pts = 12.5 * (sw / max_w) * second["rel"]
    topic_pts = round(50.0 * (top_weight / max_w) + second_pts, 2)

    # entities (full points when named in the headline, reduced when only
    # mentioned in the summary)
    title_entities = set(features.get("title_entities") or [])
    ent_list = []
    seen = set()
    for name in features["entities"]:
        if name in seen:
            continue
        seen.add(name)
        cnt, basis = entity_exam_count(name, exam)
        in_title = name in title_entities
        full_pts = _entity_points(name, exam)
        pts = round(full_pts if in_title else 0.45 * full_pts, 2)
        ent_list.append(
            {
                "name": name,
                "pyq_count": round(cnt, 1),
                "pyq_rows": int(round(_entity_rows(name, exam))),
                "basis": basis,
                "in_title": in_title,
                "points": pts,
            }
        )
    ent_list.sort(key=lambda x: -x["points"])
    ent_list = ent_list[:6]
    ent_pts = round(min(20.0, sum(e["points"] for e in ent_list)), 2)

    # cues (cap 12)
    cue_list = []
    cue_pts = 0.0
    for c in features["cues"]:
        if cue_pts >= 12.0:
            break
        add = min(c["points"], 12.0 - cue_pts)
        cue_list.append({"label": c["label"], "points": add})
        cue_pts += add
    cue_pts = round(cue_pts, 2)

    # recency
    age_h = max(0.0, (now_ts - float(published_ts or now_ts)) / 3600.0)
    if age_h <= 18:
        rec_pts = 10.0
    elif age_h <= 36:
        rec_pts = 8.5
    elif age_h <= 60:
        rec_pts = 6.5
    elif age_h <= 96:
        rec_pts = 4.5
    elif age_h <= 168:
        rec_pts = 2.0
    elif age_h <= 336:
        rec_pts = 0.5
    else:
        rec_pts = -2.0
    rec_pts = round(rec_pts, 2)

    source_pts = round(min(8.0, float(authority or 4.5) * 0.8), 2)

    # exam-specific bonuses
    bonuses = []
    topic_name = top["name"]
    is_bihar = topic_name == "Bihar Current Affairs" or "Bihar (state-specific)" in title_entities
    has_defence_entity = any(_DEFENCE_ENT_RE.search(n) for n in title_entities)
    has_budget_entity = any(_BUDGET_ENT_RE.search(n) for n in title_entities)
    if exam in ("bpsc", "bssc"):
        if is_bihar:
            bonuses.append({"label": "Bihar layer (BPSC/BSSC-specific)", "points": 7.0})
        if has_defence_entity or topic_name == "Defence & Space":
            bonuses.append({"label": "Defence / space depth valued by BPSC", "points": 2.0})
    if exam == "cgl":
        if topic_name in ("Economy, Budget & Reports", "Schemes, Policies & Programmes") or has_budget_entity:
            bonuses.append({"label": "CGL budget / report edge", "points": 3.0})
        elif topic_name in ("Sports", "Awards & Honours"):
            bonuses.append({"label": "CGL sports + awards core", "points": 1.0})
    if exam == "chsl":
        if topic_name in ("Sports", "Awards & Honours"):
            bonuses.append({"label": "CHSL fact-tracker core", "points": 2.0})
    if exam == "bssc":
        if is_bihar:
            bonuses.append({"label": "Bihar layer (BPSC/BSSC-specific)", "points": 7.0})
        elif topic_name in ("Awards & Honours", "Sports", "Science, Tech & Health", "Environment & Climate", "Economy, Budget & Reports"):
            bonuses.append({"label": "SSC-style BSSC pattern", "points": 2.0})
    bonus_pts = round(sum(b["points"] for b in bonuses), 2)

    # penalties
    penalty_list = []
    if features["noise"]:
        # cap penalty magnitude at 45
        remaining = 45.0
        for n in features["noise"]:
            mag = min(abs(n["points"]), remaining)
            if mag <= 0:
                break
            penalty_list.append({"label": n["label"], "points": -mag})
            remaining -= mag
    penalty_pts = round(sum(p["points"] for p in penalty_list), 2)

    raw = topic_pts + ent_pts + cue_pts + rec_pts + source_pts + bonus_pts + penalty_pts
    raw = round(raw, 2)
    score = round(max(0.0, min(100.0, raw)), 1)

    if score >= 72:
        band = "Must read"
    elif score >= 55:
        band = "High"
    elif score >= 40:
        band = "Medium"
    elif score >= 26:
        band = "Low"
    else:
        band = "Archive"

    breakdown = {
        "score": score,
        "raw_score": raw,
        "capped": raw > 100.0,
        "band": band,
        "topic": {
            "name": topic_name,
            "weight_pct": round(top_weight, 1),
            "points": topic_pts,
            "raw": top["raw"],
        },
        "second_topic": (
            {"name": second["name"], "weight_pct": round(weights.get(second["name"], 0.0), 1), "points": round(second_pts, 2), "rel": second["rel"]}
            if second and second_pts > 0
            else None
        ),
        "entities": ent_list,
        "entity_points": ent_pts,
        "cues": cue_list,
        "cue_points": cue_pts,
        "recency": {"hours": round(age_h, 1), "points": rec_pts},
        "source": {"authority": float(authority or 4.5), "points": source_pts},
        "bonuses": bonuses,
        "bonus_points": bonus_pts,
        "penalties": penalty_list,
        "penalty_points": penalty_pts,
    }
    return {"score": score, "band": band, "raw_score": raw, "breakdown": breakdown}


# ---------------------------------------------------------------------------
# Authority lookup
# ---------------------------------------------------------------------------
PUBLISHER_AUTHORITY = {
    "press information bureau": 10.0,
    "pib": 10.0,
    "the hindu": 8.5,
    "indian express": 8.0,
    "the indian express": 8.0,
    "livemint": 7.5,
    "mint": 7.5,
    "business standard": 7.5,
    "hindustan times": 7.0,
    "the times of india": 6.5,
    "times of india": 6.5,
    "toi": 6.5,
    "ndtv": 6.5,
    "wikipedia current events": 7.0,
    "wikipedia": 7.0,
    "gktoday": 5.5,
    "drishti ias": 5.5,
}

DEFAULT_AUTHORITY = 4.5


def authority_for(publisher, fallback=DEFAULT_AUTHORITY):
    if not publisher:
        return fallback
    p = publisher.strip().lower()
    if p in PUBLISHER_AUTHORITY:
        return PUBLISHER_AUTHORITY[p]
    for key, val in PUBLISHER_AUTHORITY.items():
        if key in p or p in key:
            return val
    return fallback


# ---------------------------------------------------------------------------
# Snapshot helpers (for the API / frontend "PYQ lens")
# ---------------------------------------------------------------------------
def _lag_share(lag_dict):
    if not lag_dict:
        return {"pct_01": 0.0, "dated": 0, "label": "0–1 year"}
    dated = sum(
        v
        for k, v in lag_dict.items()
        if k not in ("no year in stem", "-1", "<-1 (future/other)")
    )
    within = lag_dict.get("0", 0) + lag_dict.get("1", 0)
    return {
        "pct_01": round(100.0 * within / dated, 1) if dated else 0.0,
        "dated": int(dated),
        "within_01": int(within),
        "label": "0–1 year before exam",
    }


def _entity_display(name, exam):
    cnt, basis = entity_exam_count(name, exam)
    c = ENTITY_COUNTS.get(name, {})
    return {
        "name": name,
        "count": round(cnt) if basis == "blended prior" else int(round(cnt)),
        "exact_count": round(cnt, 1),
        "rows": int(round(_entity_rows(name, exam))),
        "basis": basis,
        "total": c.get("total", 0),
        "cgl": c.get("cgl", 0),
        "chsl": c.get("chsl", 0),
        "bpsc": c.get("bpsc", 0),
        "bssc": c.get("bssc", 0),
        "distinct_years": c.get("distinct_years", 0),
    }


def profile_snapshot(exam):
    meta = EXAMS[exam]
    group = meta["group"]
    arch_counts = _ARCH_BY_GROUP.get(group, [])
    arch_total = sum(v for _, v in arch_counts) or 1
    archetypes = [
        {"name": n, "count": int(v), "pct": round(100.0 * v / arch_total, 1)}
        for n, v in arch_counts[:8]
    ]
    if exam == "bssc":
        # for archetypes/show a combined prior note when sample tiny
        pass
    lag = _lag_share(_LAG_BY_GROUP.get(group, {}))
    lag_all = _lag_share(_LAG_OVERALL)

    # top entities ranked by the same PYQ weight used in scoring (distinct Qs + rows + cycles)
    ent_ranked = sorted(
        ((name, _entity_points(name, exam)) for name in ENTITY_COUNTS),
        key=lambda kv: -kv[1],
    )[:10]
    top_entities = [_entity_display(name, exam) for name, _ in ent_ranked]

    # recent shift: top topics in the latest phase vs all-time
    recent_items = []
    for topic, pct in sorted(RECENT[exam].items(), key=lambda kv: -kv[1])[:8]:
        recent_items.append(
            {
                "topic": topic,
                "pct": round(pct, 1),
                "delta": round(pct - ALL_TIME[exam].get(topic, 0.0), 1),
            }
        )
    all_items = [
        {"topic": t, "pct": round(p, 1)}
        for t, p in sorted(ALL_TIME[exam].items(), key=lambda kv: -kv[1])
    ]
    blend_items = [
        {"topic": t, "pct": round(p, 1)}
        for t, p in sorted(RANK_WEIGHTS[exam].items(), key=lambda kv: -kv[1])
    ]
    phase_pairs = _PHASES.get(meta["phase"], [])
    phase_n = sum(v for _, v in phase_pairs)

    return {
        "exam": exam,
        "meta": {
            "key": exam,
            "label": meta["label"],
            "short": meta["short"],
            "subtitle": meta["subtitle"],
            "tagline": meta["tagline"],
            "color": meta["color"],
            "strategy": meta["strategy"],
            "papers": meta["papers"],
            "gk": meta["gk"],
            "ca": meta["ca"],
            "share": meta["share"],
            "cycles": meta["cycles"],
            "coverage_note": meta["coverage_note"],
        },
        "all_time_topics": all_items,
        "recent": {
            "phase": meta["phase"],
            "n": int(phase_n),
            "items": recent_items,
        },
        "ranking_weights": blend_items,
        "top_entities": top_entities,
        "archetypes": archetypes,
        "lag": {**lag, "overall_pct_01": lag_all["pct_01"]},
        "weights_note": (
            "BSSC profile blends CHSL recent (45%), BPSC recent (25%) and the BSSC sample (30%) because only 11 BSSC CA questions were parsed."
            if exam == "bssc"
            else "Ranking weights blend the exam's latest parsed cycle (55–70%) with its all-time topic mix."
        ),
    }


if __name__ == "__main__":
    # Quick self-test
    for k in EXAM_ORDER:
        snap = profile_snapshot(k)
        print(k, "top weights:", [(x["topic"], x["pct"]) for x in snap["ranking_weights"][:5]])
        print("   top entities:", [(e["name"], e["count"]) for e in snap["top_entities"][:5]])
        print("   lag 0-1:", snap["lag"])
    f = extract_features("ISRO successfully tests Gaganyaan parachute system", "The Indian Space Research Organisation completed the test on Saturday.")
    for k in EXAM_ORDER:
        r = score_article(f, k, 1_700_000_000, 8.5, 1_700_000_000 + 3600 * 5)
        print(k, r["score"], r["band"], r["breakdown"]["topic"]["name"], r["breakdown"]["entity_points"])
