from abc import ABC, abstractmethod
from datetime import date
from typing import List, Tuple, Optional

from quotes.market_data_types import DataOrigin

class DataSourceResult:
    """
    Container for data fetched from a source
    """

    def __init__(self, prices: List[Tuple[date, float]], dividends: List[Tuple[date, float]], source_name: DataOrigin,
                 splits: Optional[List[Tuple[date, float]]] = None):
        self.prices = prices
        self.dividends = dividends
        self.source_name = source_name
        # (split date, ratio), e.g. (2026-06-08, 1.1) for a 1-for-10 bonus share issue
        self.splits = splits or []

class DataSource(ABC):
    """
    Abstract base class for data sources
    """

    @abstractmethod
    def fetch_historical_data(self, ticker: str) -> Optional[DataSourceResult]:
        """Fetch all historical data for a ticker"""
        pass

    @abstractmethod
    def fetch_incremental_data(self, ticker: str, since_date: date) -> Optional[DataSourceResult]:
        """Fetch data since a specific date"""
        pass

    @abstractmethod
    def get_source_name(self) -> DataOrigin:
        """Return the name of this data source"""
        pass