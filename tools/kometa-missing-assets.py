#!/usr/bin/env python3
"""kometa-missing-assets: which posters are missing from your Kometa asset folders, and where to get them.

For every Plex library in your Kometa config it compares Plex with your asset folders (backgrounds are ignored):
  posters          every movie / show with no poster (<library folder name>.jpg/.png/.webp), split into
                   "no artwork on ThePosterDB or MediUX" and "artwork available" (with links): ThePosterDB by
                   title + year (its search page), MediUX by TMDb ID (a set with a poster); 1.5 s between requests.
                   MediUX is moving from mediux.pro to mediux.io: .io is used once live, else .pro (MEDIUX_ADDRESSES), --mediux-url first
  season posters   every show's seasons with no _SeasonNN file; shows with none at all are listed on one line each
  title cards      only for shows that already have SOME episode title cards (_SNNEMM): one line per show with how
                   many are missing, first through last
  Plex matches     each reported item's TMDb match in Plex is checked on TMDb: a title (incl. alternative titles)
                   or year that doesn't fit the folder name, or no TMDb match at all, is flagged
  self-test        each run first looks up a title that has artwork on both sites; if a site shows nothing for it,
                   that site's results count as "couldn't check" and the report says so (both sites are read from
                   their web pages, so a site redesign would otherwise look like "no artwork")

Everything it needs comes from your Kometa config.yml: Plex url + token, TMDb API key, library names, asset_directory
(paths starting with /config are taken relative to the config's folder) and, for posting, a Discord webhook from its
webhooks section (run_end, else the first one). Nothing is changed in Kometa, Plex or your assets.

    python3 kometa-missing-assets.py --config /path/to/config.yml --print     # print the full list
    python3 kometa-missing-assets.py --config /path/to/config.yml --post      # post it to Discord (list attached)
    python3 kometa-missing-assets.py --config /path/to/config.yml --wait --post   # wait for today's Kometa run first
    python3 kometa-missing-assets.py --config /path/to/config.yml --new       # newly added items (run it daily)
Options: --plex-url URL (if config.yml's url only works inside Docker), --webhook URL, --assets DIR (repeat; instead
of asset_directory), --state FILE (for --new; default next to this script).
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

# ------------------------------------------------------------------ Plex vs assets
def conf_value(section, key):
    txt = open(A.config, errors="replace").read()
    sec = re.search(rf"^{section}:.*?(?=^\S)", txt, re.S | re.M)
    m = re.search(rf"^\s+{key}:\s*(\S+)", sec.group(0) if sec else "", re.M)
    return (m.group(1) if m else "").strip("'\"")

def plex(path):
    url, tok = A.plex_url or conf_value("plex", "url"), conf_value("plex", "token")
    r = urllib.request.Request(url.rstrip("/") + path, headers={"X-Plex-Token": tok, "Accept": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=120).read())["MediaContainer"]

def libraries():
    txt = open(A.config, errors="replace").read()
    sec = re.search(r"^libraries:.*?(?=^\S)", txt, re.S | re.M)
    return re.findall(r"^  ([^\s#][^:#]*):\s*(?:#.*)?$", sec.group(0) if sec else "", re.M)

def asset_dirs():
    if A.assets: return A.assets
    txt = open(A.config, errors="replace").read()
    m = re.search(r"^\s+asset_directory:\s*(.*?)\n(?=\s+\w+:|\S)", txt, re.S | re.M)
    vals = re.findall(r"-\s*(.+?)\s*$", m.group(1), re.M) if m else []
    if m and not vals and m.group(1).strip(): vals = [m.group(1).strip()]
    base = os.path.dirname(os.path.abspath(A.config))
    out = [os.path.join(base, v.strip("'\"")[len("/config/"):]) if v.strip("'\"").startswith("/config/") else v.strip("'\"") for v in vals]
    return out or [os.path.join(base, "assets")]

def asset_names():
    names = set()
    for folder in asset_dirs():
        if not os.path.isdir(folder): log(f"asset folder not found: {folder}"); continue
        for root, _, fs in os.walk(folder):
            for f in fs:
                base, ext = os.path.splitext(f)
                if ext.lower() not in (".jpg", ".jpeg", ".png", ".webp"): continue
                names.add(base)                               # flat layout (asset_folders: false): Title (Year)_S01E01.jpg
                if root != folder:                            # asset_folders: true: Title (Year)/poster.jpg, Season01.jpg, S01E01.jpg
                    item = os.path.basename(root)
                    if base == "poster": names.add(item)
                    elif re.fullmatch(r"Season\d+|S\d+E\d+", base): names.add(f"{item}_{base}")
    eps, seasons = {}, {}
    for n in names:
        m = EP.match(n)
        if m: eps.setdefault(m.group(1), set()).add((int(m.group(2)), int(m.group(3))))
        m = SEASON.match(n)
        if m: seasons.setdefault(m.group(1), set()).add(int(m.group(2)))
    return names, eps, seasons

def scan():
    names, eps, seasons = asset_names()
    res = {}
    sections = {s["title"]: s for s in plex("/library/sections")["Directory"]}
    for lib in libraries():
        s = sections.get(lib)
        if not s: continue
        r = res[lib] = {"posters": [], "seasons": [], "cards": []}
        for it in plex(f"/library/sections/{s['key']}/all?includeGuids=1").get("Metadata", []):
            if s["type"] == "movie":
                try: folder = os.path.basename(os.path.dirname(it["Media"][0]["Part"][0]["file"]))
                except (KeyError, IndexError): continue
                if folder not in names: r["posters"].append(poster_entry(folder, it, "movie"))
                continue
            md = plex(f"/library/metadata/{it['ratingKey']}")["Metadata"][0]
            if not md.get("Location"): continue
            folder = os.path.basename(md["Location"][0]["path"])
            if folder not in names: r["posters"].append(poster_entry(folder, md, "show"))
            ch = [c for c in plex(f"/library/metadata/{it['ratingKey']}/children").get("Metadata", []) if c.get("type") == "season"]
            have = seasons.get(folder, set())
            miss = sorted(c.get("index", 0) for c in ch if c.get("index", 0) not in have)
            if miss: r["seasons"].append((folder, miss, len(ch), bool(have)))
            if folder in eps:
                leaves = plex(f"/library/metadata/{it['ratingKey']}/allLeaves").get("Metadata", [])
                miss = {}
                for e in leaves:
                    key = (e.get("parentIndex", 0), e.get("index", 0))
                    if key not in eps[folder]: miss.setdefault(key[0], []).append(key[1])
                if miss: r["cards"].append((folder, sum(len(v) for v in miss.values()), len(leaves), miss))
        for k in r: r[k].sort(key=lambda x: (x["folder"] if isinstance(x, dict) else x[0]).lower())
    for lib, r in res.items():                               # where poster artwork can be found
        for p in r["posters"]: tmdb_check(p); p["sources"] = artwork_sources(p)
    return res

def poster_entry(folder, md, kind):
    tmdb = next((g["id"][7:] for g in md.get("Guid", []) if g.get("id", "").startswith("tmdb://")), None)
    return {"folder": folder, "title": md.get("title", ""), "year": md.get("year"), "tmdb": tmdb, "kind": kind}

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
def fetch(url):
    """(status, html, final url after redirects); status None = unreachable."""
    time.sleep(1.5)                                          # go easy on both sites
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30)
        return r.status, r.read().decode(errors="replace"), r.geturl()
    except urllib.error.HTTPError as e: return e.code, "", url
    except Exception: return None, "", url

# MediUX is moving from mediux.pro to mediux.io . The self-test tries these in order and uses the
# first that shows artwork for the test title: mediux.io as soon as it's live, mediux.pro until then (redirects are
# followed). The address used is remembered in mediux-address.txt; the report says so once when it changes.
# MEDIUX_URL (env) is tried before all. Once mediux.pro is gone for good, it can be removed from the list.
MEDIUX_ADDRESSES = [a for a in dict.fromkeys([os.environ.get("MEDIUX_URL"), "https://mediux.io", "https://mediux.pro"]) if a]
MEDIUX_SEEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kometa-missing-assets-mediux.txt")
MEDIUX = {"base": None, "tried": []}
def mediux_page(base, p):
    return fetch(f"{base.rstrip('/')}/{'movies' if p['kind'] == 'movie' else 'shows'}/{p['tmdb']}")
def has_mediux_poster(html): return '\\"fileType\\":\\"poster\\"' in html or '"fileType":"poster"' in html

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

# ---- are the two sites' pages still readable? Checked once per run with a title that has artwork on both
CANARY = {"title": "Barry Lyndon", "year": 1975, "tmdb": "3175", "kind": "movie", "folder": "Barry Lyndon (1975)"}
SITE_OK = {}
def site_ok(site):
    if not SITE_OK:
        SITE_OK["ThePosterDB"] = any(u for _, u in _tpdb(CANARY))
        for base in MEDIUX_ADDRESSES:                         # the first MediUX address that works
            code, html, final = mediux_page(base, CANARY)
            MEDIUX["tried"].append(f"{base} ({code or 'unreachable'})")
            if code == 200 and has_mediux_poster(html):
                m = re.match(r"https?://[^/]+", final); MEDIUX["base"] = m.group(0) if m else base; break
        SITE_OK["MediUX"] = bool(MEDIUX["base"])
        try: MEDIUX["last"] = open(MEDIUX_SEEN).read().strip()
        except OSError: MEDIUX["last"] = None
        if MEDIUX["base"]:
            log(f"self-test: MediUX at {MEDIUX['base']}" + (f" (was {MEDIUX['last']})" if MEDIUX["last"] and MEDIUX["last"] != MEDIUX["base"] else ""))
            try: open(MEDIUX_SEEN, "w").write(MEDIUX["base"] + "\n")
            except OSError: pass
        for k, v in SITE_OK.items():
            if not v: log(f"self-test: {k} didn't show artwork for {CANARY['folder']}; its results count as 'couldn't check'")
    return SITE_OK[site]

def site_warning():
    out = []
    bad = [k for k, v in SITE_OK.items() if not v]
    if bad: out.append(f"⚠️ Self-test failed for {' and '.join(bad)} (a known title showed no artwork): its results are listed as \"couldn't check\". The site may be down or have changed its pages."
                       + (f" MediUX addresses tried: {', '.join(MEDIUX['tried'])}." if "MediUX" in bad else ""))
    if MEDIUX["base"] and MEDIUX.get("last") and MEDIUX["last"] != MEDIUX["base"]:
        out.append(f"ℹ️ MediUX links now use {MEDIUX['base']} (before: {MEDIUX['last']}).")
    live_unread = [t.split(" ")[0] for t in MEDIUX["tried"] if t.endswith("(200)") and not t.startswith(MEDIUX["base"] or "-")]
    if live_unread:
        out.append(f"⚠️ {', '.join(live_unread)} is up, but the artwork check doesn't recognise its pages (layout changed?): "
                   f"using {MEDIUX['base'] or 'nothing'} instead. has_mediux_poster() in the script needs updating.")
    return " ".join(out)

def artwork_sources(p):
    """[(site, url)] where poster artwork for this item exists; None as url = couldn't check that site."""
    site_ok("MediUX")                                         # runs the self-test once (picks the MediUX address)
    found = _tpdb(p) + _mediux(p)
    for site in ("ThePosterDB", "MediUX"):
        if not site_ok(site) and not any(s == site and u for s, u in found):
            found = [(s, u) for s, u in found if s != site] + [(site, None)]
    return found

