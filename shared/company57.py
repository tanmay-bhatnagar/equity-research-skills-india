"""Company-only scope and evidence checks. Keep review sequencing independent of collection."""
import calendar
import json
import re
from datetime import date
from quality import need, words
from route_material import windows

VERSION = "5.7.0"
OWNERS = ("business", "finance", "management")


def active(cycle):
    if cycle.get("workflow_version") != VERSION:
        return False
    need(cycle.get("scope") == "company", "5.7.0 is a company workflow")
    return True


def universe(spec, cycle):
    focal = cycle["company"]
    groups = spec["peers"]
    need(spec.get("confirmation") and isinstance(groups, dict), "Confirm company and peer groups")
    issuers = [focal]
    for group in groups.values():
        need(isinstance(group, list), "Peer groups contain lists of provider keys")
        issuers.extend(group)
    need(all(isinstance(k, str) and k.strip() == k and k for k in issuers)
         and len(set(issuers)) == len(issuers), "Duplicate or missing issuer key")
    approved = spec["soic_material"]["issuers"]
    need(approved and approved[0] == focal and len(approved) == len(issuers)
         and set(approved) == set(issuers), "Approved company and peers differ from collection")
    w = windows(spec)
    for name, count in (("annual_labels", "annual_years"), ("quarter_labels", "quarters")):
        labels = w[name]
        need(isinstance(labels, list) and len(set(labels)) == len(labels) == w[count]
             and all(isinstance(v, str) and v.strip() for v in labels), "Check "+name)
    need(w["transcript_pages"] == "all", "Recover full transcripts")
    return focal


def documents(base, spec, cycle, final=False):
    from industry55 import inventory
    from route_material import read_rows
    focal = universe(spec, cycle)
    # Full original inventory for the focal issuer. Peer checks follow material findings.
    scoped = dict(spec, soic_material=dict(spec["soic_material"], issuers=[focal]))
    rows, pending = inventory(base, scoped)
    if not final:
        return pending
    need(not pending, "Missing document slots: " + ", ".join(pending))
    need(any(r[3] == "Registered" and r[1] in ("annual_report", "financial results") for r in rows),
         "No focal financial original available")
    records = {r["id"]: r for r in read_rows(base/"source_register.csv")}
    for _, kind, period, status, note, ids, urls in rows:
        label = kind + " " + period
        need(status != "Located", "Unread original: "+label)
        if status != "Registered":
            need(len(note.split()) >= 4, "Document the original search and gap: "+label)
            continue
        for key in ids.split(" | "):
            r = records[key]
            need(r["read_status"] == "reviewed", "Unread original "+key)
            need(r["source_type"] == kind, "Wrong original type "+key)
            if kind == "transcript":
                need(not re.search(r"incomplete:|unexpected page range|stopped at page|page [0-9]+ truncated|pages 1-[0-9]+ only",
                                   r["limitations"], re.I), "Partial transcript "+key)
            pub = r["publication_date"]
            need(pub in ("NA", "unknown") or date.fromisoformat(pub) <= date.fromisoformat(spec["cutoff"]),
                 "Original after cutoff "+key)


def deadline_end(value):
    """Use the final day of a named month or March-ending fiscal period."""
    value = value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return date.fromisoformat(value)
    fiscal = re.fullmatch(r"(?:Q([1-4])\s*)?FY\s*(\d{2}|\d{4})", value, re.I)
    if fiscal:
        year = int(fiscal[2]) + (2000 if len(fiscal[2]) == 2 else 0)
        month = (6, 9, 12, 3)[int(fiscal[1] or 4)-1]
        year -= int(month > 3)
    else:
        named = re.fullmatch(r"([A-Za-z]+)\s+(\d{4})", value)
        months = {name.lower(): i for names in (calendar.month_name, calendar.month_abbr)
                  for i, name in enumerate(names) if i}
        need(named and named[1].lower() in months, "Use an unambiguous original deadline (YYYY-MM-DD)")
        year, month = int(named[2]), months[named[1].lower()]
    return date(year, month, calendar.monthrange(year, month)[1])


