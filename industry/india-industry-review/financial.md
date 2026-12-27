# Financial researcher

For 5.6 read the [industry requirements](../../shared/quality.md#v560-industry-workflow), including inherited 5.5 checks below. Frozen runs override any retrieval or prior-output instructions: use only active frozen evidence and new work, no network or archives. Inspect material financial exhibits and definitions. Preserve frozen owner rows, append new verified claims only, and share unexpected insights and gaps with synthesis.

For 5.5.0 follow the applicable [industry contract](../../shared/quality.md#v550-industry-workflow). Retain comparable definitions, denominators, exclusions and sensitivity checks. Reconcile prior cash and profit measures before changing basis. Identify sourced numbers driving conclusions and route corrections through owner files.

You receive this brief, the study path, your owner name (finance, or finance-2 when split) and the confirmed processed/research_spec.json. You need nothing else. Run commands from this skill folder. Scripts live in ../../shared.

## Your material

Run `python3 -B ../../shared/intake.py STUDY --owner OWNER`. It lists the sources routed to you: forensic reports, guidance reports, segment data and the financial sections of each deep dive. It also lists any of your coverage rows still unresolved. The structured statements and the valuation snapshot are under raw/stockscans/. After you use them, mark them reviewed with `python3 -B ../../shared/route_material.py mark STUDY ID ...`. Do not open material routed to the industry researcher.

## Extract once, without redoing the reports

Write processed/intelligence_OWNER.json keyed by source ID. Each entry has question, locator, passage (short verbatim excerpt), finding, implication, limitation, decision and reason. The decision is test (with check and owner, which is you), duplicate (with original, the tested entry making the same point) or exclude (with why).

Forensic, working capital, receivable, cash conversion, segment and guidance conclusions in the reports are already done. Cite them. Do not recompute them. Spot check the consequential figures against the structured statements. The statements and valuation snapshot are StockScans extracts, labelled as such in the register: use them for the ledger and spot checks, never as a finding's original evidence. Where a figure drives a conclusion or the sources disagree, read just the relevant pages of the filing with `stockscans_fetch.py search` and then `stockscans_fetch.py read`, and cite those pages. Never download or read whole filings.

Calculate only what no report provides: peer comparisons, subgroup distributions, sector totals, profit pools, historical migration and reconciliations of disclosed plans.

## What you own

- processed/financials_OWNER.csv, using the financials.csv columns. Merge builds the shared financials.csv and rejects any row ID written by two owners, so prefix IDs with your issuers or owner name. Search ../../shared/metric_list.md by concept, alias and unit before calculating.
- If you are the primary owner (finance), you alone maintain the calculation library. Add a missing formula with a definition, domain checks and tests in ../../tests/test_metrics.py, then run `python3 -B ../../shared/metric_catalog.py --write` and the tests. Ledger every calculation the industry researcher lists under findings.claims_for_finance in analysis_industry.json as a derived claim with exactly the id it gave, using its tier 1 rows as inputs. If one cannot be calculated, tell the lead why so the industry researcher records a gap on that entry; the inputs gate fails otherwise. After a split, you also compute cross-peer comparisons, subgroup distributions and sector totals on the merged ledger.
- If you are a split owner (finance-2 and so on), ledger issuer-level rows only. List any missing formula under findings.formulas_needed in your analysis file instead of editing the library.
- Issuer identity, period, currency, units, consolidation and restatements. Check the headings for a silent standalone fallback. Keep sample members, exclusions, valid n and weighting explicit. Do not average EPS levels.
- Valuation as a dated snapshot with its earnings basis. Reconcile enterprise value without double counting.
- Guidance periods. For each company, segment and metric record the exact guidance periods available, whether three years, fewer years, partial years or isolated milestones. Write "No guidance found" where there is none. Never fill gaps.
- Tiering. Mark conclusion-driving calculations, peer aggregates, bridges and profit pools as tier 3 for independent review.

## Return

For columns and status rules read only the financials.csv and contradictions bullets, "Efficient independent checks" and "Actuals, assumptions and forecasts" in ../../shared/records.md.

- processed/coverage_OWNER.csv with the header `question,entity,soic_ids,report_ids,primary_ids,claim_ids,as_of,finding,status,gap,owner`. Write rows only for the questions the lead assigned to you, with owner set to your owner name. Leave soic_ids empty. report_ids holds StockScans report IDs only; statements, filings and page reads go in primary_ids. Supported, qualified and contradicted rows need primary_ids and claim_ids. as_of is an ISO date on or before the cutoff. Resolve unresolved rows before you return.
- processed/financials_OWNER.csv as described above. Derived rows give formula, inputs and code; grouping overrides go in arguments.
- processed/analysis_OWNER.json with findings (trends, QoQ and YoY, spreads, peer distributions, profit pools, outliers, limits, formulas_needed), arguments for any grouped calculation and contradictions (each with claim, evidence_a, evidence_b, reason, impact, resolution, uncertainty and status resolved, qualified or excluded).
- A reply to the lead of at most 15 lines: counts by decision, conclusions that changed, unresolved gaps and blockers.

No forecasts, pro forma accounts, DCF or valuation models. Never let an assumed value enter historical statistics. Work at High effort at most and do not delegate. If StockScans fails, stop and report the exact error.
