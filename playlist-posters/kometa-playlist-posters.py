#!/usr/bin/env python3
"""kometa-playlist-posters: give your Plex users the same playlist posters you see.

Kometa's `sync_to_users` (or `playlist_sync_to_users`) shares a playlist by deleting each user's copy and making a new
one with the items and the summary. It never copies the poster, so your users see Plex's automatic collage instead of
the artwork you set with `url_poster` / `file_poster` / assets.

This script takes the poster you uploaded to each of YOUR playlists and puts it on every user's copy of that playlist.
Copies that already have an uploaded poster are skipped, so it's cheap to run every day after Kometa.

    python3 kometa-playlist-posters.py --config /path/to/kometa/config/config.yml --dry-run
    python3 kometa-playlist-posters.py --config /path/to/kometa/config/config.yml
    docker exec -u abc kometa python3 /config/kometa-playlist-posters.py --config /config/config.yml

Needs: Python 3.8+, plexapi and a YAML reader (both already inside the Kometa container).
Docs: https://github.com/fa11en82/kometa-base/tree/main/playlist-posters
"""
import argparse, json, os, re, shutil, sys, tempfile, time, urllib.request

__version__ = "1.0"

p = argparse.ArgumentParser(description="Copy your Plex playlist posters onto your users' copies of the playlists (Kometa sync_to_users).")
p.add_argument("--config", help="your Kometa config.yml (Plex url/token and playlist_exclude_users are read from it)")
p.add_argument("--url", default=os.environ.get("PLEX_URL"), help="Plex URL, instead of --config (or env PLEX_URL)")
p.add_argument("--token", default=os.environ.get("PLEX_TOKEN"), help="Plex admin token, instead of --config (or env PLEX_TOKEN)")
p.add_argument("--dry-run", action="store_true", help="show what would be uploaded, change nothing")
p.add_argument("--force", action="store_true", help="upload again even where a user's copy already has an uploaded poster")
p.add_argument("--user", action="append", default=[], metavar="NAME", help="only this user (Plex username or title); repeatable")
p.add_argument("--exclude-user", action="append", default=[], metavar="NAME", help="skip this user; repeatable (adds to playlist_exclude_users)")
p.add_argument("--playlist", action="append", default=[], metavar="TEXT", help="only playlists whose title contains TEXT; repeatable")
p.add_argument("--wait-for-kometa", nargs="?", const="auto", metavar="LOG",
               help="if Kometa is running, wait until it finishes first (reads its meta.log; default <config folder>/logs/meta.log)")
p.add_argument("--max-wait", type=float, default=10, metavar="HOURS", help="longest wait for Kometa (default 10)")
p.add_argument("--discord", default=os.environ.get("DISCORD_WEBHOOK"), metavar="URL", help="post a one-line summary to this Discord webhook (or env DISCORD_WEBHOOK)")
p.add_argument("--delay", type=float, default=0.2, help="seconds between uploads (default 0.2)")
p.add_argument("--quiet", action="store_true", help="print only the summary")
p.add_argument("--version", action="version", version=__version__)
A = p.parse_args()

def say(*a):
    if not A.quiet: print(*a, flush=True)

def load_yaml(text):
    try:
        import yaml
        return yaml.safe_load(text)
    except ImportError: pass
    try:
        from ruamel.yaml import YAML
        return YAML(typ="safe", pure=True).load(text)
    except ImportError:
        sys.exit("needs a YAML reader: pip install pyyaml  (inside the Kometa container it's already there)")

def as_list(v):
    if v is None: return []
    if isinstance(v, list): return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip() for x in str(v).split(",") if x.strip()]

# ---- settings -------------------------------------------------------------------------------------------------------
url, token, exclude = A.url, A.token, set()
if A.config:
    cfg = load_yaml(open(A.config, encoding="utf-8", errors="replace").read()) or {}
    plex = cfg.get("plex") or {}
    url, token = url or plex.get("url"), token or plex.get("token")
    exclude |= set(as_list((cfg.get("settings") or {}).get("playlist_exclude_users")))
exclude |= set(A.exclude_user)
if not url or not token:
    sys.exit("no Plex url/token: give --config (your Kometa config.yml) or --url and --token")
url = str(url).rstrip("/")

# ---- wait for Kometa ------------------------------------------------------------------------------------------------
START = re.compile(r"\|\s+Starting (\d\d:\d\d )?Run\s*\|?\s*$")
FINISH = re.compile(r"\|\s+Finished (\d\d:\d\d )?Run\s*\|?\s*$")

