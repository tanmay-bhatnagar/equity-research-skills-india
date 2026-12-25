"""Use approved comparable observations and report sample composition. Never average EPS levels."""
import statistics as _s
from data_validation import number as _n, positive as _p

def mean(values):
    """Arithmetic average of comparable observations with equal weights."""
    return _s.mean(map(_n,values))

def median(values):
    """Peer median including the midpoint of the two central values for an even sample."""
    return _s.median(map(_n,values))

def weighted_mean(values, weights):
    """Weighted average using aligned nonnegative weights with a positive total."""
    v,w=list(map(_n,values)),list(map(_n,weights))
    if len(v)!=len(w) or any(x<0 for x in w):
        raise ValueError("invalid weights")
    return sum(a*b for a,b in zip(v,w))/_p(sum(w))

def rank(value, peers):
    """Descending competition rank within peers including the subject, with ties sharing rank."""
    v,p=_n(value),list(map(_n,peers))
    if v not in p:
        raise ValueError("subject missing")
    return 1+sum(x>v for x in p)

def percentile(values, pct):
    """Distribution percentile from 0 to 100 with inclusive linear interpolation."""
    v=sorted(map(_n,values))
    if not v or not 0<=_n(pct)<=100:
        raise ValueError("invalid sample or percentile")
    i=(len(v)-1)*_n(pct)/100
    k=int(i)
    return v[k]+(i-k)*(v[min(k+1,len(v)-1)]-v[k])

def outlier_flag(value, peers):
    """Flag 1 outside the 1.5 IQR fences for at least four peers, else 0. Never drop automatically."""
    if len(peers)<4:
        raise ValueError("small sample")
    from decimal import Decimal
    scale=Decimal if isinstance(value,Decimal) else int
    a,b=percentile(peers,scale(25)),percentile(peers,scale(75))
    return int(_n(value)<a-3*(b-a)/2 or _n(value)>b+3*(b-a)/2)
