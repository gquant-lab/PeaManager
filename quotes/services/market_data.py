"""
Keeps market data (prices, dividends) in the database up to date.
"""
import logging
from datetime import timedelta

from django.db import transaction

logger = logging.getLogger(__name__)

# Each refresh re-reads this many days before the last stored price, to pick up
# data Yahoo adds or corrects after the fact (late dividends, missing days...).
LOOKBACK_DAYS = 30


def refresh_instrument(fin_obj, full=False):
    """
    Updates time series.
    full=True: re-read the whole Yahoo history and rewrite it (one-off correction).
    """
    from quotes.models.financial_data import FinancialData
    from quotes.data_sources.manager import DataSourceManager

    manager = DataSourceManager()
    last_date = fin_obj.get_latest_available_nav()

    if full or last_date is None:
        logger.info(f"Fetching historical data for {fin_obj.ticker}")
        result = manager.fetch_historical_data(fin_obj.ticker)
    else:
        start_date = last_date - timedelta(days=LOOKBACK_DAYS)
        logger.info(f"Fetching data for {fin_obj.ticker} since {start_date} (last price {last_date})")
        result = manager.fetch_incremental_data(fin_obj.ticker, start_date)

    if not result:
        logger.warning(f"No data fetched for {fin_obj.ticker}")
        return

    # All or nothing: if saving fails, the instrument's rows stay as they were
    with transaction.atomic():
        if full:
            # Dividends and splits Yahoo no longer has (e.g. BNP 2020, cancelled) must go:
            # delete this source's ones, the full re-read below writes them back.
            # Prices are not deleted: every date Yahoo has is overwritten anyway,
            # and the few it dropped (TRV.PA 2022) are kept.
            FinancialData.objects.filter(id_object=fin_obj, origin=result.source_name,
                                         field__in=["Dividends", "Split"]).delete()
        _save_rows(fin_obj, "NAV", result.prices, result.source_name)
        _save_rows(fin_obj, "Dividends", result.dividends, result.source_name)
        _save_rows(fin_obj, "Split", result.splits, result.source_name)


def _save_rows(fin_obj, field, rows, origin):
    """
    Save (date, value) rows for one instrument and one field:
    - a new date is inserted;
    - an existing row from the same origin is updated with the new value
      (picks up corrections made by the source);
    - an existing row from another origin (Amundi, FT, manual entry...) is never touched.
    """
    from quotes.models.financial_data import FinancialData

    if not rows:
        return

    # Dates in this batch already stored from another origin: leave them as they are.
    # Only the batch's date range is looked up, not the whole history.
    protected_dates = set(FinancialData.objects
                          .filter(id_object=fin_obj, field=field, date__gte=min(d for d, _ in rows))
                          .exclude(origin=origin)
                          .values_list("date", flat=True))

    data = [
        FinancialData(id_object=fin_obj, date=date_val, field=field, value=value, origin=origin)
        for date_val, value in rows
        if date_val not in protected_dates
    ]

    if data:
        # One statement: insert new dates, replace the value of existing ones
        FinancialData.objects.bulk_create(
            data,
            update_conflicts=True,
            unique_fields=["id_object", "date", "field"],
            update_fields=["value"],
        )
    logger.info(f"Saved {len(data)} {field} records for {fin_obj.ticker} (new or updated), "
                f"{len(rows) - len(data)} kept from another source")


def refresh_all(fin_objs):
    """
    Refresh every given instrument, one after another.
    """
    for fin_obj in fin_objs:
        refresh_instrument(fin_obj)
