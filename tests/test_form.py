# test_form.py SITE_DIR OUT_DIR
# Tests the landing page form against a stand-in for the Apps Script web app.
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

results = []
def check(name, ok, detail=""):
    results.append((name, ok, detail)); print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))

# Static checks on the page source
left = re.findall(r"\[(?:YOUR[^\]]*|N)\]", html)
check("no placeholders left in the page", not left, ", ".join(left))
for f in ("icon.svg", "icon.png", "apple-touch-icon.png", "favicon.ico", "og.png"):
    check(f"{f} exists", (site / f).is_file())
refs = re.findall(r'url\("([^"]+)"\)|href="([^"#:]+)"', html)
missing = [r for pair in refs for r in pair if r and not (site / r).is_file()]
check("every local file the page links exists", not missing, ", ".join(missing))
check("fonts are self-hosted, as in the app", "fonts.googleapis.com" not in html and "fonts.gstatic.com" not in html)

def fill(page, name="Ada Test", email="ada@example.com", goal="=SUM(A1) Spanish for a trip", hours="2 to 4 hours", tried="Duolingo for two weeks"):
    page.fill("#name", name); page.fill("#email", email); page.fill("#goal", goal)
    page.select_option("#hours", hours); page.fill("#tried", tried)

proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
with sync_playwright() as p:
    b = p.chromium.launch(proxy={"server": proxy, "bypass": "127.0.0.1,localhost"} if proxy else None)

    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.goto("http://127.0.0.1:8766/unconnected.html"); fill(pg); pg.click("form .btn"); pg.wait_for_timeout(300)
    check("unconnected page refuses to send and shows a message", "not connected yet" in pg.inner_text("#status") and len(received) == 0)
    pg.close()

    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.goto("http://127.0.0.1:8766/unconnected.html"); pg.wait_for_load_state("networkidle")
    faces = pg.evaluate("document.fonts.ready.then(() => [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family.replace(/\"/g, '') + ' ' + f.weight))")
    check("Archivo and Newsreader load", {"Archivo 400", "Archivo 600", "Newsreader 400", "Newsreader 600"} <= set(faces), ", ".join(faces))
    pg.close()

    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.goto("http://127.0.0.1:8766/connected.html?src=linkedin-dm"); pg.wait_for_load_state("networkidle")
    check("thank-you screen is hidden before sending", not pg.is_visible("#thanks"))
    pg.click("form .btn"); pg.wait_for_timeout(300)
    check("empty form is blocked by required fields", len(received) == 0)

    pg.evaluate("window.scrollTo(0,0)"); pg.wait_for_timeout(200)
    pg.click(".aside .btn"); pg.wait_for_timeout(1500)
    pos = pg.evaluate("[document.getElementById('ask-form').getBoundingClientRect().top, window.innerHeight, window.scrollY]")
    check("hero button scrolls to the form", 0 <= pos[0] < pos[1] - 300 and pos[2] > 0, str(pos))

    fill(pg); pg.click("form .btn"); pg.wait_for_selector("#thanks:not([hidden])", timeout=5000)
    r = received[-1] if received else {}
    check("success shows the thank-you screen", pg.is_visible("#thanks") and not pg.is_visible("#ask-form"))
    check("all fields arrive", r.get("name") == "Ada Test" and r.get("email") == "ada@example.com" and r.get("goal", "").startswith("=SUM") and r.get("hours") == "2 to 4 hours" and r.get("tried") == "Duolingo for two weeks", json.dumps(r))
    check("source tag comes from ?src=", r.get("source") == "linkedin-dm", r.get("source", ""))
    check("bot trap field arrives empty", r.get("website") == "")
    check("focus moves to the thank-you heading", pg.evaluate("document.activeElement.textContent") == "Thank you.")

    pg.click("#again"); pg.wait_for_timeout(200)
    check("send another brings back an empty form", pg.is_visible("#ask-form") and pg.input_value("#goal") == "" and pg.input_value("#hours") == "")
    pg.close()

    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.goto("http://127.0.0.1:8766/connected.html"); pg.wait_for_load_state("networkidle")
    pg.fill("#email", "bo@example.com"); pg.fill("#goal", "Statistics"); pg.click("form .btn")
    pg.wait_for_selector("#thanks:not([hidden])", timeout=5000)
    check("optional fields can be left blank", received[-1].get("hours") == "" and received[-1].get("name") == "")
    pg.close()

    mode["v"] = "fail"
    pg = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    pg.goto("http://127.0.0.1:8766/connected.html"); pg.wait_for_load_state("networkidle")
    fill(pg); pg.click("form .btn"); pg.wait_for_function("document.getElementById('status').textContent.length > 0", timeout=5000)
    check("server error shows a message and keeps the answer", "was not sent" in pg.inner_text("#status") and pg.input_value("#goal").startswith("=SUM") and not pg.is_disabled("form .btn"))
    check("source falls back to direct", received[-1].get("source") == "direct", received[-1].get("source", ""))
    check("no sideways scroll on a phone", pg.evaluate("document.documentElement.scrollWidth") <= 390)
    pg.close()

    api.shutdown(); api.server_close()
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.goto("http://127.0.0.1:8766/connected.html"); fill(pg); pg.click("form .btn")
    pg.wait_for_function("document.getElementById('status').textContent.length > 0", timeout=8000)
    check("unreachable server shows a message", "was not sent" in pg.inner_text("#status"))
    pg.close()

    for name, vp, scheme in [("desktop", {"width": 1440, "height": 900}, "light"), ("phone", {"width": 390, "height": 844}, "light"),
                             ("desktop-dark", {"width": 1440, "height": 900}, "dark"), ("phone-dark", {"width": 390, "height": 844}, "dark")]:
        pg = b.new_page(viewport=vp, device_scale_factor=2, color_scheme=scheme)
        pg.goto("http://127.0.0.1:8766/unconnected.html"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(500)
        pg.screenshot(path=str(out / f"{name}.png"), full_page=True)
        pg.close()
    b.close()

web.shutdown()
passed = sum(ok for _, ok, _ in results)
print(f"\n{passed} of {len(results)} checks passed")
sys.exit(0 if passed == len(results) else 1)
