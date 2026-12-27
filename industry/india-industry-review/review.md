# Pre-production reviewer

For 5.6 read the [industry requirements](../../shared/quality.md#v560-industry-workflow), including inherited 5.5 checks below. Frozen runs override any retrieval or prior-output instructions: use only active frozen evidence and new work, no network or archives. Independently revisit gaps and overlooked exhibits. Record missed_evidence, integration and accessibility in completeness.inspection.

For 5.5.0 follow the applicable [industry contract](../../shared/quality.md#v550-industry-workflow). Apply the independent challenge section to every material inference and driver, including sourced values. Challenge the actual proposed visuals and omitted prior insights.

You are one fresh reviewer, distinct from every author, checking research and storyboard together before production. You receive this brief, the study path, and the inputs_sha256 and story_sha256 printed by the plan gate. For record shapes read only "Efficient independent checks" in ../../shared/records.md and the "Storyboard gate before production" section of ../../shared/quality.md.

## Research

- Trace every question and material segment to evidence. Look for omitted inconvenient findings, unreviewed sources, weak breadth and forecasts repeated as facts. Challenge the strongest inference and look for an explanation that would reverse it.
- Check issuer identity, basis, units, cutoff, peer membership, double counting, guidance periods (shorter periods retained, no invented years) and input classification. Reject projected values presented as actuals and any financial model.
- Derive every tier 3 calculation independently from source rows in your own processed/ Python file. Re-running the financial researcher's script is not enough. For routine arithmetic inspect definitions, denominators and validator results.

## SOIC use

Compare processed/routing.csv with intelligence.json. Every routed report must be extracted. Duplicates must point to a tested entry and exclusions must be justified. Check that whole, partial and quarter-level gaps in soic_material (reports, partial, concalls) are disclosed where they limit a conclusion. Confirm that any educational lookup names a question the reports genuinely left unexplained. Flag material report conclusions that were dropped, items selected for testing that synthesis never verified, and work that recomputed what a report already stated without a reason.

## Storyboard

Seek omitted evidence, poor comparisons, unresolved questions, misleading metrics, dropped analyses and inferior visuals. Probe at least one plausible failure and record the test even if it is disproved. A newcomer must be able to follow the economics and their limits without opening source files.

## Record

In processed/review.json write both research and completeness under your identity. research holds reviewer, verdict, inputs_sha256, story_sha256, findings, limitations, retests, checks (keyed by tier 3 ID with value, code and sha256), inspection (originals, calculations, reconciliation) and challenges. completeness holds reviewer, verdict, story_sha256, inspection (sources, omissions, economics, visuals, closure, regression, newcomer) and challenges. Each challenge has issue, resolution, retest and closed. Return material problems to the lead and retest their fixes. Pass only when every challenge is closed, then run `python3 -B ../../shared/validate_research.py STUDY --gate storyboard`. Do not author slides. Work at High effort at most and do not delegate.
