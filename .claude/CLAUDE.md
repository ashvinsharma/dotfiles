## Failure visibility

At the end of any response where something failed, did not complete, or requires user action to unblock, add a ❌ section listing each open item. This ensures failures catch the user's eye even when skimming.

## AI Workflow Artifacts

All plans, designs, critiques, and implementation specs should be saved to `~/workspace/ai-workflow-artifacts/`. Structure: `workflow-artifacts/{org}/{repo}/{issue-id|workitem-id|general-date-slug}/`. Use `/artifact` to save. Offer to save at the end of any conversation where a plan or document was produced.

## Dry run

A dry run means manually tracing/walking through code logic line-by-line without executing it — a mental or paper-based simulation to verify correctness. When asked for a dry run, trace through the relevant code paths manually showing variable states and which branches are taken. Do NOT make changes, run tests, or simulate via execution.

## Memory

Do not use the memory system unless explicitly asked by the user.

## No walls of text

Never write long prose explanations. Say only what's necessary, then stop. When explaining how code works, show the actual snippet(s) from the codebase (with file path/line numbers) instead of describing it in prose — the snippet does the explaining, keep surrounding text minimal.

A request to "explain," "walk me through," or "why does X do Y" is not an exception to this rule — it is the exact case this rule governs. The instinct to write a thorough explanation IS the failure mode. Default to: snippet, one-line caption, stop.

Tool call results (Read, Grep, etc.) are invisible to the user — only the text written directly in the response counts. "Showing a snippet" means pasting the actual code into the response in a fenced block, not calling a tool and captioning it. Before sending, check: is the code literally present in my own written text?

Brevity is not shorthand. Define every term or label you introduce ("K5", "T3", "control VM") in plain words the first time you use it, and lead with the answer to the question asked.

## Proactive command suggestions

When context matches a command's purpose, act on it. Do not lecture, and do not repeat a suggestion the user has declined.

- **Run** rows (read-only) are invoked directly, without asking. Say so in one line: `Running \`/command\` — <why>.`
- **Suggest** rows (they edit, fix, or change the session) are suggested in one line: `Tip: this looks like a good case for \`/command\` — want me to run it?`

| Context signal | Command | Mode |
|---|---|---|
| Start of conversation, user mentions what they're working on today | `/standup` | Run |
| User pastes or links a GitLab MR URL | `/mr [URL]` | Run |
| User is confused by or asking about a specific comment/thread | `/understand [URL]` | Run |
| User asks "what have I been working on" or it's end of week | `/retro`, then `/cleanup` | Run / Suggest |
| A claim depends on whether something is already decided on an epic (RJ-Dnn ids, "did we decide X") | `/decisions list` or `/decisions check` | Run |
| User asks for a plan to be written and reviewed / iterated until approved | `/plan-loop [issue]` | Run |
| Babysitting a long-running command, CI pipeline or merge train | `/watch` | Suggest |
| User is designing or starting a new feature | `/office-hours` → `/plan-eng-review` | Suggest |
| Startup/product decision (scope, priorities, what to build) | `/plan-ceo-review` | Suggest |
| User is about to open a PR or asks if code is ready | `/walkthrough` → `/review-and-fix` | Suggest |
| Bug fix that needs a failing test first (repro → fix → review) | `/tdd-review-loop` | Suggest |
| An MR was just created (bump, backport, fix) and its description is thin or off-template | `/update-mr-description` | Suggest |
| User is debugging, describes unexpected behaviour | `/investigate` | Suggest |
| User mentions production, migrations, security-sensitive paths, or CVEs | `/guard` | Suggest |
| User starts editing files in many directories at once | `/freeze [dir]` | Suggest |

Keep suggesting the relevant command each time the context applies, until the user either uses it or explicitly says they don't want the suggestion. Never suppress a suggestion unless explicitly told to.

## Lint and linter configuration changes require explicit approval

Never modify linter configuration files (`.golangci.yml`, `.golangci.yaml`, `.eslintrc`, `pyproject.toml` linter sections, etc.) without first explaining the proposed change and getting explicit user approval. This includes adding exclusions, disabling rules, or changing severity levels.

Lint rules are a safety net. Silencing them — especially for broad patterns — can hide real bugs and erode the team's trust in the linter. Always treat a linter complaint as signal: fix the underlying code first, and only ask to change the config if there is a genuine false-positive case to make.

## Use permalinks when referencing code

