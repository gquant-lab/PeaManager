"""
Shared enumerations, used both by the models (as field choices) and by the
data sources (to tag where fetched data comes from).

Values are stored as-is in the database: renaming a value needs a data migration.
"""
from django.db import models


class DataOrigin(models.TextChoices):
    YAHOO = "Yahoo Finance", "Yahoo Finance"
    AMUNDI = "Amundi", "Amundi"  # fund issuer data (incl. ex-Lyxor funds), e.g. official NAV history
    FT = "Financial Times", "Financial Times"


class TimeSeriesField(models.TextChoices):
    NAV = "NAV", "NAV"
    DIVIDENDS = "Dividends", "Dividends"
    SPLIT = "Split", "Split"  # value = ratio, e.g. 1.1 for a 1-for-10 bonus share issue
