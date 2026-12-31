"""Bounded exact inputs, round half up only at presentation."""

from decimal import Decimal
from fractions import Fraction
import re


def amount(v):
    if type(v) not in (int, str, Decimal) or not re.fullmatch(
        r"-?[0-9]{1,12}(?:\.[0-9]{1,6})?", str(v)
    ):
        raise ValueError("expected plain decimal")
    return Fraction(str(v))


def show(v):
    cents = int(abs(v) * 100 + Fraction(1, 2))
    return ("-" if v < 0 and cents else "") + f"{cents//100}.{cents%100:02d}"
