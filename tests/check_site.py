# check_site.py [SITE_DIR]
# Checks the words, links and hosts of every public page (every .html file in SITE_DIR).
# Needs only Python. Exits non-zero if any check fails, so CI blocks the deploy.
import re, sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
site = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "site"

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
SPOKEN = ("alt", "aria-label", "placeholder", "title")  # attributes a visitor reads or hears

class Page(HTMLParser):
    """One page: its raw HTML, its tags with the text and links inside each, and the text a visitor can read or hear."""
    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.name, self.raw = path.relative_to(site).as_posix(), path.read_text(encoding="utf-8")
        self.tags, self.open, self.parts = [], [], []
        self.feed(self.raw); self.close()
        self.text = re.sub(r"\s+", " ", " ".join(self.parts))

    def handle_starttag(self, tag, attrs):
        node = {"tag": tag, "attrs": {k: v or "" for k, v in attrs}, "text": "", "links": []}
        self.tags.append(node)
        self.parts += [node["attrs"][a] for a in SPOKEN if a in node["attrs"]]
        if tag == "meta" and ("description" in node["attrs"].get("name", "") + node["attrs"].get("property", "")):
            self.parts.append(node["attrs"].get("content", ""))
        if tag == "a":
            for around in self.open:
                around["links"].append(node["attrs"].get("href", ""))
        if tag not in VOID:
            self.open.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.open) - 1, -1, -1):
            if self.open[i]["tag"] == tag:
                del self.open[i:]
                break

    def handle_data(self, data):
        if self.open and self.open[-1]["tag"] in ("script", "style"):
            return
        self.parts.append(data)
        for node in self.open:
            node["text"] += data

    def all(self, tag, **attrs):
        return [t for t in self.tags if t["tag"] == tag and all(t["attrs"].get(k) == v for k, v in attrs.items())]

results = []
def check(name, problems):
    """Passes when the list of problems is empty."""
    results.append(not problems)
    print(("PASS " if not problems else "FAIL ") + name + ("  [" + "; ".join(problems) + "]" if problems else ""))

pages = [Page(p) for p in sorted(site.rglob("*.html"))]
check("there are pages to check", [] if pages else [f"no .html file in {site}"])

# No placeholders. "date of the commit" is looked for in the raw HTML, where it could hide inside a tag.
PLACEHOLDERS = ("[", "]", "todo", "tbd", "xxx", "lorem")
check("no placeholders on any page",
      [f"{p.name}: {w}" for p in pages for w in PLACEHOLDERS if w in p.text.lower()]
      + [f"{p.name}: date of the commit" for p in pages if "date of the commit" in p.raw.lower()])

# No new external hosts. To add one on purpose, add it to allowed_hosts.txt.
allowed = {h.strip() for h in (HERE / "allowed_hosts.txt").read_text().splitlines() if h.strip() and not h.startswith("#")}
check("no script, style, image or frame comes from a host that is not on the list",
      [f"{p.name}: {host}" for p in pages for t in p.tags if t["tag"] in ("script", "link", "img", "iframe")
       for a in ("src", "href") if (host := urlsplit(t["attrs"].get(a, "").strip()).netloc.lower()) and host not in allowed])

# Each course has its own price, and Oppikop sets it.
OLD_PRICE = ("$40", "suggested price", "suggest a price")
check("no page names the old price or asks for one",
      [f"{p.name}: {w}" for p in pages for w in OLD_PRICE if w in p.raw.lower() or w in p.text.lower()])

# Courses are general courses. No page says one is fitted to the person who takes it.
FITTED = ("one person at a time", "built for one person", "built around your goal")
check("no page says a course is fitted to one person",
      [f"{p.name}: {w}" for p in pages for w in FITTED if w in p.text.lower()])

# The "What it costs" section on the main page.
cost = [t for p in pages if p.name == "index.html" for t in p.all("section", **{"aria-labelledby": "h-cost"})]
check("what it costs names US dollars, 7 days and Link, and links to the terms and the refund policy",
      [f"{len(cost)} cost sections, not one"] if len(cost) != 1 else
      [f"no {w}" for w in ("US dollars", "7 days", "no subscription", "Link") if w not in cost[0]["text"]]
      + [f"no link to {h}" for h in ("/terms", "/refund") if h not in cost[0]["links"]])

# The policy pages. GitHub Pages serves /refund from refund.html.
UPDATED = r"Last updated: (January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4}\b"
def policy_page(name, *words):
    """What is wrong with one policy page: it is missing, or lacks one of the words or a date."""
    page = next((p for p in pages if p.name == f"{name}.html"), None)
    if not page:
        return [f"no {name}.html"]
    main = " ".join(t["text"] for t in page.all("main"))
    return [f"no {w}" for w in words if w not in main] + ([] if re.search(UPDATED, main) else ["no Last updated date"])

check("the refund page is there, with the company, the contact, 7 days and a date",
      policy_page("refund", "Oppikop LLC", "hello@oppikop.com", "7 days"))

# The terms say nothing about who owns a course's content.
check("the terms page is there, with the company, the contact, US dollars and a date",
      policy_page("terms", "Oppikop LLC", "hello@oppikop.com", "US dollars"))
check("no heading on the terms page is about ownership",
      [t["text"] for p in pages if p.name == "terms.html" for t in p.tags if re.fullmatch("h[1-6]", t["tag"])
       and re.search("ownership|intellectual property", t["text"], re.I)])
check("the privacy page is there, with the company, the contact, Stripe and a date",
      policy_page("privacy", "Oppikop LLC", "hello@oppikop.com", "Stripe"))

check("every page links to the refund policy, the terms and the privacy page in its footer",
      [f"{p.name}: no link to {h}" for p in pages for h in ("/refund", "/terms", "/privacy")
       if not any(h in f["links"] for f in p.all("footer"))])

# Every link to a page or file of this site has something behind it.
def target_exists(href):
    path = urlsplit(href).path.strip("/")
    return any((site / f).is_file() for f in ((path, f"{path}.html") if path else ("index.html",)))
check("every link and file of this site that a page names is there",
      [f"{p.name}: {v}" for p in pages for t in p.tags for a in ("href", "src")
       if (v := t["attrs"].get(a, "")) and not urlsplit(v).scheme and not urlsplit(v).netloc and not v.startswith("#")
       and not target_exists(v)]
      + [f"{c.name}: {u}" for c in sorted(site.glob("*.css")) for u in re.findall(r'url\("([^"]+)"\)', c.read_text()) if not (site / u).is_file()])

# The logo draws its O as a square eye. Its name, and its text when read or copied, stay whole.
def logo_problems(page):
    logos = [t for t in page.all("a") if "brand" in t["attrs"].get("class", "").split()]
    if len(logos) != 1:
        return [f"{page.name}: {len(logos)} logo links, not one"]
    name, text = logos[0]["attrs"].get("aria-label", ""), logos[0]["text"].strip()
    return [f"{page.name}: {what} is \"{got}\"" for what, got in (("name", name), ("text", text)) if got != "Oppikop"]
check("the logo link is named Oppikop on every page", [x for p in pages for x in logo_problems(p)])

check("no em dashes on any page", [f"{p.name}: {p.text.count(chr(0x2014))}" for p in pages if chr(0x2014) in p.text])

print(f"\n{sum(results)} of {len(results)} checks passed on {len(pages)} page(s)")
sys.exit(0 if all(results) else 1)
