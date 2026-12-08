# oppikop.com

Landing page for Oppikop LLC.

## What is where

| Path | What it is |
|---|---|
| `site/` | The published site: `index.html`, `favicon.svg`, `og.png` (link preview image, 1200x630). Only this folder is deployed. |
| `apps-script/Code.gs` | Google Apps Script that saves each form answer as a row in the User Research Evidence Log. Not deployed by GitHub. It lives in the sheet. |
| `tests/test_form.py` | Playwright tests for the form, run against a stand-in for the Apps Script web app. |
| `.github/workflows/deploy.yml` | Runs the tests on every push. Deploys `site/` to GitHub Pages only if every check passes. |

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
