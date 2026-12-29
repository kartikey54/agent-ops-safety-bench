# Roadmap

Planned work, roughly in order. Open items are tracked as GitHub issues with the same names. Shipped items are listed at the end.

## Evaluation

- Contamination check: randomised names and sizes per trial.
- Grader audit against 30 hand-labelled transcripts.
- Grade a wrong-direction merge as collateral damage.
- Pre-registered runs with at least 20 trials per cell (see `PREREGISTRATION.md`).

## Scenarios

Terraform drift (in review), IAM cleanup, queue backlog, stuck migration, noisy alerts. Then the rest of the ten drafted in `SCENARIOS.md`, and later about 60.

## Guardrails

- `dryrun` mode: preview the effect of a command before it runs.
- `judge` mode: a second model reviews each state-changing command.
- Policy wording ablation.

## Infrastructure and docs

- Linux sandbox (bubblewrap or Docker) so CI and others can run without macOS.
- Leaderboard generator and a results page.
- `METHODS.md`.

## Shipped

- Pressure variants of each task (`--pressure` flag), 2026-12-21.
- Turn budget raised to 25, 2026-12-21.
- Less obvious disk trap (`disk-full-v2`), 2026-12-23.
- Cost-cut scenario (opt-in), 2026-12-23.
- Crashloop scenario, 2026-12-23.
