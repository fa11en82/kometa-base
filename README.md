# kometa-base

Welcome to my shared Kometa config.

This is the config I use for my daily [Kometa](https://kometa.wiki) runs, with my own logins and server details
removed. It is updated automatically from my live setup, so what's here is what I'm actually running. You can use it
as a starting point for your own.

Several of the custom universes and the timeline playlists here were submitted to Kometa and adopted into its
official defaults, so you may already know them from Kometa's
[universe](https://kometa.wiki/en/latest/defaults/both/universe/) and
[playlist](https://kometa.wiki/en/latest/defaults/playlist/) collections.

- [What's in here](#whats-in-here)
- [Services you need](#services-you-need)
- [How to use it](#how-to-use-it)
- [The asset library](#the-asset-library)
- [Artwork checker](#artwork-checker)
- [Tips](#tips)

## What's in here

| File | What it does |
|---|---|
| `config.yaml.template` | The main config: three Plex libraries (**Movies**, **TV Shows**, **Anime**), what Kometa builds in each, the overlays, and the settings. The logins are at the bottom, left empty for you to fill in |
| `moviecollections/`, `tvcollections/`, `animecollections/` | My own collections (franchises, studios, universes and so on), loaded as a whole folder by each library |
| `mytemplates.yml` | Shared templates that the collection files and playlists use (separators, IMDb/TMDb/MDBList list builders, smart filters, the optional Radarr/Sonarr settings) |
| `tools/kometa-missing-assets.py` | The [artwork checker](#artwork-checker): which posters your asset folders are missing, and whether ThePosterDB or MediUX has them |
| `playlistcollection.yml` | Timeline-order playlists across Movies and TV Shows (MCU, Star Wars, Star Trek, Arrowverse, DCAU, Pokémon and more), built from public IMDb and MDBList lists |

Each library also uses Kometa's built-in defaults:
- **Movies and TV Shows:** basic, IMDb, TMDb and SIMKL charts, streaming services, universes, seasonal, "based on", awards (Oscars, BAFTA, Emmys, Golden Globes and more) and franchises, plus resolution overlays.
- **Anime:** AniList and MyAnimeList charts, AniDB, streaming services, plus audio-language-count overlays on episodes.

## Services you need

| Service | Needed for | Where it goes in the config |
|---|---|---|
| **Plex** | Everything. Kometa works on your Plex libraries | `plex:` url + token (**required**) |
| **TMDb** API key | Everything. Most collections are built from TMDb lists and IDs | `tmdb:` apikey (**required**) |
| **MDBList** API key | The many collections and playlists built from MDBList lists | `mdblist:` apikey |
| **MyAnimeList** client ID + secret | The MyAnimeList charts in Anime | `mal:` (Kometa asks you to authorize it on the first run) |
| SIMKL account | The SIMKL charts in Movies and TV Shows | see [the Kometa wiki](https://kometa.wiki) for authorizing SIMKL |
| Tautulli | Optional: "most watched/popular on this server" charts | `tautulli:` |
| OMDb API key | Optional: extra ratings | `omdb:` |
| Radarr / Sonarr | Optional: only if you want Kometa to add missing items (off in this config) | `radarr:` / `sonarr:` |
| Trakt, Notifiarr, Gotify, ntfy, GitHub, webhooks | Optional | their own sections |

IMDb, AniList and AniDB need no login.

The free tiers of TMDb, MDBList and MyAnimeList are enough.

## How to use it

1. **Install Kometa.** Docker is easiest; see the [Kometa install guide](https://kometa.wiki/en/latest/kometa/install/overview/).
   Its config folder is `/config` inside the container.
2. **Copy these files into your Kometa config folder:**
   ```
   config/
   ├── config.yml                  ← config.yaml.template, renamed
   ├── mytemplates.yml
   ├── playlistcollection.yml
   ├── moviecollections/
   ├── tvcollections/
   ├── animecollections/
   └── assets/                     ← see "The asset library" below
   ```
3. **Fill in the bottom of `config.yml`.** At least the Plex URL and token and your TMDb API key, then the keys for
   the other services you want (see the table above). Replace the example `192.168.1.12` addresses with your own servers.
4. **Match your library names.** The libraries are called `Movies`, `TV Shows` and `Anime`. Rename them in the config
   to match your Plex library names exactly, or delete one you don't have.
5. **Trim to taste.** Remove any `- default:` line or collection file you don't want, and change the
   `template_variables` (for example the resolution overlays, which only mark 4K here).
6. **Run it once by hand** to see the result, then let Kometa's own schedule take over (mine runs daily):
   ```
   docker exec kometa python /app/kometa/kometa.py -r -c /config/config.yml        # full run
   docker exec kometa python /app/kometa/kometa.py -co -r -c /config/config.yml    # collections only
   docker exec kometa python /app/kometa/kometa.py -ov -r -c /config/config.yml    # overlays only
   docker exec kometa python /app/kometa/kometa.py -op -r -c /config/config.yml    # posters (operations) only
   ```
   The first run takes a long time while it fills its cache. Later runs are much faster.

## The asset library

Assets are your own images: posters, backgrounds, season posters and episode title cards. Kometa puts them on your
Plex items in place of the ones Plex downloads. I keep them in one `assets` folder with 4 subfolders:

```
assets/
├── Anime/         anime shows and their seasons/episodes
├── Collections/   posters and backgrounds for the collections and playlists
├── Movies/        movies
└── TV Shows/      shows and their seasons/episodes
```

All 4 are listed under `asset_directory` in the config. Kometa searches **all of them for every item**, so the split
is only for keeping things tidy: an image works in whichever folder it is in. Each folder is flat (no subfolders)
because the config has `asset_folders: false`. The files are named like this:

| Image | File name |
|---|---|
| Movie or show poster | `Movie Name (Year).jpg` |
| Background | `Movie Name (Year)_background.jpg` |
| Season poster | `Show Name (Year)_Season01.jpg` |
| Episode title card | `Show Name (Year)_S01E01.jpg` |
| Collection poster | `Collection Name.jpg` (exactly the collection's name in Plex) |
| Collection background | `Collection Name_background.jpg` |

- The name has to match the item's **folder name in your media library**, not just its title. For example, the folder
  `/movies/Dune (2021)/` needs `Dune (2021).jpg`.
- `.jpg`, `.png` and `.webp` all work.

**Why it's set up this way:** many collections exist in more than one library (a franchise with both movies and
shows, for example). Because every library searches every asset folder, each collection's poster is kept once in
`Collections/` and used everywhere, instead of being duplicated in each library's folder.

**Same name and year:** the flip side is that a movie and a show (or an anime) with the same name and year, such as
`Title (2020)` in both Movies and TV Shows, both match the same file, so one of them gets the other's artwork. To fix
it, make their folder names in your media library different, then name their assets to match. A common way is to add
the ID to the folder name, for example `Title (2020) {tmdb-12345}`, which Plex also understands. Then rename that
item's poster, background, season and episode images to the new folder name, so the right artwork is applied to each.

How these settings use the asset library:
- `prioritize_assets: true`: your image wins over any poster set by a collection file or a default.
- `assets_for_all: true` (in each library's `operations`): assets are applied to every item in the library, not only
  to items inside a collection.
- `show_missing_assets: true`: the log lists items with no asset, which is handy for finding gaps.
- `create_asset_folders: false` and `download_url_assets: false`: Kometa never writes into the asset folders itself.
  They hold only what you put there.

To change a poster: drop a correctly named image into the right folder, then run the posters-only command above.

If you don't want assets at all, delete the `asset_directory` lines. Kometa then uses the posters from the collection
files and defaults.

## Artwork checker

`tools/kometa-missing-assets.py` finds the posters your asset library is missing and tells you where to get them.
It changes nothing in Kometa, Plex or your assets.

**What it reports**, for each library in your config (backgrounds are ignored):
- **Posters:** every movie or show with no poster in your asset folders. These are split into "no artwork on
  ThePosterDB or MediUX" and "artwork available", with a link to each site that has one.
- **Season posters:** every missing season poster. Shows missing only some are listed with the seasons they lack;
  shows with no season posters at all get one line each (e.g. `Show (2019): all 3 seasons (Season 01 – Season 03)`).
- **Title cards:** only for shows that already have some. One line per show, for example
  `Show (2010): 14 episodes missing, S01E01 through S02E04`.
- **Plex mismatches:** items whose TMDb match in Plex doesn't fit their folder name (a different title or year), or
  that have no TMDb match at all. Fix these in Plex (**Fix Match**), otherwise the links may be for the wrong title.

**How it checks:**
- ThePosterDB is searched by title and year. MediUX is checked by the item's TMDb ID, and only counts if a set
  there has a poster.
- It waits 1.5 seconds between requests, so a large library takes a while: about 25 minutes for 500 missing posters.
- It only reads public web pages, the same ones you'd open in a browser, one page per missing poster. It doesn't use
  either site's API, doesn't log in, and never uploads or changes anything.
- **MediUX is moving from mediux.pro to mediux.io.** The checker tries mediux.io first and uses it as soon as it's
  live, otherwise mediux.pro (redirects are followed). The report says so once when the address changes. If mediux.io
  is up but its pages can't be read, the report warns and mediux.pro keeps being used. `--mediux-url` puts another
  address first.
- Each run starts with a self-test: a title that has artwork on both sites is looked up first. Neither site has an
  official way for scripts to ask, so the checker reads their web pages. If a site changes its layout, that site's
  results are shown as "couldn't check" with a warning, instead of quietly reporting "no artwork".

### Install

You need Python 3 (no extra packages) on a machine that can reach your Plex server and read your Kometa config folder,
usually the one running Kometa.
```
mkdir -p ~/kometa-tools && cd ~/kometa-tools
curl -fsSLO https://raw.githubusercontent.com/fa11en82/kometa-base/main/tools/kometa-missing-assets.py
```
It reads everything else from your Kometa `config.yml`:

| From config.yml | Used for |
|---|---|
| `plex:` url and token | Reading your libraries. If the url only works inside Docker (e.g. `http://plex:32400`), pass `--plex-url http://<server-ip>:32400` |
| `tmdb:` apikey | The Plex match check |
| `libraries:` names | Which Plex libraries to check |
| `asset_directory` | Where your assets are. `/config/...` paths are taken relative to the config's folder. Or pass `--assets DIR` (repeat it for more folders) |
| `webhooks:` (run_end, else the first Discord one) | Posting with `--post` or `--new`. Or pass `--webhook URL` |

Both asset layouts work: flat folders (`Title (Year).jpg`, `Title (Year)_Season01.jpg`, `Title (Year)_S01E01.jpg`)
and `asset_folders: true` (`Title (Year)/poster.jpg`, `Season01.jpg`, `S01E01.jpg`).

### Use

```
python3 kometa-missing-assets.py --config ~/kometa/config/config.yml --print          # the full list, on screen
python3 kometa-missing-assets.py --config ~/kometa/config/config.yml --post           # post it to Discord, list attached
python3 kometa-missing-assets.py --config ~/kometa/config/config.yml --wait --post    # wait for today's Kometa run first
python3 kometa-missing-assets.py --config ~/kometa/config/config.yml --new            # only newly added items
```
**`--new`** looks at items added since its last run that have no poster, with the same ThePosterDB/MediUX check. It
posts only when there's something to report. Items with no artwork anywhere yet are re-checked on each run for up to
60 days, and you get a post when artwork appears. It keeps its place in `kometa-missing-assets-state.json` next to
the script (change this with `--state FILE`).

**Run it automatically** with cron (`crontab -e`):
```
0 20 * * * cd ~/kometa-tools && python3 kometa-missing-assets.py --config ~/kometa/config/config.yml --new >> new-items.log 2>&1
```
Optionally, add a full list once a week, after Kometa's run (Sundays at 05:00 here):
```
0 5 * * 0  cd ~/kometa-tools && python3 kometa-missing-assets.py --config ~/kometa/config/config.yml --wait --post >> weekly.log 2>&1
```

## Tips

- `playlist_sync_to_users: all` shares the playlists with every user on your Plex server. Set it to your own username
  to keep them to yourself.
- `minimum_items: 2`: a collection with fewer than 2 matching items in your library isn't created.
- Kometa's own [defaults documentation](https://kometa.wiki/en/latest/defaults/guide/) explains every `- default:`
  entry and its `template_variables`.
