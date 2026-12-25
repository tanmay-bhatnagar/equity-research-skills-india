"""Measures for companies with order-based revenues."""
from data_validation import number as _n, positive as _p

def book_to_revenue(book, revenue):
    """Order book / annual revenue (x). Use comparable scope and currency. This is not a delivery forecast."""
    value = _n(book)
    if value < 0:
        raise ValueError('Negative backlog')
    return value / _p(revenue)
