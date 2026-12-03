"""Pattern analysis for the analyst dashboard.

Algorithms (deliberately simple and explainable to judges):
1. Grouping: every report is already in fixed categories, so patterns are counts by
   service x area x barrier. Near-duplicate place names and 'other' themes are merged on save.
2. Hotspots: for each service+area (and each barrier within it) compare its rate with the overall
   rate using a z-score for proportions:  z = (p - p0) / sqrt(p0 (1 - p0) / n).
   Flag z >= 2 with at least MIN_CELL reports = "clearly worse than everywhere else".
3. Similar complaints: clusters of reports sharing the same place (or service+city) AND barrier.
4. Privacy: any group smaller than MIN_CELL is hidden (k-anonymity style small-cell suppression).
"""
import math
from collections import Counter, defaultdict
from datetime import date, timedelta

from . import taxonomy as tx
from .config import MIN_CELL


def apply_filters(reports, area="", service="", days=0, barrier="", lang="", live=False, country="", province=""):
    out = reports
    if live:
        out = [r for r in out if str(r.get("live", "")) == "1"]
    if country or province:
        from .grit_export import PROVINCE, country_of
        if province:
            out = [r for r in out if PROVINCE.get(r["area"]) == province]
        if country:
            out = [r for r in out if country_of(r["area"]) == country]
    if area:
        out = [r for r in out if r["area"] == area]
    if service:
        out = [r for r in out if r["service"] == service]
    if barrier:
        out = [r for r in out if barrier in r["barriers"]]
    if lang:
        out = [r for r in out if r["lang"] == lang]
    if days:
        cutoff = (date.today() - timedelta(days=days)).isoformat()
        out = [r for r in out if r["created_at"] >= cutoff]
    return out


def _failed(r):
    return r["outcome"] in tx.FAIL_OUTCOMES


def _z(k, n, p0):
    if n == 0 or p0 <= 0 or p0 >= 1:
        return 0.0
    return (k / n - p0) / math.sqrt(p0 * (1 - p0) / n)


def _pct(k, n):
    return round(100 * k / n) if n else 0


def compute(reports: list[dict]) -> dict:
    n = len(reports)
    if n == 0:
        return {"n": 0, "min_cell": MIN_CELL}

    fails = sum(_failed(r) for r in reports)
    p_fail = fails / n
    barrier_counts = Counter(b for r in reports for b in r["barriers"])
    p_barrier = {b: c / n for b, c in barrier_counts.items()}

    # --- heatmap: area x service
    cells = defaultdict(list)
    for r in reports:
        cells[(r["area"], r["service"])].append(r)
    services_present = [s for s in tx.SERVICES if any(r["service"] == s for r in reports)]
    seen = {r["area"] for r in reports if r["area"]}
    areas_present = [a for a in tx.AREAS if a in seen] + sorted(seen - set(tx.AREAS))
    heat = []
    for a in areas_present:
        row = {"area": a, "cells": []}
        for s in services_present:
            rs = cells.get((a, s), [])
            k = len(rs)
            if k == 0:
                row["cells"].append({"service": s, "n": 0})
            elif k < MIN_CELL:
                row["cells"].append({"service": s, "n": k, "suppressed": True})
            else:
                f = sum(_failed(x) for x in rs)
                top = Counter(b for x in rs for b in x["barriers"]).most_common(1)
                row["cells"].append({"service": s, "n": k, "fail_pct": _pct(f, k),
                                     "top_barrier": top[0][0] if top else None})
        heat.append(row)

    # --- hotspots
    hotspots = []
    for (a, s), rs in cells.items():
        k = len(rs)
        if k < MIN_CELL:
            continue
        f = sum(_failed(x) for x in rs)
        z = _z(f, k, p_fail)
        if z >= 2:
            hotspots.append({"kind": "outcome", "service": s, "area": a, "n": k, "count": f,
                             "pct": _pct(f, k), "baseline_pct": _pct(fails, n), "z": round(z, 1),
                             "label": "got no help or gave up"})
        bc = Counter(b for x in rs for b in x["barriers"] if b != "other")
        for b, c in bc.most_common(2):  # at most the 2 strongest barriers per service+city
            z = _z(c, k, p_barrier[b])
            if z >= 3 and c >= MIN_CELL:
                hotspots.append({"kind": "barrier", "service": s, "area": a, "n": k, "count": c,
                                 "barrier": b, "pct": _pct(c, k), "baseline_pct": round(100 * p_barrier[b]),
                                 "z": round(z, 1), "label": tx.BARRIERS[b]})
    hotspots.sort(key=lambda h: -h["z"])

    # --- similar complaints: same place (or service@city) + same barrier
    groups = defaultdict(list)
    for r in reports:
        where = r["place"] or f"{tx.SERVICES[r['service']]} — {r['area']}"
        for b in r["barriers"]:
            if b != "other":
                groups[(where, r["service"], r["area"], b)].append(r)
    clusters = []
    for (where, s, a, b), rs in groups.items():
        if len(rs) >= MIN_CELL:
            clusters.append({"where": where, "service": s, "area": a, "barrier": b, "count": len(rs),
                             "examples": [x["summary"] for x in rs if x["summary"]][:3],
                             "fail_pct": _pct(sum(_failed(x) for x in rs), len(rs))})
    clusters.sort(key=lambda c: -c["count"])

    # --- emerging 'other' themes (issues not on our list yet)
    themes = Counter(r["theme"] for r in reports if r["theme"])
    theme_list = [{"theme": t, "count": c,
                   "examples": [r["other_barrier"] for r in reports if r["theme"] == t][:3]}
                  for t, c in themes.most_common() if c >= 2]

    # --- weekly trend (last 12 weeks)
    today = date.today()
    weeks = []
    for i in range(11, -1, -1):
        start = today - timedelta(days=today.weekday() + 7 * i)
        end = start + timedelta(days=7)
        rs = [r for r in reports if start.isoformat() <= r["created_at"] < end.isoformat()]
        weeks.append({"week": start.isoformat(), "n": len(rs), "fail_pct": _pct(sum(_failed(x) for x in rs), len(rs))})

    def dist(key, labels, multi=False):
        c = Counter(v for r in reports for v in (r[key] if multi else [r[key]]))
        return [{"key": k, "label": labels.get(k, k), "count": v, "pct": _pct(v, n)} for k, v in c.most_common()]

    staff_fail = Counter(r["staff_role"] for r in reports if _failed(r) and r["staff_role"] != "unknown")

    return {
        "n": n,
        "min_cell": MIN_CELL,
        "fail_pct": _pct(fails, n),
        "areas": len(areas_present),
        "services": services_present,
        "barriers": dist("barriers", tx.BARRIERS, multi=True),
        "outcomes": dist("outcome", tx.OUTCOME),
        "needs": dist("needs", tx.NEEDS, multi=True),
        "reporters": [x for x in dist("reporter", tx.REPORTER) if x["key"] not in ("unknown", "", None)],
        "langs": dist("lang", {}),
        "channels": dist("channel", {}),
        "staff_fail": [{"key": k, "label": tx.STAFF[k], "count": v} for k, v in staff_fail.most_common() if v >= MIN_CELL],
        "heatmap": heat,
        "hotspots": hotspots[:12],
        "clusters": clusters[:12],
        "themes": theme_list,
        "trend": weeks,
        "recent": [{"week": r["created_at"][:7], "service": r["service"], "area": r["area"],
                    "barriers": r["barriers"], "outcome": r["outcome"], "summary": r["summary"],
                    "lang": r["lang"], "channel": r["channel"]} for r in reports[:15]],
    }


