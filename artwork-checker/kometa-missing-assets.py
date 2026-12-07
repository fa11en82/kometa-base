#!/usr/bin/env python3
"""kometa-missing-assets: which posters are missing from your Kometa asset folders, and where to get them.

For every Plex library in your Kometa config it compares Plex with your asset folders (backgrounds are ignored):
  posters          every movie / show with no poster, with what MediUX has for it, from MediUX's official public
                   API (no account or key): how many posters, by whom, and a link; or nothing yet. Plus a
                   ThePosterDB search link (ThePosterDB has no API: link only, never fetched). --no-mediux: links only
  season posters   every show's seasons with no _SeasonNN file; shows with none at all are listed on one line each
  title cards      only for shows that already have SOME episode title cards (_SNNEMM): one line per show with how
                   many are missing, first through last
  Plex matches     each reported item's TMDb match in Plex is checked on TMDb: a title (incl. alternative titles)
                   or year that doesn't fit the folder name, or no TMDb match at all, is flagged

Settings come from your Kometa config.yml, read the way Kometa reads them: each library (and library_name) under
libraries:, with the global settings: overridden by the library's own settings: block - asset_directory (one or a
list), asset_folders (true: <dir>/<name>/poster.jpg, Season01.jpg, S01E01.jpg; false: <dir>/<name>.jpg,
<name>_Season01.jpg, <name>_S01E01.jpg) and asset_depth. Plex url/token (global, or the library's own plex:), the TMDb
API key and a Discord webhook (webhooks:, run_end first). Posters set in the library's metadata_files (url_poster,
file_poster, tpdb_poster; from - file, - folder, - url, - git or - repo) count as covered. /config/... paths are the
folder config.yml is in; other container paths can be mapped with --path-map. Nothing in Kometa, Plex or your assets
is changed. Needs Python 3.8+ and PyYAML (pip install pyyaml), or run it inside the Kometa container.

    python3 kometa-missing-assets.py --config /path/to/config.yml --print     # print the full list
    python3 kometa-missing-assets.py --config /path/to/config.yml --post      # post it to Discord (list attached)
    python3 kometa-missing-assets.py --config /path/to/config.yml --wait --post   # wait for today's Kometa run first
    python3 kometa-missing-assets.py --config /path/to/config.yml --new       # newly added items (run it daily),
                                     # plus titles that had nothing on MediUX (60 days) and now do
Options: --plex-url URL, --path-map CONTAINER=HOST, --assets DIR, --library NAME, --check-urls, --webhook URL,
--state FILE, --mediux-cache FILE, --mediux-url URL, --no-mediux. Full instructions: https://github.com/fa11en82/kometa-base/tree/main/artwork-checker
"""
import argparse, datetime, glob, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request, uuid

A = None                                   # parsed arguments
TODAY = datetime.date.today().isoformat()
MAX_WAIT = 10 * 3600
FIELD = re.compile(r"\|\s?(.*?)\s*\|$")
RUN_START = re.compile(r"Starting (?:\d\d:\d\d )?Run")
RUN_END = re.compile(r"Finished (?:\d\d:\d\d )?Run")
EP = re.compile(r"(.+)_S(\d+)E(\d+)$")
SEASON = re.compile(r"(.+)_Season(\d+)$")

def log(*a): print(time.strftime("%F %T"), *a, flush=True)

# ------------------------------------------------------------------ waiting
def today_run():
    """(log file, finished?) of today's Kometa run, or (None, False)."""
    for f in sorted(glob.glob(os.path.join(os.path.dirname(A.config), "logs", "meta*.log")), key=os.path.getmtime, reverse=True):
        start, done = None, False
        with open(f, errors="replace") as fh:
            for l in fh:
                if "Run" not in l: continue
                m = FIELD.search(l.rstrip()); t = m.group(1).strip() if m else ""
                if start is None and RUN_START.fullmatch(t): start = l[1:11]
                if RUN_END.fullmatch(t): done = True
        if start == TODAY: return f, done
    return None, False

# ------------------------------------------------------------------ Kometa config (read the way Kometa reads it)
CFG, CONFIG_DIR, _IDX, _COVER, _SECTIONS = None, None, {}, {}, {}
IMG = (".png", ".jpg", ".jpeg", ".webp")
POSTER_KEYS = ("url_poster", "file_poster", "tpdb_poster")

def load_yaml(text):
    try:
        import yaml
        return yaml.safe_load(text)
    except ImportError: pass
    try:
        from ruamel.yaml import YAML
        return YAML(typ="safe", pure=True).load(text)
    except ImportError:
        raise SystemExit("needs a YAML reader: pip install pyyaml  (or on Debian/Ubuntu: sudo apt install python3-yaml).\n"
                         "Inside the Kometa container it's already there.")

def cfg():
    global CFG
    if CFG is None: CFG = load_yaml(open(A.config, encoding="utf-8", errors="replace").read()) or {}
    return CFG

def as_list(v): return [] if v is None else v if isinstance(v, list) else [v]

def conf_value(section, key):
    v = (cfg().get(section) or {}).get(key)
    return "" if v is None else str(v)

