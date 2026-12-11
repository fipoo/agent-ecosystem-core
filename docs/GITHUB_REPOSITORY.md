# GitHub repository preparation

This directory is the AEC source repository. Runtime data belongs in the
user's AEC state directory and is intentionally excluded from Git. The tracked
`defaults/` files are clean seeds for a fresh installation; setup preserves
any state that already exists.

## Current local Git state

- The local remote `origin` is configured as `https://github.com/fipoo/agent-ecosystem-core.git`.
- The local branch is `main` at `cb49c45`; the user reported that this commit was pushed to `origin/main`.
- This working tree has local uncommitted changes. AEC has not committed or pushed the current cleanup.

## Local checks

From the repository root:

```sh
python3 -m unittest discover -s tests -p 'test_*.py' -v
python3 -m compileall -q scripts tests
python3 scripts/aec version
```

After installing AEC and running setup for the intended client profile, use
`python3 scripts/aec doctor` to check that profile's integrations.

GitHub Actions runs the automated suite on Linux, macOS, and Windows. The
Linux matrix also checks common Debian-family, Fedora-family, and Arch-family
container environments. Hosted checks do not validate a COSMIC desktop
session; run the AEC smoke test on the target Pop!_OS/COSMIC machine too.

## Before publishing

1. Review the GitHub preview and confirm that only source, first-party AEC
   skills, documentation, and tests appear. Generated architecture renders in
   `images-render/` are local-only and ignored by Git.
2. Choose and add a repository license. No license is selected by the source
   tree; public visibility alone does not grant reuse rights.
3. Confirm the GitHub repository exists and is accessible, set its visibility
   and branch protections, then publish only from a reviewed commit.
4. Check the Actions page for native macOS and Windows results. Do not describe
   those platforms as verified until their jobs have passed.

Review and commit the prepared changes locally, then push the follow-up commit
to remove the renders from the current branch tree. The earlier commit remains
in Git history unless history is deliberately rewritten.
