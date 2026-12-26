#!/usr/bin/env python3
## Copyright (c) 2026 qtop contributors
## SPDX-License-Identifier: MIT
"""Print the GitHub release notes of a version from its CHANGELOG section; read-only.

Each item gets the emoji of its prefix (cicd/cd/changelog.py). With --pr, the pull requests are
listed by title and author, read with the gh CLI; the leading date and tags of a title are left
out. --commit finds the pull requests itself, and --title-file writes the release title, themed after
the first one: release-draft.yml writes the draft with both. Otherwise the title and a gh command that
drafts the release go to stderr.
--pr-summary prints the section's items as the Summary bullets of a pull request description instead.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

try:
    from cicd.cd.changelog import EMOJI, prefix_of, sections
except ImportError:
    from changelog import EMOJI, prefix_of, sections

ROOT = Path(__file__).resolve().parents[2]
TITLE_TAGS = re.compile(r"^(?:\d{8}\s+)?(?:\([^)]*\)\s*)*")
VERIFY = """
### Verify a download
The wheel and the source package are signed by this repository's build workflow; the other files describe them. With the GitHub CLI:

```bash
gh attestation verify <wheel or source package> --repo {repo} --signer-workflow {repo}/.github/workflows/attest.yml --source-ref refs/tags/v{version}
```"""


def gh_pull_request(repo, number):
    """Return (title, author login, url) of a pull request, read with the gh CLI."""
    output = subprocess.check_output(["gh", "pr", "view", str(number), "--repo", repo, "--json", "title,author,url"], universal_newlines=True)
    data = json.loads(output)
    return data["title"], data["author"]["login"], data["url"]


def gh_merged_numbers(repo, commit):
    """Return the numbers of the merged pull requests that brought commit."""
    path = "repos/%s/commits/%s/pulls" % (repo, commit)
    return [int(number) for number in subprocess.check_output(["gh", "api", path, "--jq", ".[] | select(.merged_at).number"], universal_newlines=True).split()]


def notes(changelog, version, repo, pull_requests=()):
    """Return the release notes of version: items with emoji, how to verify, pull requests and the compare link."""
    found = sections(changelog)
    versions = [name for name, _ in found]
    if version not in versions:
        raise ValueError("no CHANGELOG section %s" % version)
    index = versions.index(version)
    lines = ["## What's Changed"]
    lines += ["* %s %s" % (EMOJI[prefix_of(item)], item) if prefix_of(item) in EMOJI else "* " + item for item in found[index][1]]
    lines.append(VERIFY.format(repo=repo, version=version))
    if pull_requests:
        lines += ["", "### Pull requests"]
        lines += ["* %s by @%s in %s" % (TITLE_TAGS.sub("", title), author, url) for title, author, url in pull_requests]
    if index + 1 < len(found):
        lines += ["", "**Full Changelog**: https://github.com/%s/compare/v%s...v%s" % (repo, versions[index + 1], version)]
    return "\n".join(lines) + "\n"


def pr_summary(changelog, version):
    """Return the items of version as pull request Summary bullets, one per CHANGELOG line."""
    found = dict(sections(changelog))
    if version not in found:
        raise ValueError("no CHANGELOG section %s" % version)
    return "".join("- %s\n" % item for item in found[version])


def parse_args(argv=None):
    """Parse the version, pull requests, theme and repository."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", help="CHANGELOG version (default: the latest)")
    parser.add_argument("--pr", type=int, action="append", default=[], help="pull request number to list; repeatable")
    parser.add_argument("--commit", help="list the merged pull requests of this commit instead")
    parser.add_argument("--theme", default="", help="words after 'v<version>: ' in the title (default: from the first pull request)")
    parser.add_argument("--title-file", help="write the title here instead of suggesting a gh command")
    parser.add_argument("--repo", help="GitHub repository, <owner>/<name>; only --pr-summary does without")
    parser.add_argument("--pr-summary", action="store_true", help="print only the items, as pull request Summary bullets")
    args = parser.parse_args(argv)
    if not (args.repo or args.pr_summary):
        parser.error("--repo is needed")
    return args


def main(argv=None, read_pr=gh_pull_request, read_numbers=gh_merged_numbers):
    """Print the notes to stdout; the title goes to --title-file, or to stderr in a draft command."""
    args = parse_args(argv)
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    version = args.version or sections(changelog)[0][0]
    try:
        if args.pr_summary:
            sys.stdout.write(pr_summary(changelog, version))
            return 0
        numbers = read_numbers(args.repo, args.commit) if args.commit else args.pr
        pull_requests = [read_pr(args.repo, number) for number in numbers]
        body = notes(changelog, version, args.repo, pull_requests)
    except (ValueError, subprocess.CalledProcessError, OSError) as exc:
        print("cd-release-notes: %s" % exc, file=sys.stderr)
        return 2
    sys.stdout.write(body)
    theme = args.theme or (TITLE_TAGS.sub("", pull_requests[0][0]).replace("release sprint: ", "", 1) if pull_requests else "")
    title = "v%s: %s" % (version, theme) if theme else "v" + version
    if args.title_file:
        Path(args.title_file).write_text(title + "\n", encoding="utf-8")
        return 0
    print("\nDraft it with:\n  gh release create v%s --repo %s --draft --verify-tag --title %r --notes-file <this output>" % (version, args.repo, title), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