def host_path(p):
    """A path from Kometa's config as seen from where this runs: --path-map CONTAINER=HOST first; then Kometa's own
    /config (and relative paths, and config/...) = the folder config.yml is in."""
    p = str(p).strip()
    for m in A.path_map or []:
        c, h = m.split("=", 1); c = c.rstrip("/")
        if p == c or p.startswith(c + "/"): return h.rstrip("/") + p[len(c):]
    if p == "/config" or p.startswith("/config/"): return os.path.join(CONFIG_DIR, p[8:])
    if p.startswith("config/"): return os.path.join(CONFIG_DIR, p[7:])
    return p if os.path.isabs(p) else os.path.join(CONFIG_DIR, p)

def libraries():
    """One entry per library in config.yml, with Kometa's settings for it: global settings, overridden by the library's
    own settings: block. Defaults as in Kometa: asset_directory <config>/assets, asset_folders true, asset_depth 0."""
    c = cfg(); glob_s = c.get("settings") or {}; out = []
    for key, lc in (c.get("libraries") or {}).items():
        lc = lc or {}
        name = str(lc.get("library_name") or key)
        if A.library and str(key) not in A.library and name not in A.library: continue
        s = {**glob_s, **(lc.get("settings") or {})}
        for k in ("asset_directory", "asset_folders", "asset_depth"):
            if k in lc: s[k] = lc[k]                          # older configs put them straight under the library
        dirs = A.assets or [host_path(d) for d in as_list(s.get("asset_directory"))] or [os.path.join(CONFIG_DIR, "assets")]
        folders = s.get("asset_folders", True); folders = True if folders is None else bool(folders)
        p = {**(c.get("plex") or {}), **(lc.get("plex") or {})}   # a library can have its own plex: url/token
        out.append({"key": str(key), "name": name, "dirs": dirs, "folders": folders, "depth": int(s.get("asset_depth") or 0),
                    "url": (A.plex_url or str(p.get("url") or "")).rstrip("/"), "token": str(p.get("token") or ""),
                    "metadata": as_list(lc.get("metadata_files")) + as_list(lc.get("metadata_path"))})
    return out

def plex(path, lib=None):
    lib = lib or (libraries() or [{"url": (A.plex_url or conf_value("plex", "url")).rstrip("/"), "token": conf_value("plex", "token")}])[0]
    r = urllib.request.Request(lib["url"] + path, headers={"X-Plex-Token": lib["token"], "Accept": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=120).read())["MediaContainer"]

def sections(lib):
    if lib["url"] not in _SECTIONS: _SECTIONS[lib["url"]] = {s["title"]: s for s in plex("/library/sections", lib)["Directory"]}
    return _SECTIONS[lib["url"]]

# ---- the asset folders, looked through the way Kometa does
def asset_index(lib):
    """{asset name: {"poster": bool, "seasons": {n}, "eps": {(s, e)}}} for this library's settings.
    asset_folders true:  <dir>/<name>/poster.ext, Season01.ext, S01E01.ext; <name> may sit up to asset_depth folders deeper
    asset_folders false: <dir>/<name>.ext, <name>_Season01.ext, <name>_S01E01.ext (directly in the folder)"""
    key = (tuple(lib["dirs"]), lib["folders"], lib["depth"])
    if key in _IDX: return _IDX[key]
    idx = {}
    def add(name, base):
        e = idx.setdefault(name, {"poster": False, "seasons": set(), "eps": set()})
        if base is None: e["poster"] = True; return
        m = re.fullmatch(r"Season(\d+)", base, re.I)
        if m: e["seasons"].add(int(m.group(1))); return
        m = re.fullmatch(r"S(\d+)E(\d+)", base, re.I)
        if m: e["eps"].add((int(m.group(1)), int(m.group(2))))
    def images(d):
        try: return [(os.path.splitext(f.name)[0], f.name) for f in os.scandir(d) if f.is_file() and os.path.splitext(f.name)[1].lower() in IMG]
        except OSError: return []
    for d in lib["dirs"]:
        if not os.path.isdir(d): log(f"asset folder not found: {d} (if Kometa runs in Docker, see --path-map)"); continue
        if lib["folders"]:
            level = [d]
            for _ in range(lib["depth"] + 1):
                nxt = []
                for parent in level:
                    try: subs = [e for e in os.scandir(parent) if e.is_dir()]
                    except OSError: continue
                    for sd in subs:
                        nxt.append(sd.path)
                        for base, _f in images(sd.path):
                            if base.lower() == "poster": add(sd.name, None)
                            elif re.fullmatch(r"Season\d+|S\d+E\d+", base, re.I): add(sd.name, base)
                level = nxt
        else:
            for base, _f in images(d):
                m = re.fullmatch(r"(.+)_(Season\d+|S\d+E\d+)", base, re.I)
                if m: add(m.group(1), m.group(2))
                elif not base.lower().endswith("_background"): add(base, None)
    _IDX[key] = idx
    return idx

def asset_name(md, kind, lib):
    """The name Kometa looks for: the item's folder name (a movie file straight in a library folder: its file name)."""
    if kind == "movie":
        try: f = md["Media"][0]["Part"][0]["file"]
        except (KeyError, IndexError): return None
        d = os.path.dirname(f).replace("\\", "/")
        roots = {l.get("path", "").rstrip("/\\").replace("\\", "/") for l in sections(lib)[lib["name"]].get("Location", [])}
        return os.path.splitext(os.path.basename(f))[0] if d in roots else os.path.basename(d)
    return os.path.basename(md["Location"][0]["path"].rstrip("/\\")) if md.get("Location") else None

