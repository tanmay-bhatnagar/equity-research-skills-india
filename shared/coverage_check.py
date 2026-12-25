"""Validate evidence coverage before handoff. Reviewers still verify source content."""
import csv
import sys
from datetime import date

FIELDS = "question entity soic_ids report_ids primary_ids claim_ids as_of finding status gap owner".split()

def validate(stream, *, reviewed=None, claims=None, cutoff=None, final=False, sessions=True):
    rows = csv.DictReader(stream)
    if rows.fieldnames != FIELDS:
        raise ValueError("Expected columns " + ", ".join(FIELDS))
    seen = set()
    for line, row in enumerate(rows, 2):
        if None in row or None in row.values():
            raise ValueError(f"Row {line} has the wrong width")
        r = {k: v.strip() for k, v in row.items()}
        key = r["entity"], r["question"]
        def check(ok, msg):
            if not ok:
                raise ValueError(f"Row {line}: {msg}")
        check(key not in seen, "duplicate entity and question")
        seen.add(key)
        check(all(r[k] for k in ("entity","question","finding","owner","as_of")), "missing review context")
        status = r["status"]
        check(status in {"supported","qualified","contradicted","unresolved","inapplicable"}, "unknown status")
        when = date.fromisoformat(r["as_of"])
        check(cutoff is None or when <= cutoff, "coverage after cutoff")
        check(not final or status != "unresolved", "unresolved coverage")
        for field in ("soic_ids", "report_ids", "primary_ids", "claim_ids"):
            allowed = claims if field == "claim_ids" else reviewed
            if r[field]:
                for item in r[field].split("|"):
                    key = item.strip()
                    check(key and (allowed is None or key in allowed), "unknown or unreviewed " + field + " " + key)
        if status in {"supported","qualified","contradicted"}:
            check(r["primary_ids"] and r["claim_ids"], "missing original evidence or claim")
        if status != "supported" or (sessions and not r["soic_ids"]) or not r["report_ids"]:
            check(r["gap"], "explain missing coverage, qualification or exclusion")
    if not seen:
        raise ValueError("Empty coverage matrix")
    return len(seen)

if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8-sig", newline="") as stream:
        print(validate(stream), "coverage rows checked")
