<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.png">
    <img alt="repository.github: a virtual Kodi add-on repository, served straight from GitHub" src=".github/assets/banner-light.png">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/i96751414/repository.github/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/i96751414/repository.github?label=release&color=1a8a82"></a>
  <a href="https://github.com/i96751414/repository.github/actions/workflows/build.yml"><img alt="Build status" src="https://github.com/i96751414/repository.github/actions/workflows/build.yml/badge.svg"></a>
  <a href="https://app.codacy.com/gh/i96751414/repository.github/dashboard"><img alt="Codacy grade" src="https://app.codacy.com/project/badge/Grade/6b656425c8fe409eb18500bcc51c4475"></a>
  <img alt="Kodi 18+" src="https://img.shields.io/badge/Kodi-18%2B-17b2e7">
  <img alt="Python 2.7 | 3" src="https://img.shields.io/badge/python-2.7%20%7C%203-3776ab">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/github/license/i96751414/repository.github?color=4a6178"></a>
</p>

**repository.github** is a Kodi add-on repository that has nothing to host. Instead of keeping a separate
repository full of zips and an `addons.xml` that has to be rebuilt on every release, it runs a small local server
that answers Kodi's repository requests straight from each add-on's own GitHub repository.

Tag a release on GitHub and Kodi sees the update.

## Why use it

- **No zip hosting.** Add-on zips, `addon.xml` files and icons come from the add-on repositories themselves:
  source archives, release assets or raw files.
- **Always in sync.** Versions come from your tags and releases, so there's no second repository to forget to
  update.
- **Per-platform builds.** Each device only gets the add-ons and zips built for its system and architecture
  (`linux-arm64`, `android-armv7`, `windows-x64`, …).
- **Private repositories.** Add a GitHub token to an entry to serve add-ons from private repos.
- **Resilient.** If GitHub is slow or rate limited, Kodi keeps its current add-on list and retries later instead
  of dropping add-ons.

## How it works

```mermaid
flowchart LR
    kodi["Kodi"] -- "addons.xml, zips" --> server["repository.github<br/>127.0.0.1:61234"]
    server -- "tags, releases" --> api["GitHub API"]
    server -- "addon.xml, icons" --> raw["Raw files"]
    server -- "add-on zips" --> zips["Archives and<br/>release assets"]
```

1. Kodi asks the repository for `addons.xml`, as it does with any other repository.
2. The add-on's service, listening on `127.0.0.1`, looks up the latest version of each listed add-on (from its
   releases, tags or default branch) and builds `addons.xml` on the fly from their `addon.xml` files.
3. When Kodi installs or updates an add-on, the zip is proxied from GitHub: a source archive of the tag, a
   per-platform release asset, or any URL the entry defines.

Responses are cached for an hour to stay well within GitHub's API limits.

## Installation

