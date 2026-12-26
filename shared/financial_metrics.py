"""Like-for-like inputs only. Percentages use percentage units. Round at display."""
from data_validation import number as _n, positive as _p

def growth(current, prior):
    """QoQ or YoY growth (%) from a positive comparable base, including reported EPS growth."""
    return 100*(_n(current)/_p(prior)-1)

def cagr(start, end, years):
    """Historical compound annual growth rate (CAGR %) over elapsed years between positive observations."""
    return 100*((_p(end)/_p(start))**(1/_p(years))-1)

def required_growth(actual, published_target, years):
    """Required CAGR (%) from an actual to a published target over remaining years, never a forecast."""
    return cagr(actual,published_target,years)

def margin(profit, revenue):
    """Gross, EBITDA, EBIT or PAT margin (%) using matching profit and revenue."""
    return 100*_n(profit)/_p(revenue)

def pp_change(current_pct, previous_pct):
    """Percentage point change in rates or margins."""
    return _n(current_pct)-_n(previous_pct)

def roe(pat, average_equity):
    """Return on equity (ROE %) using annual attributable PAT and average matching equity."""
    return margin(pat,average_equity)

def roce(ebit, average_capital_employed):
    """Return on capital employed (ROCE %) using annual EBIT and average capital employed."""
    return margin(ebit,average_capital_employed)

def net_debt(debt, cash):
    """Interest-bearing debt less available cash and equivalents in matching currency units."""
    return _n(debt)-_n(cash)

def net_leverage(net_debt_amount, ebitda):
    """Net debt divided by positive trailing annual EBITDA (x)."""
    return _n(net_debt_amount)/_p(ebitda)

def debt_equity(debt, equity):
    """Debt to equity ratio (x) on the same reporting date."""
    return _n(debt)/_p(equity)

def interest_cover(ebit, interest):
    """Interest coverage (x) using EBIT and interest expense as a positive amount."""
    return _n(ebit)/_p(interest)

def working_capital(current_assets, current_liabilities):
    """Net working capital equals current assets less current liabilities."""
    return _n(current_assets)-_n(current_liabilities)

def turnover_days(average_balance, period_flow, days):
    """DSO, DIO, DPO or working capital days using matching sales, costs, purchases or revenue and period length."""
    return _n(average_balance)*_p(days)/_p(period_flow)

def cash_cycle(dso, dio, dpo):
    """Cash conversion cycle (CCC days) equals receivable plus inventory less payable days."""
    return _n(dso)+_n(dio)-_n(dpo)

def cash_conversion(cfo, pat):
    """Cash conversion (%) equals operating cash flow divided by positive PAT."""
    return margin(cfo,pat)

def free_cash_flow(cfo, cash_capex):
    """Free cash flow (FCF) equals CFO less cash capex supplied as positive spend."""
    if _n(cash_capex)<0:
        raise ValueError("capex sign")
    return _n(cfo)-_n(cash_capex)

def utilisation(output, available_capacity):
    """Capacity utilisation (%) for the same product, unit and time period."""
    return margin(output,available_capacity)

def market_share(player, market):
    """Player share (%) of matching industry sales or volumes."""
    return margin(player,market)

def profit_share(segment_profit, pool_profit):
    """Profit pool share (%) using matching profit definitions and a positive total after eliminations."""
    return margin(segment_profit,pool_profit)

def component_share(parts, whole):
    """Share (%) of one or more non-overlapping disclosed components within their matching total, e.g. export or non-MoD order book."""
    items = parts if isinstance(parts, (list, tuple)) else [parts]
    values = list(map(_n, items))
    if not values or min(values) < 0:
        raise ValueError("component sign")
    if sum(values) > _p(whole):
        raise ValueError("components exceed total")
    return 100*sum(values)/_p(whole)

def total(values):
    """Sum of non-overlapping comparable observations, including disclosed capex plans."""
    from math import fsum
    if not values:
        raise ValueError("empty sample")
    from decimal import Decimal
    parts=list(map(_n,values))
    return sum(parts) if any(isinstance(v,Decimal) for v in parts) else fsum(parts)

def asset_turnover(revenue, average_assets):
    """Asset turnover (x) equals annual revenue divided by average total assets."""
    return _n(revenue)/_p(average_assets)

def capex_intensity(capex, revenue):
    """Capex to revenue (%) using positive investment spend for the same period."""
    if _n(capex)<0:
        raise ValueError("capex sign")
    return margin(capex,revenue)

def market_cap(price, shares):
    """Market capitalisation equals dated price times contemporaneous shares outstanding."""
    return _p(price)*_p(shares)

def price_earnings(price, eps):
    """P/E multiple (x) using dated price and positive reported earnings per share on a comparable basis."""
    return _p(price)/_p(eps)

def enterprise_value(equity_value, net_debt_amount, signed_adjustments):
    """EV equals market cap plus net debt and explicit signed adjustments for other claims and assets."""
    return _p(equity_value)+_n(net_debt_amount)+_n(signed_adjustments)

def ev_multiple(ev, operating_measure):
    """EV/EBITDA or EV/sales (x) using a positive matching enterprise operating measure."""
    return _n(ev)/_p(operating_measure)

def difference(end, start):
    """Absolute change or standalone quarter from comparable cumulative amounts."""
    return _n(end)-_n(start)

def convert_units(value, factor):
    """Rescale an observation using a verified positive unit conversion factor."""
    return _n(value)*_p(factor)