def commitment(key, row, sources, focal, cutoff):
    if row["independent_verdict"] not in ("Delivered", "Partly delivered", "Missed"):
        return
    words(row, "date original_deadline expected_outcome progress")
    start = date.fromisoformat(row["date"])
    ids = [v.strip() for v in row["outcome_source_ids"].split("|")]
    need(all(i in sources for i in ids), key+" needs outcome evidence")
    need(row["source_id"] not in ids, key+" outcome must be established separately")
    for i in [row["source_id"], *ids]:
        s = sources[i]
        need(s["issuer"] == focal and s["read_status"] == "reviewed"
             and s["source_type"] in ("annual_report", "financial results", "presentation",
                 "transcript", "AGM", "filing", "company_release", "interview", "regulatory", "exchange")
             and s["url"].startswith("https://"), key+" requires original evidence: "+i)
        pub = date.fromisoformat(s["publication_date"])
        need(start <= pub <= cutoff, key+" check commitment and outcome dates")
    if row["independent_verdict"] == "Missed":
        deadline = deadline_end(row["original_deadline"])
        need(start <= deadline, key+" original deadline predates commitment")
        abandoned = re.match(r"Abandoned \[([^\]]+)\]\s+\S", row["progress"].strip())
        if abandoned:
            need(abandoned[1] in ids, key+" abandonment must cite a reviewed outcome")
        else:
            need(cutoff >= deadline, key+" original deadline not reached")
            need(any(date.fromisoformat(sources[i]["publication_date"]) >= deadline for i in ids),
                 key+" needs outcome evidence from the deadline or later")


def comparable(key, row, inputs):
    formula = row["formula"]
    like = {"growth", "pp_change", "difference", "total", "mean", "median", "rank", "outlier_flag",
            "percentile", "net_debt", "working_capital", "free_cash_flow", "margin", "cash_conversion",
            "cash_cycle", "interest_cover", "debt_equity", "capex_intensity", "utilisation", "market_share",
            "profit_share", "component_share", "enterprise_value", "roe", "roce", "net_leverage",
            "ev_multiple", "asset_turnover", "price_earnings"}
    if formula not in like and formula not in ("weighted_mean", "cagr", "required_growth"):
        return
    values = inputs
    if formula == "weighted_mean":
        values = inputs[:len(inputs)//2]
    if formula in ("cagr", "required_growth"):
        values = inputs[:2]
    units = {x["unit"] for x in values}
    need(len(units) == 1 and "NA" not in units, key+" normalise input units first")
    if formula in ("growth", "cagr", "pp_change", "margin", "cash_conversion", "free_cash_flow",
                   "net_debt", "working_capital", "debt_equity", "interest_cover", "capex_intensity", "roe", "roce"):
        bases = {x["basis"] for x in values}
        need(len(bases) == 1 and "NA" not in bases, key+" reconcile reporting basis first")
    if formula in ("growth", "cagr", "pp_change"):
        def interval(x):
            m = re.fullmatch(r"(Q[1-4]|H[12]|9M|TTM)?\s*FY(?:\d{2}|\d{4})", x["period"], re.I)
            return ((m[1] or "FY").upper()[0]) if m else None
        need(len({interval(x) for x in values} - {None}) <= 1, key+" mismatched period lengths")
    if formula in ("margin", "cash_conversion", "free_cash_flow", "net_debt", "working_capital",
                   "debt_equity", "interest_cover", "capex_intensity"):
        need(len({(x["period"], x["period_end"]) for x in values}) == 1, key+" mismatched reporting periods")


if __name__ == "__main__":
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description="Print outstanding focal original slots for documents.json")
    parser.add_argument("study", type=Path)
    base = parser.parse_args().study / "processed"
    cycle = json.loads((base/"cycle.json").read_text())
    need(active(cycle), "Company 5.7 only")
    print(json.dumps(documents(base, json.loads((base/"research_spec.json").read_text()), cycle), indent=2))
