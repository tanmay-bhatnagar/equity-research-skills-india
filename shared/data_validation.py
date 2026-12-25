"""Shared guards. Invalid or unavailable inputs raise ValueError, never default to zero."""
from decimal import Decimal
from math import isfinite, isclose

def number(value):
    """Finite numeric input in the declared unit, with missing values rejected."""
    if isinstance(value,bool):
        raise ValueError("boolean input")
    try:
        result=value if isinstance(value,Decimal) else float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("missing or invalid input") from exc
    if not isfinite(result):
        raise ValueError("nonfinite input")
    return result

def positive(value):
    """Strictly positive denominator or time interval."""
    value=number(value)
    if value<=0:
        raise ValueError("nonpositive denominator or interval")
    return value

def comparable(units):
    """Require matching nonempty unit labels before aggregation."""
    units=list(units)
    if len(set(units))!=1 or not str(units[0] or '').strip() or units[0]=='NA':
        raise ValueError("incompatible units")
    return units[0]

def reconcile(total, parts, tolerance=0):
    """Check a disclosed total against components with an explicit absolute rounding allowance."""
    parts=list(map(number,parts))
    if not parts:
        raise ValueError("no components")
    return isclose(number(total),sum(parts),rel_tol=0,abs_tol=number(tolerance))
