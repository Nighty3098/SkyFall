"""
WiGLE Wi-Fi MAC Vendor Lookup Tool

Downloads the official IEEE OUI database (oui.csv), maps 6-character MAC
prefixes from a WiGLE CSV export to their hardware manufacturers, and
saves the enriched dataset to a new CSV file.

Usage:
    python3 get_vendors_for_db.py

Inputs:
    - Input CSV path: Path to the raw WiGLE Wi-Fi CSV file.
    - Output CSV path: Destination path for the processed CSV file.

Dependencies:
    - pandas
"""

import urllib.request
from pathlib import Path

import pandas as pd

source = "https://standards-oui.ieee.org/oui/oui.csv"
oui_db = Path("../data/oui.csv")


def download_vendors_db():
    try:
        if oui_db.is_file():
            oui_db.unlink()
            print("Old file deleted:", oui_db)
            download_vendors_db()
        else:
            req = urllib.request.Request(
                source,
                headers={
                    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"
                    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                },
            )
            with (
                urllib.request.urlopen(req) as response,
                open(oui_db, "wb") as out_file,
            ):
                out_file.write(response.read())
            print("Downloaded: ", oui_db)
    except Exception as e:
        print(e)


def load_vendors_dict():
    df_oui = pd.read_csv(oui_db, dtype={"Assignment": str}).drop_duplicates(
        subset=["Assignment"]
    )
    return dict(zip(df_oui["Assignment"].str.upper(), df_oui["Organization Name"]))


def get_vendor(mac, vendors_dict):
    prefix = str(mac).replace(":", "")[:6].upper()
    return vendors_dict.get(prefix, "Unknown")


def process_wifi_map(input_file, output_file):
    try:
        vendors_dict = load_vendors_dict()

        with open(input_file, encoding="utf-8", errors="ignore") as f:
            first_line = f.readline().strip()

        has_wigle_header = first_line.startswith("WigleWifi")
        skip = 1 if has_wigle_header else 0

        df = pd.read_csv(input_file, sep=",", skiprows=skip)
        df["Vendor"] = df["MAC"].apply(get_vendor, args=(vendors_dict,))
        df.to_csv(output_file, index=False)

        print(f"Finished! Saved to {output_file}")
    except FileNotFoundError:
        print(f"Error: File {input_file} not found.")
    except Exception as e:
        print(f"An error occurred: {e}")


if __name__ == "__main__":
    print("Works with wigle csv db")
    download_vendors_db()
    input_path = input("INPUT CSV: ")
    output_path = input("OUTPUT CSV: ")
    process_wifi_map(input_path, output_path)
