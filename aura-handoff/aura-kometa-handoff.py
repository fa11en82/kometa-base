#!/usr/bin/env python3
"""aura-kometa-handoff.py: hand the images AURA saves over to Kometa's asset folders, under Kometa's names.

AURA (https://github.com/mediux-team/aura) downloads MediUX posters, backgrounds, season posters and title
cards. With "Save images locally" and the name templates in the README, it saves them by TMDb ID:

    <staging>/<Plex library>/<TMDb ID>/poster.jpg | background.jpg | Season01.jpg | S01E02.jpg

Kometa finds assets by the media's FOLDER name, which often isn't the Plex title, so AURA can't save straight
into Kometa's asset folders. This script asks Plex which item has that TMDb ID and what its folder is called,
then copies each image to the name Kometa looks for:

    layout = flat     (asset_folders: false)   Alien (1979).jpg, Alien (1979)_background.jpg,
                                               Severance (2022)_Season01.jpg, Severance (2022)_S01E02.jpg
    layout = folders  (asset_folders: true)    Alien (1979)/poster.jpg, Alien (1979)/background.jpg,
                                               Severance (2022)/Season01.jpg, Severance (2022)/S01E02.jpg

Kometa then applies them on its next run. Safety:
- An asset it replaces (same name, any image extension) is moved to replaced/<date>/ and kept 14 days.
- Items listed in protected.txt are never replaced (missing images are still added).
- Images it can't place (TMDb ID not in Plex, unexpected file name) stay in staging, are retried every run,
  and are posted to Discord once.
- Staging files are deleted 7 days after they were handed off, unless AURA saved a newer version.

    python3 aura-kometa-handoff.py --check       # test the settings, Plex and the folders; changes nothing
    python3 aura-kometa-handoff.py --dry-run     # show what it would do; changes nothing, posts nothing
    python3 aura-kometa-handoff.py               # do it (run it every 15 minutes)

Settings come from aura-handoff.ini next to this script (or --config FILE). See README.md.
Needs Python 3.8+ and nothing else (PyYAML is used if it's installed, but isn't required).
"""
import argparse, configparser, datetime, fcntl, json, os, re, shutil, sys, time, urllib.request

VERSION = "1.0.0"
HERE = os.path.dirname(os.path.realpath(__file__))
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".jfif")   # compared lower-case, so .JPG counts too
NAME = re.compile(r"^(poster|background|Season\d{2,}|S\d{2,}E\d{2,})$")
WEBHOOK_RE = re.compile(r"https://(?:discord|discordapp)\.com/api/webhooks/[^\s'\"]+")


