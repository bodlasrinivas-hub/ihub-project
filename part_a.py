import pandas as pd
from patlib import Path

DATA=Path("data/raw")
subscribers = pd.read_csv(DATA / "subscribers.csv")
recharges = pd.read_csv(DATA / "recharges.csv")

subscribers.head()
print(subscribers.head())