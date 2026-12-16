def parse_year(date: str | None) -> int | None:
    """'2010-07-15' -> 2010; empty or malformed -> None."""
    if not date or len(date) < 4 or not date[:4].isdigit():
        return None
    return int(date[:4])
