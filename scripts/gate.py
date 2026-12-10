#!/usr/bin/env python3
"""Gate job of the AI review workflow.

Decides, cheaply and before any model is called, whether this event gets a review:

  action  review | note | skip
  tier    standard | deep
  profiles, model, PR number, ...

It fails closed: anything unexpected means "skip" with a reason in the log. It only exits
non-zero for a configuration error in the workflow itself (for example a forbidden model).
Standard library only, so it runs on a bare runner.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import sys
import urllib.error
import urllib.request

DEEP_LABEL = "deep-review"
TRUSTED_ASSOCIATIONS = {"OWNER", "MEMBER", "COLLABORATOR"}
REVIEW_ACTIONS = {"opened", "synchronize", "reopened", "ready_for_review"}
PROFILE_ORDER = ["firmware", "gateware", "go", "python"]
PROFILE_EXTENSIONS = {
    "firmware": (".c", ".h", ".cc", ".cpp", ".hpp", ".s", ".S", ".ld"),
    "gateware": (".v", ".sv", ".vh", ".svh"),
    "go": (".go",),
    "python": (".py", ".pyi"),
}
VALID_PROFILES = set(PROFILE_ORDER) | {"auto", "generic"}
# Never a Claude model (the point is a second opinion from another model family) and never
# OpenRouter's auto router (we want a deterministic, known reviewer).
FORBIDDEN_MODEL = re.compile(r"anthropic|claude|(^|/)auto$|^~", re.IGNORECASE)
COMMAND_RE = re.compile(r"^/(deep-review|review)(?=\s|$)")
MAX_FILE_PAGES = 30  # the API returns at most 3000 files


class Skip(Exception):
    """This event gets no review; the message says why."""


# ---------------------------------------------------------------- pure decision logic


def parse_command(body: str | None) -> str | None:
    """Tier asked for by a PR comment, or None if the comment is not a command."""
    for line in (body or "").splitlines():
        line = line.strip()
        if not line:
            continue
        m = COMMAND_RE.match(line)
        if not m:
            return None
        return "deep" if m.group(1) == "deep-review" else "standard"
    return None


def classify_event(event_name: str, event: dict, review_bot_prs: bool) -> tuple[str, int]:
    """Return (tier, pr_number) for an event that may get a review, else raise Skip."""
    action = event.get("action")
    if event_name == "pull_request":
        pr = event.get("pull_request") or {}
        number = pr.get("number")
        if action == "labeled":
            label = (event.get("label") or {}).get("name")
            if label != DEEP_LABEL:
                raise Skip(f"label '{label}' is not '{DEEP_LABEL}'")
            tier = "deep"
        elif action in REVIEW_ACTIONS:
            labels = {lbl.get("name") for lbl in pr.get("labels") or []}
            if action == "opened" and DEEP_LABEL in labels:
                raise Skip(f"opened with the '{DEEP_LABEL}' label: its 'labeled' event runs the deep review")
            tier = "standard"
        else:
            raise Skip(f"pull_request action '{action}' does not trigger a review")
        user = pr.get("user") or {}
        if user.get("type") == "Bot" and not review_bot_prs:
            raise Skip(f"PR author {user.get('login')} is a bot (set review_bot_prs: true to review bot PRs)")
        return tier, number

    if event_name == "issue_comment":
        if action != "created":
            raise Skip(f"issue_comment action '{action}' is ignored")
        issue = event.get("issue") or {}
        if not issue.get("pull_request"):
            raise Skip("comment is on an issue, not a pull request")
        comment = event.get("comment") or {}
        tier = parse_command(comment.get("body"))
        if tier is None:
            raise Skip("comment is not a /review or /deep-review command")
        association = comment.get("author_association")
        if association not in TRUSTED_ASSOCIATIONS:
            login = (comment.get("user") or {}).get("login")
            raise Skip(
                f"command from {login} ignored: author_association {association} is not one of "
                f"{', '.join(sorted(TRUSTED_ASSOCIATIONS))}"
            )
        return tier, issue.get("number")

    raise Skip(f"event '{event_name}' is not handled (use pull_request and issue_comment)")


def check_pr(pr: dict, repository: str) -> None:
    """Raise Skip for PRs we never review: drafts, closed PRs, fork PRs."""
    if pr.get("draft"):
        raise Skip("PR is a draft (it is reviewed when marked ready for review)")
    if pr.get("state") != "open":
        raise Skip(f"PR is {pr.get('state')}")
    head_repo = ((pr.get("head") or {}).get("repo") or {}).get("full_name")
    if head_repo != repository:
        raise Skip(f"PR comes from a fork ({head_repo or 'deleted repository'}); fork PRs are not reviewed")


def load_globs(text: str) -> list[str]:
    globs = []
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            globs.append(line)
    return globs


def is_ignored(path: str, globs: list[str]) -> bool:
    # fnmatchcase: '*' matches across '/', the same as PR-Agent's ignore.glob.
    return any(fnmatch.fnmatchcase(path, g) for g in globs)


def analyze_files(files: list[dict], globs: list[str]) -> tuple[list[str], int, int]:
    """Return (reviewed paths, changed lines in reviewed files, number of ignored files)."""
    kept, lines, ignored = [], 0, 0
    for f in files:
        path = f.get("filename", "")
        if is_ignored(path, globs):
            ignored += 1
            continue
        kept.append(path)
        lines += int(f.get("additions", 0)) + int(f.get("deletions", 0))
    return kept, lines, ignored


def detect_profiles(paths: list[str]) -> list[str]:
    found = set()
    for path in paths:
        for profile, exts in PROFILE_EXTENSIONS.items():
            if path.endswith(exts):
                found.add(profile)
    return [p for p in PROFILE_ORDER if p in found]


def resolve_profiles(requested: str, paths: list[str]) -> list[str]:
    names = [p.strip() for p in (requested or "auto").split(",") if p.strip()] or ["auto"]
    unknown = [p for p in names if p not in VALID_PROFILES]
    if unknown:
        raise ValueError(f"unknown profile(s) {unknown}; use {sorted(VALID_PROFILES)}")
    if "auto" in names:
        return detect_profiles(paths)
    return [p for p in PROFILE_ORDER if p in names]


def check_model(model: str) -> None:
    if not model or FORBIDDEN_MODEL.search(model):
        raise ValueError(f"model '{model}' is not allowed: no Claude models, no auto router, no ~latest aliases")


# ---------------------------------------------------------------- I/O


def http_json(url: str, token: str) -> tuple[int, object]:
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "ai-review-gate",
    })
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode() or "null")
    except urllib.error.HTTPError as e:
        return e.code, None


def github_get(path: str) -> object:
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    status, data = http_json(f"{api}{path}", os.environ["GH_TOKEN"])
    if status != 200:
        raise Skip(f"GitHub API {path} returned HTTP {status}")
    return data


def list_pr_files(repository: str, number: int) -> list[dict]:
    files: list[dict] = []
    for page in range(1, MAX_FILE_PAGES + 1):
        batch = github_get(f"/repos/{repository}/pulls/{number}/files?per_page=100&page={page}")
        files.extend(batch)
        if len(batch) < 100:
            break
    return files


def check_openrouter_key(key: str) -> None:
    """Skip, with a warning, when the key is rejected or out of credit. Costs no tokens."""
    status, data = http_json("https://openrouter.ai/api/v1/key", key)
    if status == 401:
        raise Skip("WARNING: OpenRouter rejected OPENROUTER_API_KEY (HTTP 401); is it still the placeholder?")
    if status != 200:
        raise Skip(f"WARNING: OpenRouter key check returned HTTP {status}; skipping this review")
    info = (data or {}).get("data") or {}
    remaining = info.get("limit_remaining")
    print(f"OpenRouter key: usage ${info.get('usage')}, limit ${info.get('limit')}, remaining ${remaining}")
    if remaining is not None and remaining <= 0:
        raise Skip("WARNING: OpenRouter key has no credit left this month (limit reached)")


def write_outputs(values: dict) -> None:
    out = os.environ.get("GITHUB_OUTPUT")
    lines = [f"{k}={v}" for k, v in values.items()]
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    else:
        print("\n".join(lines))


def summary(text: str) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")


def main() -> int:
    env = os.environ
    repository = env["GITHUB_REPOSITORY"]
    event_name = env["GITHUB_EVENT_NAME"]
    with open(env["GITHUB_EVENT_PATH"], encoding="utf-8") as fh:
        event = json.load(fh)

    outputs = {"action": "skip", "tier": "", "model": "", "fallback_model": "", "profiles": "",
               "pr_number": "", "changed_lines": "0", "max_tokens": "", "reason": ""}
    try:
        models = {
            "standard": (env["STANDARD_MODEL"], env["STANDARD_FALLBACK"], env.get("STANDARD_MAX_TOKENS", "100000")),
            "deep": (env["DEEP_MODEL"], env["DEEP_FALLBACK"], env.get("DEEP_MAX_TOKENS", "200000")),
        }
        for primary, fallback, _ in models.values():
            check_model(primary)
            check_model(fallback)
        max_lines = int(env.get("MAX_DIFF_LINES") or 3000)
        globs = load_globs(open(env["IGNORE_FILE"], encoding="utf-8").read())
        globs += load_globs(env.get("EXTRA_IGNORE_GLOBS", ""))
        requested_profile = env.get("PROFILE", "auto")
        resolve_profiles(requested_profile, [])  # validate early
    except (KeyError, ValueError) as e:
        print(f"::error::AI review is misconfigured: {e}")
        return 1

    try:
        tier, number = classify_event(event_name, event, env.get("REVIEW_BOT_PRS", "false") == "true")
        outputs["pr_number"] = str(number)
        pr = event.get("pull_request") if event_name == "pull_request" else None
        if pr is None:
            pr = github_get(f"/repos/{repository}/pulls/{number}")
        check_pr(pr, repository)
        if not env.get("OPENROUTER_API_KEY"):
            raise Skip("no OPENROUTER_API_KEY secret (fork PR, or the caller did not pass secrets: inherit)")

        kept, lines, ignored = analyze_files(list_pr_files(repository, number), globs)
        if not kept:
            raise Skip(f"all {ignored} changed file(s) match the ignore list")
        profiles = resolve_profiles(requested_profile, kept)
        check_openrouter_key(env["OPENROUTER_API_KEY"])

        model, fallback, max_tokens = models[tier]
        action = "note" if tier == "standard" and lines > max_lines else "review"
        outputs.update(action=action, tier=tier, model=model, fallback_model=fallback, max_tokens=max_tokens,
                       profiles=",".join(profiles), changed_lines=str(lines))
        reason = (f"{tier} review of PR #{number}: {len(kept)} file(s), {lines} changed line(s), "
                  f"{ignored} ignored, profiles [{', '.join(profiles) or 'generic'}], model {model}")
        if action == "note":
            reason = f"diff too large for a standard review ({lines} > {max_lines} lines); posting a note"
        outputs["reason"] = reason
        print(f"AI review: {reason}")
    except Skip as s:
        msg = str(s)
        outputs["reason"] = msg
        if msg.startswith("WARNING: "):
            print(f"::warning title=AI review skipped::{msg[len('WARNING: '):]}")
        else:
            print(f"AI review skipped: {msg}")

    summary(f"**AI review gate:** {outputs['action']}: {outputs['reason']}")
    write_outputs(outputs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
