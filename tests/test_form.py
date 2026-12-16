# test_form.py SITE_DIR OUT_DIR
# Tests the landing page form against a stand-in for the Apps Script web app.
# What the page sends is then given to the real apps-script/Code.gs, run in the browser
# against a stand-in spreadsheet, to check the row it would write.
# Exits non-zero if any check fails, so CI blocks the deploy.
import json, os, re, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer, SimpleHTTPRequestHandler
from functools import partial
from pathlib import Path
from urllib.parse import parse_qs
from playwright.sync_api import sync_playwright

site, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
received, mode = [], {"v": "ok"}

class Api(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        received.append({k: v[0] for k, v in parse_qs(body, keep_blank_values=True).items()})
        code, payload = (500, {"ok": False}) if mode["v"] == "fail" else (200, {"ok": True})
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

pages = out / "pages"; pages.mkdir(exist_ok=True)
html = (site / "index.html").read_text()
ENDPOINT_RE = re.compile(r'const ENDPOINT = "[^"]*";')
assert len(ENDPOINT_RE.findall(html)) == 1, "expected exactly one ENDPOINT line in index.html"
live_endpoint = re.search(r'const ENDPOINT = "([^"]*)";', html).group(1)
if not live_endpoint:
    print("::warning::ENDPOINT is empty in index.html. The live form will refuse to send and ask visitors to email.")
elif not live_endpoint.startswith("https://script.google.com/") or not live_endpoint.endswith("/exec"):
    print("::warning::ENDPOINT does not look like an Apps Script web app address (https://script.google.com/.../exec).")
(pages / "unconnected.html").write_text(ENDPOINT_RE.sub('const ENDPOINT = "";', html))
(pages / "connected.html").write_text(ENDPOINT_RE.sub('const ENDPOINT = "http://127.0.0.1:8765/exec";', html))
for f in site.rglob("*"):
    if f.is_file() and f.name != "index.html":
        (pages / f.relative_to(site)).parent.mkdir(parents=True, exist_ok=True)
        (pages / f.relative_to(site)).write_bytes(f.read_bytes())

api = HTTPServer(("127.0.0.1", 8765), Api)
web = HTTPServer(("127.0.0.1", 8766), partial(Quiet, directory=str(pages)))
for s in (api, web):
    threading.Thread(target=s.serve_forever, daemon=True).start()

# Stand-ins for the Google services Code.gs calls. A tab is a list of rows; '' is an empty cell.
GS_STUBS = """
var tabs = {}, mails = [];
function Tab(rows) { this.rows = rows; }
Tab.prototype = {
  appendRow: function (r) { this.rows.push(r.slice()); },
  setFrozenRows: function () {},
  getLastColumn: function () {
    return this.rows.reduce(function (m, r) { for (var i = r.length; i > m; i--) if (r[i - 1] !== '') return i; return m; }, 0);
  },
  getRange: function (row, col, nr, nc) {
    var rows = this.rows;
    return {
      getValues: function () {
        var out = [];
        for (var i = 0; i < nr; i++) { out.push([]); for (var j = 0; j < nc; j++) { var v = (rows[row - 1 + i] || [])[col - 1 + j]; out[i].push(v == null ? '' : v); } }
        return out;
      },
      setValue: function (x) { this.setValues([[x]]); },
      setValues: function (v) {
        v.forEach(function (vals, i) {
          var r = rows[row - 1 + i] = rows[row - 1 + i] || [];
          while (r.length < col - 1) r.push('');
          vals.forEach(function (x, j) { r[col - 1 + j] = x; });
        });
      }
    };
  }
};
var book = { getSheetByName: function (n) { return tabs[n] || null; }, insertSheet: function (n) { return (tabs[n] = new Tab([])); }, getUrl: function () { return 'sheet'; } };
var SpreadsheetApp = { getActiveSpreadsheet: function () { return book; } };
var LockService = { getScriptLock: function () { return { waitLock: function () {}, releaseLock: function () {} }; } };
var MailApp = { sendEmail: function (to, subject, body) { mails.push(body); } };
var Session = { getEffectiveUser: function () { return { getEmail: function () { return 'owner'; } }; } };
var ContentService = { MimeType: { JSON: 'json' }, createTextOutput: function (t) { return { setMimeType: function () { return JSON.parse(t); } }; } };
// Gives one answer to Code.gs. Returns its reply, the tab as text, and the last notification email.
function save(answer, startRows) {
  if (startRows) tabs[SHEET_NAME] = new Tab(startRows);
  var reply = doPost({ parameter: answer }), tab = tabs[SHEET_NAME];
  return { reply: reply, rows: tab ? tab.rows.map(function (r) { return r.map(String); }) : [], mail: mails[mails.length - 1] || '' };
}
"""
OLD_HEAD = ["Received", "Name", "Email", "Wants to learn, and why now", "Hours a week", "Already tried", "Source",
            "Project", "Unavoidable", "Looked", "Lacking", "PULL score", "Replied on", "Notes"]
OLD_ROW = ["2026-12-06", "Old Row", "old@example.com", "Golf, because of a trip in May", "2 to 4 hours", "A few lessons", "direct",
           "1", "1", "1", "0", "3", "2026-12-07", "keep me"]
def by_header(rows, n=-1):
    return dict(zip(rows[0], rows[n])) if rows else {}

results = []
def check(name, ok, detail=""):
    ok = bool(ok)
    results.append((name, ok, detail)); print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))

