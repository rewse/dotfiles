from __future__ import annotations

import importlib.util
import subprocess
import sys
import unittest
import urllib.error
from datetime import date
from decimal import Decimal
from email.message import Message
from pathlib import Path
from types import ModuleType
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "dot_agents/skills/gnucash/scripts/mufg_ttm.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("mufg_ttm", SCRIPT)
    if spec is None or spec.loader is None:
        raise AssertionError("cannot load MUFG TTM script")
    module = importlib.util.module_from_spec(spec)
    sys.modules["mufg_ttm"] = module
    spec.loader.exec_module(module)
    return module


# Dummy rates in the page's shape: most rows lack their <tr> start tag, and
# the notice lists per-100 currencies by Japanese name with fullwidth marks.
PAGE = """<html><body>
<p><font color="#FF0000"><strong>公表相場は､原則､1通貨単位の円相場ですが､以下通貨のみ100通貨単位の円相場です。</strong></font><br />
<strong>インドネシア･ルピア､韓国ウォン</strong><br />
dummy footnote</p>
<table class="data-table5">
\t<tr class="s">
\t\t<th>Currency</th>
\t\t<th>TTM</th>
\t</tr>
\t<!-- BEGIN rate -->
\t<tr>
\t\t<td>US Dollar</td>
\t\t<td>米ドル</td>
\t\t<td class="t_center">USD</td>
\t\t<td class="t_right">151.55</td>
\t\t<td class="t_right">149.55</td>
\t\t<td class="t_right">150.55</td>
\t</tr>
\t\t<td>Malaysian Ringgit</td>
\t\t<td>マレーシア・リンギット</td>
\t\t<td class="t_center">MYR</td>
\t\t<td class="t_right">unquoted</td>
\t\t<td class="t_right">unquoted</td>
\t\t<td class="t_right">unquoted</td>
\t</tr>
\t\t<td>Korean Won</td>
\t\t<td>韓国ウォン</td>
\t\t<td class="t_center">KRW</td>
\t\t<td class="t_right">12.69</td>
\t\t<td class="t_right">11.69</td>
\t\t<td class="t_right">12.19</td>
\t</tr>
\t\t<td>Indonesian Rupiah</td>
\t\t<td>インドネシア・ルピア</td>
\t\t<td class="t_center">IDR</td>
\t\t<td class="t_right">0.92</td>
\t\t<td class="t_right">0.86</td>
\t\t<td class="t_right">0.89</td>
\t</tr>
</table>
</body></html>
"""

BASE = "https://www.murc-kawasesouba.jp/fx/past_3month_result.php"


class MufgTtmTest(unittest.TestCase):
    module: ModuleType

    @classmethod
    def setUpClass(cls) -> None:
        cls.module = load_script()

    def test_parse_ttm_reads_currency_row(self):
        self.assertEqual(self.module.parse_ttm(PAGE, "USD"), Decimal("150.55"))

    def test_parse_ttm_divides_per_hundred_currencies(self):
        self.assertEqual(self.module.parse_ttm(PAGE, "KRW"), Decimal("0.1219"))

    def test_parse_ttm_matches_halfwidth_names_in_notice(self):
        # The notice writes the name with a halfwidth middle dot.
        self.assertEqual(self.module.parse_ttm(PAGE, "IDR"), Decimal("0.0089"))

    def test_parse_ttm_without_notice_raises(self):
        page = PAGE.replace("以下通貨のみ100通貨単位の円相場です。", "dummy")
        with self.assertRaises(ValueError):
            self.module.parse_ttm(page, "USD")

    def test_parse_ttm_notice_names_must_be_in_table(self):
        # An unexpected separator joins the names into one that no row has,
        # which would leave KRW at its per-100 rate.
        page = PAGE.replace(
            "インドネシア･ルピア､韓国ウォン", "インドネシア･ルピア,韓国ウォン"
        )
        with self.assertRaises(ValueError):
            self.module.parse_ttm(page, "KRW")

    def test_fetch_page_treats_redirect_as_unpublished(self):
        redirect = urllib.error.HTTPError(
            f"{BASE}?y=2099&m=1&d=4",
            302,
            "Found",
            Message(),
            None,
        )
        opener = mock.Mock()
        opener.open.side_effect = redirect
        with mock.patch.object(
            self.module.urllib.request, "build_opener", return_value=opener
        ) as build:
            self.assertIsNone(self.module.fetch_page(f"{BASE}?y=2099&m=1&d=4"))
        self.assertIs(build.call_args.args[0], self.module._NoRedirect)
        handler = self.module._NoRedirect()
        self.assertIsNone(
            handler.redirect_request(None, None, 302, "Found", {}, f"{BASE}?caution=1")
        )

    def test_parse_ttm_unquoted_or_missing_is_none(self):
        self.assertIsNone(self.module.parse_ttm(PAGE, "MYR"))
        self.assertIsNone(self.module.parse_ttm(PAGE, "TWD"))
        self.assertIsNone(self.module.parse_ttm("<html>caution</html>", "USD"))

    def test_fetch_ttm_walks_back(self):
        urls: list[str] = []

        def fetch(url: str) -> str | None:
            urls.append(url)
            return PAGE if url.endswith("y=2099&m=1&d=2") else None

        # 2099-01-04 is a Sunday; Friday 2099-01-02 has rates.
        self.assertEqual(
            self.module.fetch_ttm(date(2099, 1, 4), "USD", fetch),
            (date(2099, 1, 2), Decimal("150.55")),
        )
        self.assertEqual(
            urls,
            [f"{BASE}?y=2099&m=1&d={d}" for d in (4, 3, 2)],
        )

    def test_fetch_ttm_gives_up_after_seven_days(self):
        calls: list[str] = []

        def fetch(url: str) -> str | None:
            calls.append(url)
            return PAGE

        with self.assertRaises(LookupError):
            self.module.fetch_ttm(date(2099, 1, 4), "TWD", fetch)
        self.assertEqual(len(calls), 8)

    def test_cli_rejects_bad_currency(self):
        for code in ("usd", "US", "USDX"):
            with self.subTest(code=code):
                result = subprocess.run(
                    [sys.executable, str(SCRIPT), "--currency", code, "2099-01-02"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
