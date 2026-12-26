"""Measures for companies with order-based revenues."""
from data_validation import number as _n, positive as _p

def book_to_revenue(book, revenue):
    """Order book / annual revenue (x). Use comparable scope and currency. This is not a delivery forecast."""
    value = _n(book)
    if value < 0:
        raise ValueError('Negative backlog')
    return value / _p(revenue)

def implied_execution(opening_book, inflow, closing_book):
    """Implied order-book execution equals opening backlog plus order inflow less closing backlog. Includes cancellations and price changes; not reported revenue."""
    values = [_n(opening_book), _n(inflow), _n(closing_book)]
    if min(values) < 0:
        raise ValueError('Negative backlog or inflow')
    return values[0] + values[1] - values[2]
