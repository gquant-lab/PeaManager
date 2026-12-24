"""
Return calculations on tiny made-up data, where the expected result can be
worked out by hand. Django runs them on an empty temporary database: the real
data is never touched.

Run with: python manage.py test quotes
"""
from datetime import date

from django.core.cache import cache
from django.test import TestCase, override_settings

from quotes.market_data_types import DataOrigin
from quotes.models import AccountOwner, FinancialData, FinancialObject, Order, Portfolio

# Consecutive business days (Monday to Thursday)
D0 = date(2025, 1, 3)
D1 = date(2025, 1, 6)
D2 = date(2025, 1, 7)
D3 = date(2025, 1, 8)
D4 = date(2025, 1, 9)


# In-memory cache, so the tests never read or write the real .cache/ folder
@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class ReturnTestCase(TestCase):

    def setUp(self):
        cache.clear()

    def make_stock(self, name="Stock A", prices=None, dividends=None, splits=None):
        """A made-up stock with the given {date: value} prices, dividends and splits."""
        stock = FinancialObject.objects.create(name=name, category="Stock", isin=name[:12], ticker=name[:12])
        for field, rows in (("NAV", prices), ("Dividends", dividends), ("Split", splits)):
            for d, value in (rows or {}).items():
                FinancialData.objects.create(id_object=stock, date=d, field=field, value=value,
                                             origin=DataOrigin.YAHOO)
        return stock

    def make_portfolio(self, orders):
        """A portfolio with orders given as (date, direction, stock, number, price)."""
        owner = AccountOwner.objects.create(name=f"Owner {AccountOwner.objects.count()}")
        ptf = Portfolio.objects.create(owner=owner, name="Test")
        for d, direction, stock, nb, price in orders:
            Order.objects.create(portfolio=ptf, date=d, direction=direction, id_object=stock,
                                 nb_items=nb, price=price, total_fee=0)
        return ptf


class StockReturnTests(ReturnTestCase):

    def test_1_price_return(self):
        stock = self.make_stock(prices={D1: 100, D2: 110})
        self.assertAlmostEqual(stock.get_price_return(D1, D2), 0.10)

    def test_2_dividend_and_total_return(self):
        stock = self.make_stock(prices={D1: 100, D2: 100}, dividends={D2: 2})
        self.assertAlmostEqual(stock.get_div_return(D1, D2), 0.02)
        self.assertAlmostEqual(stock.get_total_return(D1, D2), 0.02)

    def test_3_split_is_not_a_loss(self):
        # 1-for-10 bonus issue on D2: the price falls from 100 to 99,
        # but each old share became 1.1 shares: 99 x 1.1 = 108.9, so +8.9%
        stock = self.make_stock(prices={D1: 100, D2: 99}, splits={D2: 1.1})
        self.assertAlmostEqual(stock.get_price_return(D1, D2), 0.089)

    def test_4_split_before_start_is_ignored(self):
        stock = self.make_stock(prices={D1: 100, D2: 110}, splits={D0: 1.1})
        self.assertAlmostEqual(stock.get_price_return(D1, D2), 0.10)


class PortfolioReturnTests(ReturnTestCase):

    def test_5_value_and_returns_one_stock(self):
        stock = self.make_stock(prices={D1: 100, D2: 102, D3: 101})
        ptf = self.make_portfolio([(D1, "BUY", stock, 10, 100)])
        ptf.get_TS()
        self.assertEqual(list(ptf.ts_val.round(6)), [1000, 1020, 1010])
        self.assertAlmostEqual(ptf.ts_ret[D2], 0.02)
        self.assertAlmostEqual(ptf.ts_ret[D3], 101 / 102 - 1)

    def test_6_return_is_weighted(self):
        # A: 10 x 100 = 1000, B: 5 x 200 = 1000 -> equal weights; A +10%, B flat -> +5%
        # (a third day D3 is needed: with a single return, get_TS's squeeze() gives a number, not a series)
        a = self.make_stock("Stock A", prices={D1: 100, D2: 110, D3: 110})
        b = self.make_stock("Stock B", prices={D1: 200, D2: 200, D3: 200})
        ptf = self.make_portfolio([(D1, "BUY", a, 10, 100), (D1, "BUY", b, 5, 200)])
        ptf.get_TS()
        self.assertAlmostEqual(ptf.ts_ret[D2], 0.05)

    def test_7_sold_stock_no_longer_counts(self):
        # A is sold on D3: from D3 on, only B counts (B +10% on D4, A's -50% is ignored)
        a = self.make_stock("Stock A", prices={D1: 100, D2: 100, D3: 100, D4: 50})
        b = self.make_stock("Stock B", prices={D1: 100, D2: 100, D3: 100, D4: 110})
        ptf = self.make_portfolio([(D1, "BUY", a, 10, 100), (D1, "BUY", b, 10, 100),
                                   (D3, "SELL", a, 10, 100)])
        ptf.get_TS()
        self.assertAlmostEqual(ptf.ts_ret[D4], 0.10)
        self.assertAlmostEqual(ptf.ts_val[D4], 1100)

    def test_8_split_day_is_not_a_loss(self):
        # 10 shares bought at 100; on D2 a 1-for-10 bonus issue, the price falls to 91:
        # 91 x 1.1 = 100.1, so the real move is +0.1%, not -9%
        stock = self.make_stock(prices={D1: 100, D2: 91, D3: 91}, splits={D2: 1.1})
        ptf = self.make_portfolio([(D1, "BUY", stock, 10, 100)])
        ptf.get_TS()
        self.assertAlmostEqual(ptf.ts_ret[D2], 0.001, places=4)