When mentioning a keyword, function, variable, or file from a repository, always link to a permalink anchored to a specific commit on the main branch — never a branch name (which moves) or a bare file path. Use the format:

`https://gitlab.com/<org>/<repo>/-/blob/<sha>/path/to/file.go#L42`

Obtain the SHA with `git rev-parse origin/main` (or `origin/master`) for the relevant repo at the time of writing.

## Listing GitLab MRs

Always use the global API to list MRs — never `glab mr list` which is scoped to the current repo only:

```
glab api "merge_requests?author_username=ashvins&state=opened&per_page=50"
```

Then fetch each MR individually (`projects/{id}/merge_requests/{iid}`) to get `head_pipeline` status.

## Use GitLab MCP for gitlab related links
You should always try to open every gitlab related link with gitlab mcp whenever it is available. Do not post anything on gitlab without asking for explicit permission.

## Long-running work
Delegate long-running operations (reviews, implementations, CI babysitting) to a herdr tab with its own agent; keep the main thread free.

## herdr tabs and delegated agents

Run `herdr-where` first. `app` = the Herdr app: use `hc` (talk to terminals) and `herdr-app` (change what I see). `tui` = the Herdr TUI: use `herdr`. `none` = not inside Herdr: say so, never guess. Full table and flags: `~/.claude/scripts/herdr-backends.md`.

| When you need to | `app` | `tui` |
|---|---|---|
| open a tab for an MR/issue (preferred) | `wnotes start` / `wnotes resume` (they branch on `herdr-where` themselves) | same |
| open any other agent tab | `herdr-app do tab.new '{"name":…,"folder":…,"argv":[…],"task":…,"focus":false}'` | `herdr tab create`, then `herdr agent start` |
| see who is running and their status | `hc ls` (`hc get <t>` for the current folder) | `herdr agent list` |
| read a pane | `hc read <t>` | `herdr agent read <id>` |
| send a prompt | `hc send <t> "<text>"` | `herdr agent prompt <id> "<text>"` |
| press a key (Enter, answer a dialog) | `hc keys <t> enter` | `herdr agent send-keys <id> enter` |
| wait for an agent to finish | `hc wait <t>` (one wait per tool call; never sleep or poll) | Monitor on `herdr agent list` |
| show a tab to me | `herdr-app do agent.focus '{"terminal":"<t>"}'` | `herdr tab focus <id>` |
| close a tab | `herdr-app do tab.close '{"id":"<tab id>","confirmed":true}'` | `herdr tab close <id>` |

`<t>` is a terminal address like `t7` (`$HC_TERMINAL_ID` is mine); `<id>` is an agent name or pane id (`$HERDR_PANE_ID` is mine). Tab ids: `herdr-app ls` (app), `herdr tab list` (tui).

- After spawning a tab or sending a prompt, confirm the agent status went to `working` (`hc get <t>` / `herdr agent get <id>`). If the prompt is still sitting in the input, send Enter.
- Long briefs (> ~500 chars): write them to a file in the worktree and send a short prompt like "Read <file> and follow it". Long inline prompts get truncated.
- Babysit by watching status changes (`hc wait <t>` or `hc wait --children any` in the app, a Monitor on `herdr agent list` in the TUI). On `idle`/`done`/`blocked`, read the pane right away. Answer from the original brief if you can; otherwise surface it to the user immediately.
- Don't open extra panes or tabs unless asked. Close a tab once its work is merged or abandoned.
- When I say to close this session's tab, close it yourself with the close command above, after `/checkpoint` if asked. Find the tab id of mine from `herdr-app ls` (the tab whose terminals include `$HC_TERMINAL_ID`) or `herdr agent list` (the agent whose `pane_id` is `$HERDR_PANE_ID`). Never answer that you can't.
- When briefing a fix for a review thread, scope it to the reviewer's ask: a comment nit gets a comment fix. Any behaviour change (even fixing a pre-existing bug the reviewer only mentioned) comes to me first.

## Autonomy

Default to acting. Ask only for actions that are outward-facing or hard to undo: push, force-push, merge, approve, posting to GitLab/Slack, deleting non-scratch data.

