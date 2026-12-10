# Kometa artwork checker

`kometa-missing-assets.py` lists the posters your Kometa asset library is missing, and what MediUX has for each.
It reads your existing Kometa `config.yml` and works with any Kometa setup. You don't need the rest of kometa-base.
It never changes anything in Kometa, Plex or your assets.

- [What it reports](#what-it-reports)
- [Install](#install): on its own, or inside your Kometa container
- [Use](#use)
- [Fit it to your setup](#fit-it-to-your-setup): every Kometa asset option, metadata-file posters, Docker paths
- [Run it automatically](#run-it-automatically)
- [Options](#options)
- [Troubleshooting](#troubleshooting)

## What it reports

For each library in your config (backgrounds are ignored):

| Part | What |
|---|---|
| **Posters** | Every movie or show with no poster asset, and no working poster in a metadata file. Each says what MediUX has (poster count, creators, link, or nothing yet) and gets a ThePosterDB search link |
| **Season posters** | Every missing season poster. Shows missing only some are listed with the seasons they lack; shows with none get one line each |
| **Title cards** | Only for shows that already have some. One line per show: `14 episodes missing, S01E01 through S02E04` |
| **Plex mismatches** | Items whose TMDb match in Plex doesn't fit the folder name (title, including alternative titles, or year), or with no TMDb match at all. Fix these with Plex → **Fix Match** |
| **Metadata-file posters** | Items covered by `url_poster`, `file_poster` or `tpdb_poster` are counted as covered. A `file_poster` whose file is missing is reported. So is a `url_poster` link that no longer works, when run with `--check-urls` |

**Where artwork comes from:**
- **MediUX, through its official API.** For each missing poster the checker looks the title up by its TMDb ID on
  MediUX's public API (`api.mediux.io`, no account or key, [docs](https://docs.mediux.io/api/)). The report says how many
  posters MediUX has and who made them, with a link to the title on mediux.io, or "nothing on MediUX yet".
  It follows MediUX's API rules: one request at a time, answers kept in `kometa-missing-assets-mediux.json` and
  revalidated (an unchanged answer costs nothing), no polling. If MediUX says "too many requests" or is down, the rest
  of that run is marked "not checked" and the next run waits as long as MediUX asked. `--no-mediux` turns it off.
- **ThePosterDB: a search link only.** It has no public API, so its pages are never fetched (no scraping).
- **Other services:** your own Plex server, the TMDb API with your own key, and Discord when posting.

## Install

Pick one of these. Each needs only this one file.

### A. On its own (any machine with Python 3.8+)

Use any computer that can read your Kometa config folder and reach Plex. That's usually the one running Kometa.
```
mkdir -p ~/kometa-artwork-checker && cd ~/kometa-artwork-checker
curl -fsSLO https://raw.githubusercontent.com/fa11en82/kometa-base/main/artwork-checker/kometa-missing-assets.py
pip install pyyaml            # or on Debian/Ubuntu: sudo apt install python3-yaml
python3 kometa-missing-assets.py --config /path/to/kometa/config/config.yml --print
```
On Windows, download the file from the link above and run `py kometa-missing-assets.py --config C:\path\to\config.yml --print`.

To download the whole folder, including this README, without the rest of the repo:
```
git clone --depth 1 --filter=blob:none --sparse https://github.com/fa11en82/kometa-base.git kometa-artwork-checker
cd kometa-artwork-checker && git sparse-checkout set artwork-checker
```
Update later with `git pull`, or by running the `curl` line again.

### B. Inside your Kometa container (nothing to install)

The official Kometa image (`kometateam/kometa`) already has Python and a YAML reader, and inside it every path in your config is correct as written.
Put the script in your Kometa **config folder** (the one mounted as `/config`):
```
cd /path/to/kometa/config
curl -fsSLO https://raw.githubusercontent.com/fa11en82/kometa-base/main/artwork-checker/kometa-missing-assets.py
docker exec kometa python3 /config/kometa-missing-assets.py --config /config/config.yml --print
```
- If your container isn't named `kometa`, use its name.
- The official image (`kometateam/kometa`) runs as root, so `docker exec` needs nothing extra. If you run the
  container as another user (`user:` in your compose file), add the same `-u UID:GID` after `docker exec`.

### C. With a Kometa you installed with Python (no Docker)

Kometa's own Python environment already has a YAML reader:
```
/path/to/Kometa/kometa-venv/bin/python kometa-missing-assets.py --config /path/to/Kometa/config/config.yml --print
```

## Use

```
python3 kometa-missing-assets.py --config CONFIG --print           # the full list, on screen
python3 kometa-missing-assets.py --config CONFIG --post            # post it to Discord (summary, full list attached)
python3 kometa-missing-assets.py --config CONFIG --wait --post     # first wait for today's Kometa run to finish
python3 kometa-missing-assets.py --config CONFIG --new             # only items added since the last --new run
python3 kometa-missing-assets.py --config CONFIG --print --library "TV Shows"   # one library
```
**`--new`** checks items added since its last run that have no poster, and posts them with what MediUX has and a
ThePosterDB link. Titles with nothing on MediUX are watched for 60 days: `--new` reads MediUX's daily activity feed
(one request per day, not one per title) and posts when one of them gets posters. It posts only when there's
something to report. It keeps its place in `kometa-missing-assets-state.json` next to the script
(`--state FILE` to move it).

## Fit it to your setup

Everything is read from `config.yml`, the same way Kometa reads it. Usually there's nothing to set.

### Asset folders: every Kometa option

| Kometa setting | How the checker uses it |
|---|---|
| `settings: asset_directory:` | One folder or a list. If it isn't set, Kometa's default `<config folder>/assets` is used |
| `settings: asset_folders:` | `true` (Kometa's default): `<asset dir>/<Title (Year)>/poster.jpg`, `Season01.jpg`, `S01E05.jpg`. `false`: `<asset dir>/<Title (Year)>.jpg`, `<Title (Year)>_Season01.jpg`, `<Title (Year)>_S01E05.jpg`, directly in the folder |
| `settings: asset_depth:` | With `asset_folders: true`, how many folder levels deep the item folders may be (e.g. `1` for `A-Z/Title (Year)/poster.jpg`). Default `0` |
| Per-library `settings:` | A library's own `settings:` (or older configs' `asset_directory:` straight under the library) overrides the global settings for that library |
| `library_name:` | When the config's library key differs from the name in Plex |
| Per-library `plex:` | A library with its own Plex `url`/`token` is read from that server |
| `metadata_files:` | See below |

**Image types:** `.jpg`, `.jpeg`, `.png` and `.webp`. Specials are `Season00`. The asset name is the item's folder
name in your library, or the file name for a movie file that sits directly in a library folder.

### Posters set in metadata files (url_poster, file_poster, tpdb_poster)

If a library's `metadata_files:` set a poster for an item, a season or an episode, it counts as covered, so it isn't
reported as missing. All of Kometa's metadata file types are read:

| Entry | Read from |
|---|---|
| `- file: path/to/file.yml` | Your disk (`/config/...` and relative paths are taken from the config folder) |
| `- folder: path/to/folder` | Every `.yml`/`.yaml` file in it |
| `- url: https://...` | The web (GitHub page links are turned into raw links) |
| `- git: path` | The [Kometa Community-Configs](https://github.com/Kometa-Team/Community-Configs) repo |
| `- repo: path` | Your `settings: custom_repo:` |
| `- default:` | Skipped: Kometa's built-in defaults set no per-item posters |

**How entries are matched to Plex items:**
- By ID: a numeric key, `mapping_id:` or `match: mapping_id:`, compared with the item's TMDb, TVDb and IMDb IDs.
- Otherwise by title: the key, `title:`, `alt_title:` or `match: title:`, with `year:` when it's given.

**Posters that don't work:**
- `file_poster`: reported if the file doesn't exist.
- `url_poster`: links are trusted unless you add `--check-urls`, which tests each one (one request per link).

Posters set through templates aren't seen.

### Kometa in Docker, the checker outside it (path mapping)

Your `config.yml` holds paths as the **container** sees them:
- **`/config/...` paths** are handled automatically, because the checker takes them from the folder `config.yml` is in.
- **Other container paths** need `--path-map CONTAINER=HOST`, once per mount. For example, with
  `-v /srv/artwork:/assets` in your Kometa container:
  ```
  python3 kometa-missing-assets.py --config /srv/kometa/config/config.yml --path-map /assets=/srv/artwork --print
  ```
- **A Plex URL that only works inside Docker** (e.g. `http://plex:32400`) needs `--plex-url http://<server-ip>:32400`.
- **Or skip mapping entirely** and run it inside the container (install option B).

`--assets DIR` (repeatable) ignores `asset_directory` and checks only the folders you give.

### Discord

`--post` and `--new` post to the first Discord webhook in your config's `webhooks:`. `run_end` is tried first, and
non-Discord entries like `notifiarr` are skipped. To post somewhere else, use `--webhook URL`.

### TMDb

It uses your config's `tmdb: apikey:` for the Plex match check. Without a key, that check is skipped.

## Run it automatically

**Cron (Linux/macOS),** with `crontab -e`.

The new-items check every evening:
```
0 20 * * * cd ~/kometa-artwork-checker && python3 kometa-missing-assets.py --config /path/to/config.yml --new >> new-items.log 2>&1
```
The full list once a week (Sunday 05:00), after that day's Kometa run:
```
0 5 * * 0 cd ~/kometa-artwork-checker && python3 kometa-missing-assets.py --config /path/to/config.yml --wait --post >> weekly.log 2>&1
```
The same inside the Kometa container (install option B):
```
0 20 * * * docker exec kometa python3 /config/kometa-missing-assets.py --config /config/config.yml --new >> /path/to/kometa/config/new-items.log 2>&1
```
On **Windows,** use Task Scheduler with `py` and the same arguments. On **Unraid,** use the User Scripts plugin with the
`docker exec` line.

`--wait` reads Kometa's own log (`logs/meta*.log` next to `config.yml`) and waits up to 10 hours for that day's run to
finish.

## Options

| Option | What it does |
|---|---|
| `--config FILE` | Your Kometa `config.yml` (required) |
| `--print` / `--post` / `--new` | Show the list / post it to Discord / check only newly added items |
| `--wait` | First wait for today's Kometa run to finish |
| `--library NAME` | Only this library (repeat for more); config key or Plex name |
| `--path-map CONTAINER=HOST` | Translate a container path from the config to the path here (repeat) |
| `--assets DIR` | Check these asset folders instead of `asset_directory` (repeat) |
| `--plex-url URL` | Use this Plex address instead of the config's |
| `--check-urls` | Test every `url_poster` link used to cover a missing poster |
| `--webhook URL` | Post to this Discord webhook instead of the config's |
| `--state FILE` | Where `--new` keeps its place |
| `--mediux-url URL` | The MediUX website for links (the `MEDIUX_URL` environment variable works too). Default: https://mediux.io |
| `--mediux-cache FILE` | Where MediUX answers and the watch list are kept. Default: next to the state file |
| `--no-mediux` | Don't ask MediUX's API; ThePosterDB search links only |

## Troubleshooting

- **"needs a YAML reader":** run `pip install pyyaml`, or run it inside the Kometa container.
- **"asset folder not found":** the path in your config is a container path. Add `--path-map`, or run it inside the
  container.
- **"library '…' isn't in Plex":** the config key differs from the Plex library name. Set `library_name:` in
  your config.
- **Everything is reported missing:** check `asset_folders`. With `true`, posters must be `<Title (Year)>/poster.jpg`;
  with `false`, `<Title (Year)>.jpg`. The name must match the item's folder name in your library exactly.
- **Can't reach Plex:** the config's URL may only work inside Docker. Use `--plex-url`.
- **"MediUX said too many requests":** nothing to do; the next run waits the time MediUX asked for, then carries on
  from its saved answers.
- **A title is "not on MediUX yet" but you see it there:** new titles can take up to an hour to show up in MediUX's
  lookup. Check that Plex matched the right TMDb ID.
