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
        items.append({"t": clean(f["title"].text if "title" in f else ""), "s": clean(desc.text if desc is not None else "", 220),
                      "u": (href or "").strip(), "date": d})
    return items

NEWS_FEEDS = {
    "Fierce Biotech": "https://www.fiercebiotech.com/rss/xml",
    "GEN": "https://www.genengnews.com/feed/",
    "Endpoints": "https://endpts.com/feed/",
    "TechCrunch Biotech": "https://techcrunch.com/category/biotech-health/feed/",
}
NEWS_KEYS = re.compile(r"\b(AI|machine learning|protein|genom|bioinformatic|computational|startup|seed|series [a-d]|raises|funding|launch|antibod|CRISPR|sequenc|single-cell|structure)", re.I)

JOB_FEEDS = {"Biotecnika": "https://www.biotecnika.org/feed/"}
JOB_KEYS = re.compile(r"(intern|fellowship|summer research|training programme|training program|SRFP|workshop)", re.I)

def news(limit=10, max_age=10):
    out = []
    for src, url in NEWS_FEEDS.items():
        try:
            for x in rss(url):
                if x["date"] and (TODAY - x["date"]).days > max_age:
                    continue
                if NEWS_KEYS.search(x["t"] + " " + x["s"]) and x["u"].startswith("https://"):
                    out.append({**x, "src": src})
        except Exception as e:
            print("news feed failed:", src, e)
    out.sort(key=lambda x: x["date"] or dt.date.min, reverse=True)
    seen, res = set(), []
    for x in out:
        k = x["t"].lower()[:60]
        if k in seen:
            continue
        seen.add(k)
        res.append({"t": x["t"], "s": x["s"], "d": x["date"].isoformat() if x["date"] else "", "u": x["u"], "src": x["src"]})
    return res[:limit]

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

def india_news(limit=10):
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": INDIA_NEWS_Q, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
    out, seen = [], set()
    for x in rss(url):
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
    for key, fn in (("pubmed", pubmed), ("news", news), ("jobs", jobs),
                    ("india_news", india_news), ("india_papers", india_papers)):
        try:
            data[key] = fn() or old.get(key, [])
        except Exception as e:
            print(key, "failed:", e)
            data[key] = old.get(key, [])
    json.dump(data, open("data.json", "w"), ensure_ascii=False, indent=1)
    print("papers:", {k: len(v) for k, v in data["papers"].items()}, "pubmed:", len(data["pubmed"]),
          "news:", len(data["news"]), "jobs:", len(data["jobs"]),
          "india_news:", len(data["india_news"]), "india_papers:", len(data["india_papers"]))

if __name__ == "__main__":
    main()