def log(msg):
    print(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


# ---------------------------------------------------------------------------------------------- settings
class Settings:
    def __init__(self, path):
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str                       # keep library names' case
        if path and os.path.exists(path):
            cp.read(path, encoding="utf-8")
        elif path != os.path.join(HERE, "aura-handoff.ini"):
            sys.exit(f"settings file not found: {path}")
        g = lambda s, k, d="": (cp.get(s, k, fallback=d) or d).strip()
        self.file = path if path and os.path.exists(path) else None
        self.staging = g("paths", "staging", "/aura-staging")
        self.assets = g("paths", "assets", "/config/assets")
        self.kometa_config = g("paths", "kometa_config", "/config/config.yml")
        self.data = g("paths", "data", HERE)
        self.plex_url = g("plex", "url")
        self.plex_token = g("plex", "token")
        self.layout = g("options", "layout", "flat").lower()
        if self.layout not in ("flat", "folders"):
            sys.exit("layout must be flat or folders")
        self.keep_days = int(g("options", "keep_replaced_days", "14"))
        self.staging_days = int(g("options", "staging_days", "7"))
        self.webhook = g("options", "discord_webhook", "kometa")
        # [libraries] <Plex library name> = <folder under assets> ; empty section: every library, same name
        self.libraries = dict(cp.items("libraries")) if cp.has_section("libraries") else {}
        self.state = os.path.join(self.data, "state.json")
        self.protected = os.path.join(self.data, "protected.txt")
        self.replaced = os.path.join(self.data, "replaced")
        self._kometa = None

    def library_dir(self, lib):
        """asset folder for a Plex library, or None if the library isn't handled"""
        if not self.libraries:
            return os.path.join(self.assets, lib)
        if lib not in self.libraries:
            return None
        return os.path.join(self.assets, self.libraries[lib]) if self.libraries[lib] else self.assets

    def kometa(self):
        """Kometa's config.yml as a dict (PyYAML), or as text for the simple fallback reader"""
        if self._kometa is None:
            try:
                text = open(self.kometa_config, encoding="utf-8", errors="replace").read()
            except OSError:
                text = ""
            try:
                import yaml
                self._kometa = yaml.safe_load(text) or {}
            except ImportError:
                self._kometa = text
            except Exception:
                self._kometa = text
        return self._kometa

    def kometa_value(self, section, key):
        k = self.kometa()
        if isinstance(k, dict):
            v = (k.get(section) or {}).get(key)
            v = "" if v is None else str(v)
        else:
            sec = re.search(rf"^{section}:.*?(?=^\S|\Z)", k, re.S | re.M)
            m = re.search(rf"^\s+{key}:[ \t]*(\S*)", sec.group(0) if sec else "", re.M)
            v = (m.group(1) if m else "").strip("'\"")
        m = re.fullmatch(r"<<(\w+)>>", v)                # Kometa's <<NAME>> = environment KOMETA_NAME
        if m:
            v = os.environ.get(f"KOMETA_{m.group(1).upper()}", "")
        return v

    def plex(self):
        url = self.plex_url or self.kometa_value("plex", "url")
        tok = self.plex_token or self.kometa_value("plex", "token")
        if not url or not tok:
            sys.exit("no Plex url/token: set them in [plex] or point kometa_config at Kometa's config.yml")
        return url.rstrip("/"), tok

    def discord(self):
        w = self.webhook
        if w.lower() in ("", "none", "off", "no"):
            return ""
        if w.lower() != "kometa":
            return w
        k = self.kometa()
        if isinstance(k, dict):
            hooks = k.get("webhooks") or {}
            for key in ("run_end", "error", "changes"):
                for v in hooks.get(key) if isinstance(hooks.get(key), list) else [hooks.get(key)]:
                    if isinstance(v, str) and WEBHOOK_RE.fullmatch(v.strip()):
                        return v.strip()
            return ""
        sec = re.search(r"^webhooks:.*?(?=^\S|\Z)", k, re.S | re.M)
        m = WEBHOOK_RE.search(sec.group(0) if sec else "")
        return m.group(0) if m else ""


# ------------------------------------------------------------------------------------------------- Plex
class Plex:
    def __init__(self, s):
        self.url, self.token = s.plex()

    def get(self, path):
        r = urllib.request.Request(self.url + path, headers={"X-Plex-Token": self.token, "Accept": "application/json"})
        return json.loads(urllib.request.urlopen(r, timeout=120).read())["MediaContainer"]


class Folders:
    """TMDb ID -> media folder name(s), per library; Plex is asked only when there is something to hand off."""
    def __init__(self, plex):
        self.plex, self.sections, self.ids, self.cache = plex, None, {}, {}

    def sections_by_title(self):
        if self.sections is None:
            self.sections = {d["title"]: d for d in self.plex.get("/library/sections").get("Directory", [])}
        return self.sections

    def _load(self, lib):
        if lib in self.ids:
            return
        ids, sec = {}, self.sections_by_title().get(lib)
        if sec:
            for it in self.plex.get(f"/library/sections/{sec['key']}/all?includeGuids=1").get("Metadata", []):
                for g in it.get("Guid", []):
                    if g["id"].startswith("tmdb://"):
                        ids.setdefault(g["id"][7:], []).append(it)
        self.ids[lib] = ids

    def get(self, lib, tmdb):
        """folder names (several if the same movie is in the library twice, e.g. two editions)"""
        key = (lib, tmdb)
        if key in self.cache:
            return self.cache[key]
        self._load(lib)
        out = []
        for it in self.ids[lib].get(tmdb, []):
            if it["type"] == "movie":
                for media in it.get("Media", []):
                    for part in media.get("Part", []):
                        out.append(part["file"].replace("\\", "/").split("/")[-2])
            else:
                for loc in self.plex.get(f"/library/metadata/{it['ratingKey']}")["Metadata"][0].get("Location", []):
                    out.append(loc["path"].replace("\\", "/").rstrip("/").split("/")[-1])
        self.cache[key] = out = sorted(set(out))
        return out


# --------------------------------------------------------------------------------------------- hand-off
def asset_key(folder, name):
    """Kometa's flat name without extension; also how protected.txt and messages name an image"""
    return folder if name == "poster" else f"{folder}_{name}"


def target(s, libdir, folder, name):
    """(directory, file name without extension) Kometa looks for"""
    if s.layout == "folders":
        return os.path.join(libdir, folder), name
    return libdir, asset_key(folder, name)


_index = {}
def old_versions(directory, stem):
    """every image in directory named <stem>.<any image extension, any case>"""
    if directory not in _index:
        idx = {}
        for n in os.listdir(directory) if os.path.isdir(directory) else []:
            b, e = os.path.splitext(n)
            if e.lower() in IMG_EXT:
                idx.setdefault(b, []).append(n)
        _index[directory] = idx
    return [os.path.join(directory, n) for n in _index[directory].get(stem, [])]


def same_file(a, b):
    if os.path.getsize(a) != os.path.getsize(b):
        return False
    with open(a, "rb") as x, open(b, "rb") as y:
        while True:
            p, q = x.read(1 << 20), y.read(1 << 20)
            if p != q:
                return False
            if not p:
                return True


def keep_old(s, lib, path):
    """move a replaced asset to replaced/<today>/<lib>/<name> [YYYY-MM-DD HHMM].<ext>; never overwrite"""
    now = datetime.datetime.now()
    keep = os.path.join(s.replaced, f"{now:%Y-%m-%d}", lib)
    os.makedirs(keep, exist_ok=True)
    b, e = os.path.splitext(os.path.basename(path))
    if s.layout == "folders":
        b = f"{os.path.basename(os.path.dirname(path))}_{b}"
    t, i = os.path.join(keep, f"{b} [{now:%Y-%m-%d %H%M}]{e}"), 2
    while os.path.exists(t):
        t, i = os.path.join(keep, f"{b} [{now:%Y-%m-%d %H%M}] {i}{e}"), i + 1
    shutil.move(path, t)


def load_protected(s):
    """protected.txt: '<Library>/<folder name>' (the whole item) or '<Library>/<folder name>_Season01' (one image)"""
    out = set()
    if os.path.exists(s.protected):
        for line in open(s.protected, encoding="utf-8"):
            line = line.split("#", 1)[0].strip()
            if line:
                out.add(line)
    return out


def protected_by(prot, lib, key):
    for p in prot:
        plib, _, pname = p.partition("/")
        if plib == lib and (key == pname or key.startswith(pname + "_")):
            return p
    return None


def prune_replaced(s):
    if not os.path.isdir(s.replaced):
        return
    cutoff = datetime.date.today() - datetime.timedelta(days=s.keep_days)
    for d in os.listdir(s.replaced):
        try:
            day = datetime.date.fromisoformat(d)
        except ValueError:
            continue
        if day < cutoff:
            shutil.rmtree(os.path.join(s.replaced, d))
            log(f"deleted replaced/{d} (older than {s.keep_days} days)")


def clean_staging(s, state):
    """delete staging files handed off more than staging_days ago and unchanged since"""
    if s.staging_days <= 0:
        return
    cutoff, n = time.time() - s.staging_days * 86400, 0
    for rel, at in list(state["done_at"].items()):
        if at > cutoff:
            continue
        src = os.path.join(s.staging, rel)
        try:
            st = os.stat(src)
            if [int(st.st_mtime), st.st_size] != state["done"].get(rel):
                continue                                   # AURA saved a newer version: handled normally
            os.remove(src)
            n += 1
        except FileNotFoundError:
            pass
        state["done"].pop(rel, None)
        state["done_at"].pop(rel, None)
    for lib in os.listdir(s.staging) if os.path.isdir(s.staging) else []:
        ld = os.path.join(s.staging, lib)
        for t in os.listdir(ld) if os.path.isdir(ld) else []:
            try:
                os.rmdir(os.path.join(ld, t))              # only succeeds when empty
            except OSError:
                pass
    if n:
        log(f"staging: deleted {n} file(s) handed off more than {s.staging_days} days ago")


def post(s, content):
    """True when posted (or Discord is off), False when the post failed and should be tried again"""
    url = s.discord()
    if not url:
        return True
    try:
        urllib.request.urlopen(urllib.request.Request(url, method="POST",
            headers={"Content-Type": "application/json", "User-Agent": f"aura-kometa-handoff/{VERSION}"},
            data=json.dumps({"username": "AURA hand-off", "content": content[:1990]}).encode()), timeout=60)
        return True
    except Exception as e:
        log(f"Discord post failed: {e}")
        return False


# ------------------------------------------------------------------------------------------------ check
def check(s):
    ok = True
    def line(good, text):
        nonlocal ok
        ok = ok and good
        print(("  ok    " if good else "  FIX   ") + text)
    print(f"aura-kometa-handoff {VERSION}")
    print(f"settings: {s.file or 'none found, using the defaults'}")
    line(os.path.isdir(s.staging), f"AURA staging folder: {s.staging}")
    line(os.path.isdir(s.assets), f"Kometa assets folder: {s.assets}")
    line(os.access(s.assets, os.W_OK), "assets folder is writable by this user" if os.access(s.assets, os.W_OK)
         else "assets folder isn't writable by this user")
    d = s.data if os.path.isdir(s.data) else os.path.dirname(os.path.abspath(s.data))
    line(os.access(d, os.W_OK), f"data folder (state, protected.txt, replaced/): {s.data}"
         + ("" if os.path.isdir(s.data) else " (made on the first run)"))
    print(f"  ..    layout: {s.layout} (Kometa asset_folders: {'true' if s.layout == 'folders' else 'false'})")
    try:
        plex = Plex(s)
        secs = Folders(plex).sections_by_title()
        line(True, f"Plex answers at {plex.url}: libraries {', '.join(sorted(secs)) or '(none)'}")
    except SystemExit as e:
        line(False, str(e)); secs = {}
    except Exception as e:
        line(False, f"Plex: {type(e).__name__}: {e}"); secs = {}
    staged = sorted(d for d in os.listdir(s.staging) if os.path.isdir(os.path.join(s.staging, d))) \
        if os.path.isdir(s.staging) else []
    for lib in sorted(set(staged) | set(s.libraries)):
        d = s.library_dir(lib)
        n = sum(len(f) for _, _, f in os.walk(os.path.join(s.staging, lib)))
        if d is None:
            line(False, f"staging has '{lib}' ({n} files) but [libraries] doesn't list it: it's skipped")
            continue
        if secs and lib not in secs:
            line(False, f"'{lib}' isn't a Plex library name (AURA's {{{{LibraryTitle}}}} is the Plex name)")
            continue
        line(os.path.isdir(d), f"'{lib}' -> {d}  ({n} files waiting in staging)")
    hook = s.discord()
    print(f"  ..    Discord: {'posts to ' + hook[:45] + '…' if hook else 'off (no webhook found or set)'}")
    print("all good: run it with --dry-run next" if ok else "fix the lines marked FIX, then run --check again")
    return 0 if ok else 1


# ------------------------------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", default=os.path.join(HERE, "aura-handoff.ini"), help="settings file")
    ap.add_argument("--dry-run", action="store_true", help="show what would happen, change nothing")
    ap.add_argument("--check", action="store_true", help="test the settings, Plex and the folders")
    ap.add_argument("--version", action="version", version=VERSION)
    a = ap.parse_args()
    s = Settings(a.config)
    if a.check:
        sys.exit(check(s))

    os.makedirs(s.data, exist_ok=True)
    lock = open(os.path.join(s.data, ".lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return                                            # the previous run is still busy
    state = json.load(open(s.state)) if os.path.exists(s.state) else {}
    for k in ("done", "done_at", "protected"):
        state.setdefault(k, {})
    state.setdefault("reported", [])
    prot = load_protected(s)
    folders = None
    copied, replaced, unmatched, skipped, held = [], 0, [], [], []
    now = time.time()

    for lib in sorted(os.listdir(s.staging)) if os.path.isdir(s.staging) else []:
        libdir = s.library_dir(lib)
        if libdir is None or not os.path.isdir(os.path.join(s.staging, lib)):
            continue
        for tmdb in sorted(os.listdir(os.path.join(s.staging, lib))):
            d = os.path.join(s.staging, lib, tmdb)
            if not os.path.isdir(d):
                continue
            for fn in sorted(os.listdir(d)):
                src = os.path.join(d, fn)
                name, ext = os.path.splitext(fn)
                rel = f"{lib}/{tmdb}/{fn}"
                if ext.lower() not in IMG_EXT or not os.path.isfile(src):
                    continue
                if now - os.path.getmtime(src) < 60:
                    continue                              # AURA may still be writing it
                st = os.stat(src)
                sig = [int(st.st_mtime), st.st_size]
                if state["done"].get(rel) == sig:
                    continue
                if not tmdb.isdigit() or not NAME.match(name):
                    if rel not in state["reported"]:
                        skipped.append(rel)
                    continue
                folders = folders or Folders(Plex(s))
                names = folders.get(lib, tmdb)
                if not names:
                    if rel not in state["reported"]:
                        unmatched.append(rel)
                    continue
                ext = ".jpg" if ext.lower() == ".jpeg" else ext.lower()
                holding = False
                for folder in names:
                    key = asset_key(folder, name)
                    tdir, stem = target(s, libdir, folder, name)
                    dst = os.path.join(tdir, stem + ext)
                    show = os.path.relpath(dst, s.assets)
                    olds = old_versions(tdir, stem)
                    p = protected_by(prot, lib, key)
                    if p and olds:                        # protected and something is there: leave it
                        if not (os.path.exists(dst) and same_file(src, dst)):
                            holding = True
                            if state["protected"].get(rel) != sig:
                                held.append((rel, show, p))
                        continue
                    if os.path.exists(dst) and same_file(src, dst):
                        olds = [o for o in olds if o != dst]     # already there: only clear other formats
                        if not olds:
                            continue
                        if a.dry_run:
                            log(f"would move {len(olds)} other format(s) of {show} aside"); continue
                        for old in olds:
                            keep_old(s, lib, old); replaced += 1
                        _index[tdir][stem] = [os.path.basename(dst)]
                        log(f"{show} already current; moved {len(olds)} other format(s) aside")
                        continue
                    if a.dry_run:
                        log(f"would copy {rel} -> {show}" + (f" (replacing {len(olds)})" if olds else "")); continue
                    os.makedirs(tdir, exist_ok=True)
                    for old in olds:
                        keep_old(s, lib, old); replaced += 1
                    tmp = os.path.join(tdir, f".aura-{os.getpid()}{ext}")
                    shutil.copyfile(src, tmp)
                    os.replace(tmp, dst)
                    _index.setdefault(tdir, {})[stem] = [os.path.basename(dst)]
                    copied.append(show)
                    log(f"copied {rel} -> {show}" + (f" (replaced {len(olds)})" if olds else ""))
                if a.dry_run:
                    continue
                if holding:                               # retried every run; applied once unprotected
                    state["protected"][rel] = sig
                else:
                    state["done"][rel] = sig
                    state["done_at"][rel] = time.time()
                    state["protected"].pop(rel, None)
                    if rel in state["reported"]:
                        state["reported"].remove(rel)

    if a.dry_run:
        for r, t, p in held:
            log(f"protected ({p}), would leave {t} as is")
        for r in unmatched:
            log(f"not in Plex: {r}")
        for r in skipped:
            log(f"unexpected name: {r}")
        log("dry run: nothing changed")
        return
    if copied:
        log(f"{len(copied)} copied, {replaced} replaced")
    if held:
        lines = [f"🔒 **AURA hand-off:** {len(held)} image(s) not applied because the item is protected"]
        lines += [f"- `{t}` (protected by `{p}`)" for r, t, p in held[:20]]
        if len(held) > 20:
            lines.append(f"- … {len(held) - 20} more in the hand-off's log")
        lines.append("Your file stays in Kometa's folder. To use AURA's, remove the line from protected.txt.")
        for r, t, p in held:
            log(f"protected ({p}): left {t} as is")
        post(s, "\n".join(lines))
    if unmatched or skipped:
        lines = [f"⚠️ **AURA hand-off:** {len(unmatched) + len(skipped)} image(s) couldn't go to Kometa's asset folders"]
        lines += [f"- not found in Plex by TMDb ID: `{r}`" for r in unmatched[:15]]
        lines += [f"- unexpected file name (check AURA's name templates): `{r}`" for r in skipped[:15]]
        if len(unmatched) > 15 or len(skipped) > 15:
            lines.append("- … more in the hand-off's log")
        lines.append("They stay in AURA's staging folder and are retried every run; this is posted once per file.")
        for r in unmatched + skipped:
            log(f"couldn't hand off: {r}")
        if post(s, "\n".join(lines)):
            state["reported"] += unmatched + skipped
    prune_replaced(s)
    clean_staging(s, state)
    tmp = s.state + ".tmp"
    json.dump(state, open(tmp, "w"), indent=1)
    os.replace(tmp, s.state)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:
        log(f"ERROR {type(e).__name__}: {e}")
        sys.exit(1)
