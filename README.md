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
- [Playlist posters for your users](#playlist-posters-for-your-users)
- [Tips](#tips)

## What's in here

| File | What it does |
|---|---|
| `aura-handoff/` | [AURA → Kometa hand-off](#aura--kometa-hand-off): artwork you pick in AURA (MediUX) goes into Kometa's asset folders under the names Kometa looks for |
| `config.yaml.template` | The main config: three Plex libraries (**Movies**, **TV Shows**, **Anime**), what Kometa builds in each, the overlays, and the settings. The logins are at the bottom, left empty for you to fill in |
| `moviecollections/`, `tvcollections/`, `animecollections/` | My own collections (franchises, studios, universes and so on), loaded as a whole folder by each library |
| `mytemplates.yml` | Shared templates that the collection files and playlists use (separators, IMDb/TMDb/MDBList list builders, smart filters, the optional Radarr/Sonarr settings) |
| `playlist-posters/` | [Playlist posters for your users](#playlist-posters-for-your-users): puts your playlist posters on your Plex users' copies, which Kometa shares without artwork |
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

1. **Install Kometa.** Docker with the official image (`kometateam/kometa`) is easiest; see the
   [Kometa install guide](https://kometa.wiki/en/latest/kometa/install/overview/). Its config folder is `/config` inside the container.
   I run the [linuxserver.io image](https://docs.linuxserver.io/images/docker-kometa/) myself, but that isn't required:
   everything here, including the playlist posters tool, works with the official image, and the commands below are written for it.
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
   docker exec kometa python3 /kometa.py -r -c /config/config.yml        # full run
   docker exec kometa python3 /kometa.py -co -r -c /config/config.yml    # collections only
   docker exec kometa python3 /kometa.py -ov -r -c /config/config.yml    # overlays only
   docker exec kometa python3 /kometa.py -op -r -c /config/config.yml    # posters (operations) only
   ```
   Use your container's name if it isn't `kometa`. Without Docker, run `python kometa.py` with the same options from
   your Kometa folder.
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

## Playlist posters for your users

This config shares its playlists with everyone on the server (`playlist_sync_to_users: all`). Kometa copies the items
and the summary to each user, but **not the poster**, so your users see Plex's collage instead of the artwork.
[`playlist-posters/`](playlist-posters/) fixes that: after each Kometa run, it puts the poster of each of your
playlists on every user's copy. It works with **any** Kometa setup that shares playlists, and can be downloaded on its own.

Quick start, inside your Kometa container (it has everything already):
```
cd /path/to/kometa/config
curl -fsSLO https://raw.githubusercontent.com/fa11en82/kometa-base/main/playlist-posters/kometa-playlist-posters.py
docker exec kometa python3 /config/kometa-playlist-posters.py --config /config/config.yml --dry-run
```
It can also be downloaded on its own as a ZIP:
[kometa-playlist-posters.zip](https://github.com/fa11en82/kometa-base/raw/main/playlist-posters/kometa-playlist-posters.zip).
Running it on its own, a daily schedule after Kometa, Discord summaries and every option are in
**[playlist-posters/README.md](playlist-posters/README.md)**.

## AURA → Kometa hand-off

[AURA](https://github.com/mediux-team/aura) is a handy way to pick MediUX posters, backgrounds, season posters and
title cards, but Kometa finds assets by the media's **folder name**, which AURA can't save under. AURA can save by
TMDb ID, and [`aura-handoff/`](aura-handoff/) does the rest: every 15 minutes it looks each ID up in Plex and copies
the image into Kometa's asset folder as `Alien (1979).jpg`, `Severance (2022)_Season01.jpg` and so on (or into
per-item folders with `asset_folders: true`). Replaced assets are kept 14 days, your own artwork can be protected,
and problems are posted to Discord once. Collection images (AURA 1.1.0+) go to Kometa's collection of the same name,
or wait until it exists; optionally, the duplicate collections AURA creates in Plex are deleted.
It works with **any** Kometa setup that uses assets.

Quick start, inside your Kometa container once AURA's save folder is mounted there:
```
cd /path/to/kometa/config
curl -fsSL -o aura-kometa-handoff.zip https://github.com/fa11en82/kometa-base/raw/main/aura-handoff/aura-kometa-handoff.zip
unzip aura-kometa-handoff.zip
docker exec kometa python3 /config/aura-handoff/aura-kometa-handoff.py --check
```
AURA's settings, the folders, every option and the schedule are in **[aura-handoff/README.md](aura-handoff/README.md)**.

## Tips

- `playlist_sync_to_users: all` shares the playlists with every user on your Plex server. Set it to your own username
  to keep them to yourself.
- `minimum_items: 2`: a collection with fewer than 2 matching items in your library isn't created.
- Kometa's own [defaults documentation](https://kometa.wiki/en/latest/defaults/guide/) explains every `- default:`
  entry and its `template_variables`.

## License

MIT. See [LICENSE](LICENSE).
