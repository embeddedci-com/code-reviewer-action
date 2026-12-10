# Reviewer context: code-reviewer-action

This repository is the reusable AI review workflow itself. It is also the template for the
`.github/ai-review/*.md` files other repositories add: a short description of how the code is put
together, so the reviewer can spot design mistakes, not only local bugs.

## How it fits together

- `.github/workflows/review.yml` is a `workflow_call` workflow. Callers use `pull_request` and
  `issue_comment`, never `pull_request_target`. No PR code is checked out or executed.
- `scripts/gate.py` decides review/note/skip, tier and profiles. It must fail closed: anything
  unexpected is a skip with a reason, and only a workflow misconfiguration exits non-zero.
- Secrets reach only the gate (key check) and the PR-Agent container. Never echo them, never put
  them in command-line arguments.
- Models are OpenRouter slugs set only in `review.yml` inputs. Claude models and the auto router are
  refused by the gate.

## Test fixtures

End-to-end test PRs (throwaway branches) add fixtures under `testdata/e2e/`, modelled on benchpod-firmware:
- Gateware runs on one 48 MHz clock; 24 MHz is derived by divide-by-2. Any value crossing between
  clock domains must use the `cdc_pulse_payload` module; hand-rolled synchronizers are not allowed.
- The pulse that latches a crossed value must not be the pulse that consumes it.
