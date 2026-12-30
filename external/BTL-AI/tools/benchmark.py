"""python -m tools.benchmark [--seconds 10] [--config ...]."""

import sys
from src.app import main

if __name__ == "__main__":
    raise SystemExit(main(["benchmark", *sys.argv[1:]]))
