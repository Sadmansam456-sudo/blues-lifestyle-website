import re
from decimal import Decimal, ROUND_HALF_UP

MONEY = Decimal("0.01")
_BD_MOBILE = re.compile(r"^\+8801[3-9]\d{8}$")


def money(value):
    """Round to 2 decimal places (BDT), half-up."""
    return Decimal(str(value)).quantize(MONEY, rounding=ROUND_HALF_UP)


def normalise_mobile(raw):
    """Return a Bangladesh mobile as +8801XXXXXXXXX, or raise ValueError.

    Accepts 01712345678, 8801712345678, +8801712345678, 1712345678 and
    versions with spaces or dashes. This is the customer identity key.
    """
    digits = re.sub(r"\D", "", str(raw or ""))
    if digits.startswith("880"):
        digits = digits[3:]
    elif digits.startswith("0"):
        digits = digits[1:]
    number = "+880" + digits
    if not _BD_MOBILE.match(number):
        raise ValueError(f"Not a valid Bangladesh mobile number: {raw!r}")
    return number
