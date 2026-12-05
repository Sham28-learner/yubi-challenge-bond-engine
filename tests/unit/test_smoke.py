"""Initial smoke test verifying package import and Python 3.12 environment."""

import sys
from decimal import Decimal
from fractions import Fraction

import bondengine


def test_package_import_and_python_version() -> None:
    assert bondengine.__version__ == "0.1.0"
    assert sys.version_info[:2] == (3, 12)


def test_exact_numeric_primitives_available() -> None:
    # Sanity check for D-003: Decimal + Fraction exact arithmetic
    assert Decimal("0.1") + Decimal("0.2") == Decimal("0.3")
    assert Fraction(30, 360) == Fraction(1, 12)
