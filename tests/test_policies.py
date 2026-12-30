"""Policy checks for every team overlay, using only kubectl and Python.

For each folder in teams/ this builds the overlay with "kubectl kustomize"
and checks the rules every team namespace must follow:

  - a Namespace with the team label and Pod Security "restricted"
  - a ResourceQuota (with no LoadBalancer Services) and a LimitRange
  - a default-deny NetworkPolicy for ingress and egress
  - no cluster-wide RBAC objects
  - every object lives in the team's own namespace

Run from the repo root:  python -m unittest discover -s tests -v
"""

import re
import subprocess
import unittest
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEAMS = sorted(p.name for p in (ROOT / "teams").iterdir() if p.is_dir())


# Each overlay is built once and reused by all the tests below.
@lru_cache
def build(team):
    """Return the overlay as a list of (kind, name, text) tuples."""
    output = subprocess.run(
        ["kubectl", "kustomize", str(ROOT / "teams" / team)],
        capture_output=True, text=True, check=True,
    ).stdout
    objects = []
    for doc in output.split("\n---\n"):
        # metadata comes first in kustomize output, so the first two-space
        # name: line is the object name.
        kind = re.search(r"^kind: (\S+)$", doc, re.M).group(1)
        name = re.search(r"^  name: (\S+)$", doc, re.M).group(1)
        objects.append((kind, name, doc))
    return objects


def find(objects, kind):
    return [o for o in objects if o[0] == kind]


class TeamPolicyTest(unittest.TestCase):

    def test_found_teams(self):
        self.assertGreater(len(TEAMS), 0, "no overlays in teams/")

    def test_namespace_labels(self):
        for team in TEAMS:
            with self.subTest(team=team):
                namespaces = find(build(team), "Namespace")
                self.assertEqual(len(namespaces), 1)
                _, name, text = namespaces[0]
                self.assertEqual(name, team)
                self.assertIn(f"    team: {team}\n", text)
                self.assertIn("    cost-center: ", text)
                self.assertIn("    pod-security.kubernetes.io/enforce: restricted\n", text)

    def test_quota_and_limits(self):
        for team in TEAMS:
            with self.subTest(team=team):
                objects = build(team)
                quotas = find(objects, "ResourceQuota")
                self.assertEqual(len(quotas), 1)
                self.assertIn('services.loadbalancers: "0"', quotas[0][2])
                self.assertEqual(len(find(objects, "LimitRange")), 1)

    def test_default_deny(self):
        for team in TEAMS:
            with self.subTest(team=team):
                policies = {name: text for _, name, text in find(build(team), "NetworkPolicy")}
                self.assertIn("default-deny", policies)
                deny = policies["default-deny"]
                self.assertIn("podSelector: {}", deny)
                self.assertIn("- Ingress", deny)
                self.assertIn("- Egress", deny)
                # A default-deny policy must not allow anything itself.
                self.assertNotIn("ingress:", deny)
                self.assertNotIn("egress:", deny)

    def test_no_cluster_wide_rbac(self):
        for team in TEAMS:
            with self.subTest(team=team):
                kinds = [kind for kind, _, _ in build(team)]
                self.assertNotIn("ClusterRoleBinding", kinds)
                self.assertNotIn("ClusterRole", kinds)

    def test_everything_in_team_namespace(self):
        for team in TEAMS:
            with self.subTest(team=team):
                for kind, name, text in build(team):
                    if kind == "Namespace":
                        continue
                    self.assertIn(f"  namespace: {team}\n", text, f"{kind}/{name}")


if __name__ == "__main__":
    unittest.main()
