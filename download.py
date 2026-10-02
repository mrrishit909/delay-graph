"""Step 1: BTS Reporting Carrier On-Time Performance, June 2026 (every domestic flight of the large US airlines).

    ./venv/bin/python download.py   -> data/raw/On_Time_Reporting_Carrier_On_Time_Performance_(1987_present)_2026_6.csv
"""
import io
import urllib.request
import zipfile
from pathlib import Path

URL = "https://transtats.bts.gov/PREZIP/On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2026_6.zip"
RAW = Path(__file__).parent / "data" / "raw"

if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(URL, timeout=600).read())).extractall(RAW)