# ---- posters set in metadata files (url_poster / file_poster / tpdb_poster) count as covered
def raw_github(u):
    m = re.match(r"https://github\.com/([^/]+)/([^/]+)/(?:tree|blob)/([^/]+)/?(.*)", u)
    return f"https://raw.githubusercontent.com/{m.group(1)}/{m.group(2)}/{m.group(3)}/{m.group(4)}" if m else u

def load_metadata(src):
    """[(parsed yml, label)] for one metadata_files entry: - file:, - folder:, - url:, - git:, - repo: (default:/pmm: are
    Kometa's built-in defaults and set no per-item posters). A plain string is a file path."""
    out = []
    def get_url(u):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "kometa-missing-assets"}), timeout=60).read().decode()
        except Exception as e: log(f"metadata file {u}: {e}"); return None
    def yml(p): return p if p.endswith((".yml", ".yaml")) else p + ".yml"
    for kind, val in (src.items() if isinstance(src, dict) else [("file", src)]):
        for v in as_list(val):
            v = str(v)
            if kind == "file":
                p = host_path(v)
                if os.path.isfile(p): out.append((load_yaml(open(p, encoding="utf-8").read()), v))
                else: log(f"metadata file not found: {p}")
            elif kind == "folder":
                d = host_path(v)
                for p in sorted(glob.glob(os.path.join(d, "*.yml")) + glob.glob(os.path.join(d, "*.yaml"))):
                    out.append((load_yaml(open(p, encoding="utf-8").read()), p))
            elif kind == "url":
                t = get_url(raw_github(v)); out += [(load_yaml(t), v)] if t else []
            elif kind == "git":
                t = get_url(f"https://raw.githubusercontent.com/Kometa-Team/Community-Configs/master/{yml(v.strip('/'))}")
                out += [(load_yaml(t), f"git: {v}")] if t else []
            elif kind == "repo":
                base = str((cfg().get("settings") or {}).get("custom_repo") or "")
                if not base: log(f"metadata repo: {v}: no custom_repo in settings"); continue
                t = get_url(raw_github(base.rstrip("/")) + "/" + yml(v.strip("/"))); out += [(load_yaml(t), f"repo: {v}")] if t else []
    return out

def poster_of(attrs):
    """(attribute, value) of the first poster attribute set in a metadata entry, or None."""
    return next(((k, str(attrs[k])) for k in POSTER_KEYS if isinstance(attrs, dict) and attrs.get(k)), None)

def metadata_cover(lib):
    """Entries from this library's metadata files that set a poster for an item, a season or an episode."""
    if lib["key"] in _COVER: return _COVER[lib["key"]]
    entries = []
    for src in lib["metadata"]:
        for doc, where in load_metadata(src):
            for k, v in ((doc or {}).get("metadata") or {}).items():
                if not isinstance(v, dict): continue
                match = v.get("match") or {}
                ids = {str(x) for x in as_list(v.get("mapping_id")) + as_list(match.get("mapping_id"))}
                if isinstance(k, int) or str(k).isdigit(): ids.add(str(k))
                titles = {norm(str(t)) for t in [k if not str(k).isdigit() else None, v.get("title"), v.get("alt_title")]
                          + as_list(match.get("title")) if t}
                seasons = {}
                for sn, sv in (v.get("seasons") or {}).items():
                    if not isinstance(sv, dict): continue
                    seasons[int(sn)] = {"poster": poster_of(sv),
                                        "eps": {int(en): poster_of(ev) for en, ev in (sv.get("episodes") or {}).items() if poster_of(ev)}}
                e = {"ids": ids, "titles": titles, "year": v.get("year") or match.get("year"), "poster": poster_of(v),
                     "seasons": seasons, "where": where, "name": str(k)}
                if e["poster"] or any(s["poster"] or s["eps"] for s in seasons.values()): entries.append(e)
    _COVER[lib["key"]] = entries
    return entries

def cover_for(lib, md):
    """The metadata entry that sets artwork for this Plex item, or None."""
    ids = {g.get("id", "").split("://", 1)[-1] for g in md.get("Guid", [])}
    t = {norm(md.get("title", "")), norm(md.get("originalTitle", "") or "")} - {""}
    for e in metadata_cover(lib):
        if e["ids"] & ids: return e
        if e["titles"] & t and (not e["year"] or not md.get("year") or int(e["year"]) == int(md["year"])): return e
    return None

URL_OK = {}
def source_ok(src):
    """Does a poster set in a metadata file work? file_poster: the file exists. url_poster: only checked with
    --check-urls (one request each). tpdb_poster: assumed fine."""
    kind, val = src
    if kind == "file_poster": return os.path.isfile(host_path(val))
    if kind == "url_poster" and A.check_urls:
        if val not in URL_OK:
            try:
                r = urllib.request.urlopen(urllib.request.Request(val, method="HEAD", headers={"User-Agent": UA}), timeout=30)
                URL_OK[val] = r.status < 400
            except urllib.error.HTTPError as e:
                URL_OK[val] = e.code in (403, 405)                 # some hosts refuse HEAD: not proof it's broken
            except Exception: URL_OK[val] = False
        return URL_OK[val]
    return True

