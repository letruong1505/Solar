"""Đọc số tiền VND thành chữ (tiếng Việt)."""
from __future__ import annotations

_D = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
_UNITS = ["", " nghìn", " triệu", " tỷ"]


def _three(n: int, full: bool) -> str:
    """Đọc nhóm 3 chữ số; full=True nếu phía trước còn nhóm khác (đọc 'không trăm')."""
    tr, ch, dv = n // 100, (n // 10) % 10, n % 10
    parts = []
    if tr or full:
        parts.append(f"{_D[tr]} trăm")
    if ch > 1:
        parts.append(f"{_D[ch]} mươi")
    elif ch == 1:
        parts.append("mười")
    elif dv and (tr or full):
        parts.append("lẻ")
    if dv:
        if ch > 1 and dv == 1:
            parts.append("mốt")
        elif ch >= 1 and dv == 5:
            parts.append("lăm")
        else:
            parts.append(_D[dv])
    return " ".join(parts)


def vnd_in_words(amount: int) -> str:
    n = int(round(amount))
    if n < 0:
        return "âm " + vnd_in_words(-n)
    if n == 0:
        return "Không đồng"
    groups = []
    while n:
        groups.append(n % 1000)
        n //= 1000
    out = []
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if g == 0:
            continue
        full = i < len(groups) - 1
        unit = _UNITS[i % 4] if i < 4 else _UNITS[i % 3 + 1]
        if i >= 4:  # nghìn tỷ, triệu tỷ ...
            unit = {4: " nghìn tỷ", 5: " triệu tỷ"}.get(i, "")
        out.append(_three(g, full) + unit)
    s = " ".join(out).strip()
    return s[0].upper() + s[1:] + " đồng"
