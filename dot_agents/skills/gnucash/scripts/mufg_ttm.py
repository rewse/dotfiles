#!/usr/bin/env python3
"""Print the MUFG TTM, in yen per currency unit, for each date.

Rates come from the past-rate pages of Mitsubishi UFJ Research and
Consulting. A date without published rates uses the latest earlier day
that has them, at most seven days back.

Usage: mufg_ttm.py --currency CODE YYYY-MM-DD [YYYY-MM-DD ...]
Output: one DATE<TAB>RATE_DATE<TAB>TTM line per date.
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import date
from datetime import timedelta
from decimal import Decimal
from email.message import Message
from typing import IO

URL = "https://www.murc-kawasesouba.jp/fx/past_3month_result.php?y={y}&m={m}&d={d}"
LOOKBACK_DAYS = 7
TABLE = re.compile(r'<table class="data-table5">(.*?)</table>', re.DOTALL)
CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.DOTALL)
PER_HUNDRED_NOTICE = "以下通貨のみ100通貨単位の円相場です。"
STRONG = re.compile(r"<strong>(.*?)</strong>", re.DOTALL)
RATE = re.compile(r"[0-9]{1,6}(\.[0-9]{1,6})?")
CURRENCY = re.compile(r"[A-Z]{3}")


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip()


def _per_hundred_names(html: str) -> set[str]:
    """Japanese names of currencies quoted per 100 units.

    Raises ValueError when the notice cannot be read, because treating a
    per-100 rate as a per-unit rate would be off by a factor of 100.
    """
    page = _normalize(html)
    notice = page.find(_normalize(PER_HUNDRED_NOTICE))
    table = page.find('<table class="data-table5">')
    if notice < 0 or table < notice:
        raise ValueError("the page has no notice of currencies quoted per 100 units")
    names = STRONG.search(page[notice + len(_normalize(PER_HUNDRED_NOTICE)) : table])
    if not names or not names.group(1).strip():
        raise ValueError("the notice of currencies quoted per 100 units lists none")
    return {_normalize(name) for name in names.group(1).split("、")}


def parse_ttm(html: str, currency: str) -> Decimal | None:
    """TTM per unit of currency, or None when the page does not quote it."""
    table = TABLE.search(html)
    if not table:
        return None
    per_hundred = _per_hundred_names(html)
    # Most rows lack their <tr> start tag, so rows are split at </tr>.
    rows = [
        [cell.strip() for cell in CELL.findall(row)]
        for row in table.group(1).split("</tr>")
    ]
    rows = [cells for cells in rows if len(cells) >= 6]
    unknown = per_hundred - {_normalize(cells[1]) for cells in rows}
    if unknown:
        # A name no row has means the notice was misread, and a per-100 rate
        # would then pass as a per-unit rate.
        raise ValueError(f"per-100 notice names no listed currency: {sorted(unknown)}")
    for cells in rows:
        if cells[2] != currency:
            continue
        if not RATE.fullmatch(cells[5]):
            return None
        ttm = Decimal(cells[5])
        if _normalize(cells[1]) in per_hundred:
            ttm /= 100
        return ttm if ttm > 0 else None
    return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: Message,
        newurl: str,
    ) -> urllib.request.Request | None:
        return None


def fetch_page(url: str) -> str | None:
    """Fetch a rate page; None when it redirects (no rates for that day)."""
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(url, timeout=30) as response:
            # The page is Shift_JIS even though its meta tag says otherwise.
            return response.read().decode("cp932")
    except urllib.error.HTTPError as error:
        if 300 <= error.code < 400:
            return None
        raise


def fetch_ttm(
    day: date, currency: str, fetch: Callable[[str], str | None] = fetch_page
) -> tuple[date, Decimal]:
    """TTM for day, or for the latest earlier day that quotes the currency."""
    for back in range(LOOKBACK_DAYS + 1):
        rate_day = day - timedelta(days=back)
        html = fetch(URL.format(y=rate_day.year, m=rate_day.month, d=rate_day.day))
        ttm = parse_ttm(html, currency) if html is not None else None
        if ttm is not None:
            return rate_day, ttm
    raise LookupError(f"no {currency} TTM within {LOOKBACK_DAYS} days before {day}")


def _currency(text: str) -> str:
    if not CURRENCY.fullmatch(text):
        raise argparse.ArgumentTypeError(f"want an uppercase ISO 4217 code: {text!r}")
    return text


def _date(text: str) -> date:
    try:
        if len(text) != 10:
            raise ValueError
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"want YYYY-MM-DD: {text!r}") from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Print the MUFG TTM, in yen per currency unit, for each date."
    )
    parser.add_argument("--currency", required=True, type=_currency)
    parser.add_argument("dates", nargs="+", type=_date, help="YYYY-MM-DD")
    args = parser.parse_args(argv)
    for day in sorted(set(args.dates)):
        try:
            rate_day, ttm = fetch_ttm(day, args.currency)
        except (LookupError, ValueError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
        print(f"{day}\t{rate_day}\t{ttm:f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