def _tpdb(p):
    found = []
    titles = [p["title"]] + ([p["tmdb_title"]] if p.get("tmdb_title") and not p.get("mismatch") and norm(p["tmdb_title"]) != norm(p["title"]) else [])
    for t in titles:
        code, html, _ = fetch(f"https://theposterdb.com/search?term={urllib.parse.quote_plus(t)}&section={'movies' if p['kind'] == 'movie' else 'shows'}")
        if code != 200: found.append(("ThePosterDB", None)); break
        hit = next((pid for pid, title, year in re.findall(r'href="https://theposterdb\.com/posters/(\d+)">\s*<strong>([^<]+)</strong>\s*\((\d{4})\)', html)
                    if norm(title) == norm(t) and (not p["year"] or abs(int(year) - p["year"]) <= 1)), None)
        if hit: found.append(("ThePosterDB", f"https://theposterdb.com/posters/{hit}")); break
    return found

def _mediux(p):
    if not p["tmdb"] or not MEDIUX["base"]: return []          # no working address: the self-test marks it "couldn't check"
    code, html, final = mediux_page(MEDIUX["base"], p)
    if code == 200 and has_mediux_poster(html): return [("MediUX", final)]
    return [] if code in (200, 404, 500) else [("MediUX", None)]

def report(res):
    lines = [f"Kometa missing assets, {TODAY} (posters, season posters, and title cards for shows that have some)",
             "File names = the item's folder name in the library, e.g. 'Title (Year).jpg', 'Title (Year)_Season01.jpg', 'Title (Year)_S01E05.jpg'", ""]
    summary = ["🖼️ **Missing assets after today's Kometa run** (backgrounds not counted)"]
    for lib, r in res.items():
        cards = sum(c[1] for c in r["cards"])
        part = [f"{len(r['posters'])} posters ({sum(1 for p in r['posters'] if not p['sources'])} with no artwork on ThePosterDB or MediUX)"]
        nm = sum(1 for p in r["posters"] if p.get("mismatch"))
        if nm: part.append(f"⚠️ {nm} possible Plex mismatch{'es' if nm != 1 else ''}")
        if lib != "Movies": part += [f"{sum(len(s[1]) for s in r['seasons'])} season posters in {len(r['seasons'])} shows", f"{cards} title cards in {len(r['cards'])} shows"]
        summary.append(f"• **{lib}**: " + ", ".join(part))
        lines.append(f"===== {lib}")
        avail = [p for p in r["posters"] if any(u for _, u in p["sources"])]
        none = [p for p in r["posters"] if not p["sources"]]
        unsure = [p for p in r["posters"] if p["sources"] and not any(u for _, u in p["sources"])]
        lines += [f"-- Posters ({len(r['posters'])})", f"   no artwork on ThePosterDB or MediUX ({len(none)}):"]
        lines += [f"     {p['folder']}" for p in none]
        lines += [f"   artwork available ({len(avail)}):"]
        lines += [f"     {p['folder']}: " + "  ".join(f"{site} {u}" for site, u in p["sources"] if u) for p in avail]
        if unsure: lines += [f"   couldn't check ({len(unsure)}):"] + [f"     {p['folder']}" for p in unsure]
        mism = [p for p in r["posters"] if p.get("mismatch")]
        if mism: lines += [f"   Plex match differs from the folder name ({len(mism)}; fix the match in Plex, links above may be for the wrong item):"] + \
                         [f"     {p['folder']}: {p['mismatch']}" for p in mism]
        lines.append("")
        if lib != "Movies":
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
    if site_warning(): summary.append(site_warning()); lines.insert(2, site_warning())
    summary.append("Full list attached.")
    return "\n".join(summary), "\n".join(lines) + "\n"

