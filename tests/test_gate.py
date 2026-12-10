"""Unit tests for scripts/gate.py decision logic. Run: python3 -m unittest discover -s tests"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import gate  # noqa: E402

REPO = "embeddedci-com/example"
GLOBS = gate.load_globs(open(os.path.join(os.path.dirname(__file__), "..", "config", "ignore-globs.txt")).read())


def pr_event(action, labels=(), user_type="User", label=None):
    ev = {"action": action, "pull_request": {
        "number": 7, "labels": [{"name": n} for n in labels], "user": {"login": "someone", "type": user_type}}}
    if label:
        ev["label"] = {"name": label}
    return ev


def comment_event(body, association="MEMBER", on_pr=True, action="created"):
    issue = {"number": 9}
    if on_pr:
        issue["pull_request"] = {"url": "x"}
    return {"action": action, "issue": issue,
            "comment": {"body": body, "author_association": association, "user": {"login": "someone"}}}


class ClassifyEvent(unittest.TestCase):
    def test_push_is_standard(self):
        for action in ("opened", "synchronize", "reopened", "ready_for_review"):
            self.assertEqual(gate.classify_event("pull_request", pr_event(action), False), ("standard", 7))

    def test_deep_label_is_deep(self):
        self.assertEqual(gate.classify_event("pull_request", pr_event("labeled", label="deep-review"), False),
                         ("deep", 7))

    def test_other_label_skips(self):
        with self.assertRaises(gate.Skip):
            gate.classify_event("pull_request", pr_event("labeled", label="bug"), False)

    def test_opened_with_deep_label_left_to_labeled_event(self):
        with self.assertRaises(gate.Skip):
            gate.classify_event("pull_request", pr_event("opened", labels=["deep-review"]), False)

    def test_push_with_deep_label_still_standard(self):
        self.assertEqual(gate.classify_event("pull_request", pr_event("synchronize", labels=["deep-review"]), False),
                         ("standard", 7))

    def test_closed_and_edited_skip(self):
        for action in ("closed", "edited", "unlabeled"):
            with self.assertRaises(gate.Skip):
                gate.classify_event("pull_request", pr_event(action), False)

    def test_bot_pr_skipped_unless_enabled(self):
        with self.assertRaises(gate.Skip):
            gate.classify_event("pull_request", pr_event("opened", user_type="Bot"), False)
        self.assertEqual(gate.classify_event("pull_request", pr_event("opened", user_type="Bot"), True)[0], "standard")

    def test_comment_commands(self):
        self.assertEqual(gate.classify_event("issue_comment", comment_event("/deep-review"), False), ("deep", 9))
        self.assertEqual(gate.classify_event("issue_comment", comment_event("/review please"), False),
                         ("standard", 9))
        self.assertEqual(gate.classify_event("issue_comment", comment_event("\n  /deep-review\nthanks"), False)[0],
                         "deep")

    def test_comment_not_command(self):
        for body in ("looks good", "please /review", "/reviewer", "/deep-reviewing", ""):
            with self.assertRaises(gate.Skip, msg=body):
                gate.classify_event("issue_comment", comment_event(body), False)

    def test_comment_untrusted_author(self):
        for assoc in ("CONTRIBUTOR", "FIRST_TIME_CONTRIBUTOR", "NONE", None):
            with self.assertRaises(gate.Skip):
                gate.classify_event("issue_comment", comment_event("/deep-review", association=assoc), False)
        for assoc in ("OWNER", "MEMBER", "COLLABORATOR"):
            gate.classify_event("issue_comment", comment_event("/deep-review", association=assoc), False)

    def test_comment_on_issue_or_edited(self):
        with self.assertRaises(gate.Skip):
            gate.classify_event("issue_comment", comment_event("/review", on_pr=False), False)
        with self.assertRaises(gate.Skip):
            gate.classify_event("issue_comment", comment_event("/review", action="edited"), False)

    def test_pull_request_target_not_handled(self):
        with self.assertRaises(gate.Skip):
            gate.classify_event("pull_request_target", pr_event("opened"), False)


class CheckPr(unittest.TestCase):
    def pr(self, **kw):
        base = {"draft": False, "state": "open", "head": {"repo": {"full_name": REPO}}}
        base.update(kw)
        return base

    def test_ok(self):
        gate.check_pr(self.pr(), REPO)

    def test_draft(self):
        with self.assertRaisesRegex(gate.Skip, "draft"):
            gate.check_pr(self.pr(draft=True), REPO)

    def test_closed(self):
        with self.assertRaises(gate.Skip):
            gate.check_pr(self.pr(state="closed"), REPO)

    def test_fork_and_deleted_fork(self):
        with self.assertRaisesRegex(gate.Skip, "fork"):
            gate.check_pr(self.pr(head={"repo": {"full_name": "stranger/example"}}), REPO)
        with self.assertRaisesRegex(gate.Skip, "fork"):
            gate.check_pr(self.pr(head={"repo": None}), REPO)


class Files(unittest.TestCase):
    def test_ignore_list(self):
        for path in ("pcb/main.kicad_pcb", "a.kicad_sch", "gerbers/board-F_Cu.gtl", "build/fw.bin", "x/y.hex",
                     "uv.lock", "web/package-lock.json", "go.sum", "stm32h563/lib/stm32cube/cmsis_core/x.h",
                     "scenario/ThirdParty/vl53l0x/api.c", "vendor/x/y.go", "proto/a_pb2.py", "fab/drill.drl"):
            self.assertTrue(gate.is_ignored(path, GLOBS), path)
        for path in ("src/main.c", "ice40/src/top.v", "cmd/root.go", "benchpod/client.py", "README.md",
                     "stm32h563/src/lock.c", "docs/locking.md"):
            self.assertFalse(gate.is_ignored(path, GLOBS), path)

    def test_analyze_counts_only_reviewed_files(self):
        files = [{"filename": "pcb/a.kicad_pcb", "additions": 9000, "deletions": 1000},
                 {"filename": "src/a.c", "additions": 10, "deletions": 5}]
        self.assertEqual(gate.analyze_files(files, GLOBS), (["src/a.c"], 15, 1))


class Profiles(unittest.TestCase):
    def test_auto(self):
        self.assertEqual(gate.resolve_profiles("auto", ["a.c", "b.v", "c.md"]), ["firmware", "gateware"])
        self.assertEqual(gate.resolve_profiles("auto", ["x.py", "y.go"]), ["go", "python"])
        self.assertEqual(gate.resolve_profiles("auto", ["README.md"]), [])

    def test_explicit(self):
        self.assertEqual(gate.resolve_profiles("python", ["a.c"]), ["python"])
        self.assertEqual(gate.resolve_profiles("gateware, firmware", []), ["firmware", "gateware"])
        self.assertEqual(gate.resolve_profiles("generic", ["a.c"]), [])

    def test_unknown(self):
        with self.assertRaises(ValueError):
            gate.resolve_profiles("rust", [])


class Models(unittest.TestCase):
    def test_allowed(self):
        for m in ("deepseek/deepseek-v4.1-flash", "google/gemini-3.8-flash", "openai/gpt-6.2-sol",
                  "google/gemini-4-neon"):
            gate.check_model(m)

    def test_forbidden(self):
        for m in ("anthropic/claude-opus-5.5", "openrouter/auto", "auto", "~google/gemini-neon-latest", "",
                  "some/claude-distill"):
            with self.assertRaises(ValueError, msg=m):
                gate.check_model(m)


if __name__ == "__main__":
    unittest.main()
