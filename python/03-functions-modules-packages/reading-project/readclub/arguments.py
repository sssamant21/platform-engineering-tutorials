import argparse

def make_parser():
    parser = argparse.ArgumentParser(
        prog="readclub", description="Calculate a daily reading goal",
        allow_abbrev=False,
    )
    parser.add_argument("pages", type=int, help="pages remaining")
    parser.add_argument("--days", type=int, help="number of reading days")
    return parser
