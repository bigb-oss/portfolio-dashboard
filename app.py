"""
Portfolio P/E & PEG Dashboard
Live data via yfinance, deployed on Render.

The portfolio is now defined client-side and POSTed to the API,
so users can edit holdings/weights directly in the UI.
"""
from flask import Flask, render_template, jsonify, request
import yfinance as yf
from datetime import datetime
import os

app = Flask(__name__)

# Seed portfolio shown on first visit. After that, the user's edits live in
# their browser's localStorage and override this completely.
SEED_PORTFOLIO = [
    {"ticker": "GOOG",  "weight": 18.49, "growth": 11.1,  "type": "stock"},
    {"ticker": "VFFSX", "weight": 11.42, "growth": 23.5,  "type": "fund"},
    {"ticker": "SGOV",  "weight": 11.25, "growth": None,  "type": "bond"},
    {"ticker": "CASH",  "weight":  9.72, "growth": None,  "type": "cash"},
    {"ticker": "VOO",   "weight":  8.95, "growth": 23.5,  "type": "etf"},
    {"ticker": "QQQM",  "weight":  7.64, "growth": 25.0,  "type": "etf"},
    {"ticker": "JEPQ",  "weight":  7.04, "growth": 20.0,  "type": "etf"},
    {"ticker": "VXUS",  "weight":  6.24, "growth": 14.3,  "type": "etf"},
    {"ticker": "IGV",   "weight":  5.15, "growth": 20.0,  "type": "etf"},
    {"ticker": "VB",    "weight":  3.49, "growth": 11.9,  "type": "etf"},
    {"ticker": "SPMO",  "weight":  2.75, "growth": 22.0,  "type": "etf"},
    {"ticker": "VGT",   "weight":  2.50, "growth": 34.7,  "type": "etf"},
    {"ticker": "VIGIX", "weight":  2.39, "growth": 25.0,  "type": "fund"},
    {"ticker": "SMH",   "weight":  2.08, "growth": 28.0,  "type": "etf"},
    {"ticker": "BITO",  "weight":  0.43, "growth": None,  "type": "crypto"},
    {"ticker": "DUOL",  "weight":  0.45, "growth": 30.0,  "type": "stock"},
]


def classify_asset(ticker, info):
    """Best-effort classification from yfinance metadata."""
    if ticker.upper() == "CASH":
        return "cash"

    qtype = (info.get("quoteType") or "").upper()
    if qtype == "ETF":
        category = (info.get("category") or "").lower()
        long_name = (info.get("longName") or "").lower()
        if "bond" in category or "treasury" in category or "treasury" in long_name:
            return "bond"
        if "bitcoin" in category or "bitcoin" in long_name or "crypto" in category:
            return "crypto"
        return "etf"
    if qtype == "MUTUALFUND":
        return "fund"
    if qtype == "EQUITY":
        return "stock"
    return "stock"


def fetch_ticker_data(holding):
    """Pull live data from yfinance. Falls back gracefully on errors."""
    ticker = holding["ticker"].strip().upper()
    user_growth = holding.get("growth")

    if ticker == "CASH":
        return {
            "ticker": "CASH", "name": "Cash", "type": "cash",
            "price": None, "pe": None, "forward_pe": None,
            "growth": None, "growth_source": "n/a",
            "error": None, "valid": True,
        }

    try:
        t = yf.Ticker(ticker)
        info = t.info or {}

        # If yfinance returns essentially nothing, the ticker is invalid
        if not info or (not info.get("regularMarketPrice")
                        and not info.get("currentPrice")
                        and not info.get("longName")
                        and not info.get("shortName")):
            return {
                "ticker": ticker, "name": ticker, "type": "unknown",
                "price": None, "pe": None, "forward_pe": None,
                "growth": user_growth,
                "growth_source": "user" if user_growth is not None else None,
                "error": f"Ticker '{ticker}' not found", "valid": False,
            }

        asset_type = classify_asset(ticker, info)
        price = info.get("regularMarketPrice") or info.get("currentPrice")
        pe = info.get("trailingPE")
        forward_pe = info.get("forwardPE")
        name = info.get("shortName") or info.get("longName") or ticker

        if asset_type in ("bond", "crypto"):
            pe = None
            forward_pe = None

        growth_raw = info.get("earningsGrowth")
        api_growth = round(growth_raw * 100, 2) if growth_raw is not None else None

        if user_growth is not None:
            growth = user_growth
            growth_source = "user"
        elif asset_type == "stock" and api_growth is not None:
            growth = api_growth
            growth_source = "live"
        else:
            growth = None
            growth_source = "none"

        return {
            "ticker": ticker, "name": name, "type": asset_type,
            "price": round(price, 2) if price else None,
            "pe": round(pe, 2) if pe else None,
            "forward_pe": round(forward_pe, 2) if forward_pe else None,
            "growth": growth, "growth_source": growth_source,
            "error": None, "valid": True,
        }
    except Exception as e:
        return {
            "ticker": ticker, "name": ticker, "type": "unknown",
            "price": None, "pe": None, "forward_pe": None,
            "growth": user_growth,
            "growth_source": "user" if user_growth is not None else None,
            "error": str(e), "valid": False,
        }


