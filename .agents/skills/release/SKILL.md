---
name: release
description: Cut a new release of the repository.github Kodi add-on by bumping the version in addon.xml, writing the <news> changelog, verifying, committing and tagging vX.Y.Z so CI publishes the GitHub release.
disable-model-invocation: true
---

# Release

CI (`.github/workflows/build.yml`) does the publishing. When a `v*` tag is created, it lints, then
runs `gh release create <tag>` with the `<news>` block of `addon.xml` as the release notes. Users
install the GitHub **source archive** of the tag. That is why `.gitattributes` `export-ignore` must
list every dev-only path.

Tags are lightweight and named `vX.Y.Z`. The version scheme is currently `0.0.N`.

## 1. Preconditions (stop and report if any fails)

```bash
git switch master && git pull --ff-only
git status --porcelain                      # must be empty
gh run list --branch master --limit 1       # last build must be green
```

## 2. Work out the version and changelog

```bash
last=$(git describe --tags --abbrev=0)
git log --oneline "$last"..HEAD
grep -o 'version="[^"]*"' addon.xml | sed -n 2p     # the add-on version (the 1st match is the XML declaration)
```

- If there are no commits since `$last`, there is nothing to release. Stop.
- If `addon.xml` already has a version greater than `$last` (bumped during development), keep it.
  Otherwise propose the next patch version.
- Draft the `<news>` bullets from the commits since `$last`:
  - user-facing changes only, one `- ` line each, imperative, in the style of the existing entries;
  - leave out pure refactors, CI and test changes;
  - fold related commits into one line.

  `<news>` holds **only this release's** changes. Replace the previous release's bullets.

**Show the version and the news to the user and wait for approval.**

## 3. Apply and verify

- Edit only the `version` attribute and the `<news>` content in `addon.xml`. Keep the existing
  indentation and the file's lack of a trailing newline.
- Run:

  ```bash
  .venv/bin/flake8
  .venv/bin/python -m pytest -q
  .venv/bin/python .agents/skills/smoke-test/scripts/smoke_test.py --skip-zips
  git archive HEAD | tar -t | grep -vE '^(lib/|resources/)'   # only add-on files may ship
  ```

  The archive listing must show only `LICENSE`, `README.md`, `addon.xml`, `default.py`,
  `dependencies.py`, `icon.png` and `service.py` outside `lib/` and `resources/`. If anything else
  appears (tests, CLAUDE.md, .claude, .agents...), add it to `.gitattributes` with
  `export-ignore` first.

## 4. Commit, tag, push (each push needs explicit approval)

```bash
git commit -am "Update addon.xml for vX.Y.Z release"   # skip if a feature commit already bumped the version
git tag vX.Y.Z
```

Then ask the user before running `git push origin master` and `git push origin vX.Y.Z`. Pushing
the tag publishes the release to every user.

## 5. Confirm

After the push, check once with `gh run list --limit 2`. When the run has finished, check
`gh release view vX.Y.Z`. Report the release URL, or the failing job with `gh run view --log-failed`.
