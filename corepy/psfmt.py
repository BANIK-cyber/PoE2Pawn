"""Форматирование чисел как в PowerShell с русской локалью.

PowerShell интерполирует double через текущую культуру: разделитель дробной части —
запятая, группы разрядов — неразрывный пробел (U+00A0). Без этого строки вроде
"×1,5" и "1 234%" не совпадут с эталонным ядром.
"""

NBSP = "\u00a0"


def ps_int(x):
    """PowerShell [int] — округление к ближайшему (banker's rounding)."""
    return int(round(float(x)))


def ps_num(x, decimals=0):
    """Аналог "{0:N<decimals>}" с русской культурой."""
    val = float(x)
    if decimals == 0:
        s = f"{val:,.0f}"
    else:
        s = f"{val:,.{decimals}f}"
    return s.replace(",", NBSP).replace(".", ",")


def ps_plain(x, decimals=0):
    """Число без групп разрядов, точка как разделитель (InvariantCulture)."""
    val = float(x)
    s = f"{val:.{decimals}f}" if decimals else f"{val:.0f}"
    return s
