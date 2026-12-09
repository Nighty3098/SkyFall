"""
Wi-Fi Access Point Location Estimator & Deduplicator (WiGLE CSV Format).

Preserves all original WiGLE CSV columns and metadata header, filters out
low-accuracy GPS readings, merges dual-band/multi-SSID duplicates by base MAC
and SSID, updates CurrentLatitude/CurrentLongitude with weighted centroid
coordinates, and appends summary columns (BASE_MAC, MAC_LIST, Samples).
"""

from pathlib import Path

import pandas as pd


def process_ap_group(group_df: pd.DataFrame) -> pd.Series:
    """
    Deduplicate an AP group, update coordinates via weighted centroid,
    and append metadata.
    """
    best_row = (
        group_df.sort_values(by=["RSSI", "AccuracyMeters"], ascending=[False, True])
        .iloc[0]
        .copy()
    )

    # If we have very close readings (> -60 dBm),
    # drop weak far-away reflections (< -75 dBm)
    max_rssi = group_df["RSSI"].max()
    if max_rssi > -60:
        filtered_df = group_df[group_df["RSSI"] >= -75]
        if not filtered_df.empty:
            group_df = filtered_df

    # Stronger exponential weight for RSSI (divisor 5.0 instead of 10.0)
    # so close readings anchor the position
    signal_weight = 10 ** (group_df["RSSI"] / 5.0)

    # Softer linear GPS accuracy penalty (clipped at 5.0m
    # to prevent over-trusting optimistic GPS fixes)
    acc_weight = 1.0 / group_df["AccuracyMeters"].clip(lower=5.0)

    weights = signal_weight * acc_weight
    total_weight = weights.sum()

    best_row["CurrentLatitude"] = round(
        (group_df["CurrentLatitude"] * weights).sum() / total_weight, 7
    )
    best_row["CurrentLongitude"] = round(
        (group_df["CurrentLongitude"] * weights).sum() / total_weight, 7
    )
    best_row["AccuracyMeters"] = round(group_df["AccuracyMeters"].min(), 1)

    best_row["MAC_LIST"] = ",".join(group_df["MAC"].dropna().unique())
    best_row["Samples"] = len(group_df)

    return best_row


def process_wifi_map(input_file: Path, output_file: Path) -> None:
    """
    Load WiGLE CSV, deduplicate and update AP locations,
    and export with original schema.
    """
    try:
        # Check for WiGLE metadata header on the first line
        with open(input_file, encoding="utf-8", errors="ignore") as f:
            first_line = f.readline().strip()

        has_wigle_header = first_line.startswith("WigleWifi")
        skip = 1 if has_wigle_header else 0

        df = pd.read_csv(input_file, sep=",", skiprows=skip)

        # Enforce numeric types for calculation columns and filter bad GPS readings
        for col in ["AccuracyMeters", "RSSI", "CurrentLatitude", "CurrentLongitude"]:
            df[col] = pd.to_numeric(df[col], errors="coerce")

        df = df.dropna(
            subset=["AccuracyMeters", "RSSI", "CurrentLatitude", "CurrentLongitude"]
        )
        df = df[(df["AccuracyMeters"] <= 20) & (df["CurrentLatitude"] != 0)].copy()

        # Create base MAC (first 16 chars) to group dual-band radios of the same router
        df["BASE_MAC"] = df["MAC"].str.lower().str[:16]

        # Process all AP groups (both duplicates and singletons)
        # while keeping all columns
        processed_rows = [
            process_ap_group(group_df)
            for _, group_df in df.groupby(
                ["BASE_MAC", "SSID"], dropna=False, sort=False
            )
        ]

        out_df = pd.DataFrame(processed_rows)

        # Write original WiGLE metadata header (if present)
        # followed by the updated CSV table
        with open(output_file, "w", encoding="utf-8", newline="") as f:
            if has_wigle_header:
                f.write(first_line + "\n")
            out_df.to_csv(f, index=False)

        print(
            f"Finished! Deduplicated {len(df)} rows into {len(out_df)}"
            "unique APs. Saved to {output_file}"
        )
    except FileNotFoundError:
        print(f"Error: File {input_file} not found.")
    except Exception as e:
        print(f"An error occurred: {e}")


if __name__ == "__main__":
    print("Works with WiGLE CSV DB")
    input_path = Path(input("INPUT CSV: ").strip()).expanduser()
    output_path = Path(input("OUTPUT CSV: ").strip()).expanduser()
    process_wifi_map(input_path, output_path)