def scan():
    res = {}
    for lib in libraries():
        s = sections(lib).get(lib["name"])
        if not s: log(f"library '{lib['name']}' isn't in Plex"); continue
        idx = asset_index(lib)
        r = res[lib["name"]] = {"type": s["type"], "posters": [], "seasons": [], "cards": [], "covered": 0, "broken": []}
        for it in plex(f"/library/sections/{s['key']}/all?includeGuids=1", lib).get("Metadata", []):
            kind = "movie" if s["type"] == "movie" else "show"
            md = it if kind == "movie" else plex(f"/library/metadata/{it['ratingKey']}?includeGuids=1", lib)["Metadata"][0]
            folder = asset_name(md, kind, lib)
            if not folder: continue
            a = idx.get(folder, {"poster": False, "seasons": set(), "eps": set()})
            cov = cover_for(lib, md)
            if not a["poster"]:
                src = cov and cov["poster"]
                if src and source_ok(src): r["covered"] += 1
                else:
                    if src: r["broken"].append((folder, f"{src[0]}: {src[1]} ({cov['where']})"))
                    r["posters"].append(poster_entry(folder, md, kind))
            if kind == "movie": continue
            ch = [c for c in plex(f"/library/metadata/{it['ratingKey']}/children", lib).get("Metadata", []) if c.get("type") == "season"]
            def season_set(n): return cov and n in cov["seasons"] and cov["seasons"][n]["poster"] and source_ok(cov["seasons"][n]["poster"])
            have = a["seasons"] | {c.get("index", 0) for c in ch if season_set(c.get("index", 0))}
            miss = sorted(c.get("index", 0) for c in ch if c.get("index", 0) not in have)
            if miss: r["seasons"].append((folder, miss, len(ch), bool(have)))
            cov_eps = {(sn, en) for sn, sv in (cov["seasons"] if cov else {}).items() for en, src in sv["eps"].items() if source_ok(src)}
            if a["eps"] or cov_eps:
                leaves = plex(f"/library/metadata/{it['ratingKey']}/allLeaves", lib).get("Metadata", [])
                miss = {}
                for e in leaves:
                    k = (e.get("parentIndex", 0), e.get("index", 0))
                    if k not in a["eps"] and k not in cov_eps: miss.setdefault(k[0], []).append(k[1])
                if miss: r["cards"].append((folder, sum(len(v) for v in miss.values()), len(leaves), miss))
        for k in ("posters", "seasons", "cards", "broken"): r[k].sort(key=lambda x: (x["folder"] if isinstance(x, dict) else x[0]).lower())
    for lib, r in res.items():                               # where poster artwork can be found
        for p in r["posters"]:
            tmdb_check(p); p["links"] = artwork_links(p)
            if not p.get("mismatch") and not A.no_mediux: mediux_check(p); mx_watch(p, lib)   # wrong match = wrong title
    mx_save()
    return res

def poster_entry(folder, md, kind):
    tmdb = next((g["id"][7:] for g in md.get("Guid", []) if g.get("id", "").startswith("tmdb://")), None)
    return {"folder": folder, "title": md.get("title", ""), "year": md.get("year"), "tmdb": tmdb, "kind": kind}

def norm(t): return re.sub(r"[^a-z0-9]", "", t.lower().replace("&", "and"))

# ---- does Plex's TMDb match agree with the library folder? (wrong matches mean wrong links and wrong artwork)
def tmdb_check(p):
    """Sets p["tmdb_title"], p["tmdb_year"] and p["mismatch"] (None when the folder name agrees with TMDb)."""
    import difflib
    p["mismatch"] = None
    m = re.match(r"^(.*?)\s*\((\d{4})\)", re.sub(r"\s*[\[{][^\]}]*[\]}]", "", p["folder"]))
    f_title, f_year = (m.group(1), int(m.group(2))) if m else (p["folder"], p.get("year"))
    if not p.get("tmdb"): p["mismatch"] = "Plex has no TMDb match for it"; return
    time.sleep(0.25)
    kind = "movie" if p["kind"] == "movie" else "tv"
    try:
        d = json.loads(urllib.request.urlopen(f"https://api.themoviedb.org/3/{kind}/{p['tmdb']}?api_key={conf_value('tmdb', 'apikey')}"
                                              "&append_to_response=alternative_titles", timeout=30).read())
    except urllib.error.HTTPError as e:
        if e.code == 404: p["mismatch"] = f"Plex's TMDb ID {p['tmdb']} doesn't exist on TMDb"
        return
    except Exception: return                                  # TMDb unreachable: no verdict
    title = d.get("title") or d.get("name") or ""
    date = d.get("release_date") or d.get("first_air_date") or ""
    year = int(date[:4]) if date[:4].isdigit() else None
    p["tmdb_title"], p["tmdb_year"] = title, year
    alts = d.get("alternative_titles", {}); alts = alts.get("titles") or alts.get("results") or []
    names = [title, d.get("original_title") or d.get("original_name") or ""] + [a.get("title", "") for a in alts]
    t_ok = any(norm(n) == norm(f_title) for n in names if n) or \
           max((difflib.SequenceMatcher(None, norm(n), norm(f_title)).ratio() for n in names if n), default=0) >= 0.85
    y_ok = not (year and f_year) or abs(year - f_year) <= 1
    if not (t_ok and y_ok): p["mismatch"] = f"Plex matched it to TMDb '{title} ({year or '?'})' (tmdb {p['tmdb']})"

UA = "kometa-missing-assets"

