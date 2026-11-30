"""Fetch or verify the frozen pair of Coinbase Exchange daily-close series."""
from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
PRICES = ROOT / "coinbase_btc_eth_2024h1.csv"
PROVENANCE = ROOT / "coinbase_btc_eth_2024h1.json"
PRODUCTS = ("BTC-USD", "ETH-USD")
START = datetime(2024, 1, 1, tzinfo=timezone.utc)
END = datetime(2024, 7, 1, tzinfo=timezone.utc)
DAY = timedelta(days=1)


def fetch_snapshot() -> tuple[bytes, dict]:
    query = urlencode({"start": START.isoformat(), "end": END.isoformat(), "granularity": 86400})
    expected = set(range(int(START.timestamp()), int(END.timestamp()), 86400))
    closes = {}
    urls = []
    for product in PRODUCTS:
        url = f"https://api.exchange.coinbase.com/products/{product}/candles?{query}"
        urls.append(url)
        request = Request(url, headers={"User-Agent": "MSBD5017-audit-study/1.0"})
        with urlopen(request, timeout=30) as response:
            candles = json.load(response, parse_float=Decimal)
        series = {}
        for timestamp, _, _, _, close, _ in candles:
            if timestamp in expected:
                if timestamp in series or close <= 0:
                    raise ValueError(f"duplicate timestamp or invalid close for {product}")
                series[timestamp] = close
        if series.keys() != expected:
            raise ValueError(f"missing daily candles for {product}")
        closes[product] = series

    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["date", *PRODUCTS])
    for timestamp in sorted(expected):
        date = datetime.fromtimestamp(timestamp, timezone.utc).date()
        writer.writerow([date, *(format(closes[product][timestamp], "f") for product in PRODUCTS)])
    data = output.getvalue().encode("utf-8")
    provenance = {
        "kind": "real_market",
        "source": "Coinbase Exchange public product candles",
        "documentation": "https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-candles",
        "requests": urls,
        "products": list(PRODUCTS),
        "field": "close, USD",
        "start_inclusive_utc": START.date().isoformat(),
        "end_exclusive_utc": END.date().isoformat(),
        "granularity_seconds": int(DAY.total_seconds()),
        "rows": len(expected),
        "csv_sha256": hashlib.sha256(data).hexdigest(),
    }
    return data, provenance


def main() -> None:
    data, provenance = fetch_snapshot()
    if PRICES.exists() or PROVENANCE.exists():
        if data != PRICES.read_bytes() or provenance != json.loads(PROVENANCE.read_bytes()):
            raise SystemExit("Coinbase response differs from the frozen snapshot")
        print(f"Verified {len(data)} frozen bytes, SHA-256 {provenance['csv_sha256']}")
        return
    PRICES.write_bytes(data)
    PROVENANCE.write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Saved {provenance['rows']} daily rows, SHA-256 {provenance['csv_sha256']}")


if __name__ == "__main__":
    main()
