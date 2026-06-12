from pathlib import Path

import pandas as pd
import sqlite3

PROJECT = Path(__file__).resolve().parents[1]
CSV_PATH = PROJECT / "Data" / "merged_data.csv"
DB_PATH = PROJECT / "Data" / "metrolinx.db"
EXPORT_DIR = PROJECT / "Data" / "exports"


def load_trains():
    df = pd.read_csv(CSV_PATH, low_memory=False)
    trains = df[df["mode"] == "Train"].copy()
    for col in ("arrival_time", "departure_time"):
        trains[col] = pd.to_datetime(trains[col], errors="coerce")
    return trains


def build_trip_duration(trains):
    bounds = (
        trains.groupby(
            ["trip_id", "route_short_name", "route_long_name", "direction_id", "service_id"],
            dropna=False,
        )
        .agg(
            trip_start=("departure_time", "min"),
            trip_end=("departure_time", "max"),
            start_hour=("hour", "min"),
            day_of_week=("day_of_week", "min"),
            is_weekend=("is_weekend", "max"),
        )
        .reset_index()
    )
    bounds["duration_minutes"] = (
        bounds["trip_end"] - bounds["trip_start"]
    ).dt.total_seconds() / 60.0
    return bounds[bounds["duration_minutes"] > 0].copy()


def build_line_stats(trip_duration):
    medians = trip_duration.groupby("route_short_name")["duration_minutes"].median()
    td = trip_duration.merge(
        medians.rename("median_duration_min"), on="route_short_name", how="left"
    )
    td["is_consistent_trip"] = (
        (td["duration_minutes"] - td["median_duration_min"]).abs() <= 5
    ).astype(int)
    stats = (
        td.groupby("route_short_name")
        .agg(
            trip_count=("trip_id", "count"),
            avg_duration_min=("duration_minutes", "mean"),
            duration_stddev_min=("duration_minutes", "std"),
            min_duration_min=("duration_minutes", "min"),
            max_duration_min=("duration_minutes", "max"),
            consistent_trip_pct=("is_consistent_trip", lambda s: 100 * s.mean()),
        )
        .reset_index()
    )
    for col in (
        "avg_duration_min",
        "duration_stddev_min",
        "min_duration_min",
        "max_duration_min",
        "consistent_trip_pct",
    ):
        stats[col] = stats[col].round(2 if "pct" not in col else 1)
    return stats.sort_values("duration_stddev_min", ascending=False)


def build_hourly_volume(trains):
    return (
        trains.groupby(["route_short_name", "hour", "day_of_week", "is_weekend"])
        .agg(trips_in_hour=("trip_id", "nunique"))
        .reset_index()
    )


def build_peak_summary(trains):
    peak = trains.copy()
    peak["period"] = peak["hour"].apply(
        lambda h: "Peak" if (6 <= h <= 9) or (15 <= h <= 18) else "Off-Peak"
    )
    return (
        peak.groupby(["route_short_name", "period"])
        .agg(trips=("trip_id", "nunique"))
        .reset_index()
    )


def build_line_efficiency(line_stats):
    df = line_stats.copy()
    n = len(df)
    df["consistency_rank"] = df["consistent_trip_pct"].rank(ascending=False, method="min")
    df["frequency_rank"] = df["trip_count"].rank(ascending=False, method="min")
    df["variability_rank"] = df["duration_stddev_min"].rank(ascending=True, method="min")
    df["line_efficiency_score"] = (
        ((n - df["consistency_rank"] + 1) / n) * 40
        + ((n - df["frequency_rank"] + 1) / n) * 35
        + ((n - df["variability_rank"] + 1) / n) * 25
    ).round(1)
    return df.sort_values("line_efficiency_score", ascending=False)


def build_recommendations(efficiency):
    df = efficiency.copy()
    trip_q1 = df["trip_count"].quantile(0.25)

    def recommend(row):
        if row["line_efficiency_score"] == df["line_efficiency_score"].min():
            return "Lowest efficiency: review schedule stabilization and frequency"
        if row["duration_stddev_min"] >= df["duration_stddev_min"].nlargest(2).min():
            return "High duration variability: consider schedule adjustments"
        if row["consistent_trip_pct"] < 70:
            return "Low consistency vs line median: tighten trip duration patterns"
        if row["trip_count"] < trip_q1:
            return "Low frequency: evaluate peak-hour service increases"
        return "Within normal range"

    df["recommendation"] = df.apply(recommend, axis=1)
    return df.sort_values("line_efficiency_score").loc[
        :,
        [
            "route_short_name",
            "line_efficiency_score",
            "consistent_trip_pct",
            "duration_stddev_min",
            "trip_count",
            "recommendation",
        ],
    ]


def write_outputs(tables):
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    try:
        tables["stop_times_fact"].to_sql("stop_times_fact", conn, index=False)
        for name, frame in tables.items():
            if name == "stop_times_fact":
                continue
            frame.to_sql(name, conn, index=False, if_exists="replace")
            frame.to_csv(EXPORT_DIR / f"{name}.csv", index=False)

        conn.executescript(
            """
            CREATE VIEW v_trip_duration AS SELECT * FROM trip_duration;
            CREATE VIEW v_line_stats AS SELECT * FROM line_stats;
            CREATE VIEW v_hourly_volume AS SELECT * FROM hourly_volume;
            CREATE VIEW v_line_efficiency AS SELECT * FROM line_efficiency;
            CREATE VIEW v_peak_summary AS SELECT * FROM peak_summary;
            CREATE VIEW v_recommendations AS SELECT * FROM recommendations;
            """
        )
        conn.commit()
    finally:
        conn.close()


def main():
    trains = load_trains()
    trip_duration = build_trip_duration(trains)
    line_stats = build_line_stats(trip_duration)
    line_efficiency = build_line_efficiency(line_stats)
    write_outputs(
        {
            "stop_times_fact": trains,
            "trip_duration": trip_duration,
            "line_stats": line_stats,
            "hourly_volume": build_hourly_volume(trains),
            "peak_summary": build_peak_summary(trains),
            "line_efficiency": line_efficiency,
            "recommendations": build_recommendations(line_efficiency),
        }
    )


if __name__ == "__main__":
    main()
