"""
Keeps market data (prices, dividends) in the database up to date.
"""
import logging
from datetime import timedelta

logger = logging.getLogger(__name__)

# Each refresh re-reads this many days before the last stored price, to pick up
# data Yahoo adds or corrects after the fact (late dividends, missing days...).
LOOKBACK_DAYS = 30


def refresh_instrument(fin_obj):
    """
    Updates time series
    """
    from quotes.models.financial_data import FinancialData
    from quotes.data_sources.manager import DataSourceManager

    manager = DataSourceManager()
    last_date = fin_obj.get_latest_available_nav()

    if last_date is None:
        logger.info(f"Fetching historical data for {fin_obj.ticker}")
        result = manager.fetch_historical_data(fin_obj.ticker)
    else:
        start_date = last_date - timedelta(days=LOOKBACK_DAYS)
        logger.info(f"Fetching data for {fin_obj.ticker} since {start_date} (last price {last_date})")
        result = manager.fetch_incremental_data(fin_obj.ticker, start_date)

    if not result:
        logger.warning(f"No data fetched for {fin_obj.ticker}")
        return

    # Save prices to database
    price_data = []
    for date_val, price_val in result.prices:
        price_data.append(FinancialData(
            id_object=fin_obj,
            date=date_val,
            field="NAV",
            value=price_val,
            origin=result.source_name.value
        ))

    if price_data:
        created = FinancialData.objects.bulk_create(price_data, ignore_conflicts=True)
        logger.info(f"Saved {len(created)} new price records for {fin_obj.ticker} (skipped duplicates)")

    # Save dividends to database
    div_data = []
    for date_val, div_val in result.dividends:
        div_data.append(
            FinancialData(
                id_object=fin_obj,
                date=date_val,
                field="Dividends",
                value=div_val,
                origin=result.source_name.value
            )
        )

    if div_data:
        created = FinancialData.objects.bulk_create(div_data, ignore_conflicts=True)
        logger.info(f"Saved {len(created)} new dividend records for {fin_obj.ticker} (skipped duplicates)")


def refresh_all(fin_objs):
    """
    Refresh every given instrument, one after another.
    """
    for fin_obj in fin_objs:
        refresh_instrument(fin_obj)
