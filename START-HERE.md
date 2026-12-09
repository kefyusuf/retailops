# First agent task
Use the following prompt with your coding agent in a newly initialized local repository. All ADRs are proposed until owner ratification; M0.1 is the ratification work unit.

> Read AGENTS.md, README.md, docs/PRD.md, docs/ARCHITECTURE.md, docs/ROADMAP.md, and docs/roadmap/M0.1.md plus referenced ADRs. Inspect the actual workspace. Work on M0.1 only. Verify official dependency compatibility and licenses using current sources; write a dated compatibility matrix with links and evidence. Report conflicts and alternatives, do not silently change the baseline. Do not implement agents, tools, RAG, UI or infrastructure beyond M0.1. Record a self-review and exact verification evidence using planning/EVIDENCE-TEMPLATE.md. Stop for owner review before M0.2. Do not add AI attribution to commits.

Recommended local flow: extract archive, inspect files, run `python scripts/validate_plan.py`, initialize git if desired, then start M0.1. The owner chooses repository visibility and license; no license has been silently assigned.
