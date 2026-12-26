"""Name and phone normalisation and name similarity, with no third-party libraries."""

import re

NO_PHONE = {"", "no", "none", "nan", "no phone", "n/a", "0", "0000000000"}


def norm_name(value) -> str:
    text = "" if value is None else str(value)
    text = re.sub(r"[^A-Z0-9 ]", " ", text.upper().replace(",", " "))
    return " ".join(text.split())


def sorted_tokens(value) -> str:
    """Name parts in alphabetical order, ignoring single letters (initials)."""
    return " ".join(sorted(t for t in norm_name(value).split() if len(t) > 1))


def norm_phone(value, country_code: str = "999", national_digits: int = 9) -> str:
    """Return the first usable number in international form, or '' when none is usable.

    Handles leading zeros, numbers already carrying the country code, numbers that lost
    their leading zero in a spreadsheet, '.0' endings, spaces, and several numbers in one cell.
    """
    text = "" if value is None else str(value).strip()
    text = re.sub(r"\.0$", "", text)
    if text.lower() in NO_PHONE:
        return ""
    full = len(country_code) + national_digits
    for part in re.split(r"[/,;&]+|\s{2,}", text):
        d = re.sub(r"\D", "", part)
        if not d or set(d) == {"0"}:
            continue
        if d.startswith(country_code) and len(d) == full:
            return d
        if d.startswith("0") and len(d) == national_digits + 1:
            return country_code + d[1:]
        if len(d) == national_digits:
            return country_code + d
    return ""


def jaro_winkler(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    window = max(len(a), len(b)) // 2 - 1
    a_flags, b_flags = [False] * len(a), [False] * len(b)
    matches = 0
    for i, ch in enumerate(a):
        lo, hi = max(0, i - window), min(i + window + 1, len(b))
        for j in range(lo, hi):
            if not b_flags[j] and b[j] == ch:
                a_flags[i] = b_flags[j] = True
                matches += 1
                break
    if not matches:
        return 0.0
    a_m = [c for c, f in zip(a, a_flags) if f]
    b_m = [c for c, f in zip(b, b_flags) if f]
    transpositions = sum(x != y for x, y in zip(a_m, b_m)) / 2
    jaro = (matches / len(a) + matches / len(b) + (matches - transpositions) / matches) / 3
    prefix = 0
    for x, y in zip(a[:4], b[:4]):
        if x != y:
            break
        prefix += 1
    return jaro + prefix * 0.1 * (1 - jaro)


def name_score(a, b) -> float:
    """Similarity from 0 to 100, taking the better of the raw and the sorted-token comparison."""
    na, nb = norm_name(a), norm_name(b)
    if not na or not nb:
        return float("nan")
    return round(100 * max(jaro_winkler(na, nb), jaro_winkler(sorted_tokens(a), sorted_tokens(b))), 1)


def name_category(a, b, threshold: float = 85) -> str:
    """How two names relate: exact, reordered, likely the same person, or a different person."""
    na, nb = norm_name(a), norm_name(b)
    if not na or not nb:
        return "Name missing"
    if na == nb:
        return "Exact match"
    if sorted_tokens(a) == sorted_tokens(b):
        return "Same names, different order"
    ta, tb = set(sorted_tokens(a).split()), set(sorted_tokens(b).split())
    if ta and tb and (ta <= tb or tb <= ta):
        return "Likely same person (name part missing)"
    if name_score(a, b) >= threshold:
        return "Likely same person (spelling)"
    return "Different person"
