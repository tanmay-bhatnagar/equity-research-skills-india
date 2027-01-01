# Working on Equity Research Skills India

Start at [industry research](industry/india-industry-review/SKILL.md) or [company research](company/india-company-analysis/SKILL.md). Each workflow hands off to its own presentation skill. For approved evidence use [industry presentation](industry/investment-presentation/SKILL.md) or [company presentation](company/company-investment-presentation/SKILL.md) directly.

Keep common helpers in shared/ and offline suites in tests/. From the repository root run `python3 -B -m unittest discover -s tests`. Keep research and credentials outside the checkout. Use fictional test cases. Read DATA_POLICY.md before contributing.

For a study, follow the selected SKILL.md and shared/quality.md. Research requires explicit user intent and confirmed scope. Use a dedicated sibling research root. Never run a study during maintenance or tests.

For changes, check affected workflows, update tests and release notes and keep relative links portable. Review new paths explicitly in .gitignore. Run python3 -B shared/check_release.py and inspect the staged diff before publishing. Never include private material in a commit or a test log.

New companies follow [Company 5.7.1](shared/quality.md#company-571) and the [role briefs](company/india-company-analysis/roles.md). Use one scope confirmation, shared written collection, separate management ownership and three independent reviews. Industry remains on workflow 5.5.0. Keep old workflows readable and use offline fictional fixtures for changes to shared code.

Use independent private branches industry/<slug> and company/<slug>. Never import an industry study into a company cycle. Only industry collection requests Deep Dive. Keep shared utilities neutral and run the two isolated acceptance suites as part of the release check.