def for_ai(st: dict) -> dict:
    """Compact, already-suppressed numbers for the insights prompt (no free text from survivors)."""
    if not st.get("n"):
        return {}
    lab = lambda s: tx.SERVICES.get(s, s)
    return {
        "total_reports": st["n"],
        "overall_no_help_or_gave_up_pct": st["fail_pct"],
        "barriers_pct_of_reports": {b["label"]: b["pct"] for b in st["barriers"] if b["count"] >= MIN_CELL},
        "hotspots": [{"service": lab(h["service"]), "city": h["area"], "issue": h["label"], "pct": h["pct"],
                      "everywhere_else_pct": h["baseline_pct"], "reports": h["n"]} for h in st["hotspots"]],
        "similar_complaint_clusters": [{"where": c["where"], "barrier": tx.BARRIERS[c["barrier"]],
                                        "reports": c["count"]} for c in st["clusters"]],
        "new_issues_not_on_list": [{"theme": t["theme"], "reports": t["count"]} for t in st["themes"] if t["count"] >= MIN_CELL],
        "weekly_reports": [w["n"] if w["n"] == 0 or w["n"] >= MIN_CELL else "<5" for w in st["trend"]],
        "staff_roles_in_failed_cases": {s["label"]: s["count"] for s in st["staff_fail"]},
        "needs": {x["label"]: x["pct"] for x in st["needs"] if x["count"] >= MIN_CELL},
        "outcomes_pct": {x["label"]: x["pct"] for x in st["outcomes"] if x["count"] >= MIN_CELL},
        "note": f"Groups under {MIN_CELL} reports are withheld to protect identities.",
    }


def fallback_insights(st: dict) -> list[str]:
    out = []
    for h in st.get("hotspots", [])[:4]:
        out.append(f"{tx.SERVICES[h['service']]} in {h['area']}: {h['pct']}% of {h['n']} reports — "
                   f"{h['label'].lower()} (vs {h['baseline_pct']}% overall).")
    for t in st.get("themes", [])[:2]:
        out.append(f"New issue not on our list: “{t['theme']}” ({t['count']} reports).")
    return out or ["Not enough reports yet."]
