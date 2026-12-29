def daily_goal(pages, *, days=7):
    if type(pages) is not int or type(days) is not int:
        raise TypeError("Use whole numbers")
    if pages < 0 or days < 1:
        raise ValueError("Check pages and days")
    return (pages + days - 1) // days
