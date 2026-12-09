"""Market numbers from Yahoo Finance. Numbers never pass through the LLM."""


def fetch_markets(symbols: list[dict]) -> list[dict]:
    try:
        import yfinance as yf
    except ImportError:
        return []
    rows = []
    for s in symbols:
        try:
            closes = yf.Ticker(s["symbol"]).history(period="7d", interval="1d")["Close"].dropna()
            if len(closes) < 2:
                continue
            last, prev = float(closes.iloc[-1]), float(closes.iloc[-2])
            rows.append({
                "name": s["name"],
                "value": format_value(last, s.get("decimals", 2), s.get("suffix", "")),
                "change": (last - prev) / prev * 100 if prev else 0.0,
            })
        except Exception as e:
            print(f"  ! market {s['symbol']} failed: {e}")
    return rows


def format_value(v: float, decimals: int, suffix: str) -> str:
    return f"{v:,.{decimals}f}{suffix}"
