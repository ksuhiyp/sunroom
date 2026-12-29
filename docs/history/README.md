# History notes

## Commit hashes before 28 Dec 2026

On 28 Dec 2026 the email address of every commit was rewritten to `ksuhiyp@gmail.com`, in both the author and the
committer field (P3-6, `docs/superpowers/specs/2026-12-28-phase3-plan6-release-design.md` §5.1). The tool was
git-filter-repo 2.47.0. Only the email changed. Names, dates, messages and file trees stayed the same, so every commit
got a new hash.

The docs and logs written before that day (`docs/decisions.md`, the phase logs, the roadmap's `commit` fields, the
plans) still cite the old hashes. To find the commit an old hash names, look it up in
[`commit-map.txt`](commit-map.txt): the old full hash is in the first column and the new one in the second. For example:

    grep '^5eebfde' docs/history/commit-map.txt

Commit messages that named another commit were updated to the new hashes by the rewrite itself.


## KICKOFF.md

[`KICKOFF.md`](KICKOFF.md) is the Phase 0 starter prompt, the first prompt given to Claude Code for this project. It is
kept for the record; it does not describe the project as it is now.
