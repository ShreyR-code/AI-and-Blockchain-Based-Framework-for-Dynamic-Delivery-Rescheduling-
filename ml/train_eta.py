"""Train the ETA model. Expects data/deliveries.csv with columns:
distance_km, hour, weekday, temp_c, rain_mm, traffic_idx, stops_left, actual_minutes"""
import pandas as pd, joblib
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, mean_squared_error

df = pd.read_csv("data/deliveries.csv")
X, y = df.drop(columns="actual_minutes"), df["actual_minutes"]
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=42)
model = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.08).fit(Xtr, ytr)
p = model.predict(Xte)
print("MAE :", mean_absolute_error(yte, p))
print("RMSE:", mean_squared_error(yte, p) ** 0.5)
joblib.dump(model, "ml/eta_model.joblib")
