"""
FinancialObject model - represents stocks, ETFs, indices, etc.
"""
from typing import Iterable, Optional
from django.db import models
from datetime import date, datetime, time
import logging

logger = logging.getLogger(__name__)

class FinancialObject(models.Model):
    
    class ObjectType(models.TextChoices):
        STOCK = "Stock"
        INDEX = "Index"
        ETF = "ETF"
        ETFShare = "ETFShare"

    name = models.CharField(max_length=100)
    category = models.CharField(max_length=10, choices=ObjectType.choices)
    isin = models.CharField(max_length=12)
    ticker = models.CharField(max_length=12, blank=True, null=True)

    def __str__(self):
        return f"{self.category} - {self.name}"

    def get_latest_available_nav(self):
        """
        Date of the most recent stored price (NAV rows only, not dividends or splits).
        """
        from .financial_data import FinancialData
        from quotes.market_data_types import TimeSeriesField

        return (FinancialData.objects
                .filter(id_object=self.id, field=TimeSeriesField.NAV)
                .order_by("-date")
                .values_list("date", flat=True)
                .first())

    def get_split_factor(self, after: date, until: date) -> float:
        """
        Product of the split ratios dated after `after` and up to `until`.
        E.g. 1.1 for one 1-for-10 bonus share issue: a price from before it,
        divided by 1.1, is comparable with prices after it.
        """
        from .financial_data import FinancialData

        factor = 1.0
        for ratio in FinancialData.objects.filter(id_object=self, field="Split", date__gt=after,
                                                  date__lte=until).values_list("value", flat=True):
            factor *= ratio
        return factor

    def get_price_return(self, start_date: date, end_date: date | None = None) -> float | None:
        """
        Get Price Return between 2 dates
        """
        from .financial_data import FinancialData

        if end_date is None:
            end_date = datetime.today().date()

        ini = FinancialData.objects.filter(
            id_object=self,
            date__gte=start_date,
            field="NAV",
            origin="Yahoo Finance").order_by("date").values_list("date", "value").first()

        end = FinancialData.objects.filter(
            id_object=self,
            date__lte=end_date,
            field="NAV",
            origin="Yahoo Finance").order_by("-date").values_list("date", "value").first()

        if ini is None or end is None:
            return None

        (ini_date, ini_nav), (end_date, end_nav) = ini, end
        # A split in between lowers the price but not the holder's wealth
        return end_nav * self.get_split_factor(ini_date, end_date) / ini_nav - 1
    
    def get_div_return(self, start_date: date, end_date: date | None = None) -> float | None:
        """
        Get Dividend Return between 2 dates
        """
        from .financial_data import FinancialData

        if end_date is None:
            end_date = datetime.today().date()

        divs = FinancialData.objects.filter(
            id_object=self, 
            date__gte=start_date, 
            date__lte=end_date, 
            field="Dividends", 
            origin="Yahoo Finance").values_list("value", flat=True)

        total_divs = sum(divs)

        ini_nav = FinancialData.objects.filter(
            id_object=self, 
            date__gte=start_date, 
            field="NAV", 
            origin="Yahoo Finance").order_by("date").values_list("value", flat=True).first()
        
        if ini_nav is None:
            return None
        
        return total_divs / ini_nav
    
    def get_total_return(self, start_date: date, end_date: date | None = None) -> float | None:
        """
        Get Total Return between 2 dates
        """
        price_return = self.get_price_return(start_date, end_date)
        div_return = self.get_div_return(start_date, end_date)

        if price_return is None or div_return is None:
            return None
        
        return price_return + div_return