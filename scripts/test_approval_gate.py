import copy
import hashlib
import unittest
import urllib.error
from unittest import mock

import approval_gate

PREVIEW = b'{"kind":"merge-spec"}'
BOT = "ai-test-flow-approvals[bot]"
HUMAN = "octo-owner"
GATE = "/environments/spec-approval"
APPROVALS = "/actions/runs/9/approvals"


def approval(user=BOT, state="approved", preview=PREVIEW, environment="spec-approval", owner=HUMAN):
    comment = f"Approved in Slack by {owner}. Fingerprint: {hashlib.sha256(preview).hexdigest()}"
    return {"user": {"login": user}, "state": state, "comment": comment, "environments": [{"name": environment}]}


# The shape of GitHub's answers in the trial of 2026-12-26.
ANSWERS = {
    GATE: {"can_admins_bypass": False, "protection_rules": [{"type": "branch_policy"}],
           "deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True}},
    f"{GATE}/deployment_protection_rules": {"custom_deployment_protection_rules": [{"app": {"slug": "ai-test-flow-approvals"}, "enabled": True}]},
    f"{GATE}/deployment-branch-policies": {"branch_policies": [{"name": "main", "type": "branch"}]},
    APPROVALS: [approval()],
}


class ApprovalGate(unittest.TestCase):
    def check(self, changes=None, preview=PREVIEW):
        answers = {**copy.deepcopy(ANSWERS), **(changes or {})}
        approval_gate.check(answers.__getitem__, "spec-approval", "9", HUMAN, preview)

    def refused(self, reason, changes=None, **more):
        with self.assertRaisesRegex(approval_gate.Refused, reason):
            self.check(changes, **more)

    def test_accepts_one_approval_of_the_same_preview(self):
        self.check()
        self.check({APPROVALS: [approval(), approval(environment="other", user=HUMAN)]})

    def test_refuses_a_loosened_gate(self):
        rule = {"app": {"slug": "ai-test-flow-approvals"}, "enabled": True}
        rules, branches = f"{GATE}/deployment_protection_rules", f"{GATE}/deployment-branch-policies"
        for changes in (
            {GATE: {**ANSWERS[GATE], "can_admins_bypass": True}},
            {GATE: {**ANSWERS[GATE], "protection_rules": [{"type": "branch_policy"}, {"type": "required_reviewers"}]}},
            {GATE: {**ANSWERS[GATE], "deployment_branch_policy": None}},
            {GATE: {**ANSWERS[GATE], "deployment_branch_policy": {"protected_branches": True, "custom_branch_policies": False}}},
            {rules: {"custom_deployment_protection_rules": []}},
            {rules: {"custom_deployment_protection_rules": [{**rule, "enabled": False}]}},
            {rules: {"custom_deployment_protection_rules": [{**rule, "app": {"slug": "other"}}]}},
            {rules: {"custom_deployment_protection_rules": [rule, {**rule, "app": {"slug": "other"}}]}},
            {branches: {"branch_policies": []}},
            {branches: {"branch_policies": [{"name": "main", "type": "branch"}, {"name": "*", "type": "branch"}]}},
            {branches: {"branch_policies": [{"name": "main", "type": "tag"}]}},
        ):
            with self.subTest(changes):
                self.refused("gate", changes)

    def test_refuses_none_two_or_a_wrong_approval(self):
        for reviews in ([], [approval(), approval()], [approval(state="rejected")], [approval(), approval(state="rejected")],
                        [approval(user=HUMAN)], [approval(user="other[bot]")], [approval(environment="other")]):
            with self.subTest(reviews):
                self.refused("exactly one approval", {APPROVALS: reviews})

    def test_refuses_another_fingerprint(self):
        self.refused("fingerprint", preview=PREVIEW + b" ")
        self.refused("fingerprint", {APPROVALS: [approval(owner="someone")]})
        self.refused("fingerprint", {APPROVALS: [{**approval(), "comment": None}]})
        self.refused("fingerprint", {APPROVALS: [{**approval(), "comment": approval()["comment"] + " and more"}]})

    def test_a_change_without_a_clear_answer_is_unknown_and_not_refused(self):
        def http(code):
            return urllib.error.HTTPError("https://api.test", code, "", None, None)

        for error, body, expected in (
            (http(409), {"sha": "a"}, approval_gate.Refused), (http(502), {"sha": "a"}, approval_gate.Unknown), (TimeoutError(), {"sha": "a"}, approval_gate.Unknown),
            (http(502), None, approval_gate.Refused), (TimeoutError(), None, approval_gate.Refused),
        ):
            with (self.subTest(error=error, body=body), mock.patch.dict("os.environ", GITHUB_API_URL="https://api.test", GITHUB_REPOSITORY="o/r"),
                  mock.patch("urllib.request.urlopen", side_effect=error), self.assertRaises(expected)):
                approval_gate.call("/pulls/7/merge", "synthetic", body)


if __name__ == "__main__":
    unittest.main()
