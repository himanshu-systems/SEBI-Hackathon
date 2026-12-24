"""Today, in India. Servers run on UTC, where it is still yesterday until 5:30 in the Indian morning."""
import datetime as dt

INDIA = dt.timezone(dt.timedelta(hours=5, minutes=30), "IST")


def today() -> dt.date:
    return dt.datetime.now(INDIA).date()
