import os
from .arguments import make_parser
from .goals import daily_goal
from .settings import get_days

def main(argv=None, environ=None):
    parser = make_parser()
    args = parser.parse_args(argv)
    options = os.environ if environ is None else environ
    try:
        days = get_days(options, override=args.days)
        goal = daily_goal(args.pages, days=days)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Read {goal} pages per day for {days} days.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