# Static checks on the page source
left = re.findall(r"\[(?:YOUR[^\]]*|N)\]|\{[NR]\}", html)
check("no placeholders left in the page", not left, ", ".join(left))
for f in ("icon.svg", "icon.png", "apple-touch-icon.png", "favicon.ico", "og.png"):
    check(f"{f} exists", (site / f).is_file())
refs = re.findall(r'url\("([^"]+)"\)|href="([^"#:/][^"#:]*)"', html)  # files; check_site.py checks the links to other pages
missing = [r for pair in refs for r in pair if r and not (site / r).is_file()]
check("every local file the page links exists", not missing, ", ".join(missing))
check("fonts are self-hosted, as in the app", "fonts.googleapis.com" not in html and "fonts.gstatic.com" not in html)
check("no em dashes in the page", "\u2014" not in html)
prices = re.findall(r"\$\d+", re.sub(r"<script.*?</script>|<style.*?</style>", "", html, flags=re.S))
check("no fixed price on the page: each course has its own", not prices and "suggested price" not in html.lower(), ", ".join(prices))
check("the pilot terms stand in full above the form", html.count('<p>Pilot terms: module 1 is free. Each course has its own price in US dollars, shown before you pay. You pay once, with no subscription, and you can get a full refund within 7 days. We build up to 60 courses a month. Dhanesh will tell you by email if yours is one of them. Read the <a href="/terms">terms</a> and the <a href="/refund">refund policy</a>.</p>') == 1)
check("the budget block states the price terms", html.count("<h3>Your budget</h3><p>Module 1 is free. Each course has its own price, because each course is built for one person. You see the price in US dollars before you pay. You pay once.</p>") == 1)
check("the reply time is the same in both places", html.count("by email within 2 working days.") == 2 and len(re.findall(r"working days", html)) == 2)
check("no script is loaded from a file or another site", not re.search(r"<script[^>]*\ssrc=", html))
order = re.findall(r'<section[^>]*?(?:id="(top|ask)"|aria-labelledby="(h-how|h-four|h-why|h-idea)")', html)
check("sections run: opening, steps, four things, reasons, idea, form", [a or b for a, b in order] == ["top", "h-how", "h-four", "h-why", "h-idea", "ask"], str(order))