def kometa_running(log):
    try: lines = open(log, encoding="utf-8", errors="replace").read().splitlines()
    except OSError: return False
    st = [i for i, l in enumerate(lines) if START.search(l)]
    fi = [i for i, l in enumerate(lines) if FINISH.search(l)]
    return bool(st) and (not fi or fi[-1] < st[-1])

if A.wait_for_kometa:
    log = A.wait_for_kometa
    if log == "auto":
        if not A.config: sys.exit("--wait-for-kometa without a log path needs --config")
        log = os.path.join(os.path.dirname(os.path.abspath(A.config)), "logs", "meta.log")
    if not os.path.exists(log): say(f"no Kometa log at {log}: not waiting")
    t0 = time.time()
    while kometa_running(log):
        if time.time() - t0 > A.max_wait * 3600: say("gave up waiting for Kometa; going ahead"); break
        say("Kometa is running; checking again in 5 minutes"); time.sleep(300)

# ---- Plex -----------------------------------------------------------------------------------------------------------
try:
    from plexapi.server import PlexServer
except ImportError:
    sys.exit("needs plexapi: pip install plexapi  (inside the Kometa container it's already there)")

def selected_poster(pl):
    for x in pl.posters():
        if x.selected: return x.ratingKey or ""
    return ""

def wanted(title):
    return not A.playlist or any(t.lower() in title.lower() for t in A.playlist)

def discord(msg):
    if not A.discord: return
    try:
        urllib.request.urlopen(urllib.request.Request(A.discord, method="POST",
            headers={"Content-Type": "application/json", "User-Agent": "kometa-playlist-posters"},
            data=json.dumps({"username": "Playlist posters", "content": msg[:1900]}).encode()), timeout=30)
    except Exception as e: print("Discord post failed:", e, file=sys.stderr)

t_start = time.time()
srv = PlexServer(url, token, timeout=120)

# 1. your playlists that have an uploaded poster (a playlist showing Plex's collage is left alone)
tmp = tempfile.mkdtemp(prefix="kometa-playlist-posters-")
posters = {}
try:
    for n, pl in enumerate(srv.playlists()):
        if not wanted(pl.title) or not selected_poster(pl).startswith("upload://"): continue
        thumb = srv.query(f"/playlists/{pl.ratingKey}")[0].attrib.get("thumb", "")
        if not thumb or "/composite/" in thumb: continue
        data = srv._session.get(srv.url(thumb, includeToken=True), timeout=120).content
        if len(data) < 1000: continue
        path = os.path.join(tmp, f"{n}.img")
        with open(path, "wb") as f: f.write(data)
        posters[pl.title] = path
    say(f"your playlists with an uploaded poster: {len(posters)}")

    # 2. the users the server is shared with (what Kometa's sync_to_users: all uses)
    users = [u for u in srv.myPlexAccount().users() if any(s.machineIdentifier == srv.machineIdentifier for s in u.servers)]
    pick = {x.lower() for x in A.user}
    skip = {x.lower() for x in exclude}
    names = lambda u: {str(u.title).lower(), str(u.username or "").lower()} - {""}
    if pick: users = [u for u in users if names(u) & pick]
    users = [u for u in users if not names(u) & skip]
    say(f"users: {len(users)}")

    uploaded = already = no_copy = 0; failed = []
    for u in users:
        if not posters: break
        try:
            us = srv.switchUser(u)
            copies = {pl.title: pl for pl in us.playlists()}
        except Exception as e:
            failed.append(f"{u.title}: couldn't sign in as this user ({type(e).__name__})"); continue
        n_user = 0
        for title, path in posters.items():
            pl = copies.get(title)
            if pl is None: no_copy += 1; continue
            try:
                if not A.force and selected_poster(pl).startswith("upload://"): already += 1; continue
                if not A.dry_run: pl.uploadPoster(filepath=path)
                uploaded += 1; n_user += 1
                time.sleep(A.delay)
            except Exception as e:
                failed.append(f"{u.title} / {title}: {type(e).__name__} {str(e)[:80]}")
        say(f"  {u.title}: {n_user} {'would be ' if A.dry_run else ''}updated")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

mins = (time.time() - t_start) / 60
summary = (f"{len(posters)} playlists x {len(users)} users: {'would upload' if A.dry_run else 'uploaded'} {uploaded}, "
           f"already had it {already}, no copy {no_copy}, failed {len(failed)} ({mins:.1f} min)")
print(summary, flush=True)
for f in failed: print("  failed:", f, flush=True)
if not A.dry_run:
    msg = f"{'⚠️' if failed else '🖼️'} Playlist posters: {uploaded} user copies updated ({len(posters)} playlists, {len(users)} users, {already} already had it)"
    if failed: msg += f"\n{len(failed)} failed: " + "; ".join(failed[:5])
    discord(msg)
sys.exit(1 if failed else 0)