1. In Kodi, enable **Settings → System → Add-ons → Unknown sources**.
2. Download **Source code (zip)** from the [latest release](https://github.com/i96751414/repository.github/releases/latest).
3. [Install from zip file](https://kodi.wiki/view/Add-on_manager#How_to_install_from_a_ZIP_file) and pick the
   downloaded zip.
4. The add-ons are now under **Add-ons → Install from repository → GitHub Add-on repository**.

## Included add-ons

The repository ships with these add-ons (see [`resources/repository.json`](resources/repository.json)):

| Add-on | ID | Description |
|---|---|---|
| [Torrest](https://github.com/i96751414/plugin.video.torrest) | `plugin.video.torrest` | Torrest on Kodi. Ships per-platform builds. |
| [Flix](https://github.com/i96751414/plugin.video.flix) | `plugin.video.flix` | A movie scraper for Kodi. |
| [Xtream Codes](https://github.com/i96751414/plugin.video.xtreamcodes) | `plugin.video.xtreamcodes` | Integration with Xtream Codes. |
| [PDF Reader](https://github.com/i96751414/plugin.image.pdfreader) | `plugin.image.pdfreader` | Read PDF files in Kodi. |
| [Customizer](https://github.com/i96751414/service.subtitles.customizer) | `service.subtitles.customizer` | A simple subtitles customizer. |
| [Log Viewer](https://github.com/i96751414/script.logviewer) | `script.logviewer` | View the Kodi log file directly in Kodi. |
| [Cached](https://github.com/i96751414/script.module.cached) | `script.module.cached` | A simple cache implementation for Kodi add-ons. |
| GitHub Add-on repository | `repository.github` | This repository, so it keeps itself up to date. |

## Add your own add-ons

Any public GitHub repository with an `addon.xml` can be added through an **entries file**: a JSON list of
add-on entries.

1. Write an entries file, for example `my-addons.json`:

   ```json
   [
     {
       "id": "plugin.video.example",
       "username": "your-github-user",
       "asset_prefix": "https://raw.githubusercontent.com/{username}/{repository}/{ref}/",
       "assets": {
         "zip": "https://github.com/{username}/{repository}/archive/v{version}.zip"
       }
     }
   ]
   ```

2. Copy it to the Kodi device, then open the add-on settings and choose **Import entries**. A `.zip` containing
   `.json` entries files works too.
3. The new add-ons show up in the repository right away. Use **Delete entries** or **Delete all entries** to remove
   them again.

Imported entries are saved in the add-on profile (`userdata/addon_data/repository.github/entries.json`) and are
loaded after the bundled ones, so an imported entry replaces a bundled entry with the same `id`.

<details>
<summary><b>More examples</b></summary>

**Per-platform release assets.** Only devices matching `platforms` see the add-on, and each one downloads the zip
built for it:

```json
{
  "id": "plugin.video.torrest",
  "username": "i96751414",
  "platforms": ["android-arm64", "linux-arm64", "linux-x64", "windows-x64"],
  "asset_prefix": "https://raw.githubusercontent.com/{username}/{repository}/{ref}/",
  "assets": {
    "zip": "https://github.com/{username}/{repository}/releases/download/v{version}/{id}-{version}.{system}_{arch}.zip"
  }
}
```

**Private repository.** The token needs read access to the repository's contents. Release assets of private
repositories are reached through `release_asset://<tag>/<asset name>`:

```json
{
  "id": "plugin.video.private",
  "username": "your-github-user",
  "token": "github_pat_...",
  "tag_pattern": "^v\\d+\\.\\d+\\.\\d+$",
  "assets": {
    "zip": "release_asset://v{version}/{id}-{version}.zip"
  }
}
```

**Add-on in a differently named repository, tracking a branch:**

```json
{
  "id": "script.example",
  "username": "your-github-user",
  "repository": "kodi-script-example",
  "branch": "develop"
}
```

</details>

## Entry reference

Each entry follows this schema (also available as a [JSON schema](resources/repository-schema.json)). Only `id` and
`username` are required.

| Property       | Required | Description |
|----------------|----------|-------------|
| `id`           | yes      | Add-on id, as in its `addon.xml`. |
| `username`     | yes      | GitHub user or organization that owns the repository. |
| `repository`   | no       | GitHub repository name. Defaults to the add-on `id`. |
| `branch`       | no       | Git ref to read the add-on from. Defaults to, in order: the commit of the latest release, the matching tag, the repository's default branch, or `main` if none of these can be fetched. |
| `tag_pattern`  | no       | Regular expression that tags must match to be considered. Defaults to all tags. |
| `asset_prefix` | no       | Prefix added to asset locations that are evaluated automatically (assets not listed in `assets`). Without it, files are read through the GitHub API; `https://raw.githubusercontent.com/{username}/{repository}/{ref}/` reads them without using up API requests. |
| `assets`       | no       | Maps an asset's path in the repository (e.g. `icon.png`) to its real location. The special key `zip` sets the location of the add-on zip; without it, GitHub's source archive of the version's tag is used. Other assets not listed here are evaluated automatically. See [asset locations](#asset-locations). |
| `token`        | no       | GitHub token used to access the repository. Without it, the repository must be public. |
| `platforms`    | no       | Platforms the add-on supports, as `{system}-{arch}` (e.g. `linux-arm64`). Defaults to all platforms. |

### Asset locations

An asset location can be:

- a path relative to the repository root, read at the resolved ref;
- an `http://` or `https://` URL;
- a release asset, as `release_asset://<release tag>/<asset name>`.

Locations are [format strings](https://docs.python.org/3/library/string.html#formatstrings) with these keywords:

| Keyword        | Value |
|----------------|-------|
| `{id}`         | Add-on id. |
| `{username}`   | Repository owner. |
| `{repository}` | Repository name. |
| `{ref}`        | Resolved git ref (commit, tag or branch). |
| `{system}`     | Device system: `linux`, `android`, `darwin` or `windows`. |
| `{arch}`       | Device architecture: `x64`, `x86`, `arm`, `arm64` or `armv7`. |
| `{version}`    | Add-on version. Only available for the `zip` asset. |

### Endpoints

The server listens on `127.0.0.1` on the port set in the add-on settings (`61234` by default):

| Endpoint                     | Description |
|------------------------------|-------------|
| `/addons.xml`                | Repository index with every add-on's `addon.xml`. |
| `/addons.xml.md5`            | Checksum of `addons.xml`. |
| `/{addon_id}/{asset_path}`   | Add-on assets and zips. |
| `/update`                    | Reloads the entries and clears the caches. |

## Troubleshooting

<details>
<summary><b>A new release doesn't show up in Kodi</b></summary>

GitHub responses are cached for up to an hour. Open the add-on settings, choose **Update repository**, then run
**Check for updates** in Kodi's add-on browser.
</details>

<details>
<summary><b>"Unable to start the repository server on port …"</b></summary>

Another program is using the port. Choose a different **Repository port** in the add-on settings and restart
Kodi.
</details>

<details>
<summary><b>Add-ons disappear or fail to update after many requests</b></summary>

Without a token, GitHub allows 60 API requests per hour per IP address, which a household with several Kodi
devices can exceed. Add a `token` to your entries to get a much higher limit.
</details>

<details>
<summary><b>An add-on is missing on one device</b></summary>

Entries with `platforms` are only listed on matching devices. **About** in the add-on settings shows the platform
detected for the device.
</details>

If none of this helps, [open an issue](https://github.com/i96751414/repository.github/issues/new) and attach your
[Kodi log](https://kodi.wiki/view/Log_file).

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/flake8                    # lint
.venv/bin/python -m pytest -q       # unit tests, no network and no Kodi needed
.venv/bin/python standalone.py      # run the server on :8080 without Kodi, against the real GitHub
```

The add-on supports Python 2.7 and 3 (Kodi 18 and later) and only uses the standard library at runtime.

## License

[MIT](LICENSE)
