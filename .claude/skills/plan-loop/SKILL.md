---
name: plan-loop
description: Write an implementation plan for an issue and iterate it through independent reviews until a reviewer explicitly approves — /plan-eng-review → /artifact → fresh critique (plan + issue only) → revise → repeat. Stops at an approved plan; never implements, commits code, pushes or posts. Use for "plan this and get it reviewed until approved", or /plan-loop <issue-url> [--max-rounds N].
argument-hint: "<issue url | group/project#N> [--max-rounds N (default 5)] [--context TEXT]"
---

# Plan loop

Runs unattended. Do not ask the user anything mid-loop; record open questions in the plan's "Open questions" section.

## 0. Setup
- Fetch the issue (title, description, labels, last ~10 non-system notes) with `glab api` from `$HOME`.
- Check what's already merged for it (`related_merge_requests`) so the plan covers only the remaining work.
- Artifact dir: `~/workspace/ai-workflow-artifacts/workflow-artifacts/<org>/<repo>/issue-<iid>/a-plan/`.

## 1. Plan (round n)
- Round 1: run `/plan-eng-review` on the issue. Later rounds: revise the previous plan, fixing every blocking and should-fix point (and cheap nits).
- Save it with `/artifact` as `v{nn}/plan-v{nn}.md`. Every claim about code cites `file:line` at a pinned SHA.

## 2. Critique (independent)
- First choice: `/critique` (GPT-5 via opencode). **If the critique file is empty or under ~20 lines, treat it as a failure** (an expired token fails silently), note "opencode unavailable" and fall back.
- Fallback: `Agent` with `subagent_type: "reviewer"`. A NEW agent every round, never `fork`. The prompt holds only: the plan file path, the issue text verbatim, the repo checkout path. No chat context, no earlier critiques.
- The reviewer must end with exactly one verdict line: `VERDICT: APPROVED` or `VERDICT: CHANGES REQUESTED`, plus findings labelled blocking / should-fix / nit.
- Save it as `v{nn}/critique-v{nn}.md` and commit the artifacts repo.

## 3. Loop
- `APPROVED` → stop. `CHANGES REQUESTED` and rounds < max → go to step 1 with n+1.
- Max rounds reached without approval → stop and list the open points.

## 4. Hand back
- One short report: final plan path, a one-line table per round (round | blocking | should-fix | verdict), and open items in a ❌ section (scope against AGENTS.md stop lines, priority/security flags, investigations not fixed).
- Run `/checkpoint`.

## Never
Implement, commit code, push, or post to GitLab. Committing the artifacts repo is allowed.