# ---- where to find artwork. MediUX: its official public API (https://api.mediux.io, no account or key; docs at
# docs.mediux.io), following its rules: one request at a time, ETags kept and sent back (304 = unchanged), no polling of
# titles; new uploads for titles with nothing yet are found through the daily activity feed. On "too many requests" or
# "unavailable" it stops asking for the rest of the run and waits Retry-After (10 min without one) before the next run.
# ThePosterDB has no API and its pages are never fetched (no scraping): a search link only.
MX_API = "https://api.mediux.io"
MX_SITE = os.environ.get("MEDIUX_URL", "https://mediux.io").rstrip("/")
MX_FILE = None                                           # set from --mediux-cache
MX_WATCH_DAYS = 60
MX = {"c": None, "stopped": None, "calls": 0}

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None           # lookups answer 302: read Location, don't follow
_MX_OPEN = urllib.request.build_opener(_NoRedirect)

def mx_cache():
    if MX["c"] is None:
        try: MX["c"] = json.load(open(MX_FILE))
        except (OSError, ValueError): MX["c"] = {}
        for k in ("titles", "watch", "feeds"): MX["c"].setdefault(k, {})
        until = MX["c"].get("wait_until", 0)
        if until > time.time():
            MX["stopped"] = f"MediUX asked to wait until {time.strftime('%H:%M', time.localtime(until))}; not checked this time"
    return MX["c"]

def mx_save():
    if MX["c"] is None or A.no_mediux: return
    tmp = MX_FILE + ".part"; json.dump(MX["c"], open(tmp, "w"), indent=1); os.replace(tmp, MX_FILE)

def mx_get(path, etag=None):
    """(status, headers, parsed JSON or None). None status = not asked (stopped or unreachable)."""
    mx_cache()
    if A.no_mediux: MX["stopped"] = MX["stopped"] or "MediUX checks turned off (--no-mediux)"
    if MX["stopped"]: return None, None, None
    h = {"User-Agent": "kometa-missing-assets (github.com/fa11en82/kometa-base)", "Accept": "application/json"}
    if etag: h["If-None-Match"] = etag
    if MX["calls"]: time.sleep(0.3)
    MX["calls"] += 1
    try:
        r = _MX_OPEN.open(urllib.request.Request(MX_API + path, headers=h), timeout=30)
        return r.status, r.headers, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:                       # 302 / 304 / 404 land here too
        if e.code in (429, 503):
            ra = e.headers.get("Retry-After", "")
            wait = int(ra) if ra.isdigit() else 600
            MX["c"]["wait_until"] = time.time() + wait
            MX["stopped"] = (f"MediUX said {'too many requests' if e.code == 429 else 'temporarily unavailable'} "
                             f"(HTTP {e.code}); the rest weren't checked")
        return e.code, e.headers, None
    except Exception as e:
        MX["stopped"] = f"MediUX API unreachable ({e.__class__.__name__}); not checked"
        return None, None, None

def mediux_check(p):
    """Sets p["mediux"]: state 'available' (posters, sets, creators, url) / 'none' (on MediUX, no posters yet) /
    'absent' (title not on MediUX) / 'unchecked' (no TMDb ID, or the API couldn't be asked)."""
    fam = "movies" if p["kind"] == "movie" else "shows"
    if not p.get("tmdb"): p["mediux"] = {"state": "unchecked"}; return p["mediux"]
    c = mx_cache(); key = f"{fam}/{p['tmdb']}"
    e = c["titles"].setdefault(key, {})
    if not e.get("id"):
        st, hd, _ = mx_get(f"/{fam}/tmdb/{p['tmdb']}")
        if st in (301, 302, 303, 307, 308):
            m = re.search(rf"/{fam}/(\d+)/?$", hd.get("Location", "")); e["id"] = int(m.group(1)) if m else None
        elif st == 404:
            e.update(state="absent", checked=TODAY); p["mediux"] = {"state": "absent"}; return p["mediux"]
        if not e.get("id"): p["mediux"] = {"state": "unchecked"}; return p["mediux"]
    st, hd, d = mx_get(f"/{fam}/{e['id']}/assets", e.get("etag"))
    if st == 200 and d:
        posters = (d.get("data") or {}).get("posters") or []
        creators = []
        for x in posters:
            u = (x.get("creator") or {}).get("username")
            if u and u not in creators: creators.append(u)
        e.update(etag=hd.get("ETag"), posters=len(posters), creators=creators[:5],
                 sets=len({(x["set"]["kind"], x["set"]["id"]) for x in posters if x.get("set")}))
    elif st in (404, 410):                                     # gone from MediUX: forget the ID
        c["titles"][key] = {"state": "absent", "checked": TODAY}; p["mediux"] = {"state": "absent"}; return p["mediux"]
    elif st != 304 or "posters" not in e:
        p["mediux"] = {"state": "unchecked"}; return p["mediux"]
    e.update(state="available" if e.get("posters") else "none", checked=TODAY)
    p["mediux"] = {"state": e["state"], "posters": e.get("posters", 0), "sets": e.get("sets", 0),
                   "creators": e.get("creators", []), "url": f"{MX_SITE}/{fam}/{e['id']}"}
    return p["mediux"]

