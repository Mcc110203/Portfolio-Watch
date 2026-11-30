# Portfolio Watch

A free, private dashboard for a Trading 212 portfolio. You import your pie export, and it shows live prices, P/L, rule-based flags, rebalancing trades and news.

- **Cost:** £0. It uses GitHub Actions, GitHub Pages and free Yahoo Finance data, with no API keys.
- **Privacy:** your quantities and invested amounts are stored only in your browser (localStorage). The repo only holds ticker symbols.
- **Freshness:** prices refresh every 30 minutes on weekdays from 07:00 to 21:30 UTC. Yahoo data can be delayed by about 15 minutes.

## Setup (about 10 minutes)

1. **Create a repo.** On GitHub, click New repository, name it `portfolio-watch`, and make it **Public**. GitHub Pages is free only for public repos, but only your tickers will be visible.
2. **Upload the files.** Click "uploading an existing file" and drag in everything from this folder, keeping the folder structure (`.github/workflows/update.yml`, `docs/index.html`, `scripts/fetch_data.py`, `tickers.txt`, `requirements.txt`). Folders starting with `.` can be hidden on Mac or Windows. If the upload misses `.github`, create the file by hand with Add file → Create new file and type the path `.github/workflows/update.yml`.
3. **Turn on Pages.** Go to Settings → Pages → Build and deployment → Source and choose **GitHub Actions**.
4. **Run it once.** Go to Actions → "Update market data" → Run workflow. Wait about 1 to 2 minutes for it to turn green.
5. **Open your site** at `https://<your-username>.github.io/portfolio-watch/` and drop your Trading 212 pie CSV onto the page.

To refresh your holdings later, export the pie again from Trading 212 and drop the new CSV in. The targets and classes you've set are kept.

## Adding a new holding
Add its Yahoo ticker to `tickers.txt` (London-listed: `TICKER.L`, US shares: plain `AAPL`). You can check the ticker on finance.yahoo.com. When you commit the change, the workflow re-runs automatically.

## Run it on your own computer instead (fully private, no GitHub)
```
pip install -r requirements.txt
python scripts/fetch_data.py
python -m http.server -d docs 8000
```
Then open http://localhost:8000.

## How the page works
| Panel | What it does |
|---|---|
| Where you could make changes | Checks each holding against **your** rules: take-profit %, loss-review %, max weight, target drift, big daily moves, RSI, below its 200-day average, near its 52-week high. Edit the thresholds under *Rules*. |
| Rebalance & next deposit | Shows the trades needed to get back to your target weights. **Deposit split** puts your next deposit into the most underweight holdings first, so you don't have to sell. |
| Live view | Price, day change, P/L, weight vs target, 1M/3M/1Y returns, distance from the 200-day average, RSI, 52-week range and a 90-day sparkline. |
| News | Latest Yahoo headlines for each ticker. |

Use **Back up** to save your holdings, targets and rules to a file. Use **Restore** on another device or browser.

## Notes
- GitHub pauses scheduled workflows in repos with **no commits for 60 days**. If prices stop updating, open the Actions tab and re-enable the workflow, or make any small commit.
- Yahoo sometimes rate-limits GitHub's servers. If a run fails, re-run it later.
- The page only flags what your own rules say. It is not financial advice.
