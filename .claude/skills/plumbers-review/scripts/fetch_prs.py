#!/usr/bin/env python3
"""List open PRs that wait on the current GitHub user's review.

A PR is listed when either
  * the user is requested as a reviewer by name ("direct"), or
  * the team is requested and no other team member is requested by name ("team"),
and the user's latest approve/request-changes review is not an approval.

For each PR, the files whose CODEOWNERS entry (last matching rule, as on GitHub)
names the team are picked out, and their patches are written to
<out-dir>/<number>.diff. The rest of the output is JSON on stdout.

Usage: fetch_prs.py [--repo recogni/rock] [--team rock-plumbers] [--out-dir DIR]
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

QUERY = """
query($q: String!, $login: String!, $endCursor: String) {
  search(query: $q, type: ISSUE, first: 50, after: $endCursor) {
    pageInfo { hasNextPage endCursor }
    nodes { ... on PullRequest {
      number title isDraft url updatedAt baseRefName author { login }
      additions deletions changedFiles
      reviewRequests(first: 50) { nodes { requestedReviewer {
        __typename ... on User { login } ... on Team { slug } } } }
      reviews(last: 100, author: $login) { nodes { state submittedAt } }
    } }
  }
}
"""


def gh(*args: str) -> str:
    proc = subprocess.run(["gh", *args], capture_output=True, text=True)
    if proc.returncode != 0:
        sys.exit(f"gh {args[0]} {args[-1] if len(args) < 4 else ''} failed:\n{proc.stderr}")
    return proc.stdout


def gh_json_pages(*args: str) -> list:
    """`gh api --paginate --slurp` result: one entry per page."""
    return json.loads(gh("api", "--paginate", "--slurp", *args))


def codeowners_rules(repo: str, ref: str) -> list[tuple[re.Pattern, list[str]]]:
    text = gh("api", "-H", "Accept: application/vnd.github.raw",
              f"repos/{repo}/contents/.github/CODEOWNERS?ref={ref}")
    rules = []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        pattern, *owners = line.split()
        rules.append((pattern_to_regex(pattern), owners))
    return rules


def pattern_to_regex(pattern: str) -> re.Pattern:
    """gitignore-style CODEOWNERS pattern -> regex over repo-relative paths."""
    anchored = pattern.startswith("/") or "/" in pattern.rstrip("/")
    dir_only = pattern.endswith("/")
    p = pattern.strip("/")
    out, i = [], 0
    while i < len(p):
        if p.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif p.startswith("**", i):
            out.append(".*")
            i += 2
        elif p[i] == "*":
            out.append("[^/]*")
            i += 1
        elif p[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(p[i]))
            i += 1
    prefix = "^" if anchored else "^(?:.*/)?"
    suffix = "/.*$" if dir_only else "(?:/.*)?$"
    return re.compile(prefix + "".join(out) + suffix)


def owners_of(path: str, rules) -> list[str]:
    owners: list[str] = []
    for regex, rule_owners in rules:  # last match wins
        if regex.match(path):
            owners = rule_owners
    return owners


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="recogni/rock")
    ap.add_argument("--team", default="rock-plumbers")
    ap.add_argument("--out-dir", default=None, help="where to write <number>.diff files")
    args = ap.parse_args()

    org = args.repo.split("/")[0]
    team_handle = f"@{org}/{args.team}"
    out_dir = Path(args.out_dir or tempfile.mkdtemp(prefix="plumbers-review-"))
    out_dir.mkdir(parents=True, exist_ok=True)

    me = gh("api", "user", "-q", ".login").strip()
    members = {u["login"] for page in gh_json_pages(f"orgs/{org}/teams/{args.team}/members")
               for u in page} - {me}

    # review-requested:<me> also matches requests to any team the user is in.
    pages = gh_json_pages("graphql", "-f", f"query={QUERY}",
                          "-f", f"q=repo:{args.repo} is:pr is:open review-requested:{me}",
                          "-f", f"login={me}")
    candidates = [n for page in pages for n in page["data"]["search"]["nodes"]]

    rules_by_ref: dict[str, list] = {}
    result = []
    for pr in candidates:
        requested = [r["requestedReviewer"] for r in pr["reviewRequests"]["nodes"]
                     if r["requestedReviewer"]]
        users = {r["login"] for r in requested if r["__typename"] == "User"}
        teams = {r["slug"] for r in requested if r["__typename"] == "Team"}

        decisive = [r for r in pr["reviews"]["nodes"]
                    if r["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED")]
        if decisive and decisive[-1]["state"] == "APPROVED":
            continue

        if me in users:
            reason = "direct"
        elif args.team in teams and not users & members:
            reason = "team"
        else:
            continue

        ref = pr["baseRefName"]
        if ref not in rules_by_ref:
            rules_by_ref[ref] = codeowners_rules(args.repo, ref)
        rules = rules_by_ref[ref]

        files = [f for page in gh_json_pages(f"repos/{args.repo}/pulls/{pr['number']}/files")
                 for f in page]
        owned = [f for f in files if team_handle in owners_of(f["filename"], rules)]

        diff_path = out_dir / f"{pr['number']}.diff"
        with diff_path.open("w") as fh:
            for f in owned:
                fh.write(f"=== {f['status']} {f['filename']} (+{f['additions']} -{f['deletions']})\n")
                fh.write((f.get("patch") or "(patch not available: binary or too large)") + "\n\n")

        result.append({
            "number": pr["number"],
            "title": pr["title"],
            "author": pr["author"]["login"] if pr["author"] else None,
            "draft": pr["isDraft"],
            "reason": reason,
            "updated": pr["updatedAt"][:10],
            "github_url": pr["url"],
            "graphite_url": f"https://app.graphite.dev/github/pr/{args.repo}/{pr['number']}",
            "size": {"files": pr["changedFiles"], "additions": pr["additions"],
                     "deletions": pr["deletions"]},
            "requested_users": sorted(users),
            "team_owned_files": [f["filename"] for f in owned],
            "team_owned_diff": str(diff_path),
        })

    json.dump({"me": me, "team": args.team, "out_dir": str(out_dir), "prs": result},
              sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
