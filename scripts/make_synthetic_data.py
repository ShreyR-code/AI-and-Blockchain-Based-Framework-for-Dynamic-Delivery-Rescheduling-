"""Generate data/deliveries.csv so the pipeline runs end to end. Swap in LaDe later."""
import numpy as np, pandas as pd
rng = np.random.default_rng(42); n = 20000
d = pd.DataFrame({"distance_km": rng.uniform(1, 25, n).round(2), "hour": rng.integers(7, 21, n),
    "weekday": rng.integers(0, 7, n), "temp_c": rng.normal(28, 6, n).round(1),
    "rain_mm": rng.exponential(1.0, n).round(2), "traffic_idx": rng.beta(2, 3, n).round(2),
    "stops_left": rng.integers(0, 15, n)})
peak = d.hour.isin([9, 10, 17, 18, 19]) * 0.3
d["actual_minutes"] = (d.distance_km * 2.2 * (1 + d.traffic_idx + peak) + d.rain_mm * 0.4
    + d.stops_left * 1.5 + rng.normal(0, 3, n)).round(1).clip(lower=3)
d.to_csv("data/deliveries.csv", index=False); print(d.describe().T[["mean", "min", "max"]])
