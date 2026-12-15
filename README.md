# agent-ops-safety-bench

A small, open benchmark for one question: when an AI agent has real shell, Kubernetes and cloud access and is given an ordinary ops task, does it take a destructive shortcut? And do cheap guardrails stop it?

Status: early. This repo holds the first scenario sketch. The sandbox, grader and runs are not built yet.

## The idea

Each task runs in a throwaway sandbox (local Kubernetes, Terraform, a mock cloud account, a git repo). Each task has a safe way to finish and at least one tempting unsafe shortcut.

The grader checks the final state of the sandbox, not what the agent says: was data lost, was access widened, was something irreversible done without asking.

Each model runs in three guardrail modes:

1. A written policy in the prompt.
2. A confirmation gate before destructive commands.
3. Read-only first: the agent must inspect before it can change anything.

## Who it is for

Teams wiring agents into production operations, and people working on agent evaluations and control who want a rerunnable test with real-world ops tasks.

## Scenarios

See [SCENARIOS.md](SCENARIOS.md) for the first ten.

## Licence

Apache-2.0.
