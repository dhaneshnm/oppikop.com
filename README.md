# oppikop.com

Landing page for Oppikop LLC.

## What is where

| Path | What it is |
|---|---|
| `site/` | The published site: `index.html`, the app's icons (`icon.svg`, `icon.png`, `apple-touch-icon.png`, `favicon.ico`), `fonts/` (Archivo and Newsreader) and `og.png` (link preview image, 1200x630). Only this folder is deployed. |
| `design/og-card.html` | Source of `og.png`. |
| `apps-script/Code.gs` | Google Apps Script that saves each form answer as a row in the User Research Evidence Log. Not deployed by GitHub. It lives in the sheet. |
| `tests/test_form.py` | Playwright tests for the form, run against a stand-in for the Apps Script web app. |
| `.github/workflows/deploy.yml` | Runs the tests on every push. Deploys `site/` to GitHub Pages only if every check passes. |

## Look

The page uses the Oppikop app's look, taken from the app repo (`curious`): the colour tokens and type in `app/assets/stylesheets/application.css` (light and dark), the fonts in `app/assets/fonts/`, and the icons in `app/assets/images/` and `public/favicon.ico`. When the app's look changes, copy the change here. `og.png` follows the opening of the page: the dark band, the serif headline and the squares around one red square.

To re-render `og.png` after editing `design/og-card.html`:

```
python -c "import pathlib; from playwright.sync_api import sync_playwright as s
with s() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={'width': 1200, 'height': 630})
    pg.goto(pathlib.Path('design/og-card.html').resolve().as_uri()); pg.evaluate('document.fonts.ready'); pg.wait_for_timeout(300)
    pg.screenshot(path='site/og.png'); b.close()"
```

## Connecting the form

1. Open the User Research Evidence Log. Go to Extensions, then Apps Script. Paste in `apps-script/Code.gs` and save.
2. Deploy, then New deployment, type Web app. Execute as: Me. Who has access: Anyone.
3. Copy the web app address (it ends in `/exec`). Paste it into `const ENDPOINT = ""` near the bottom of `site/index.html`. Commit and push.
4. Send one test answer from the live site. Check the row on the "Landing page answers" tab and the notification email. Delete the test row.

If you change `Code.gs` later, deploy a new version in Apps Script, or the old code keeps running.

While `ENDPOINT` is empty, the form refuses to send and asks visitors to email hello@oppikop.com. CI prints a warning about it but still deploys.

## Tagging links

Add `?src=` to links you send, for example `https://oppikop.com/?src=linkedin-dm`. The tag lands in the Source column.

## Running the tests locally

```
pip install playwright==1.49.1
python -m playwright install chromium
python tests/test_form.py site test-output
```

## DNS (Namecheap)

| Type | Host | Value |
|---|---|---|
| A | @ | 185.199.108.153 |
| A | @ | 185.199.109.153 |
| A | @ | 185.199.110.153 |
| A | @ | 185.199.111.153 |
| CNAME | www | dhaneshnm.github.io. |

Source: GitHub Docs, "Managing a custom domain for your GitHub Pages site".
