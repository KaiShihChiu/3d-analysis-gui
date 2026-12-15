"""Counts in words: "1 row", "2 rows", "1,250 dies" (W3-ui-tabs-f: "1 rows" in Models). Pure functions,
no tkinter."""

_IRREGULAR = {"die": "dies", "TEM": "TEM", "csv": "csv", "series": "series", "care area": "care areas"}


def plural(word: str, n: int) -> str:
    """`word` for a count of `n` ("row" -> "rows" unless n is 1)."""
    if int(n) == 1:
        return word
    if word in _IRREGULAR:
        return _IRREGULAR[word]
    if word.endswith(("s", "x", "ch", "sh")):
        return word + "es"
    if word.endswith("y") and word[-2:-1] not in "aeiou":
        return word[:-1] + "ies"
    return word + "s"


def count(n: int, word: str) -> str:
    """'1 row', '12 rows', '1,250 dies'."""
    return "{:,} {}".format(int(n), plural(word, n))
