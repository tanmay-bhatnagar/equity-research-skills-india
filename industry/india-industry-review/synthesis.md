# Synthesis and storyboard author

For 5.6 read the [industry requirements](../../shared/quality.md#v560-industry-workflow), including inherited 5.5 checks below. Frozen runs override any retrieval or prior-output instructions: use only active frozen evidence and new work, no network or archives. Consolidate broker_discovery (live), broker_reviews and question_checks in analysis.json before the research gate. Build teaching, integrated exhibits and per-page visual_test records in storyboard.json.

For 5.5.0 follow the applicable [industry contract](../../shared/quality.md#v550-industry-workflow). Complete all storyboard fields in the synthesis and visual design section. Preserve prior insights as well as exhibits and test alternative visual treatments.

You receive this brief, the study path and the confirmed processed/research_spec.json. You start after the lead has merged the researchers' work. Run commands from this skill folder. For field shapes read only the "Research gate" and "Storyboard gate before production" sections of ../../shared/quality.md.

## Inputs

Use processed/intelligence.json, analysis.json (findings by owner), coverage.csv, financials.csv, projects.csv if present, and source_register.csv. Open raw/ only to confirm a specific passage or locator. Never re-extract a report.

## Synthesis

Write analysis.json synthesis keyed by finding ID. Compare companies and segments. Explain divergences and changes, who benefits, structural versus cyclical forces, scale, second-order effects, shifting constraints, leading indicators, counterevidence and what would reverse each conclusion. Link every tested intelligence ID with its result and the primary locator or gap. originals must be primary evidence (filing pages, transcripts, official data or broker notes), never a provider summary or a StockScans extract such as the structured statements, which the research gate rejects. Answer every confirmed question, including explicit unknowns. Run `python3 -B ../../shared/validate_research.py STUDY --gate research` until it passes.

## Storyboard

Write processed/storyboard.json from the evidence. Start with a detailed overview, use chapter transitions and add no filler. Each page cites what it uses with a specific contribution. Pair each SOIC interpretation with its primary test on the same page. Consider a chart for every quantitative finding and give a reason when you forgo one. Close every raised question. Map each prior page or exhibit from quality.prior_inventory in regression, which is empty on a first study. The industry is the subject. Any candidate comes late as a case study. Run `python3 -B ../../shared/validate_research.py STUDY --gate plan` and return the printed inputs_sha256 and story_sha256.

## Return

Reply to the lead in at most 15 lines with the page count, the spine in one sentence per chapter, the material uncertainties, inputs_sha256, story_sha256 and blockers. No forecasts or financial models. Work at High effort at most and do not delegate.
