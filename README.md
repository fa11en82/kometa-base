# kometa-base

Welcome to my shared Kometa config.

[Kometa](https://kometa.wiki) is a program that dresses up a Plex server: it makes collections (such as all films of a series),
adds playlists, and sets posters. A **config** is the set of text files that tells it what to do. These are mine, for you to copy.

**New to this?** Read [Words used here](#words-used-here), then follow [How to use it](#how-to-use-it) step by step. Never used
Docker or typed commands on a server? Start with [these basics](https://github.com/fa11en82/helpful-scripts/blob/main/BASICS.md). Every grey box has a **copy button** in its top right corner.

This is the config I use for my daily [Kometa](https://kometa.wiki) runs, with my own logins and server details
removed. It is updated automatically from my live setup, so what's here is what I'm actually running. You can use it
as a starting point for your own.

Several of the custom universes and the timeline playlists here were submitted to Kometa and adopted into its
official defaults, so you may already know them from Kometa's
[universe](https://kometa.wiki/en/latest/defaults/both/universe/) and
[playlist](https://kometa.wiki/en/latest/defaults/playlist/) collections.

- [Words used here](#words-used-here)
- [What's in here](#whats-in-here)
- [Services you need](#services-you-need)
- [How to use it](#how-to-use-it)
- [The asset library](#the-asset-library)
- [Pokémon in story order](#pokémon-in-story-order)
- [Playlist posters for your users](#playlist-posters-for-your-users)
- [Tips](#tips)

## Words used here

| Word | Meaning |
|---|---|
| **Plex library** | A group in Plex, such as Movies or TV Shows |
| **Collection** | A group of movies or shows inside a library, such as "James Bond" |
| **Overlay** | A small label drawn on a poster, such as "4K" or a rating |
| **Asset** | An image file of your own that Kometa uses as a poster or background |
| **Default** | A ready-made list of collections or overlays that comes with Kometa. A line `- default: name` turns one on |
| **Template variables** | Settings under a default that change how it works |
| **Token, API key** | A long password for programs. You make one on each service's website and paste it into the config. Keep it secret |
| **TMDb, IMDb, MDBList** | Websites with information about movies and shows, or lists of them |
| **YAML** (`.yml`) | The kind of text file Kometa reads. **The spaces at the start of a line matter**, so keep lines lined up like the example |
| **`/config`** | Kometa's config folder as seen from inside its Docker container |

## What's in here

| File | What it does |
|---|---|
| [aura-kometa-handoff](https://github.com/mediux-team/aura-kometa-handoff) (own repo, stable releases on MediUX's GitHub) | [AURA → Kometa hand-off](#aura--kometa-hand-off): artwork you pick in AURA (MediUX) goes into Kometa's asset folders under the names Kometa looks for |
| `config.yaml.template` | The main config: three Plex libraries (**Movies**, **TV Shows**, **Anime**), what Kometa builds in each, the overlays, and the settings. The logins are at the bottom, left empty for you to fill in |
| `moviecollections/`, `tvcollections/`, `animecollections/` | My own collections (franchises, studios, universes and so on), loaded as a whole folder by each library |
| `mytemplates.yml` | Shared templates that the collection files and playlists use (separators, IMDb/TMDb/MDBList list builders, smart filters, the optional Radarr/Sonarr settings) |
| `playlist-posters/` | [Playlist posters for your users](#playlist-posters-for-your-users): puts your playlist posters on your Plex users' copies, which Kometa shares without artwork |
| `pokemon_timeline.yml` | [The whole Pokémon anime in story order](#pokémon-in-story-order) as one playlist: every episode, movie and short, about 1,340 lines. Optional, so it is not switched on in `config.yaml.template` |
| `playlistcollection.yml` | The two Battlestar Galactica (Reboot) playlists, pinned to my own episode order. The other timeline playlists (MCU, Star Wars, Star Trek, Arrowverse, DCAU, Pokémon and more) come from Kometa's [playlist](https://kometa.wiki/en/latest/defaults/playlist/) default, which grew out of this file |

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

You need Plex working first, with at least one library of movies or shows.

1. **Install Kometa.** Docker with the official image (`kometateam/kometa`) is easiest; see the
   [Kometa install guide](https://kometa.wiki/en/latest/kometa/install/). Its config folder is `/config` inside the container.
   I run the [linuxserver.io image](https://docs.linuxserver.io/images/docker-kometa/) myself, but that isn't required:
   everything here, including the playlist posters tool, works with the official image, and the commands below are written for it.
2. **Copy these files into your Kometa config folder.** On this page on GitHub, click the green **Code** button, then
   **Download ZIP**, and unzip it. Then copy these files and folders over, so it looks like this:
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
   the other services you want (see the table above). The Kometa wiki shows where to find each one, for example
   [the Plex token](https://support.plex.tv/articles/204059436-finding-an-authentication-token-x-plex-token/) and
   [the TMDb key](https://kometa.wiki/en/latest/config/tmdb/). Never share this file once it's filled in. Replace the example `192.168.1.12` addresses with your own servers.
4. **Match your library names.** The libraries are called `Movies`, `TV Shows` and `Anime`. Rename them in the config
   to match your Plex library names exactly, or delete one you don't have.
5. **Trim to taste.** Remove any `- default:` line or collection file you don't want, and change the
   `template_variables` (for example the resolution overlays, which only mark 4K here).
6. **Run it once by hand** to see the result, then let Kometa's own schedule take over (mine runs daily):

   Full run:
   ```
   docker exec kometa python3 /kometa.py -r -c /config/config.yml
   ```

   Collections only:
   ```
   docker exec kometa python3 /kometa.py -co -r -c /config/config.yml
   ```

   Overlays only:
   ```
   docker exec kometa python3 /kometa.py -ov -r -c /config/config.yml
   ```

   Posters (operations) only:
   ```
   docker exec kometa python3 /kometa.py -op -r -c /config/config.yml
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

Each library searches **only its own folder plus `Collections/`**. That is set per library, under the library's
`settings:`, and the global setting only covers the playlists:

| Where | `asset_directory` |
|---|---|
| Movies library | `assets/Collections`, `assets/Movies` |
| TV Shows library | `assets/Collections`, `assets/TV Shows` |
| Anime library | `assets/Anime`, `assets/Collections` |
| global `settings:` | `assets/Collections` (playlists, which belong to no library) |

Each folder is flat (no subfolders) because the config has `asset_folders: false`. The files are named like this:

| Image | File name |
|---|---|
| Movie or show poster | `Movie Name (Year).jpg` |
| Background | `Movie Name (Year)_background.jpg` |
| Season poster | `Show Name (Year)_Season01.jpg` |
| Episode title card | `Show Name (Year)_S01E01.jpg` |
| Collection or playlist poster | `Collection Name.jpg` (exactly the collection's name in Plex) |
| Collection or playlist background | `Collection Name_background.jpg` |

- The name has to match the item's **folder name in your media library**, not just its title. For example, the folder
  `/movies/Dune (2021)/` needs `Dune (2021).jpg`.
- `.jpg`, `.png` and `.webp` all work.
- Put an item's images in the folder of the library that holds it: a movie's poster in `Movies/`, an anime's in
  `Anime/`. An image in another library's folder is not found.

**Why it's set up this way:** Kometa matches an asset by file name only. When every library searched every folder, a
movie and a show (or an anime) with the same name and year, such as `Title (2020)` in both Movies and TV Shows,
both matched the same file, so one of them got the other's artwork. Giving each library its own
folder ends that: the Movies library never sees `TV Shows/` or `Anime/`, so same-named items in different libraries
each keep their own images, and there is no need to rename folders in your media library to tell them apart.

Collections are the exception. Many of them exist in more than one library (a franchise with both movies and shows,
for example), so every library also searches `Collections/`, and each collection's poster is kept there once and
used everywhere instead of being copied into each library's folder. The global `asset_directory` is only
`Collections/` because playlists span libraries and are matched with the global setting.

A few details:
- The lists are plain lists of folders. Kometa also accepts a form that splits item folders from collection folders,
  but this setup doesn't use it, because a collection that exists in only one library can keep its poster in that
  library's own folder too.
- When the same file name is in both folders of a library, the folder listed first wins. Collections come first for
  Movies and TV Shows, the library folder first for Anime.
- A collection and a movie can have the same name (`Wreck-It Ralph.jpg` in `Collections/` for the collection and
  `Wreck-It Ralph (2012).jpg` in `Movies/` for the film). They don't clash because the movie's name includes the year.

How these settings in `config.yml` use the asset library:
- `prioritize_assets: true`: your image wins over any poster set by a collection file or a default.
- `assets_for_all: true` (in each library's `operations`): assets are applied to every item in the library, not only
  to items inside a collection.
- `show_missing_assets: true`: the log lists items with no asset, which is handy for finding gaps.
- `create_asset_folders: false` and `download_url_assets: false`: Kometa never writes into the asset folders itself.
  They hold only what you put there.

To change a poster: drop a correctly named image into the right folder, then run the posters-only command above.

If you don't want assets at all, delete the `asset_directory` lines (the global one and the one in each library).
Kometa then uses the posters from the collection files and defaults.

## Pokémon in story order

`pokemon_timeline.yml` makes one Plex playlist with the whole Pokémon anime in the order the story happens: Ash's
journey from start to finish, then Horizons. Movies, shorts and *Pokémon Chronicles* episodes play where they fit.
Stories with their own timeline, such as *Pokémon Origins* and *Detective Pikachu*, come at the end. New Horizons
episodes are added by themselves each time Kometa runs.

It replaces the Pokémon playlist from Kometa's defaults. To use it:

1. Copy `pokemon_timeline.yml` into your Kometa config folder, next to `config.yml`.
2. In `config.yml`, find `playlist_files:` and change that part so it looks like this. The two Pokémon lines are the new ones:
   ```yaml
   playlist_files:
   - file: config/pokemon_timeline.yml
   - file: config/playlistcollection.yml
   - default: playlist
     template_variables:
       use_bsg: false
       use_bsgto: false
       use_pokemon: false
   ```
3. Open `pokemon_timeline.yml` and change the `libraries:` line to the names of your own Plex libraries.
4. Run Kometa. You should see a playlist called **Pokémon (Timeline Order)** in Plex.

Good to know:
- Your Pokémon library must use Plex's normal **Plex Series** agent (the setting that decides where Plex gets its show
  information). Libraries on another agent, such as HAMA or TVDB, only get the movies.
- It does not matter how your seasons are numbered, because every line is Plex's own ID for that episode.
- Episodes you don't have are skipped. Kometa only writes "Plex ID ... not found" in its log.

The order comes from [Pokémon Chronology](https://mal.github.io/pokemon) and
[SnorlaxMonster's anime ordering](https://bulbapedia.bulbagarden.net/wiki/User:SnorlaxMonster/Anime_ordering) on Bulbapedia.

## Playlist posters for your users

This config shares its playlists with everyone on the server (`playlist_sync_to_users: all`). Kometa copies the items
and the summary to each user, but **not the poster**, so your users see Plex's collage instead of the artwork.
[`playlist-posters/`](playlist-posters/) fixes that: after each Kometa run, it puts the poster of each of your
playlists on every user's copy. It works with **any** Kometa setup that shares playlists, and can be downloaded on its own.

Quick start, inside your Kometa container (it has everything already).

Download the script into your Kometa config folder (put your own folder after `cd`):
```
cd /path/to/kometa/config
curl -fsSLO https://raw.githubusercontent.com/fa11en82/kometa-base/main/playlist-posters/kometa-playlist-posters.py
```
See what it would do. This changes nothing (`--dry-run`):
```
docker exec kometa python3 /config/kometa-playlist-posters.py --config /config/config.yml --dry-run
```
It can also be downloaded on its own as a ZIP:
[kometa-playlist-posters.zip](https://github.com/fa11en82/kometa-base/raw/main/playlist-posters/kometa-playlist-posters.zip).
Running it on its own, a daily schedule after Kometa, Discord summaries and every option are in
**[playlist-posters/README.md](playlist-posters/README.md)**.

## AURA → Kometa hand-off

The AURA → Kometa hand-off (artwork you pick in [AURA](https://github.com/mediux-team/aura) goes into Kometa's asset
folders under the names Kometa looks for) has moved to its own repo, with a Docker image, Windows support and the ZIP
on every release. Stable releases: **[mediux-team/aura-kometa-handoff](https://github.com/mediux-team/aura-kometa-handoff)**;
development: [fa11en82/aura-kometa-handoff](https://github.com/fa11en82/aura-kometa-handoff).

## Tips

- `playlist_sync_to_users: all` shares the playlists with every user on your Plex server. Set it to your own username
  to keep them to yourself.
- `minimum_items: 2`: a collection with fewer than 2 matching items in your library isn't created.
- **Playlist file order matters.** Kometa keeps the first playlist it reads with a given name and skips later ones as
  duplicates. `playlistcollection.yml` is listed before `default: playlist`, so its two Battlestar playlists win and
  the default's copies are skipped (`use_bsg: false` and `use_bsgto: false` alone don't free the names). Listed the
  other way round, every playlist in the file is skipped and Kometa reports "playlists or music_playlists attribute
  is required".
- **Your own collection instead of a franchise one.** The `franchise` default builds one collection per TMDb
  collection. To build one of them from your own list instead (in `moviecollections/` here), add its TMDb collection
  ID to `exclude` under the franchise's `template_variables`, or Kometa skips your version as a duplicate. TMDb
  sometimes replaces a collection with a new ID, so when the "Skipping duplicate collection" warning comes back, look
  up the new ID and add it.
- Kometa's own [defaults documentation](https://kometa.wiki/en/latest/defaults/guide/) explains every `- default:`
  entry and its `template_variables`.

## Questions and feedback

Found a bug? [Report a problem](https://github.com/fa11en82/kometa-base/issues/new?template=bug_report.yml): the form asks where it happened, about
your setup and for your logs, so it can be looked into without a round of questions. Remove passwords and tokens first,
because reports are public. Have an idea? [Suggest it](https://github.com/fa11en82/kometa-base/issues/new?template=idea.yml). For questions, or just to say hi, come to [#repo-chat](https://discord.gg/bEDxMuupYX) on my Discord server,
or message me there: [fa11en82](https://discord.com/users/495083764758872064).

## License

MIT. See [LICENSE](LICENSE).

<p align="center"><a href="https://github.com/fa11en82"><img src="https://raw.githubusercontent.com/fa11en82/fa11en82/main/assets/f8.png" alt="fa11en82 logo" width="160"></a></p>
