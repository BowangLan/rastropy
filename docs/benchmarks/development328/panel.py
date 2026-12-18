"""Generate a portable comparison using all paired wall times."""

import json
from pathlib import Path

from analysis import series

if __name__ == "__main__":
    records = {f"{row['tier']}.{row['case']}": row for row in series()}
    template = Path(__file__).with_name("template.html").read_text().rstrip()
    print(template.replace("RECORDS", json.dumps(records, sort_keys=True, allow_nan=False)))
