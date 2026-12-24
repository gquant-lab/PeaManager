from django.core.management.base import BaseCommand, CommandError
from quotes.models import FinancialObject
from quotes.services.market_data import refresh_instrument

class Command(BaseCommand):
    help="Download from YF api all necessary data to get portfolio time series"

    def add_arguments(self, parser):
        parser.add_argument("--full", action="store_true",
                            help="Re-read the whole history and rewrite stored Yahoo data")

    def handle(self, *args, **options):

        # Step 1: get all Financial Objects currently declared in DB
        fin_objs = FinancialObject.objects.all()

        # Step 2: is first time or not?
        for fin_obj in fin_objs:
            print(fin_obj.name)
            refresh_instrument(fin_obj, full=options["full"])
