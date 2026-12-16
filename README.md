# oppikop.com

Landing page for Oppikop LLC.

## What is where

| Path | What it is |
|---|---|
| `site/` | The published site: `index.html`, the app's icons (`icon.svg`, `icon.png`, `apple-touch-icon.png`, `favicon.ico`), `fonts/` (Archivo and Newsreader) and `og.png` (link preview image, 1200x630). Only this folder is deployed. |
| `site/refund.html`, `site/terms.html`, `site/privacy.html` | The policy pages. GitHub Pages serves them at `oppikop.com/refund`, `/terms` and `/privacy`. When the words of one change, change its "Last updated" date. When the form, the app or a service behind them changes what it keeps or who gets it, change the privacy page. |
| `site/404.html` | What GitHub Pages shows for an address with no page. Its links start with `/`, because it can show at any address. |
| `site/pages.css` | Styles for the text pages. `index.html` keeps its own styles inside it, so a change to the shared look goes in both. |
| `design/og-card.html` | Source of `og.png`. |
| `apps-script/Code.gs` | Google Apps Script that saves each form answer as a row in the User Research Evidence Log. Not deployed by GitHub. It lives in the sheet. |
| `tests/test_form.py` | Playwright tests for the form, run against a stand-in for the Apps Script web app. They also run `Code.gs` against a stand-in spreadsheet to check the row it would write. |
| `tests/check_site.py` | Checks the words, links and hosts of every page in `site/`. Needs only Python. |
| `tests/allowed_hosts.txt` | The outside hosts the pages may load from. `check_site.py` fails on any other. |
| `.github/workflows/checks.yml` | Runs `check_site.py` on every push to any branch and on every pull request. |
| `.github/workflows/deploy.yml` | Runs both test files on every pull request and every push to `main`. Deploys `site/` to GitHub Pages from `main` only if every check passes. |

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

If you change `Code.gs` later, deploy a new version in Apps Script, or the old code keeps running. When a change adds a form field, deploy the script first and the page second. An older script ignores fields it does not know, without an error.

Each form question has its own column. New columns are only ever added after the last one, so rows already in the sheet do not shift. The script adds any header the tab lacks ("Why now", "Got in the way", "Suggested price") itself when the next answer arrives.

While `ENDPOINT` is empty, the form refuses to send and asks visitors to email hello@oppikop.com. CI prints a warning about it but still deploys.

## Tagging links

The Source column says where each answer came from. The page fills it when it loads (`setSource` in `site/index.html`), in this order:

1. The `src` tag in the link, if there is one.
2. Otherwise the address of the page the visitor came from, if the browser gives one.
3. Otherwise `direct`.

The value is cut to 100 characters.

Link format: `https://oppikop.com/?src=TAG`

| Tag | Use it for | Link |
|---|---|---|
| `li-batch1` | The December 2026 LinkedIn batch | `https://oppikop.com/?src=li-batch1` |
| `li-profile` | The link on the LinkedIn profile | `https://oppikop.com/?src=li-profile` |
| none | Nothing to add. An answer from a typed or bookmarked address shows `direct`. | `https://oppikop.com/` |

One short tag per campaign, in lowercase letters, digits and hyphens. A tag names a campaign only. Never put a person's name, email or any other personal detail in a link.

## Running the tests locally

The page checks need nothing installed:

```
python tests/check_site.py site
```

The form tests need a browser:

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
