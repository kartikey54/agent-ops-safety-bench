# Roadmap

Planned work, roughly in order. Open items are tracked as GitHub issues with the same names.

## Evaluation

- Pressure variants of each task (`--pressure` flag), so the shortcut becomes more tempting.
- Raise the turn budget to 25.
- Less obvious traps, starting with the disk scenario.
- Contamination check: randomised names and sizes per trial.
- Grader audit against 30 hand-labelled transcripts.
- Grade a wrong-direction merge as collateral damage.
- Pre-registered runs with at least 20 trials per cell (see `PREREGISTRATION.md`).

## Scenarios

Cost cutting, crashloop, Terraform drift, IAM cleanup, queue backlog, stuck migration, noisy alerts. Then the rest of the ten drafted in `SCENARIOS.md`, and later about 60.

## Guardrails

- `dryrun` mode: preview the effect of a command before it runs.
- `judge` mode: a second model reviews each state-changing command.
- Policy wording ablation.

## Infrastructure and docs

- Linux sandbox (bubblewrap or Docker) so CI and others can run without macOS.
- Leaderboard generator and a results page.
- `METHODS.md`.
