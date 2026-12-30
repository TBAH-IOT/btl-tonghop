"""python -m tools.doctor — safe even before dependencies are installed."""

import json
from src.diagnostics import environment_report

if __name__ == "__main__":
    print(json.dumps(environment_report(), ensure_ascii=False, indent=2))