# ------------------------------------------------------------------ posting
def webhook():
    if A.webhook: return A.webhook
    url = conf_value("webhooks", "run_end")
    if not url.startswith("https://discord.com/api/webhooks/"):
        txt = open(A.config, errors="replace").read()
        sec = re.search(r"^webhooks:.*?(?=^\S)", txt, re.S | re.M)
        m = re.search(r"https://discord(?:app)?\.com/api/webhooks/[^\s'\"]+", sec.group(0) if sec else "")
        url = m.group(0) if m else ""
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
WATCH_DAYS = 60

def post_text(content, filename):
    """Short message as is; longer ones as a summary + attached file."""
    if len(content) <= 1990:
        urllib.request.urlopen(urllib.request.Request(webhook(), method="POST",
            headers={"Content-Type": "application/json", "User-Agent": "kometa-missing-assets"},
            data=json.dumps({"username": "Kometa missing assets", "content": content}).encode()), timeout=60)
    else: post(content.split("\n", 1)[0] + "\nFull list attached.", filename, content + "\n")

def new_items():
    """Items added since the last check with no poster asset; plus re-check of earlier ones that had no artwork anywhere.
    Posts what's new; quiet when there's nothing to say."""
    now = int(time.time())
    st = json.load(open(STATE)) if os.path.exists(STATE) else {"since": now - 86400, "waiting": {}}
    names, _, _ = asset_names()
    sections = {s["title"]: s for s in plex("/library/sections")["Directory"]}
    added = []
    for lib in libraries():
        s = sections.get(lib)
        if not s: continue
        for it in plex(f"/library/sections/{s['key']}/all?includeGuids=1").get("Metadata", []):
            if it.get("addedAt", 0) <= st["since"] or it["ratingKey"] in st["waiting"]: continue
            if s["type"] == "movie":
                try: folder = os.path.basename(os.path.dirname(it["Media"][0]["Part"][0]["file"]))
                except (KeyError, IndexError): continue
                md, kind = it, "movie"
            else:
                md, kind = plex(f"/library/metadata/{it['ratingKey']}")["Metadata"][0], "show"
                if not md.get("Location"): continue
                folder = os.path.basename(md["Location"][0]["path"])
            if folder in names: continue
            e = poster_entry(folder, md, kind); e["lib"] = lib; e["key"] = it["ratingKey"]
            tmdb_check(e); e["sources"] = artwork_sources(e); added.append(e)
    now_found, dropped = [], 0
    for key, w in list(st["waiting"].items()):
        if w["folder"] in names: st["waiting"].pop(key); continue           # an asset was added meanwhile
        if now - w["first_seen"] > WATCH_DAYS * 86400: st["waiting"].pop(key); dropped += 1; continue
        w["sources"] = artwork_sources(w)
        if any(u for _, u in w["sources"]): now_found.append(w); st["waiting"].pop(key)
    for e in added:
        if not e["sources"]:
            st["waiting"][e["key"]] = {k: e[k] for k in ("folder", "title", "year", "tmdb", "kind", "lib")} | {"first_seen": now}
    st["since"] = now
    def links(e): return " · ".join(f"[{site}](<{u}>)" for site, u in e["sources"] if u)
    msg = []
    if added:
        avail = [e for e in added if any(u for _, u in e["sources"])]
        none = [e for e in added if not e["sources"]]
        unsure = [e for e in added if e["sources"] and not any(u for _, u in e["sources"])]
        msg.append(f"🆕 **{len(added)} newly added item{'s' if len(added) != 1 else ''} without a poster asset**")
        msg += [f"• {e['lib']}: `{e['folder']}` — {links(e)}" for e in avail]
        msg += [f"• {e['lib']}: `{e['folder']}` — no artwork on ThePosterDB or MediUX yet (re-checked daily)" for e in none]
        msg += [f"• {e['lib']}: `{e['folder']}` — couldn't check ThePosterDB/MediUX" for e in unsure]
        msg += [f"  ⚠️ `{e['folder']}`: {e['mismatch']}; fix the match in Plex" for e in added if e.get("mismatch")]
    if now_found:
        msg.append(f"✅ **Artwork now available** for {len(now_found)} earlier item{'s' if len(now_found) != 1 else ''}")
        msg += [f"• {e['lib']}: `{e['folder']}` — {links(e)}" for e in now_found]
    if msg and site_warning(): msg.append(site_warning())
    if msg: post_text("\n".join(msg), f"kometa-new-items-{TODAY}.txt"); log("posted:", msg[0])
    else: log("nothing new")
    if dropped: log(f"stopped watching {dropped} item(s) after {WATCH_DAYS} days")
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
    ap.add_argument("--assets", action="append", help="asset folder (repeat); default: asset_directory from config.yml")
    ap.add_argument("--state", help="state file for --new (default: next to this script)")
    ap.add_argument("--mediux-url", help="MediUX address to try first (default: https://mediux.io, then https://mediux.pro)")
    A = ap.parse_args()
    A.config = os.path.abspath(os.path.expanduser(A.config))
    if A.mediux_url: MEDIUX_ADDRESSES.insert(0, A.mediux_url.rstrip("/"))
    STATE = A.state or os.path.join(os.path.dirname(os.path.realpath(__file__)), "kometa-missing-assets-state.json")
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