def mx_watch(p, lib):
    """Remember a title with nothing on MediUX yet; the daily feed check reports it when artwork appears."""
    if p.get("mediux", {}).get("state") not in ("none", "absent") or not p.get("tmdb"): return
    w = mx_cache()["watch"]; fam = "movies" if p["kind"] == "movie" else "shows"
    w.setdefault(f"{fam}/{p['tmdb']}", {"folder": p["folder"], "lib": lib, "kind": p["kind"], "tmdb": p["tmdb"],
        "title": p.get("tmdb_title") or p["title"], "year": p.get("tmdb_year") or p.get("year"), "since": TODAY})

def mx_feed_news(have_asset):
    """Watched titles that got MediUX posters, found by reading the activity feed of each whole UTC day since the
    last check (kept 14 days). Drops titles that now have an asset file or were watched over MX_WATCH_DAYS."""
    c = mx_cache(); w = c["watch"]
    cutoff = (datetime.date.today() - datetime.timedelta(days=MX_WATCH_DAYS)).isoformat()
    for k in [k for k, v in w.items() if v["since"] < cutoff or v["folder"] in have_asset]: del w[k]
    utc = datetime.datetime.now(datetime.timezone.utc).date()
    last = c.get("feed_done") or (utc - datetime.timedelta(days=2)).isoformat()
    day = max(datetime.date.fromisoformat(last) + datetime.timedelta(days=1), utc - datetime.timedelta(days=13))
    by_id = {(k.split("/")[0], c["titles"].get(k, {}).get("id")): k for k in w}
    by_name = {(k.split("/")[0], norm(v["title"]), v.get("year")): k for k, v in w.items()}
    hit = set()
    while day < utc and w:
        st, _, d = mx_get(f"/feeds/media-sets/{day.isoformat()}")
        if st == 404: c["feed_done"] = day.isoformat(); day += datetime.timedelta(days=1); continue
        if st != 200 or not d: break
        for s in d.get("data") or []:
            ent = s.get("entity") or {}; fam = {"movie": "movies", "show": "shows"}.get(ent.get("kind"))
            if not fam: continue
            k = by_id.get((fam, ent.get("id"))) or by_name.get((fam, norm(ent.get("title") or ""), ent.get("year")))
            if k: hit.add(k)
        if (d.get("meta") or {}).get("truncated"): log(f"MediUX feed {day} truncated; some uploads may be missed")
        c["feed_done"] = day.isoformat(); day += datetime.timedelta(days=1)
    found = []
    for k in sorted(hit):
        v = w[k]; p = {"folder": v["folder"], "title": v["title"], "year": v.get("year"), "tmdb": v["tmdb"],
                       "kind": v["kind"], "lib": v["lib"], "mismatch": None}
        if mediux_check(p)["state"] == "available":
            p["links"] = artwork_links(p); found.append(p); del w[k]
    return found

def mediux_text(p, md=False):
    m = p.get("mediux") or {}
    if m.get("state") == "available":
        who = ", ".join(m["creators"][:3]) + (" …" if len(m["creators"]) > 3 else "")
        n = f"{m['posters']} poster{'s' if m['posters'] != 1 else ''} by {who}"
        return f"MediUX: {n} [open](<{m['url']}>)" if md else f"MediUX: {n} {m['url']}"
    return {"none": "MediUX: on MediUX, no posters yet", "absent": "MediUX: not on MediUX yet"}.get(
        m.get("state"), "MediUX: not checked")

def mediux_note():
    return f"⚠️ {MX['stopped']}." if MX["stopped"] and not A.no_mediux else ""

def artwork_links(p):
    """[(site, url)]: ThePosterDB search (built, never fetched); MediUX is described by mediux_text()."""
    sect = "movies" if p["kind"] == "movie" else "shows"
    t = p["tmdb_title"] if p.get("tmdb_title") and not p.get("mismatch") else p["title"]
    return [("ThePosterDB search", f"https://theposterdb.com/search?term={urllib.parse.quote_plus(t)}&section={sect}")]

