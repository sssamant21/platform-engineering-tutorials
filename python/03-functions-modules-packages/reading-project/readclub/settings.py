def get_days(options, override=None):
    if override is not None:
        if type(override) is not int:
            raise TypeError("days must be an integer")
        days = override
    else:
        try:
            days = int(options.get("READCLUB_DAYS", "7"))
        except ValueError as exc:
            raise ValueError("READCLUB_DAYS must be a whole number") from exc
    if days < 1:
        raise ValueError("days must be positive")
    return days
