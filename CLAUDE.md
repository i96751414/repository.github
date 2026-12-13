# repository.github

A Kodi add-on that acts as a *virtual* add-on repository. A local HTTP server
(`127.0.0.1:61234` by default) answers Kodi's repository requests (`addons.xml`,
`addons.xml.md5`, `{addon_id}/{asset}`) by proxying each listed add-on's own GitHub repository.
That way no zip-hosting repository has to be maintained. Entries come from
`resources/repository.json` (bundled) plus `entries.json` in the add-on profile (imported by the
user). The README documents the entry schema and endpoints.

## Commands

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # Kodistubs, flake8, pytest
.venv/bin/flake8                         # lint (CI runs this on Python 3.7)
.venv/bin/python -m pytest -q            # unit tests, no network, no Kodi
.venv/bin/python standalone.py           # server on :8080 without Kodi (real GitHub)
```

For an end-to-end check against GitHub use the `smoke-test` skill. Project skills live in
`.agents/skills/` (`.claude/skills` is a symlink to it).

## Layout

| Path | Role | Needs Kodi? |
|---|---|---|
| `default.py` → `lib/entries.py` | Script entry point: settings actions (import/delete/clear entries, update, about) | yes |
| `service.py` → `lib/service.py` | Kodi service: runs the HTTP server, keeps the port in `addon.xml` in sync with settings | yes |
| `dependencies.py` → `lib/compatibility.py` | Installs/registers `script.module.*` dependencies at runtime (`futures` on Py2) | yes |
| `lib/kodi.py` | Kodi helpers: `ADDON`, `translate`, notifications, log handler | yes |
| `lib/routes.py`, `lib/httpserver.py` | Route table and threaded HTTP server | no |
| `lib/repository.py` | Core logic: entry schema validation, ref/tag resolution, asset URL resolution, `addons.xml` building | no |
| `lib/github.py`, `lib/utils.py` | Minimal GitHub API client and urllib wrapper (`request`, `Response`) | no |
| `lib/cache.py`, `lib/version.py` | TTL `LoadingCache`, version comparison (`Version`, `DebianVersion`) | no |
| `lib/platform/` | Platform detection: `kodi_platform` (parses kodi.log, needs Kodi), `os_platform`, `core` (tries Kodi, falls back to OS) | `core`/`kodi_platform` yes |
| `standalone.py` | Runs the server without Kodi (export-ignored, dev only) | no |
| `tests/` | pytest suite (export-ignored) | no |

## Rules

- **Python 2.7 and 3 compatibility** (Kodi 18+). Py2 support will be dropped eventually; until
  then all shipped code (not `tests/`) must run on both:
  - no f-strings, type annotations or keyword-only args; use `.format()` and `# type:` comments;
  - classes extend `object`;
  - guard py3-only imports with `try/except ImportError` like the existing ones;
  - use `lib.utils.PY3` / `str_to_unicode` / `string_types` for str/bytes differences;
  - only the standard library at runtime (plus `concurrent.futures`, provided on Py2 by
    `dependencies.py`).
- **Keep the Kodi-free modules Kodi-free.** `standalone.py` and the tests import `repository`,
  `routes`, `httpserver`, `github`, `utils`, `cache`, `version` and `platform.os_platform`
  directly. Never import `xbmc*`, `lib.kodi` or `lib.platform.core` from them. `Repository` takes
  `platform=` for that reason.
- **Everything at the repo root ships to users.** Releases are GitHub source archives of the tag.
  Any new dev-only file or directory must get an `export-ignore` line in `.gitattributes`.
- **Entry fields are defined in four places that must agree:** `_entry_schema` in
  `lib/repository.py`, `resources/repository-schema.json`, the README table, and the `Addon`
  namedtuple. `tests/test_schema.py` checks the first two.
- **UI strings**: IDs 30000+ in `resources/language/*/strings.po`. Add every new ID to **all four**
  languages, in the same order (`msgstr ""` is fine for untranslated ones). The settings action
  buttons (`settings.xml`, labels 30002–30006) must stay in the same order as `methods` in
  `entries.run()`, which labels its menu with `translate(30002 + i)`. `tests/test_resources.py`
  enforces both.
- `HTTPRequestHandler.get_routes` is a class-level list, so `add_repository_routes` registers
  globally. Tests monkeypatch it.
- `lib/service.py` rewrites `addon.xml` at runtime when the port setting changes. Don't
  "fix" that.

## Testing

Unit tests fake GitHub (`tests/test_repository.py` swaps `GitHubRepositoryApi` and `request`) and
run a real server on an ephemeral port (`tests/test_http.py`). Add or adjust tests with every
behaviour change. Tests are Python 3 only (CI: 3.7, so no 3.8+ syntax). `xfail(strict=True)`
marks known bugs; fix the bug and drop the marker together.

## Workflow

- Commits: short imperative subject ("Add X to repository", "Handle port mismatches"); reference
  issues as `#N`. No body needed for small changes.
- User-facing changes go in the `<news>` block of `addon.xml`. It is the GitHub release notes and
  holds only the current release's changes. The first change after a release bumps the patch
  `version` and replaces the bullets.
- Releases: the `release` skill (tag `vX.Y.Z` → CI creates the GitHub release).
- New add-on entries: the `add-addon` skill.