def report(res):
    lines = [f"Kometa missing assets, {TODAY} (posters, season posters, and title cards for shows that have some)",
             "Asset names = the item's folder name in the library: 'Title (Year).jpg', 'Title (Year)_Season01.jpg', 'Title (Year)_S01E05.jpg' (asset_folders: false) or 'Title (Year)/poster.jpg', 'Season01.jpg', 'S01E05.jpg' (asset_folders: true)", ""]
    summary = ["🖼️ **Missing assets after today's Kometa run** (backgrounds not counted)"]
    for lib, r in res.items():
        cards = sum(c[1] for c in r["cards"])
        avail = sum(1 for p in r["posters"] if p.get("mediux", {}).get("state") == "available")
        part = [f"{len(r['posters'])} posters" + ("" if A.no_mediux else f" ({avail} on MediUX)")]
        nm = sum(1 for p in r["posters"] if p.get("mismatch"))
        if nm: part.append(f"⚠️ {nm} possible Plex mismatch{'es' if nm != 1 else ''}")
        if r["covered"]: part.append(f"{r['covered']} covered by posters in metadata files")
        if r["broken"]: part.append(f"⚠️ {len(r['broken'])} metadata-file poster{'s' if len(r['broken']) != 1 else ''} not working")
        if r["type"] != "movie": part += [f"{sum(len(s[1]) for s in r['seasons'])} season posters in {len(r['seasons'])} shows", f"{cards} title cards in {len(r['cards'])} shows"]
        summary.append(f"• **{lib}**: " + ", ".join(part))
        lines.append(f"===== {lib}")
        def pline(p): return f"     {p['folder']}: " + ("" if A.no_mediux else f"{mediux_text(p)}  |  ") + "  ".join(f"{s} {u}" for s, u in p["links"])
        groups = [("available on MediUX", [p for p in r["posters"] if p.get("mediux", {}).get("state") == "available"]),
                  ("nothing on MediUX yet (--new watches these for new uploads, 60 days)",
                   [p for p in r["posters"] if p.get("mediux", {}).get("state") in ("none", "absent")]),
                  ("MediUX not checked", [p for p in r["posters"] if p.get("mediux", {}).get("state") not in ("available", "none", "absent")])]
        lines += [f"-- Posters ({len(r['posters'])})"]
        if A.no_mediux: groups = [("links to look for artwork", r["posters"])]
        for name, ps in groups:
            if ps: lines += [f"   {name} ({len(ps)}):"] + [pline(p) for p in ps]
        mism = [p for p in r["posters"] if p.get("mismatch")]
        if mism: lines += [f"   Plex match differs from the folder name ({len(mism)}; fix the match in Plex, links above may be for the wrong item):"] + \
                         [f"     {p['folder']}: {p['mismatch']}" for p in mism]
        lines.append("")
        if r["broken"]: lines += [f"   posters set in metadata files that don't work ({len(r['broken'])}; listed above too):"] + \
                                 [f"     {f}: {why}" for f, why in r["broken"]] + [""]
        if r["type"] != "movie":
            def sname(n): return "Specials" if n == 0 else f"Season {n:02d}"
            some = [x for x in r["seasons"] if x[3]]; none_ = [x for x in r["seasons"] if not x[3]]
            lines += [f"-- Season posters ({sum(len(x[1]) for x in r['seasons'])} in {len(r['seasons'])} shows)"]
            lines += [f"   shows missing some ({len(some)}):"] + [f"     {f}: " + ", ".join(sname(n) for n in miss) for f, miss, _, _ in some]
            lines += [f"   shows with no season posters ({len(none_)}):"]
            lines += [f"     {f}: " + (f"all {total} seasons ({sname(miss[0])} – {sname(miss[-1])})" if total > 1 else sname(miss[0]))
                      for f, miss, total, _ in none_] + [""]
            lines += [f"-- Title cards ({cards}, only shows that already have some)"]
            for f, n, total, miss in r["cards"]:             # one line per show: count, first through last missing
                eps_missing = sorted((s, e) for s, es in miss.items() for e in es)
                (s1, e1), (s2, e2) = eps_missing[0], eps_missing[-1]
                span = f"S{s1:02d}E{e1:02d}" if n == 1 else f"S{s1:02d}E{e1:02d} through S{s2:02d}E{e2:02d}"
                lines.append(f"  {f}: {n} episode{'s' if n != 1 else ''} missing, {span}")
            lines.append("")
    if mediux_note(): summary.append(mediux_note()); lines.insert(2, mediux_note())
    if not A.no_mediux and any(p.get("mismatch") for r in res.values() for p in r["posters"]):
        summary.append("Possible Plex mismatches aren't looked up on MediUX: fix the match first.")
    summary.append("Full list attached.")
    return "\n".join(summary), "\n".join(lines) + "\n"

# ------------------------------------------------------------------ posting
def webhook():
    if A.webhook: return A.webhook
    wh = cfg().get("webhooks") or {}
    cands = as_list(wh.get("run_end")) + [u for v in wh.values() for u in as_list(v)]
    url = next((str(u) for u in cands if re.match(r"https://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/", str(u))), "")
    if not url: raise SystemExit("no Discord webhook: pass --webhook URL, or set one in config.yml's webhooks section")
    return url

