# Portfolio P/E & PEG Dashboard

A live dashboard that pulls prices and P/E ratios from Yahoo Finance (via yfinance)
and computes weighted portfolio P/E and PEG. ETF earnings-growth defaults are
hardcoded (since yfinance does not expose them); override any value in the UI.

## Local development

```bash
pip install -r requirements.txt
python app.py
# Visit http://localhost:5000
```

## Editing your portfolio

Edit `DEFAULT_PORTFOLIO` in `app.py`. Each holding takes a ticker, weight (%),
and a `growth_default` (used when yfinance can't supply analyst growth — typical
for ETFs).

## Deploy to Render

The repo includes a `render.yaml` blueprint, so Render will auto-detect settings.
See the deployment walkthrough in chat.
