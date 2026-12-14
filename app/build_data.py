"""
BluHunter data builder.

Builds app/data/spells.json from:
  * Windower's res/spells.lua  -> authoritative list of blue magic spells (id, name, level, points)
  * BG-Wiki (MediaWiki API)    -> where each spell is learned (monster, level, zone, spawn notes, map)
  * BG-Wiki Skill_Caps/Blue_Mage -> blue magic skill cap per level (used for the learn requirement)

Learning rule (BG-Wiki, "Blue Magic Skill"): a spell can be learned once your blue magic skill
(natural + merits + gear) is at least  skill_cap(spell_level) - 31.

Run:  python build_data.py
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

if getattr(sys, "frozen", False):          # packaged as BluHunter.exe
    HERE = os.path.dirname(os.path.abspath(sys.executable))
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
WINDOWER_RES = os.path.normpath(os.path.join(HERE, "..", "..", "..", "res", "spells.lua"))
OUT = os.path.join(HERE, "data", "spells.json")
API = "https://www.bg-wiki.com/api.php"
WIKI = "https://www.bg-wiki.com/ffxi/"
UA = "BluHunter/1.0 (Windower addon data builder)"
LEARN_WINDOW = 31


def api(params, retries=3):
    params = dict(params, format="json")
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            if attempt == retries - 1:
                raise
            print(f"  retry ({e})")
            time.sleep(2 * (attempt + 1))


LOG = None  # the app swaps in its own logger


def log(msg):
    if LOG:
        LOG(msg)
    else:
        print(msg, flush=True)


# --------------------------------------------------------------------------- res/spells.lua
def load_res_spells(path=WINDOWER_RES):
    spells = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if 'type="BlueMagic"' not in line:
                continue
            sid = int(re.search(r"\bid=(\d+)", line).group(1))
            name = re.search(r'\ben="([^"]*)"', line).group(1)
            lvl = re.search(r"levels=\{\[16\]=(\d+)\}", line)
            pts = re.search(r"blu_points=(\d+)", line)
            mp = re.search(r"mp_cost=(\d+)", line)
            spells.append({
                "id": sid,
                "name": name,
                "level": int(lvl.group(1)) if lvl else None,
                "points": int(pts.group(1)) if pts else None,
                "mp": int(mp.group(1)) if mp else None,
            })
    return spells


# --------------------------------------------------------------------------- wikitext helpers
LINK_RE = re.compile(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]")
TEMPLATE_SIMPLE_RE = re.compile(r"\{\{(?:color|Color)\|[^|}]*\|([^}]*)\}\}")


def clean(text):
    if not text:
        return ""
    text = text.replace("{{!}}", "|")
    # Row values are themselves link targets: "Page|Label" or ":Category:Quadav|Quadavs"
    if "|" in text and "[[" not in text and "{{" not in text:
        text = text.rsplit("|", 1)[1]
    text = TEMPLATE_SIMPLE_RE.sub(r"\1", text)
    text = LINK_RE.sub(r"\1", text)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)          # drop leftover simple templates
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("'''", "").replace("''", "")
    text = re.sub(r"^:?(Category:)?", "", text.strip())
    return re.sub(r"\s+", " ", text).strip()


def normalize_file(value):
    v = urllib.parse.unquote(value.strip().strip("[]"))
    v = re.sub(r"^(File|Image):", "", v, flags=re.I).split("|")[0].strip().replace("_", " ")
    return "" if v.lower().startswith("no map") else v


def template_params(block):
    """Parse '|key=value' params of a template body (values may span lines)."""
    params, key = {}, None
    for line in block.split("\n"):
        m = re.match(r"^\s*\|\s*([^=|]+?)\s*=(.*)$", line)
        if m:
            key = m.group(1).strip()
            params[key] = m.group(2).strip()
        elif key and not line.strip().startswith(("{{", "}}")):
            params[key] += " " + line.strip()
    return params


def find_template(text, name):
    """Return the body of the first {{name ...}} with balanced braces."""
    m = re.search(r"\{\{\s*" + re.escape(name) + r"\s*\n", text)
    if not m:
        return None
    i, depth = m.start(), 0
    while i < len(text):
        if text.startswith("{{", i):
            depth += 1
            i += 2
        elif text.startswith("}}", i):
            depth -= 1
            i += 2
            if depth == 0:
                return text[m.end():i - 2]
        else:
            i += 1
    return text[m.end():]


def parse_spell_page(text):
    info = {"family": "", "mtype": "", "desc": "", "trait": "", "learned_from": "", "sources": [], "notes": ""}
    bm = find_template(text, "Blue Magic")
    if bm:
        # only top-level params (nested templates are rare here)
        p = template_params(bm)
        info["family"] = clean(p.get("family", ""))
        info["mtype"] = clean(p.get("mtype", ""))
        info["desc"] = clean(p.get("desc", ""))
        info["trait"] = clean(p.get("trait", ""))
        info["wiki_level"] = clean(p.get("level", ""))

    table = find_template(text, "Learning Blue Magic Table")
    if table:
        head = table.split("{{Learning Blue Magic Row")[0]
        hp = template_params(head)
        info["learned_from"] = clean(hp.get("Learned From", ""))
        for chunk in table.split("{{Learning Blue Magic Row")[1:]:
            body = chunk.rsplit("}}", 1)[0] if chunk.strip().endswith("}}") else chunk
            rp = template_params(body)
            src = {
                "monster": clean(rp.get("Monster", "")),
                "level": clean(rp.get("Level", "")),
                "zone": clean(rp.get("Zone", "")),
                "spawn": clean(rp.get("SpawnCondition", "")),
                "map": normalize_file(rp.get("Map", "")),
            }
            # Rows that link a whole family (":Category:Quadav|Quadavs", ":Elemental") rather than one mob
            raw = rp.get("Monster", "").replace("{{!}}", "|").strip()
            fam = re.match(r"^\[?\[?:(?:Category:)?([^|\]{}]+)", raw)
            if fam:
                src["family_key"] = fam.group(1).strip()
            if src["monster"] or src["zone"]:
                info["sources"].append(src)

    # Obtainment notes when the spell isn't learned from a normal monster table
    sec = re.search(r"==\s*(?:Spell Obtainment|Acquisition|Obtained From|How to Obtain)\s*==(.*?)(?:\n==[^=]|\Z)", text, re.S)
    if sec and not info["sources"]:
        info["notes"] = clean(re.sub(r"\{\{Learning Blue Magic Table.*", "", sec.group(1), flags=re.S))[:600]
    return info


# --------------------------------------------------------------------------- fetchers
def fetch_pages(titles):
    """Return {requested_title: wikitext} following redirects/normalisation."""
    out = {}
    for i in range(0, len(titles), 50):
        batch = titles[i:i + 50]
        d = api({"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
                 "redirects": 1, "titles": "|".join(batch)})
        q = d.get("query", {})
        alias = {t: t for t in batch}
        for n in q.get("normalized", []):
            for k, v in list(alias.items()):
                if v == n["from"]:
                    alias[k] = n["to"]
        for r in q.get("redirects", []):
            for k, v in list(alias.items()):
                if v == r["from"]:
                    alias[k] = r["to"]
        by_title = {}
        for page in q.get("pages", {}).values():
            if "revisions" in page:
                rev = page["revisions"][0]
                by_title[page["title"]] = rev.get("slots", {}).get("main", {}).get("*", rev.get("*", ""))
        for req, final in alias.items():
            if final in by_title:
                out[req] = (final, by_title[final])
        log(f"  pages {i + len(batch)}/{len(titles)}")
        time.sleep(0.5)
    return out


def fetch_image_urls(files):
    urls = {}
    files = sorted(set(f for f in files if f))
    for i in range(0, len(files), 50):
        batch = files[i:i + 50]
        d = api({"action": "query", "prop": "imageinfo", "iiprop": "url", "redirects": 1,
                 "titles": "|".join("File:" + f for f in batch)})
        q = d.get("query", {})
        norm = {n["from"]: n["to"] for n in q.get("normalized", [])}
        redir = {r["from"]: r["to"] for r in q.get("redirects", [])}
        found = {p["title"]: p["imageinfo"][0]["url"] for p in q.get("pages", {}).values() if p.get("imageinfo")}
        for f in batch:
            t = norm.get("File:" + f, "File:" + f)
            t = redir.get(t, t)
            if t in found:
                urls[f] = found[t]
        log(f"  maps {i + len(batch)}/{len(files)}")
        time.sleep(0.5)
    return urls


def fetch_skill_caps():
    d = api({"action": "parse", "page": "Skill_Caps/Blue_Mage", "prop": "wikitext"})
    text = d["parse"]["wikitext"]["*"]
    caps, level, want = {}, None, False
    for line in text.split("\n"):
        m = re.match(r"^!.*\|\s*(\d+)\s*$", line)
        if m:
            level, want = int(m.group(1)), True
            continue
        if want and line.startswith("|") and not line.startswith("|-"):
            num = re.search(r"(\d+)", line.replace("'", ""))
            if num and level:
                caps[level] = int(num.group(1))
            want = False
    return caps


# --------------------------------------------------------------------------- Lua index for the addon
LUA_OUT = os.path.join(HERE, "data", "mobs.lua")


def lua_str(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def norm_key(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def write_lua_index(spells, path=None):
    """mobs.lua: monster name -> spell ids, plus family-name patterns limited to a zone."""
    names, families = {}, {}
    for s in spells:
        for src in s["sources"]:
            if src.get("family_key"):
                key = (src["family_key"].lower(), norm_key(src["zone"]))
                families.setdefault(key, set()).add(s["id"])
            elif src["monster"]:
                names.setdefault(src["monster"].lower(), set()).add(s["id"])
                # A row naming the whole family ("Fomor", "Troll") covers every member in that zone
                # ("Fomor Dark Knight", "Troll Gemologist"), so also index it as a family pattern.
                if src["monster"].lower() == (s.get("family") or "").lower() and src["zone"]:
                    key = (src["monster"].lower(), norm_key(src["zone"]))
                    families.setdefault(key, set()).add(s["id"])
    out = ["-- Generated by build_data.py - do not edit", "return {", " spells = {"]
    for s in spells:
        out.append(f"  [{s['id']}] = {{name={lua_str(s['name'])}, level={s['level'] or 0}, "
                   f"req={s['req_skill'] if s.get('req_skill') is not None else 0}}},")
    out += [" },", " names = {"]
    for n in sorted(names):
        out.append(f"  [{lua_str(n)}] = {{{', '.join(map(str, sorted(names[n])))}}},")
    out += [" },", " families = {"]
    for (fam, zone) in sorted(families):
        ids = ", ".join(map(str, sorted(families[(fam, zone)])))
        out.append(f"  {{key={lua_str(fam)}, zone={lua_str(zone)}, spells={{{ids}}}}},")
    out += [" },", "}"]
    path = path or LUA_OUT
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    log(f"Wrote {path}  ({len(names)} monster names, {len(families)} family/zone patterns)")


# --------------------------------------------------------------------------- main
def build(res_path=None, out_json=None, out_lua=None):
    res_path, out_json, out_lua = res_path or WINDOWER_RES, out_json or OUT, out_lua or LUA_OUT
    log(f"Reading {res_path}")
    if not os.path.exists(res_path):
        raise FileNotFoundError(f"Windower's res/spells.lua not found at {res_path}")
    spells = load_res_spells(res_path)
    log(f"  {len(spells)} blue magic spells")

    log("Fetching blue magic skill caps")
    caps = fetch_skill_caps()
    if caps.get(58) != 193:
        log(f"  WARNING: unexpected cap at 58: {caps.get(58)} (expected 193)")

    log("Fetching spell pages")
    pages = fetch_pages([s["name"] for s in spells])

    maps = []
    for s in spells:
        title, text = pages.get(s["name"], (s["name"], ""))
        s["wiki"] = WIKI + urllib.parse.quote(title.replace(" ", "_"))
        s.update(parse_spell_page(text) if text else {"sources": [], "notes": "No BG-Wiki page found."})
        lvl = s["level"] or 1
        s["req_skill"] = max(0, caps.get(lvl, 0) - LEARN_WINDOW) if caps.get(lvl) else None
        maps += [src["map"] for src in s["sources"]]

    log("Resolving map image URLs")
    urls = fetch_image_urls(maps)
    for s in spells:
        for src in s["sources"]:
            src["map_url"] = urls.get(src["map"], "")

    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump({"built": time.strftime("%Y-%m-%d %H:%M"), "learn_window": LEARN_WINDOW,
                   "skill_caps": caps, "spells": sorted(spells, key=lambda s: (s["level"] or 0, s["name"]))},
                  f, indent=1, ensure_ascii=False)
    no_src = [s["name"] for s in spells if not s["sources"]]
    log(f"Wrote {out_json}")
    try:
        write_lua_index(spells, out_lua)
    except OSError as e:
        log(f"  Couldn't write the addon's monster list ({e}). Run BluHunter as administrator to update it.")
    log(f"  {len(spells) - len(no_src)} spells with monster sources, {len(no_src)} without")
    return out_json


if __name__ == "__main__":
    try:
        build()
    except Exception as e:  # noqa: BLE001
        print("Build failed:", e, file=sys.stderr)
        sys.exit(1)