def fill(page, name="Ada Test", email="ada@example.com", goal="=SUM(A1) Spanish for a trip", why_now="A trip in March",
         tried="Duolingo for two weeks", blocker="Lost the habit after a busy week", hours="2 to 4 hours", budget="$25"):
    page.fill("#name", name); page.fill("#email", email); page.fill("#goal", goal); page.fill("#why_now", why_now)
    page.fill("#tried", tried); page.fill("#blocker", blocker); page.select_option("#hours", hours); page.fill("#budget", budget)

proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
with sync_playwright() as p:
    b = p.chromium.launch(proxy={"server": proxy, "bypass": "127.0.0.1,localhost"} if proxy else None)

    gs = b.new_page()
    gs.add_script_tag(content=GS_STUBS + (Path(__file__).resolve().parent.parent / "apps-script" / "Code.gs").read_text())

    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.goto("http://127.0.0.1:8766/unconnected.html"); fill(pg); pg.click("form .btn"); pg.wait_for_timeout(300)
    check("unconnected page refuses to send and shows a message", "not connected yet" in pg.inner_text("#status") and len(received) == 0)
    pg.close()

    pg = b.new_page(viewport={"width": 1440, "height": 900})
    asked = []; pg.on("request", lambda r: asked.append(r.url))
    pg.goto("http://127.0.0.1:8766/unconnected.html"); pg.wait_for_load_state("networkidle")
    faces = pg.evaluate("document.fonts.ready.then(() => [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family.replace(/\"/g, '') + ' ' + f.weight))")
    check("Archivo and Newsreader load", {"Archivo 400", "Archivo 600", "Newsreader 400", "Newsreader 600"} <= set(faces), ", ".join(faces))
    away = [u for u in asked if not u.startswith("http://127.0.0.1:8766/")]
    check("the page asks for nothing from another site", not away, ", ".join(away))

    fields = pg.evaluate("""[...document.getElementById('ask-form').elements].filter(e => e.name).map(e => [e.name,
        e.type === 'hidden' ? '' : document.querySelector('label[for="' + e.id + '"]').textContent, e.required, e.placeholder || ''])""")
    want = [["name", "Your name (optional)", False, ""], ["email", "Email", True, ""],
            ["goal", "What do you want to learn?", True, "Anything counts. Work, a hobby, a language, an exam."],
            ["why_now", "What made you look into this now? (optional)", False, ""],
            ["tried", "What have you already tried? (optional)", False, "Courses, books, videos, a tutor, nothing yet."],
            ["blocker", "What got in the way? (optional)", False, ""],
            ["hours", "How many hours a week can you give it? (optional)", False, ""],
            ["budget", "What price fits your budget? (optional)", False, ""],
            ["source", "", False, ""], ["website", "Leave this empty", False, ""]]
    check("form asks one question per PULL letter, then hours and price, and only email and goal are required", fields == want, json.dumps(fields))
    check("the why-now question has its helper line", pg.evaluate("document.getElementById(document.getElementById('why_now').getAttribute('aria-describedby')).textContent") == "Leave it blank if nothing did.")

    pg.focus("#name"); stops = []
    for _ in range(8):
        pg.keyboard.press("Tab"); stops.append(pg.evaluate("document.activeElement.id || document.activeElement.type"))
    trap = pg.evaluate("""(() => { const e = document.getElementById('website'), r = e.getBoundingClientRect();
        return { off: r.right < 0, unread: !!e.closest('[aria-hidden="true"]') }; })()""")
    check("bot trap is off screen, hidden from screen readers and skipped by the Tab key",
          trap["off"] and trap["unread"] and stops == ["email", "goal", "why_now", "tried", "blocker", "hours", "budget", "submit"], json.dumps([trap, stops]))
    pg.close()

    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.goto("http://127.0.0.1:8766/connected.html?src=li-batch1"); pg.wait_for_load_state("networkidle")
    check("thank-you screen is hidden before sending", not pg.is_visible("#thanks"))
    pg.click("form .btn"); pg.wait_for_timeout(300)
    check("empty form is blocked by required fields", len(received) == 0)

    pg.evaluate("window.scrollTo(0,0)"); pg.wait_for_timeout(200)
    pg.click(".aside .btn"); pg.wait_for_timeout(1500)
    pos = pg.evaluate("[document.getElementById('ask-form').getBoundingClientRect().top, window.innerHeight, window.scrollY]")
    check("hero button scrolls to the form", 0 <= pos[0] < pos[1] - 300 and pos[2] > 0, str(pos))
    pg.click(".brand"); pg.wait_for_timeout(1500)
    top = pg.evaluate("document.getElementById('top').getBoundingClientRect().top")
    check("logo scrolls back to the opening", abs(top) < 2, str(top))

    fill(pg); pg.click("form .btn"); pg.wait_for_selector("#thanks:not([hidden])", timeout=5000)
    r = received[-1] if received else {}
    check("success shows the thank-you screen", pg.is_visible("#thanks") and not pg.is_visible("#ask-form"))
    check("all fields arrive", r.get("name") == "Ada Test" and r.get("email") == "ada@example.com" and r.get("goal", "").startswith("=SUM") and r.get("why_now") == "A trip in March"
          and r.get("tried") == "Duolingo for two weeks" and r.get("blocker") == "Lost the habit after a busy week" and r.get("hours") == "2 to 4 hours" and r.get("budget") == "$25", json.dumps(r))
    check("source tag comes from ?src=", r.get("source") == "li-batch1", r.get("source", ""))
    saved = gs.evaluate("a => save(a)", r); row = by_header(saved["rows"])
    full = {"Name": "Ada Test", "Email": "ada@example.com", "Wants to learn": "'=SUM(A1) Spanish for a trip", "Hours a week": "2 to 4 hours", "Already tried": "Duolingo for two weeks",
            "Source": "li-batch1", "Why now": "A trip in March", "Got in the way": "Lost the habit after a busy week", "Suggested price": "$25"}
    check("script: a full answer lands as one row with every answer column filled", saved["reply"] == {"ok": True} and len(saved["rows"]) == 2 and len(saved["rows"][0]) == 17
          and saved["rows"][0][-3:] == ["Why now", "Got in the way", "Suggested price"] and all(row.get(k) == v for k, v in full.items()) and row.get("Received"), json.dumps(saved["rows"]))
    check("script: the notification email carries the added answers", "Why now: A trip in March" in saved["mail"] and "Got in the way: Lost the habit after a busy week" in saved["mail"] and "Suggested price: $25" in saved["mail"])
    check("bot trap field arrives empty", r.get("website") == "")
    check("focus moves to the thank-you heading", pg.evaluate("document.activeElement.textContent") == "Thank you.")

    pg.click("#again"); pg.wait_for_timeout(200)
    check("send another brings back an empty form", pg.is_visible("#ask-form") and pg.input_value("#goal") == "" and pg.input_value("#hours") == "")
    pg.close()

    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.goto("http://127.0.0.1:8766/connected.html"); pg.wait_for_load_state("networkidle")
    pg.fill("#email", "bo@example.com"); pg.fill("#goal", "Statistics"); pg.click("form .btn")
    pg.wait_for_selector("#thanks:not([hidden])", timeout=5000)
    r = received[-1]
    check("optional fields can be left blank", r.get("hours") == "" and r.get("name") == "" and r.get("why_now") == "" and r.get("blocker") == "" and r.get("tried") == "" and r.get("budget") == "")
    saved = gs.evaluate("a => save(a)", r); row = by_header(saved["rows"])
    check("script: blank added answers land as empty cells", len(saved["rows"]) == 3 and row.get("Wants to learn") == "Statistics" and row.get("Why now") == "" and row.get("Got in the way") == ""
          and row.get("Suggested price") == "" and row.get("Source") == "direct", json.dumps(saved["rows"][-1]))

    pg.click("#again"); fill(pg); pg.evaluate("document.getElementById('website').value = 'https://spam.example'")
    pg.click("form .btn"); pg.wait_for_selector("#thanks:not([hidden])", timeout=5000)
    saved = gs.evaluate("a => save(a)", received[-1])
    check("script: an answer with the bot trap filled is dropped", received[-1].get("website") == "https://spam.example" and saved["reply"] == {"ok": True} and len(saved["rows"]) == 3, str(len(saved["rows"])))

    saved = gs.evaluate("([a, rows]) => save(a, rows)", [received[0], [OLD_HEAD, OLD_ROW]]); row = by_header(saved["rows"])
    check("script: on an older tab the added columns go at the end and old rows do not move", saved["rows"][0] == OLD_HEAD + ["Why now", "Got in the way", "Suggested price"] and saved["rows"][1] == OLD_ROW
          and len(saved["rows"]) == 3 and row.get("Why now") == "A trip in March" and row.get("Got in the way") == "Lost the habit after a busy week" and row.get("Suggested price") == "$25"
          and row.get("Wants to learn, and why now", "").endswith("Spanish for a trip") and row.get("Notes") == "", json.dumps(saved["rows"]))
    P1_ROW = OLD_ROW + ["A deadline", "No time"]
    saved = gs.evaluate("([a, rows]) => save(a, rows)", [received[0], [OLD_HEAD + ["Why now", "Got in the way"], P1_ROW]]); row = by_header(saved["rows"])
    check("script: on a tab that already has two added columns only the price column is added", saved["rows"][0] == OLD_HEAD + ["Why now", "Got in the way", "Suggested price"] and saved["rows"][1] == P1_ROW
          and row.get("Why now") == "A trip in March" and row.get("Got in the way") == "Lost the habit after a busy week" and row.get("Suggested price") == "$25", json.dumps(saved["rows"]))
    pg.close()

    mode["v"] = "fail"
    pg = b.new_page(viewport={"width": 375, "height": 812}, device_scale_factor=2)
    pg.goto("http://127.0.0.1:8766/connected.html"); pg.wait_for_load_state("networkidle")
    fill(pg); pg.click("form .btn"); pg.wait_for_function("document.getElementById('status').textContent.length > 0", timeout=5000)
    check("server error shows a message and keeps the answer", "was not sent" in pg.inner_text("#status") and pg.input_value("#goal").startswith("=SUM") and not pg.is_disabled("form .btn"))
    check("source falls back to direct", received[-1].get("source") == "direct", received[-1].get("source", ""))
    check("no sideways scroll on a phone, 375 wide", pg.evaluate("document.documentElement.scrollWidth") <= 375)
    pg.close()

    api.shutdown(); api.server_close()
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.goto("http://127.0.0.1:8766/connected.html"); fill(pg); pg.click("form .btn")
    pg.wait_for_function("document.getElementById('status').textContent.length > 0", timeout=8000)
    check("unreachable server shows a message", "was not sent" in pg.inner_text("#status"))
    pg.close()

    for name, vp, scheme in [("desktop", {"width": 1440, "height": 900}, "light"), ("phone", {"width": 375, "height": 812}, "light"),
                             ("desktop-dark", {"width": 1440, "height": 900}, "dark"), ("phone-dark", {"width": 375, "height": 812}, "dark")]:
        pg = b.new_page(viewport=vp, device_scale_factor=2, color_scheme=scheme)
        pg.goto("http://127.0.0.1:8766/unconnected.html"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(500)
        pg.screenshot(path=str(out / f"{name}.png"), full_page=True)
        pg.close()
    b.close()

web.shutdown()
passed = sum(ok for _, ok, _ in results)
print(f"\n{passed} of {len(results)} checks passed")
sys.exit(0 if passed == len(results) else 1)
