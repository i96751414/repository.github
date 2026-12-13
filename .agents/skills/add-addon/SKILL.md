---
name: add-addon
description: Add a Kodi add-on hosted on GitHub to the bundled repository entries (resources/repository.json), working out its asset_prefix, zip asset, tag_pattern and platforms from the add-on's GitHub repository, then validating it end-to-end. Use when asked to add, include or list an add-on in the repository, or to change an existing entry.
---

# Add an add-on to the repository

## 1. Inspect the add-on's GitHub repository

Ask for the add-on's GitHub `owner/repo` if not given. Then use `gh` (read-only) to learn:

```bash
gh api repos/OWNER/REPO --jq '{default_branch, private}'
gh api repos/OWNER/REPO/releases --jq '.[:5][] | {tag_name, assets: [.assets[].name]}'
gh api repos/OWNER/REPO/tags --jq '.[:10][].name'
gh api repos/OWNER/REPO/contents/addon.xml --jq .path        # where addon.xml lives
gh api repos/OWNER/REPO/contents/addon.xml -H 'Accept: application/vnd.github.raw' | head -5
```

Establish:

- **id**: the `id` attribute in the add-on's `addon.xml`. It must match exactly.
- **repository**: only needed when the repo name differs from the id.
- **Tag naming**: e.g. `v1.2.3`, `1.2.3`, `1.2.3+matrix.1`. It decides the zip URL and whether a
  `tag_pattern` is needed (only when the repo has tags that are not releases of this add-on).
- **Zip source**:
  - a plain source archive (`archive/...zip`) when the repo root *is* the add-on;
  - a release asset when releases attach built zips;
  - per-platform zips if it ships binaries (then it also needs `platforms`).
- **Private repo**: needs a `token`. Never put a real token in `resources/repository.json`,
  because that file ships publicly. Private add-ons belong in user-imported entries instead; tell
  the user.

## 2. Write the entry

Append it to the end of `resources/repository.json`. Entries are served in file order. Follow
the existing entries (2-space JSON indentation, key order `id`, `username`, [`platforms`],
`asset_prefix`, `assets`). Most entries look like this:

```json
{
  "id": "plugin.video.example",
  "username": "OWNER",
  "asset_prefix": "https://raw.githubusercontent.com/{username}/{repository}/{ref}/",
  "assets": {
    "zip": "https://github.com/{username}/{repository}/archive/v{version}.zip"
  }
}
```

Variants already in use:

- tags without a `v` prefix: `archive/{version}.zip` (`script.logviewer`)
- per-platform release zips with a `platforms` list: `plugin.video.torrest`

Available format keywords: `id`, `username`, `repository`, `ref`, `system`, `arch`, and
`version` (zip only). A value starting with `release_asset://TAG/NAME` downloads a release asset
through the API. Valid platform names are `{linux,android,darwin,windows}-{x64,x86,arm,arm64,armv7}`.
The full field reference is the README and `resources/repository-schema.json`.

Prefer `raw.githubusercontent.com` / `github.com/.../archive` URLs over the API, because they
don't count against the GitHub API rate limit.

## 3. Validate

```bash
.venv/bin/python -m pytest tests/test_schema.py -q
.venv/bin/python .agents/skills/smoke-test/scripts/smoke_test.py --addon THE_ID
```

The smoke test must pass for the new id (addon.xml, icon, zip). If the add-on doesn't support
this machine's platform it is skipped. Say so, and validate the URLs by hand with `curl -sI`.

## 4. Changelog and commit

- If `addon.xml`'s `version` still equals the latest git tag (`git describe --tags --abbrev=0`),
  this is the first change since the release: bump the patch version and replace the `<news>`
  bullets. Otherwise append to them. Add `- Add <short name> to repository`.
- Show the diff. Commit only when the user asks, with the message `Add <short name> to repository`
  (e.g. "Add xtreamcodes to repository").
- Remind the user that entries reach Kodi users only with the next release of this add-on (the
  `release` skill).
