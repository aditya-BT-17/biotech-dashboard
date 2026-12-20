"""Fetch fresh data for the biotech morning dashboard and write data.json.

Runs daily in GitHub Actions. Uses only the Python standard library and free,
key-less sources: bioRxiv API, PubMed E-utilities and public RSS feeds.
"""
import json, re, html, datetime as dt, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

UA = {"User-Agent": "biotech-morning-dashboard/1.0 (GitHub Actions)"}
TODAY = dt.date.today()

def get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def clean(s, n=None):
    s = re.sub(r"<[^>]+>", " ", html.unescape(s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return (s[: n - 1] + "…") if n and len(s) > n else s

# ---------- bioRxiv ----------
CATS = ["bioinformatics", "biophysics", "systems biology", "synthetic biology"]

def biorxiv(cat, days=4, limit=10):
    frm = (TODAY - dt.timedelta(days=days)).isoformat()
    url = f"https://api.biorxiv.org/details/biorxiv/{frm}/{TODAY.isoformat()}/0?category={urllib.parse.quote(cat)}"
    data = json.loads(get(url))
    seen, out = set(), []
    for x in sorted(data.get("collection", []), key=lambda x: x.get("date", ""), reverse=True):
        doi = x.get("doi")
        if not doi or doi in seen:
            continue
        seen.add(doi)
        au = [a.strip() for a in (x.get("authors") or "").split(";") if a.strip()]
        people = [{"name": x.get("author_corresponding", ""), "role": "Corresponding author",
                   "aff": x.get("author_corresponding_institution", ""), "email": ""}] if x.get("author_corresponding") else []
        out.append([doi, clean(x.get("title")), au[0] + " et al." if len(au) > 2 else ", ".join(au), x.get("date", ""),
                    f"https://doi.org/{doi}", people])
        if len(out) >= limit:
            break
    return out

# ---------- PubMed ----------
PUBMED_Q = '("computational biology"[MeSH Terms] OR bioinformatics[Title/Abstract] OR biophysics[Title/Abstract] OR "protein language model"[Title/Abstract] OR "protein design"[Title/Abstract])'

def pubmed(limit=8, term=None, reldate=3):
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    q = urllib.parse.urlencode({"db": "pubmed", "term": term or PUBMED_Q, "retmode": "json", "retmax": limit,
                                "sort": "pub_date", "datetype": "edat", "reldate": reldate})
    ids = json.loads(get(base + "esearch.fcgi?" + q))["esearchresult"]["idlist"]
    if not ids:
        return []
    s = json.loads(get(base + "esummary.fcgi?" + urllib.parse.urlencode({"db": "pubmed", "id": ",".join(ids), "retmode": "json"})))["result"]
    out = []
    for i in ids:
        r = s.get(i, {})
        doi = next((a["value"] for a in r.get("articleids", []) if a.get("idtype") == "doi"), "")
        out.append({"t": clean(r.get("title")), "j": r.get("source", ""), "d": r.get("pubdate", ""),
                    "u": f"https://doi.org/{doi}" if doi else f"https://pubmed.ncbi.nlm.nih.gov/{i}/"})
    return out

# ---------- RSS ----------
def rss(url):
    root = ET.fromstring(get(url))
    items = []
    for it in root.iter():
        tag = it.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        f = {c.tag.split("}")[-1]: c for c in it}
        link = f.get("link")
        href = (link.get("href") or link.text) if link is not None else ""
        pick = lambda *ks: next((f[k] for k in ks if f.get(k) is not None), None)  # Elements are falsy, so no "or"
        date = pick("pubDate", "published", "updated", "date")
        d = None
        if date is not None and date.text:
            try:
                d = parsedate_to_datetime(date.text).date()
            except Exception:
                try:
                    d = dt.date.fromisoformat(date.text[:10])
                except Exception:
                    d = None
        desc = pick("description", "summary")
        cr = pick("creator", "author")
        auth = clean(cr.text if cr is not None and cr.text else (cr.findtext("{http://www.w3.org/2005/Atom}name") if cr is not None else ""))
        src = f.get("source")
        items.append({"t": clean(f["title"].text if "title" in f else ""), "s": clean(desc.text if desc is not None else "", 220),
                      "u": (href or "").strip(), "date": d, "auth": auth or "",
                      "srcname": clean(src.text) if src is not None and src.text else ""})
    return items

def gnews(q):
    """Google News RSS search (free, no key)."""
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": q, "hl": "en-US", "gl": "US", "ceid": "US:en"})

# Specialist biotech / science outlets: keep items that mention a relevant keyword.
NEWS_FEEDS = {
    "Fierce Biotech": "https://www.fiercebiotech.com/rss/xml",
    "GEN": "https://www.genengnews.com/feed/",
    "Endpoints": "https://endpts.com/feed/",
    "STAT": "https://www.statnews.com/feed/",
    "BioPharma Dive": "https://www.biopharmadive.com/feeds/news/",
    "Labiotech": "https://www.labiotech.eu/feed/",
    "Nature Biotechnology": "https://www.nature.com/nbt.rss",
    "ScienceDaily": "https://www.sciencedaily.com/rss/computers_math/computational_biology.xml",
    "Phys.org": "https://phys.org/rss-feed/biology-news/biotechnology/",
    "Quanta": "https://www.quantamagazine.org/biology/feed/",
}
# General outlets and news searches: must also mention biology.
GENERAL_FEEDS = {
    "TechCrunch": "https://techcrunch.com/category/biotech-health/feed/",
    "Google News: comp bio": gnews('"computational biology" OR bioinformatics when:7d'),
    "Google News: AI bio startups": gnews('("AI drug discovery" OR "protein design" OR "genomics startup" OR "techbio") when:7d'),
    "Google News: GenomeWeb": gnews("site:genomeweb.com when:7d"),
}
NEWS_KEYS = re.compile(r"\b(AI|machine learning|protein|genom|bioinformatic|computational|startup|seed|series [a-d]|raises|funding|launch|antibod|CRISPR|sequenc|single-cell|structure|model)", re.I)
BIO_KEYS = re.compile(r"(bio|protein|genom|gene\b|genes|cell|drug|therap|antibod|DNA|RNA|CRISPR|molecul|enzyme|microb|sequenc|pharma)", re.I)
SOURCES = {}

JOB_FEEDS = {"Biotecnika": "https://www.biotecnika.org/feed/"}
JOB_KEYS = re.compile(r"(intern|fellowship|summer research|training programme|training program|SRFP|workshop)", re.I)

def news(limit=30, max_age=10, per_source=6):
    out = []
    feeds = [(k, v, False) for k, v in NEWS_FEEDS.items()] + [(k, v, True) for k, v in GENERAL_FEEDS.items()]
    for src, url, strict in feeds:
        n = 0
        try:
            for x in rss(url):
                if x["date"] and (TODAY - x["date"]).days > max_age:
                    continue
                text = x["t"] + " " + x["s"]
                if not x["u"].startswith("https://") or not NEWS_KEYS.search(text):
                    continue
                if strict and not BIO_KEYS.search(text):
                    continue
                name = src
                if src.startswith("Google News"):
                    if " - " in x["t"]:
                        x["t"], tail = x["t"].rsplit(" - ", 1)
                        name = x["srcname"] or tail
                    x["s"] = ""  # Google News descriptions are just link lists
                out.append({**x, "src": name})
                n += 1
            SOURCES[src] = n
        except Exception as e:
            SOURCES[src] = "failed"
            print("news feed failed:", src, e)
    out.sort(key=lambda x: x["date"] or dt.date.min, reverse=True)
    seen, res, per = set(), [], {}
    for x in out:
        k = re.sub(r"[^a-z0-9]", "", x["t"].lower())[:50]
        if k in seen or per.get(x["src"], 0) >= per_source:
            continue
        seen.add(k)
        per[x["src"]] = per.get(x["src"], 0) + 1
        res.append({"t": x["t"], "s": x["s"], "d": x["date"].isoformat() if x["date"] else "", "u": x["u"], "src": x["src"]})
    return res[:limit]

def arxiv(limit=12):
    """Newest arXiv quantitative-biology papers (genomics, biomolecules, quantitative methods, networks)."""
    items = rss("https://rss.arxiv.org/rss/q-bio.GN+q-bio.BM+q-bio.QM+q-bio.MN")
    out = []
    for x in items[:limit]:
        au = [a.strip() for a in re.split(r",| and ", x["auth"]) if a.strip()]
        out.append(["", x["t"], au[0] + " et al." if len(au) > 2 else ", ".join(au), x["date"].isoformat() if x["date"] else "",
                    x["u"], []])
    SOURCES["arXiv q-bio"] = len(out)
    return out

def jobs(limit=10, max_age=45):
    out = []
    for src, url in JOB_FEEDS.items():
        try:
            for x in rss(url):
                if x["date"] and (TODAY - x["date"]).days > max_age:
                    continue
                if JOB_KEYS.search(x["t"]) and x["u"].startswith("https://"):
                    out.append({"n": x["t"], "w": x["s"], "d": x["date"].isoformat() if x["date"] else "", "u": x["u"], "src": src})
        except Exception as e:
            print("job feed failed:", src, e)
    return out[:limit]

# ---------- India ----------
INDIA_PUBMED_Q = ('India[Affiliation] AND (bioinformatics[Title/Abstract] OR "computational biology"[Title/Abstract] '
                  'OR genomics[Title/Abstract] OR "single-cell"[Title/Abstract] OR biophysics[Title/Abstract])')
INDIA_NEWS_Q = ('(biotech OR biotechnology OR bioinformatics OR genomics OR "computational biology" OR BIRAC '
                'OR "Department of Biotechnology" OR BioE3 OR GenomeIndia) India when:10d')

def india_news(limit=12):
    urls = ["https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": q, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
            for q in (INDIA_NEWS_Q, "site:biospectrumindia.com when:7d")]
    items = []
    for url in urls:
        try:
            items += rss(url)
        except Exception as e:
            print("india feed failed:", url[:80], e)
    out, seen = [], set()
    for x in items:
        t = x["t"]
        src = ""
        if " - " in t:  # Google News titles end with " - Source"
            t, src = t.rsplit(" - ", 1)
        k = t.lower()[:60]
        if not x["u"].startswith("https://") or k in seen:
            continue
        seen.add(k)
        out.append({"t": t.strip(), "s": "", "d": x["date"].isoformat() if x["date"] else "", "u": x["u"], "src": src.strip()})
    out.sort(key=lambda x: x["d"], reverse=True)
    return out[:limit]

def india_papers():
    return pubmed(limit=8, term=INDIA_PUBMED_Q, reldate=14)

def main():
    try:
        old = json.load(open("data.json"))
    except Exception:
        old = {}
    data = {"updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "papers": {}}
    for c in CATS:
        try:
            data["papers"][c] = biorxiv(c)
        except Exception as e:
            print("bioRxiv failed:", c, e)
            data["papers"][c] = old.get("papers", {}).get(c, [])
    try:
        data["papers"]["arxiv"] = arxiv() or old.get("papers", {}).get("arxiv", [])
    except Exception as e:
        print("arXiv failed:", e)
        data["papers"]["arxiv"] = old.get("papers", {}).get("arxiv", [])
    for key, fn in (("pubmed", pubmed), ("news", news), ("jobs", jobs),
                    ("india_news", india_news), ("india_papers", india_papers)):
        try:
            data[key] = fn() or old.get(key, [])
        except Exception as e:
            print(key, "failed:", e)
            data[key] = old.get(key, [])
    data["sources"] = SOURCES
    json.dump(data, open("data.json", "w"), ensure_ascii=False, indent=1)
    print("papers:", {k: len(v) for k, v in data["papers"].items()}, "pubmed:", len(data["pubmed"]),
          "news:", len(data["news"]), "jobs:", len(data["jobs"]),
          "india_news:", len(data["india_news"]), "india_papers:", len(data["india_papers"]))

if __name__ == "__main__":
    main()