def calculate_portfolio_metrics(holdings_data, holdings_config):
    """Weighted harmonic P/E + weighted arithmetic growth over equity sleeve."""
    by_ticker = {h["ticker"]: h for h in holdings_data}

    total_weight = sum(c["weight"] for c in holdings_config)
    equity_weight = sum(
        c["weight"] for c in holdings_config
        if (by_ticker.get(c["ticker"].upper(), {}).get("pe") is not None
            and by_ticker.get(c["ticker"].upper(), {}).get("growth") is not None)
    )

    sum_w_over_pe = 0.0
    sum_w_x_growth = 0.0
    rows = []

    for cfg in holdings_config:
        tk = cfg["ticker"].strip().upper()
        data = by_ticker.get(tk, {})
        pe = data.get("pe")
        growth = data.get("growth")

        eq_wt_pct = None
        peg = None
        if pe is not None and growth is not None and growth > 0 and equity_weight > 0:
            eq_wt_norm = cfg["weight"] / equity_weight
            eq_wt_pct = round(eq_wt_norm * 100, 2)
            sum_w_over_pe += eq_wt_norm / pe
            sum_w_x_growth += eq_wt_norm * growth
            peg = round(pe / growth, 2)

        rows.append({
            "ticker": tk, "name": data.get("name", tk),
            "type": data.get("type", "unknown"),
            "weight": cfg["weight"], "equity_weight": eq_wt_pct,
            "price": data.get("price"), "pe": pe,
            "forward_pe": data.get("forward_pe"),
            "growth": growth, "growth_source": data.get("growth_source"),
            "peg": peg, "error": data.get("error"),
            "valid": data.get("valid", True),
        })

    weighted_pe = round(1 / sum_w_over_pe, 2) if sum_w_over_pe > 0 else None
    weighted_growth = round(sum_w_x_growth, 2) if sum_w_x_growth > 0 else None
    peg = (round(weighted_pe / weighted_growth, 2)
           if weighted_pe and weighted_growth and weighted_growth > 0 else None)

    return {
        "rows": rows,
        "weighted_pe": weighted_pe,
        "weighted_growth": weighted_growth,
        "peg": peg,
        "equity_weight": round(equity_weight, 2),
        "total_weight": round(total_weight, 2),
        "cash_bond_weight": round(total_weight - equity_weight, 2),
        "as_of": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
    }


# Routes -----------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/seed")
def api_seed():
    """Returns the default portfolio shown on first visit."""
    return jsonify({"holdings": SEED_PORTFOLIO})


@app.route("/api/portfolio", methods=["POST"])
def api_portfolio():
    """Compute live metrics for whatever holdings the user submits."""
    payload = request.get_json(silent=True) or {}
    holdings_config = payload.get("holdings", [])

    cleaned = []
    for h in holdings_config:
        tk = (h.get("ticker") or "").strip().upper()
        if not tk:
            continue
        try:
            wt = float(h.get("weight") or 0)
        except (TypeError, ValueError):
            wt = 0
        growth = h.get("growth")
        if growth in ("", None):
            growth = None
        else:
            try:
                growth = float(growth)
            except (TypeError, ValueError):
                growth = None
        cleaned.append({"ticker": tk, "weight": wt, "growth": growth})

    if not cleaned:
        return jsonify({"error": "No holdings provided"}), 400

    holdings_data = [fetch_ticker_data(h) for h in cleaned]
    metrics = calculate_portfolio_metrics(holdings_data, cleaned)
    return jsonify(metrics)


@app.route("/api/lookup/<ticker>")
def api_lookup(ticker):
    """Quick ticker validation/preview when user adds a new symbol."""
    data = fetch_ticker_data({"ticker": ticker, "weight": 0, "growth": None})
    return jsonify(data)


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
