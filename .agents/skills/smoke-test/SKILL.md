---
name: smoke-test
description: Run the virtual repository end-to-end against the real GitHub with the standalone server, checking addons.xml, its md5, and every entry's addon.xml, icon and zip. Use to confirm a change works for real (beyond unit tests), after adding or changing an entry in resources/repository.json, before a release, or when asked to run/start/try the repository or server.
---

# Smoke test

`scripts/smoke_test.py` does everything: it starts `standalone.py` (port 8080, entries from
`resources/repository.json`), runs the checks, prints a PASS/FAIL report and stops the server.

```bash
.venv/bin/python .agents/skills/smoke-test/scripts/smoke_test.py                 # everything
.venv/bin/python .agents/skills/smoke-test/scripts/smoke_test.py --addon plugin.video.flix   # one entry (repeatable)
.venv/bin/python .agents/skills/smoke-test/scripts/smoke_test.py --skip-zips     # metadata only, much faster
```

Run it from the repository root, with a timeout of about 10 minutes for a full run (torrest's
zip is ~9 MB). Exit code 0 means every check passed.

## What it checks

- `GET /addons.xml` is valid XML and lists every entry that applies to this machine's platform
  (entries with a `platforms` list that excludes it are skipped on purpose)
- `GET /addons.xml.md5` matches the md5 of `addons.xml`
- for each add-on: `addon.xml` (id matches), each `<icon>` asset, and `{id}-{version}.zip` is a
  valid zip (the version is the one `addons.xml` advertises, so this exercises ref/tag resolution)
- unknown add-on returns 404, `GET /update` returns 200

## Reading failures

On failure the script prints the server log path and its error lines. Common causes:

- **HTTP 403 / rate limit**: unauthenticated GitHub API calls are limited to 60/hour. A full run uses
  roughly one or two per entry; wait, or narrow the run with `--addon`.
- **An entry missing from addons.xml**: its `addon.xml` could not be fetched or parsed. Check
  `asset_prefix`/`branch`, and that the add-on's repository has `addon.xml` at that path for the
  resolved ref.
- **Whole `/addons.xml` returns 500**: one entry's `addon.xml` request raised (e.g. a 404 from the
  GitHub contents API), which currently fails the whole document, not just that entry.
- **Zip 404 or not a zip**: the `zip` asset template doesn't match how that project names its
  tags/release files, or no tag matches the version (see `tag_pattern`).
- **Port 8080 in use**: something else (often a previous run) is listening; stop it first.

Report the PASS/FAIL table to the user, and for each failure the cause you found in the log.
