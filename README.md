# code-reviewer-action

A reusable GitHub Actions workflow that gives every pull request an independent AI review from a
non-Claude model, through [OpenRouter](https://openrouter.ai) and the open-source
[PR-Agent](https://github.com/qodo-ai/pr-agent) engine. Used by the `embeddedci-com` repositories.

Reviews are advisory: the reviewer only comments, never pushes, and is not a required check.

## Add it to a repository

Create `.github/workflows/ai-review.yml`:

```yaml
name: AI review
on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review, labeled]
  issue_comment:
    types: [created]
permissions:
  contents: read
  pull-requests: write
  issues: write
jobs:
  review:
    uses: embeddedci-com/code-reviewer-action/.github/workflows/review.yml@v1
    secrets:
      # Only the review key, not every repository secret.
      OPENROUTER_API_KEY: ${{ secrets.OPENROUTER_API_KEY }}
```

The repository needs the `OPENROUTER_API_KEY` secret (an organization secret works). Create a
`deep-review` label if you want to use the deep tier by label.

Use `pull_request`, never `pull_request_target`: the workflow does not need it, and fork PRs are
skipped on purpose.

## What it does

| Event | Result |
|---|---|
| PR opened, pushed, reopened, marked ready | standard review |
| `deep-review` label added | deep review |
| comment `/review` | standard review |
| comment `/deep-review` | deep review |
| draft PR, closed PR, fork PR, bot PR, other labels or comments | skipped (reason in the log) |
| standard tier, diff over `max_diff_lines` | short note instead of a review |
| key missing, rejected (401) or out of credit | skipped with a warning, check stays green |

Comment commands are honored only from users whose `author_association` is OWNER, MEMBER or
COLLABORATOR. PR code is never checked out or run: PR-Agent reads the diff through the API.
Each push updates the same review comment instead of adding a new one (the workflow names its
login, `github-actions[bot]`, so PR-Agent can find its comment). It posts no "review updated"
note either, so a PR sends one notification email for its review, not one per push.

| Tier | Model | Fallback |
|---|---|---|
| standard | `openai/gpt-6-luna` | `z-ai/glm-5.3-flash` |
| deep | `openai/gpt-6.2-sol` | `openai/gpt-6-luna` |

The deep tier also sends more surrounding code and more repository context, and asks the model to
trace effects outside the diff.

## Rules and context

The model's instructions are built from three layers:

1. [`rules/global.md`](rules/global.md): real bugs, architectural mistakes, concurrency and
   security; at most 3 findings, each with a concrete trigger; no hedged findings or style nits.
2. Profile rules, picked from the changed file types (`profile: auto`) or set by the caller:
   [`firmware`](rules/firmware.md) (`.c/.h`), [`gateware`](rules/gateware.md) (`.v/.sv`),
   [`go`](rules/go.md), [`python`](rules/python.md). Mixed PRs get each matching profile.
3. Repository context, read from the repository's **default branch** (a PR cannot change the
   context it is reviewed against). By default:
   - `.github/ai-review/*.md`: notes written for the reviewer: how the app is put together,
     invariants, ownership and threading rules, cross-repo contracts, "never do X" rules.
   - `ARCHITECTURE.md` (or `docs/ARCHITECTURE.md`)
   - `AGENTS.md`

   Context is capped at 400 lines (standard) and 1200 lines (deep). Keep it to what a reviewer
   needs to spot a wrong design, not a full manual.

A repository's `.pr_agent.toml` is not read: models and keys are set only here. Put
repository-specific review notes in `.github/ai-review/` instead.

Files that are never sent to the model (KiCad, Gerbers, binaries, lockfiles, vendored HAL/CMSIS,
generated code) are listed in [`config/ignore-globs.txt`](config/ignore-globs.txt).

## Inputs

All optional.

| Input | Default | |
|---|---|---|
| `profile` | `auto` | `auto`, `generic`, or a comma list of `firmware,gateware,go,python` |
| `standard_model`, `standard_fallback_model` | see above | OpenRouter slugs |
| `deep_model`, `deep_fallback_model` | see above | OpenRouter slugs |
| `max_diff_lines` | `3000` | standard tier limit, ignored files not counted |
| `extra_ignore_globs` | | more globs, one per line |
| `context_files` | see above | JSON list of repository context files |
| `review_bot_prs` | `false` | also review PRs opened by bots |
| `action_ref` | `v1` | ref to load rules and scripts from (for testing this repo) |

Claude models, OpenRouter's auto router and `~latest` aliases are refused.

## Versions

Callers pin `@v1`, a tag that moves to the latest `v1.x.y` release. Changing a model or a rule is a
new release plus moving `v1`; callers do not change.

## Development

```bash
python3 -m unittest discover -s tests
actionlint
```

## License

Apache-2.0