def post(content, filename, body):
    b = uuid.uuid4().hex
    data = (f'--{b}\r\nContent-Disposition: form-data; name="payload_json"\r\nContent-Type: application/json\r\n\r\n'
            + json.dumps({"username": "Kometa missing assets", "content": content[:1990]})
            + f'\r\n--{b}\r\nContent-Disposition: form-data; name="files[0]"; filename="{filename}"\r\nContent-Type: text/plain\r\n\r\n').encode() \
           + body.encode() + f"\r\n--{b}--\r\n".encode()
    urllib.request.urlopen(urllib.request.Request(webhook(), data=data, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={b}", "User-Agent": "kometa-missing-assets"}), timeout=60)

# ------------------------------------------------------------------ new items (daily)
STATE = None                                             # set from --state

def post_text(content, filename):
    """Short message as is; longer ones as a summary + attached file."""
    if len(content) <= 1990:
        urllib.request.urlopen(urllib.request.Request(webhook(), method="POST",
            headers={"Content-Type": "application/json", "User-Agent": "kometa-missing-assets"},
            data=json.dumps({"username": "Kometa missing assets", "content": content}).encode()), timeout=60)
    else: post(content.split("\n", 1)[0] + "\nFull list attached.", filename, content + "\n")

def new_items():
    """Items added since the last check with no poster asset, with links to look for artwork. Quiet when there are none."""
    now = int(time.time())
    st = json.load(open(STATE)) if os.path.exists(STATE) else {"since": now - 86400}
    added, have = [], set()
    for lib in libraries():
        s_ = sections(lib).get(lib["name"])
        if not s_: continue
        idx = asset_index(lib)
        have |= {f for f, v in idx.items() if v.get("poster")}
        for it in plex(f"/library/sections/{s_['key']}/all?includeGuids=1", lib).get("Metadata", []):
            if it.get("addedAt", 0) <= st["since"]: continue
            kind = "movie" if s_["type"] == "movie" else "show"
            md = it if kind == "movie" else plex(f"/library/metadata/{it['ratingKey']}?includeGuids=1", lib)["Metadata"][0]
            folder = asset_name(md, kind, lib)
            if not folder or idx.get(folder, {}).get("poster"): continue
            cov = cover_for(lib, md)
            if cov and cov["poster"] and source_ok(cov["poster"]): continue
            e = poster_entry(folder, md, kind); e["lib"] = lib["name"]; e["key"] = it["ratingKey"]
            tmdb_check(e); e["links"] = artwork_links(e)
            if not e.get("mismatch") and not A.no_mediux: mediux_check(e); mx_watch(e, lib["name"])
            added.append(e)
    st.pop("waiting", None); st["since"] = now
    news = [] if A.no_mediux else mx_feed_news(have)
    mx_save()
    def links(e): return " · ".join(f"[{site}](<{u}>)" for site, u in e["links"])
    def mx(e): return "" if A.no_mediux else f"{mediux_text(e, md=True)} · "
    msg = []
    if added:
        msg.append(f"🆕 **{len(added)} newly added item{'s' if len(added) != 1 else ''} without a poster asset**")
        msg += [f"• {e['lib']}: `{e['folder']}` — {mx(e)}{links(e)}" for e in added]
        msg += [f"  ⚠️ `{e['folder']}`: {e['mismatch']}; fix the match in Plex" for e in added if e.get("mismatch")]
    if news:
        msg.append(f"🎨 **New on MediUX for {len(news)} title{'s' if len(news) != 1 else ''} that had nothing before**")
        msg += [f"• {e['lib']}: `{e['folder']}` — {mediux_text(e, md=True)}" for e in news]
    if msg and mediux_note(): msg.append(mediux_note())
    if msg: post_text("\n".join(msg), f"kometa-new-items-{TODAY}.txt"); log("posted:", msg[0])
    else: log("nothing new")
    tmp = STATE + ".part"; json.dump(st, open(tmp, "w"), indent=1); os.replace(tmp, STATE)

def main():
    global A, STATE
    ap = argparse.ArgumentParser(description="Missing Kometa poster assets, with ThePosterDB/MediUX availability")
    ap.add_argument("--config", required=True, help="your Kometa config.yml")
    ap.add_argument("--print", action="store_true", help="print the full list")
    ap.add_argument("--post", action="store_true", help="post the full list to Discord")
    ap.add_argument("--wait", action="store_true", help="first wait (up to 10 h) for today's Kometa run to finish")
    ap.add_argument("--new", action="store_true", help="only items added since the last --new run (run it daily)")
    ap.add_argument("--plex-url", help="Plex URL to use instead of config.yml's (e.g. http://localhost:32400)")
    ap.add_argument("--webhook", help="Discord webhook URL instead of the one in config.yml")
    ap.add_argument("--assets", action="append", help="asset folder (repeat); default: each library's asset_directory from config.yml")
    ap.add_argument("--path-map", action="append", metavar="CONTAINER=HOST",
                    help="Kometa runs in Docker and config.yml has container paths: e.g. --path-map /assets=/srv/kometa/assets (repeat)")
    ap.add_argument("--library", action="append", help="only this library (repeat); default: every library in config.yml")
    ap.add_argument("--check-urls", action="store_true", help="also check that url_poster links in metadata files still work")
    ap.add_argument("--state", help="state file for --new (default: next to this script)")
    ap.add_argument("--mediux-url", help="MediUX website for the links (default: https://mediux.io)")
    ap.add_argument("--mediux-cache", help="where MediUX answers are kept (default: next to the state file)")
    ap.add_argument("--no-mediux", action="store_true", help="don't ask MediUX's API; ThePosterDB search links only")
    A = ap.parse_args()
    A.config = os.path.abspath(os.path.expanduser(A.config))
    global CONFIG_DIR
    CONFIG_DIR = os.path.dirname(A.config)
    if not os.path.isfile(A.config): ap.error(f"config not found: {A.config}")
    for m in A.path_map or []:
        if "=" not in m: ap.error(f"--path-map needs CONTAINER=HOST, got {m}")
    STATE = A.state or os.path.join(os.path.dirname(os.path.realpath(__file__)), "kometa-missing-assets-state.json")
    global MX_FILE, MX_SITE
    MX_FILE = A.mediux_cache or os.path.join(os.path.dirname(os.path.abspath(STATE)), "kometa-missing-assets-mediux.json")
    if A.mediux_url: MX_SITE = A.mediux_url.rstrip("/")
    if not (A.print or A.post or A.new): ap.error("say what to do: --print, --post or --new")
    if A.wait:
        t0 = time.time()
        while time.time() - t0 < MAX_WAIT:
            f, done = today_run()
            if done: break
            log("today's Kometa run hasn't finished yet; waiting"); time.sleep(600)
        else: raise SystemExit("gave up waiting for today's Kometa run")
    if A.new: return new_items()
    summary, body = report(scan())
    if A.print: print(summary); print(); print(body)
    if A.post: post(summary, f"kometa-missing-assets-{TODAY}.txt", body); log("posted")

if __name__ == "__main__":
    main()
