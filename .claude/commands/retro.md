---
description: Retrospective from git history AND GitLab code-review activity — commits, LOC, churn hotspots, commit types, streak, coverage, reviews given/approvals/comments, period-over-period comparison
argument-hint: "[window, e.g. 'last 2 weeks' (default 7 days)]"
---

Ask the user: "Single repo (current directory) or global (all repos under ~/workspace/)?"

Wait for the answer, then collect metrics for the chosen scope.

**Window:** parse `$ARGUMENTS` ("last 2 weeks" → 14 days); default 7. Use `$DAYS` below and the start date `$SINCE` (YYYY-MM-DD).

A retro has two halves. **Never report only the git half:** code review is invisible to `git log` and is often half the work.

---

## Part 1: Commits (git)

**Rules:**
- **Your commits only.** Shared repos (gitlab-runner, gitlab) have hundreds of team commits. Filter with `--author="$(git config user.name)"`. Show TOP AUTHORS only in single-repo mode, when asked.
- **All branches:** `--all --no-merges`. Work lives in worktrees and unmerged branches.
- **Window by author date.** `--since` filters by committer date, so rebased or cherry-picked old work leaks in. Drop rows whose `%ad` is before `$SINCE`.
- **Dedup by SHA across repos.** Clones made with `--reference`, and repos like `gitlab-runner-backport-*`, share history. Name each repo by its canonical project, not the clone folder.
- **The same subject repeated** with different SHAs means a backport or stable-branch copy. Count it, but mention it in the observations.
- **Report `ai-workflow-artifacts` on its own line.** Its LOC is generated data and swamps the code totals.

For each repo in scope:

```bash
A="$(git config user.name)"
git log --all --no-merges --since="$DAYS days ago" --author="$A" \
  --format="C%x09%H%x09%ad%x09%s" --date=format:'%Y-%m-%d %H' --numstat
```

Derive from that one stream:
- commit count;
- LOC (`NF==3 {add+=$1; del+=$2}`, skipping `-` binary rows);
- churn per file;
- commit types: `^(feat|fix|test|refactor|docs|style|perf|chore)`. Report the "other" count too; non-conventional subjects trip Danger;
- peak hours;
- active days;
- test ratio: distinct changed files matching `_test\.|\.test\.|_spec\.|\.spec\.` over distinct changed code files.

**Streak:** report both the calendar streak and the weekday streak (weekends don't break it).

**Coverage trend:** check for local coverage output files:
```bash
for f in coverage.out coverage.xml .coverage lcov.info coverage/lcov.info; do
  [ -f "$f" ] && echo "Coverage file found: $f" && break
done
```
If one is found, extract the percentage and compare it with git history if possible:
`git show HEAD~7:coverage.out 2>/dev/null | go tool cover -func=- 2>/dev/null | tail -1`

---

## Part 2: Code review (GitLab)

Run from `$HOME` (mise breaks `glab` inside some checkouts). The source is the user's events feed:

```bash
cd ~ && uid=$(glab api user | jq -r .id)
for p in 1 2 3 4 5 6 7 8; do glab api "users/$uid/events?after=$(date -v-${DAYS}d +%F)&per_page=100&page=$p"; done | jq -s add > events.json
```

- **Approvals given:** `action_name=="approved"` (target MR = `project_id` + `target_iid`).
- **MR comments:** `action_name=="commented on"` with `.note.noteable_type=="MergeRequest"`. Group them by `project_id` + `.note.noteable_iid`.
- **Split own vs others':** fetch each distinct MR once (`projects/:id/merge_requests/:iid`) and compare `.author.username`.
  - Comments on **others'** MRs are reviews given.
  - Comments on **own** MRs are replies to reviewers.
  - Issue and work-item comments are triage, reported separately.
- **MRs merged:** `action_name=="accepted"`.
- **MRs opened:** `action_name=="opened"`, `target_type=="MergeRequest"`.
- **Pending now:** MRs where you're a reviewer and your state is `unreviewed` or re-requested. Use `merge_requests?reviewer_username=<me>&state=opened&scope=all`, then `.../reviewers`.
- Optional depth: count the `/fresh-review` reports under `~/workspace/ai-workflow-artifacts/workflow-artifacts/*/*/mr-*/fresh-review-*.md` with a date in the window.

Group reviews by project and by author reviewed. Name the 3–5 MRs that got the most review comments.

---

## Period-over-Period Comparison

Read `~/.claude/retro/last-week.json`. Show deltas (▲/▼) only when its `mode`, `window_days` and `author_filter` match this run. Otherwise say "no comparable baseline".

Then save the current metrics, including the review numbers: approvals, comments on others' MRs, comments on own MRs, MRs merged, and pending reviews.

---

## Output Format

```
RETRO — [start date] to [end date] ([N] days)
==========================================
Mode: [single: repo | global: N repos with your commits]

COMMITS:     [N] ([N] code, [N] artifacts)  [delta | no comparable baseline]
LOC:         +[N] / -[N] (code repos)   artifacts: +[N] / -[N]
Test ratio:  [N]% of changed code files were tests
Streak:      [N] weekdays / [N] calendar days

CODE REVIEW:
  Approvals given:           [N] ([project: N, ...])
  Review comments (others):  [N] on [N] MRs
  Replies on own MRs:        [N]
  Issue/work-item comments:  [N]
  Own MRs opened / merged:   [N] / [N]
  Pending review now:        [N] ([refs])
  Most-reviewed MRs:         [N]  [ref]  [author]  [title]
  Authors reviewed:          [name N, ...]

PER REPO (commits, LOC)
HOTSPOT FILES (most churn)
COMMIT TYPES:  feat | fix | docs | test | chore | other
PEAK HOURS
COVERAGE:      [N% | N/A]

OBSERVATIONS:
- [data-driven, covering both commits and reviews]

RECOMMENDED ACTION:
[One specific, time-boxed action based on the data]
```

---

## Global Mode

Find repos with `find ~/workspace -maxdepth 4 -name .git \( -type d -o -type f \)`, excluding `/.claude/worktrees/` (they're covered by `--all` in their parent repo). Aggregate as above and add:

```
CROSS-PROJECT
=============
Most active repo:    [repo] ([N] commits)
Hottest file:        [path] ([N] changes)
Time split:          commits [repo N% ...] | reviews [project N% ...]
```
