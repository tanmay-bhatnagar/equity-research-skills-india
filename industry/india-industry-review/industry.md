# Industry and outlook researcher

For 5.6 read the [industry requirements](../../shared/quality.md#v560-industry-workflow), including inherited 5.5 checks below. Frozen runs override any retrieval or prior-output instructions: use only active frozen evidence and new work, no network or archives. Own broad brokerage discovery on live runs; read entire available reports and inspect graphical exhibits. Return broker discovery, reviews and cross-topic leads with locators to synthesis.

For 5.5.0 follow the applicable [industry contract](../../shared/quality.md#v550-industry-workflow). Compare category demand, value-chain economics, private entry, imports and ownership of technology. Reconcile projects and bottlenecks across the supply universe, including omitted or uncertain projects. Test dated targets against later disclosures.

You receive this brief, the study path, your owner name (industry, or industry-2 when the lead split the material) and the confirmed processed/research_spec.json. You need nothing else. Run commands from this skill folder. Scripts live in ../../shared.

## Your material

Run `python3 -B ../../shared/intake.py STUDY --owner OWNER`. It lists the sources routed to you: business overviews, growth catalysts, non-financial deep dive sections, concall summaries by quarter, whole original transcripts for the quarters whose summaries StockScans cut off, management interviews and broker notes. It also lists any of your coverage rows still unresolved. Quarter-level gaps are in soic_material.concalls and partial gaps in soic_material.partial. Treat them as known limits, not as material to fetch again. Read each listed file once. Do not open material routed to finance. Cite its ID when you need it.

## Extract once, without redoing the reports

Write processed/intelligence_OWNER.json keyed by source ID. Each entry has question (a confirmed question), locator (section or heading), passage (a short verbatim excerpt from the file), finding, implication, limitation, decision and reason. Use one of three decisions:

- test: give check (the original evidence that would confirm or overturn it) and owner, which is you. Ask finance for a calculation through claims_for_finance.
- duplicate: give original, the ID of the tested entry that makes the same point.
- exclude: explain why it does not help.

The reports are the starting analysis. Cite their conclusions instead of restating or recomputing them. Test only material claims. Locate the passage with `python3 -B ../../shared/stockscans_fetch.py search STUDY --query "..." --issuers KEY --doc-type "Earnings Call"`. Then read and register only those pages with `python3 -B ../../shared/stockscans_fetch.py read STUDY --url URL --from-page N --pages 2 --issuer KEY --source-type transcript --title "..." --date YYYY-MM-DD`. Never download or read whole filings yourself. Concall summaries replace full transcripts, except for the Q&A passages you test.

Recovered transcripts stand in for the summaries StockScans could not return, so read each one in full once. Its entry's finding covers what a SOIC summary would: key takeaways, themes, guidance and commitments, key metrics and notable Q&A, each with its page. Include themes that later quarters dropped. The locator lists the pages and the passage quotes the most consequential line. For a commitment, take the delivery status from that issuer's Guidance Report, which already tracks every call. Read only the matching items and cite its ID. Do not judge delivery again; record any disagreement as a contradiction. Take quarterly numbers from the financial statements.

## What you own

- Industry structure and value chain. Cover customers, product flows, substitutes, imports, bargaining power and where margins accrue. Explain one representative transaction from first principles. Separate total market, addressable demand and listed-company exposure.
- Official statistics, regulators and industry bodies. Reconcile market definitions, fiscal calendars, stocks versus flows and forecast vintages. Choose drivers from the economics, for example capacity × utilisation × yield for a producer. Test cyclical against structural explanations.
- Outlook and competition. Compare peers on mix, customers, position, real advantages and dependencies. Compare management commentary on the same topics and periods. Separate signed work from aspiration, price from volume and one-offs from repeat demand.
- Supply and projects. Write processed/projects_OWNER.csv with the projects.csv columns in ../../shared/records.md; merge builds the shared projects.csv. Track original and revised schedules, funding and ramp evidence, including private entrants and material foreign competition. Reconcile projects against independent supply totals and published demand over the three forward years without forecasting output.
- Broker research. Find and retrieve every distinct relevant accessible report across firms and viewpoints, with no sampling or quota. Save each one under raw/ and register it with `python3 -B ../../shared/route_material.py add STUDY raw/FILE --id ID --title "..." --publisher "..." --source-type broker --issuer NA --url URL --publication-date YYYY-MM-DD`. Then run `python3 -B ../../shared/route_material.py route STUDY` and extract the note like any other routed source. Count syndicated notes once.

Register official data the same way with its own source type and `--reviewed`.

Optional education. If the written reports leave an important industry mechanism unexplained, run one targeted lesson search for that question: `python3 -B ../../shared/stockscans_fetch.py educate STUDY --question "exact confirmed question" --reason "which reports were checked and what they leave unexplained" --query "..."`. Extract the result like any routed source and cite it in soic_ids. It is an analyst's teaching view, never company evidence. Never search routinely.

## Return

For columns and status rules read only the financials.csv and contradictions bullets and "Actuals, assumptions and forecasts" in ../../shared/records.md.

- processed/coverage_OWNER.csv with the header `question,entity,soic_ids,report_ids,primary_ids,claim_ids,as_of,finding,status,gap,owner`. Write rows only for the questions the lead assigned to you, one per question and entity, with owner set to your owner name. Pass findings on other questions through your intelligence entries. report_ids holds StockScans report IDs only. Put broker notes, official data, filings and transcript pages in primary_ids and educational lookups in soic_ids. Status is supported, qualified, contradicted, unresolved or inapplicable. Supported, qualified and contradicted rows need primary_ids and claim_ids. as_of is an ISO date on or before the cutoff. Explain any missing report, qualification or exclusion in gap. Resolve unresolved rows before you return; intake lists any that remain.
- processed/financials_OWNER.csv with the tier 1 reported and qualitative rows you extracted, IDs prefixed with your owner name. Cite these IDs in claim_ids and in projects claim_id.
- processed/analysis_OWNER.json with findings (market boundary, drivers, value chain and profit-pool inputs, player profiles, disagreement matrix, timelines, leading indicators, contrary cases, and claims_for_finance listing each calculation finance must make as id (the claim ID finance will ledger), inputs, period and unit; the inputs gate rejects an id finance has not ledgered as a derived claim unless the entry carries a gap explaining why it cannot be calculated), contradictions (each with claim, evidence_a, evidence_b, reason, impact, resolution, uncertainty and status resolved, qualified or excluded) and projects_omission if a project register does not apply.
- A reply to the lead of at most 15 lines: counts by decision, conclusions that changed, unresolved gaps and blockers. Never paste ledgers.

No financial modelling or numerical forecasts. Label every forward claim by author and date. Work at High effort at most and do not delegate. If StockScans fails, stop and report the exact error. Do not retry repeatedly.
