# Equity Research Skills India

[![Offline checks](https://github.com/tanmay-bhatnagar/equity-research-skills-india/actions/workflows/check.yml/badge.svg)](https://github.com/tanmay-bhatnagar/equity-research-skills-india/actions/workflows/check.yml) · [MIT licence](LICENSE) · [Data policy](DATA_POLICY.md) · [Release notes](CHANGELOG.md)

Two workflows for AI agents that research Indian listed companies and industries. Start with a question about how a business makes money. Follow it through original disclosures, peer comparisons and calculation checks to an editable PowerPoint with source references.

**What you get** is a set of instructions and Python helpers. Bring your own AI host and authorised data access. You can try the presentation workflows with your own evidence offline. No datasets, subscriptions, research reports or credentials are included.

**Release 5.7.1** keeps the [5.5.0 industry workflow](shared/quality.md#v550-industry-workflow). Keep `workflow_version` at `5.5.0` for new industry records. New companies use [5.7.1](shared/quality.md#company-571). Earlier cycles retain their recorded workflow. For industry studies review the Excel coverage and original-document inventory before analysis. Peer changes require renewed approval.

Read every distinct relevant accessible brokerage report, revisit apparent gaps in the collected evidence and preserve independently useful findings. The opening explains the industry and its economics; the conclusion returns to those questions with evidence and signals to watch. These are editorial instructions, not additional gates. To validate an older 5.6.0 pack use its matching release.

## Start with one of two workflows

| Start here | What you get |
|---|---|
| [Industry research](industry/india-industry-review/SKILL.md) | An industry primer covering the economics, competitive landscape and drivers of change. See how a chosen company fits near the end. |
| [Company research](company/india-company-analysis/SKILL.md) | A standalone company dossier covering the business, peers, financial performance, management delivery and risks. No prior industry study is required. |

Each workflow takes you from scope confirmation through an editable PowerPoint. If you already have evidence or only want to revise slides, open [industry presentation](industry/investment-presentation/SKILL.md) or [company presentation](company/company-investment-presentation/SKILL.md) directly.

```text
industry/    india-industry-review/ and investment-presentation/
company/     india-company-analysis/ and company-investment-presentation/
shared/      calculations, evidence and review checks
tests/       offline workflow and metric tests
```

Each skill folder matches its skill name. Keep the checkout together because the skills use relative links to shared/. Point your agent at the nested `SKILL.md` files above if it only discovers top-level skills.

## Quick start

Use Python 3.10+ and an AI host that can read local files, run Python and render PowerPoint. Managed research also needs web access, an authorised financial data connector and independent agent contexts for full review. Rendering software comes from your host.

From a new working directory, run the following commands on macOS or Linux.

```sh
git clone https://github.com/tanmay-bhatnagar/equity-research-skills-india.git
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r equity-research-skills-india/requirements.txt
```

Open the **parent directory** in your AI host. Keep private work in a sibling folder such as `equity-research/`. For a first offline example, place your own authorised evidence in a separate folder and ask your agent:

> Read equity-research-skills-india/industry/investment-presentation/SKILL.md. Use only the supplied evidence in ./my-evidence to explain what drives profitability, how it differs across companies and what remains uncertain. Save the editable deck outside the repository.

For managed research, connect your own [StockScans MCP](https://www.stockscans.in/mcp) account. Industry collection runs through the Codex CLI, so register the server there once, complete the browser login and start a fresh session.

```sh
codex mcp add stockscans --url https://mcp.stockscans.in/mcp
codex mcp login stockscans
```

The industry workflow fetches through that connection from the shell with `shared/stockscans_fetch.py`. If `codex` is not on your PATH, set `STOCKSCANS_CODEX` to the binary.

## How the research works

```mermaid
flowchart LR
  H[Industry: confirm boundary] --> A[Agree peers and design]
  A --> I[Collect and inventory originals]
  I --> J{Approve coverage and peers?}
  J -->|Change scope| I
  J -->|Approve| B[Extract evidence]
  K[Company: confirm scope] --> B
  B --> C[Check original disclosures]
  C --> D[Synthesise and verify]
  D --> E[Challenge the storyboard]
  E --> F[Build and audit the deck]
```

The research agent proposes a peer set, metrics and exclusions based on the business. For example, credit losses and deposit costs can matter more to a bank than industrial cash conversion. The default history covers two years and eight quarters. Forward coverage uses disclosed milestones up to three years, with gaps left visible. The workflow uses published information and transparent arithmetic without building a financial model.

Reviewers check source use, calculations, missing explanations and the exported slides. [Quality gates](shared/quality.md) describe the checks, their limits and when a revision can reuse approved work. Missing data or an unavailable review capability must be disclosed. Independent verification remains essential before relying on any output.

## Example prompts

### Start a company review

> Read equity-research-skills-india/company/india-company-analysis/SKILL.md. Start a company review for my chosen NSE ticker. Propose peers, scope, periods, metrics and exclusions for my confirmation. Use ./my-research as the research root.

No prior industry dossier is required. Company research requires StockScans. After confirmation the assistant checks live statements, requests Business Overview, Growth Catalysts, Guidance and Forensic for each approved issuer, verifies filings and delivers a full PowerPoint dossier for review. Default coverage is two years and eight quarters. Discuss on request. Create a Word thesis only after confirming investment and explicitly requesting it. Append discussed quarterly reviews to that same file. An explicit company refresh archives only the selected stock. Keep the bundle together for the shared archive helper.

One confirmation covers collection through delivery. A short lead workflow routes written reports, call summaries, recovery transcripts, segments, management interviews and broker research to three specialists. Read full focal annual reports and calls, check issuer and exchange originals and investigate market context independently. Company work never collects Deep Dive or uses an industry pack. Industry work retains its five reports. Review every distinct relevant accessible brokerage report. Lessons are optional for specific unanswered questions.

Learn how the business is changing, what protects returns and how funding and execution affect existing shareholders. Follow commitments through outcomes and revisions. The synthesis author and producer work separately from three independent reviewers. The [company briefs](company/india-company-analysis/roles.md) explain responsibilities. For subsequent requested quarterly updates collect changes since the prior cutoff and revisit the original argument without rewriting it.

### Build a company deck offline

> Read equity-research-skills-india/company/company-investment-presentation/SKILL.md. Use ./my-evidence and its brief to create ./company.pptx without new retrieval.

Company slides use the supplied pack and shared helpers offline. Run python3 shared/presentation_audit.py company.pptx from the package directory using the correct deck path.

### Start an industry review

Use the [opening and follow-up messages](industry_message_templates.md) one at a time. After lightweight read-only discovery, the first reply offers three routes: study the whole industry, focus on one sub-industry, or cover the industry with extra depth in selected segments. You choose before the agent proposes peers and metrics.

Confirm two years of history and three forward years by default. The industry workflow teaches through numbers without financial modelling. Use published forecasts, announced plans and qualitative alternatives. Do not generate independent projections or target prices. Keep hypothetical teaching examples separate from the outlook. Choose financial peers separately from the wider supply universe. The team maps investment timelines, capacity and demand, profit pools and shifts in earnings potential. Every forward input and output carries a label in the data and slides. The new record format applies to new industry work, leaving prior packs intact.

> Read equity-research-skills-india/industry/india-industry-review/SKILL.md and run it from the beginning. I want to understand Indian hospitals as a first-time investor. Discuss the industry boundary and economics with me before proposing peers, periods and metrics. Use ./my-research as the research root.

**Approve the peer set and research design separately.** This authorises collection only. The lead collects each peer’s five SOIC written reports, concall summaries, management interviews and segment data once. It checks issuer and exchange archives (NSE/BSE) for original disclosures independently of provider results. A link is not a reviewed document, and several pages of one filing are not several filings. Incomplete call summaries require full transcript recovery for affected quarters or an explicit gap.

**Review the Excel workbook before analysis.** Check Coverage, Evidence and Originals for missing companies, periods, substitutions and access failures. Explicitly approve the workbook and peer set, or ask for changes. Changes trigger a revised workbook and another pause. Even complete coverage requires approval. The company workflow does not add this checkpoint.

**After approval**, the lead coordinates six roles. Industry and financial researchers own separate evidence, checking material conclusions against original pages. A synthesis author turns the findings into comparative exhibits, including changes in profit pools and a capacity calendar where disclosures permit. A reviewer challenges missing insights, inconsistent metric definitions and unsupported causal claims before production. The producer builds the deck and a separate reviewer checks the exact export.

An offline presentation can test synthesis and review, but cannot establish whether live collection found all relevant filings. Compare retrieval counts and stage-level token usage only where recorded; unavailable usage is not zero.

During discussion the assistant maintains one discussion_summary.docx, reports substantive changes and revisits open questions. Your own observations remain separate from analyst interpretations. Close or resume discussion whenever you like.

### Build slides from your own evidence

> Read equity-research-skills-india/industry/investment-presentation/SKILL.md. Use the approved brief, source register, financial extracts and reports in ./my-evidence. Build an editable industry primer at ./industry-primer.pptx. Flag missing evidence and do not collect new data.

This standalone route needs no financial connector. Use the company skills for company assessments. Revisions to an industry review still follow the research skill’s provider rule.

## Data and files

StockScans is mandatory for company research and the default for industry research. Only an industry brief may explicitly select another authorised provider. The assistant must retrieve a live company statement before starting research or revising the review. If access fails, it stops and alerts you. Keep credentials in your host’s secure connector settings.

Keep one private root next to the package, with a separate workspace per subject.

```text
equity-research/
  .industry-research-root
  industry/<industry-slug>/
  company/<stock-slug>/
```

Each study owns its raw, processed and archive directories. An industry refresh leaves all companies alone. To migrate a legacy layout, preserve the root marker, separate active stocks from industries and verify file hashes before refreshing. Keep dated archives intact. The helper rejects legacy or cross-scope targets. Use a separate empty directory for a custom root. Originals go in `raw/` and the presentation, sources and calculations go in `processed/`. Keep private evidence outside this distribution. Check the source licences before sharing a completed research pack.

Explicitly approve a specific finished deck to retain that version and its supporting research. The assistant removes superseded generated versions of that deck in the active cycle. Feedback alone leaves drafts intact. Original evidence and archives are preserved.

An explicit fresh review archives the previous cycle. A discussion or slide correction leaves the research cycle intact. The archive helper checks the root marker and previews proposed moves. Only use `--apply` for an explicitly requested refresh. From the bundle folder, replace the example paths with actual paths.

```sh
python3 shared/archive_cycle.py /path/to/research/industry/hospitals --root /path/to/research --scope industry
python3 shared/archive_cycle.py /path/to/research/company/example --root /path/to/research --scope stock
python3 shared/validate_research.py /path/to/research/industry/hospitals --gate delivery
python3 shared/presentation_audit.py /path/to/industry-primer.pptx --appendix 36
```

Replace 36 with the actual divider slide or use --no-appendix. The audits check evidence records, numerical agreement, links, captions, legends and axis bounds. Review automatic scales and warnings manually. Verify the underlying calculations and inspect rendered slides separately. These skills do not place trades or provide personalised investment advice.

## Reusable calculations

Start with the [metric list](shared/metric_list.md). Add new calculations in shared/ and corresponding tests in [tests/test_metrics.py](tests/test_metrics.py). From the repository root, run `python3 -B shared/metric_catalog.py --write` and `python3 -B -m unittest discover -s tests`.

The team checks source rows, validates routine calculations in batches and independently recalculates material conclusions. The final review compares exported datasets and inspects rendered slides. Record the separate datasets_sha256 in presentation review. Formatting-only changes require a fresh presentation check and leave research approval intact. Published targets may support labelled required growth arithmetic. If three years of guidance are unavailable, automatically use the available periods for each company, segment and metric. Show gaps and continue even when no guidance is available.


## Contributing and testing

Read [AGENTS.md](AGENTS.md) and [the data policy](DATA_POLICY.md). Use fictional fixtures only. From the checkout, enable the local hook and run the offline suite.

```sh
git config core.hooksPath .githooks
python3 -B shared/check_release.py
```

The check inspects the Git index, checks local links, compiles helpers and runs metric and workflow tests. Stage intended changes first. Review the staged diff manually for sensitive content. CI runs the same checks without a data provider. These tests do not assess a live research run or investment performance.

## Licence and limitations

Original code and documentation are available under [MIT](LICENSE). Third-party content and access rights remain separate. Read [Data rights and privacy](DATA_POLICY.md) before connecting a provider, contributing or distributing research. This project provides educational research tools. It does not provide investment advice, trading signals or execution.