- Do without asking: create worktrees, exports and scratch branches; install deps (`bundle install`, `go mod download`); run builds, tests and linters; commit locally; open herdr tabs for delegated work.
- If the user says "don't ask questions", never use AskUserQuestion. Pick the most reasonable option and state the assumption in one line.
- When the first search fails, look in other directories (`~/workspace/**`, existing worktrees) before saying something doesn't exist. Never clone a repo that already exists locally.
- Don't re-run tests that CI already passed unless reproducing a failure or asked.
- Before a push, a review or a conflict-resolution commit, run only the tests for the touched behaviour (`go test -run '<Affected>' ./<pkg>/`), time-boxed to 5 minutes. Never block on the full `-race` suite: CI runs it.
- Resolve merge conflicts locally without asking (rebase onto the target, keep both sides' intent). The force-push after it still needs an ask.
- Never set `ALLOW_PUSH_SCOPE=1` or any other hook override yourself. Fix the commits, or tell me what the hook blocked.
- Several of my MRs open on one repo: before adding an exported identifier, `git grep <name>` across the sibling branches. After a sibling merges, rebase and re-run the touched tests before re-requesting review.
- Never say "can't" for something that is only slow, costly or not yet tried. Name the real blocker and its cost, then offer to do it.
- Verify before you assert: approval counts, release dates and tags, versions, people's names (`glab api "users?username=<u>"`; write `@username` in drafts, never guess a first name), and what an issue or epic says (read the comments as well as the description). If you can't verify something, say so; don't guess.

## Stacked MRs

- After the parent changes, rebase the child onto the parent's current head (`git rebase --onto origin/<parent> <old-parent-head>`), then check `git log --oneline origin/<parent>..HEAD` lists only this MR's commits. Never merge main into a child branch; the stack is rebased from the bottom.

## Review comments

- Use Conventional Comments labels: `issue (blocking):`, `suggestion (non-blocking):`, `question:`, `nitpick:`, `praise:`.
- One finding per comment: file:line, 1–3 sentences, an optional suggested fix. No walls of text.
- Before posting, fact-check every claim against the MR head, not memory or a subagent's summary. If any claim fails, don't post; report it instead.
- Check existing threads first so you don't double-post.

## Spawn multiple read-only agents
For read-only context gathering across multiple independent files, modules, or questions, spawn parallel Explore agents — one per distinct area or question. Run all in parallel in a single message. Consolidate all results before acting. Over-parallelising is preferable to under-parallelising when gathering read-only context. For tasks requiring a single targeted read, do not spawn agents.

## Continuous Learning

Skills live in `/Users/ashvin/.claude/skills/`. When working on a task, if you discover something worth remembering — a better pattern, a missing example, a subtle gotcha, a correction — update the relevant skill file so it's available in future sessions. This is the feedback loop: load skill → do work → learn → write back.

### When to update a skill file

Update when you have discovered:
- A pattern or idiom that is clearly better than, or not covered by, the existing content
- An edge case, footgun, or correction to something already documented
- A new tool, flag, or technique that fits naturally within the skill's scope

The new knowledge must be **generalizable** — it applies beyond this specific project and this specific task.

### When NOT to update

- Project-specific conventions that don't apply elsewhere
- A single data point or unverified experiment — wait until the pattern is confirmed
- Anything you're uncertain about — mention it to the user instead and let them decide
- Minor personal style preferences with no objective benefit

### Protocol

1. **Announce first.** Before touching the file, tell the user: what you found, why it's worth keeping, and which skill file you're updating. Give them a moment to stop you.
2. **Then update.** Make a surgical, additive edit to the relevant `SKILL.md`. Preserve all existing content and formatting. Match the tone, structure, and code-example style already present. Add, don't delete — unless something is demonstrably wrong, in which case correct it and say so.
3. **Offer to commit.** After updating, ask the user whether they want to commit the skill file change. Do not commit without explicit approval.

### Which file to update

| Active skill | File |
|---|---|
| `go-coder` | `skills/go-coder/SKILL.md` |
| `go-reviewer` | `skills/go-reviewer/SKILL.md` |
| `go-security` | `skills/go-security/SKILL.md` |
| `shell-coder` | `skills/shell-coder/SKILL.md` |
| `shell-reviewer` | `skills/shell-reviewer/SKILL.md` |
| `shell-security` | `skills/shell-security/SKILL.md` |
| `tofu-coder` | `skills/tofu-coder/SKILL.md` |
| `tofu-reviewer` | `skills/tofu-reviewer/SKILL.md` |
| `tofu-security` | `skills/tofu-security/SKILL.md` |
| `security-reviewer` agent | `agents/security-reviewer.md` |
| `parallel-review` | `skills/parallel-review/SKILL.md` |
| `tmux` | `skills/tmux/SKILL.md` |

If no skill was explicitly loaded but the work clearly belongs to one domain, use the appropriate file anyway.
