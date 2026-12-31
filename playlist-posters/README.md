# Kometa playlist posters for your Plex users

`kometa-playlist-posters.py` gives everyone you share your Plex server with the same playlist posters you see.
It works with any Kometa setup that shares playlists. You don't need the rest of kometa-base.

**Is this for you?** Yes, if you use [Kometa](https://kometa.wiki) (a program that makes collections and playlists in Plex) and
share its playlists with friends or family. Without this tool they see a plain collage instead of your posters.

**New to this?** Pick way A under [Install](#install) if Kometa runs in Docker. Never typed commands on a server? Start with
[these basics](https://github.com/fa11en82/helpful-scripts/blob/main/BASICS.md). Every grey box has a **copy button** in its top right corner. Replace
`/path/to/kometa/config` with the folder that holds your Kometa `config.yml`.

- [Download](#download): the tool on its own, no need for the rest of kometa-base
- [Why I made it](#why-i-made-it)
- [Why you need it](#why-you-need-it)
- [What it does](#what-it-does)
- [Install](#install): inside your Kometa container, or on its own
- [Use](#use)
- [Run it every day after Kometa](#run-it-every-day-after-kometa)
- [Options](#options)
- [Troubleshooting](#troubleshooting)

## Download

The tool doesn't need anything else from kometa-base. Get it on its own, whichever way suits you:

| What | Link |
|---|---|
| **Everything in one ZIP** (script, this README, requirements.txt) | [kometa-playlist-posters.zip](https://github.com/fa11en82/kometa-base/raw/main/playlist-posters/kometa-playlist-posters.zip) |
| **Just the script** (one file is all you need to run it) | [kometa-playlist-posters.py](https://github.com/fa11en82/kometa-base/raw/main/playlist-posters/kometa-playlist-posters.py), right-click → *Save link as* |

From a terminal:
```
curl -fsSL -o kometa-playlist-posters.zip https://github.com/fa11en82/kometa-base/raw/main/playlist-posters/kometa-playlist-posters.zip
unzip kometa-playlist-posters.zip
```
That makes a folder called `kometa-playlist-posters`.
The ZIP is rebuilt automatically whenever the tool changes, so it always matches the files here. To update, download it
again. [Install](#install) explains where to put the script.

## Why I made it

The timeline playlists in this repo (Star Wars, the MCU, Star Trek and the rest) are shared with everyone on my Plex
server, and I spent time giving each one a proper poster. Then I looked at how my users actually see them. They got
none of that artwork, just Plex's automatic collage of whatever happened to be first in the playlist. Nothing was
wrong with my setup. Kometa simply doesn't carry the poster over when it shares a playlist, and it makes fresh copies
on every run, so fixing a user's copy by hand would be undone the next day.

I wanted my users to see the same thing I see, without anyone having to do anything. So I wrote this to run quietly
after Kometa every day and put the posters back. It now runs on my server every morning, and I'm sharing it here
because anyone who shares Kometa playlists has the same problem.

## Why you need it

Kometa shares a playlist with your users when you set `sync_to_users` on the playlist, or `playlist_sync_to_users` in
`settings:`. Each time it runs, Kometa deletes every user's copy and makes a new one with the items and the summary.
**It never copies the poster.** So your playlists show the artwork you set (`url_poster`, `file_poster`, assets), and
your users see Plex's automatic four-poster collage.

## What it does

1. Finds **your** playlists that have an uploaded poster. A playlist that only shows Plex's collage on your side is left alone.
2. For every user your server is shared with, it signs in as that user through your admin token. That's the same way
   Kometa reaches their playlists, and no user passwords are needed.
3. Puts your poster on their copy of each of those playlists. A copy that already has an uploaded poster is skipped,
   so a second run right after the first does nothing.

It only changes playlist posters. It never adds, removes or reorders anything, and never touches your own playlists.
Users in Kometa's `playlist_exclude_users` are skipped.

Kometa makes new copies on every run, so run this **after every Kometa run**, for example daily. See
[Run it every day after Kometa](#run-it-every-day-after-kometa). Between Kometa's run and this one, your users see
the collage.

It talks only to your own Plex server and plex.tv (to sign in as each user, the same as Kometa), plus Discord if you
turn that on.

## Install

You only need this one file. Pick one way:

### A. Inside your Kometa container (nothing to install)

The official Kometa image (`kometateam/kometa`) already has Python, plexapi and a YAML reader. Put the script in your Kometa **config folder** (the one
mounted as `/config`). Download it there:
```
cd /path/to/kometa/config
curl -fsSLO https://raw.githubusercontent.com/fa11en82/kometa-base/main/playlist-posters/kometa-playlist-posters.py
```
See what it would do. This changes nothing (`--dry-run`):
```
docker exec kometa python3 /config/kometa-playlist-posters.py --config /config/config.yml --dry-run
```
Looks good? Do it for real:
```
docker exec kometa python3 /config/kometa-playlist-posters.py --config /config/config.yml
```
- If your container isn't named `kometa`, use its name.
- I run the linuxserver.io Kometa image myself; it isn't required. The tool works the same with the official image.
- The official image (`kometateam/kometa`) runs as root, so `docker exec` needs nothing extra. If you run the
  container as another user (`user:` in your compose file), add the same `-u UID:GID` after `docker exec`.

### B. On its own (any machine with Python 3.8+ that can reach Plex)

Make a folder and download the script into it:
```
mkdir -p ~/kometa-playlist-posters && cd ~/kometa-playlist-posters
curl -fsSLO https://raw.githubusercontent.com/fa11en82/kometa-base/main/playlist-posters/kometa-playlist-posters.py
```
Install the two add-ons it needs:
```
pip install plexapi pyyaml
```
If that says `externally-managed-environment` (newer Ubuntu and Debian), use this instead:
```
sudo apt install python3-plexapi python3-yaml
```
See what it would do, without changing anything:
```
python3 kometa-playlist-posters.py --config /path/to/kometa/config/config.yml --dry-run
```
- Without a Kometa config, give the server directly: `--url http://PLEX-ADDRESS:32400 --token YOUR-ADMIN-TOKEN`.
  You can also set the environment variables `PLEX_URL` and `PLEX_TOKEN`.
- On Windows, download the file from the link above and use `py` instead of `python3`.
- If you installed Kometa with Python (no Docker), its own environment already has everything it needs:
  `/path/to/Kometa/kometa-venv/bin/python kometa-playlist-posters.py --config ...`

To download the folder with this README, without the rest of the repo:
```
git clone --depth 1 --filter=blob:none --sparse https://github.com/fa11en82/kometa-base.git kometa-playlist-posters
cd kometa-playlist-posters && git sparse-checkout set playlist-posters
```

## Use

These commands are for way B. **In Docker (way A)**, start each one with
`docker exec kometa python3 /config/kometa-playlist-posters.py --config /config/config.yml` and add the same options at the end.

Start with a dry run. It changes nothing:
```
python3 kometa-playlist-posters.py --config /path/to/config.yml --dry-run
```
You should see something like this:
```
your playlists with an uploaded poster: 17
users: 12
  someuser: 17 would be updated
  ...
17 playlists x 12 users: would upload 204, already had it 0, no copy 0, failed 0 (0.3 min)
```
Then run it for real by leaving out `--dry-run`. A good first test is one user and one playlist:
```
python3 kometa-playlist-posters.py --config /path/to/config.yml --user someuser --playlist "Star Wars"
```
After that, run it for everyone. Roughly 500 uploads take about 2 minutes.

**Changing a poster:** change it on your playlist (in Kometa, as usual). Kometa's next run makes new copies for your
users, and the next run of this script puts the new poster on them. To push it right away without waiting for Kometa,
run this script with `--force` and the playlist's title:
```
python3 kometa-playlist-posters.py --config /path/to/config.yml --force --playlist "Star Wars"
```

## Run it every day after Kometa

Start it shortly after Kometa's scheduled time and let it wait for Kometa to finish. `--wait-for-kometa` watches
Kometa's `logs/meta.log` next to your config:

On Linux, use cron, the built-in scheduler. Open your schedule:
```
crontab -e
```
Paste this line at the end of the file that opens, then save and close it. It starts every day at 03:10, for a Kometa in Docker
that runs at 03:00:
```
10 3 * * * docker exec kometa python3 /config/kometa-playlist-posters.py --config /config/config.yml --wait-for-kometa --quiet >> /path/to/kometa-playlist-posters.log 2>&1
```
- If you run the container as another user, add `-u UID:GID` after `docker exec` (see [Install](#install)).
- Add `--discord YOUR-DISCORD-WEBHOOK-URL` for a one-line summary after each run. It gets a ⚠️ if anything failed.
- Kometa runs at 05:00 by default; set your cron a few minutes after whatever time you use.

On Windows, use Task Scheduler with the same command.

## Options

| Option | What it does |
|---|---|
| `--config FILE` | Your Kometa `config.yml`. Plex `url`/`token` and `settings: playlist_exclude_users` are read from it |
| `--url URL`, `--token TOKEN` | Plex address and admin token instead of `--config` (or env `PLEX_URL`, `PLEX_TOKEN`) |
| `--dry-run` | Show what would be uploaded; change nothing |
| `--force` | Upload again even where a user's copy already has an uploaded poster |
| `--user NAME` | Only this user (Plex username or the name shown in Plex). Can be repeated |
| `--exclude-user NAME` | Skip this user, in addition to `playlist_exclude_users`. Can be repeated |
| `--playlist TEXT` | Only playlists whose title contains TEXT (any case). Can be repeated |
| `--wait-for-kometa [LOG]` | If Kometa is running, wait until it finishes. Default log: `logs/meta.log` next to `--config` |
| `--max-wait HOURS` | Longest wait for Kometa (default 10) |
| `--discord URL` | Post a one-line summary to a Discord webhook (or env `DISCORD_WEBHOOK`) |
| `--delay SECONDS` | Pause between uploads (default 0.2) |
| `--quiet` | Print only the summary line |

It exits with 1 if anything failed, so a scheduler can tell you.

## Troubleshooting

- **"your playlists with an uploaded poster: 0":** your playlists only have Plex's collage. Give them a poster in
  Kometa (`url_poster`, `file_poster`, or an asset in your asset folder) and run Kometa first.
- **"no copy" counts:** that user doesn't have this playlist. They may be in `exclude_users`, the playlist may not be
  synced to everyone, or they don't have access to the libraries it uses. That's normal.
- **"couldn't sign in as this user":** plex.tv didn't give a token for that user. Usually they haven't accepted your
  share invite yet. Kometa can't sync to them either.
- **Nothing changes for a user:** some Plex apps cache artwork. Pull down to refresh, or restart the app.
- **Kometa recreated the copies, but this ran before Kometa finished:** use `--wait-for-kometa`.

<p align="center"><a href="https://github.com/fa11en82"><img src="https://raw.githubusercontent.com/fa11en82/fa11en82/main/assets/f8.png" alt="fa11en82 logo" width="160"></a></p>
