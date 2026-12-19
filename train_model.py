
import numpy as np
import pandas as pd
import joblib

from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

np.random.seed(42)

# Educational demonstration dataset
n = 2000

missed = np.random.randint(0, 15, n)
taken = np.random.randint(5, 50, n)
hour = np.random.randint(0, 24, n)
weekday = np.random.randint(0, 7, n)

total = missed + taken
adherence = taken / np.maximum(total, 1)

# Generate demonstration labels with a known pattern
risk_score = (
    0.35 * (missed / 15)
    + 0.25 * (1 - adherence)
    + 0.15 * (hour < 7)
    + 0.10 * (hour > 21)
    + 0.05 * (weekday >= 5)
    + np.random.normal(0, 0.12, n)
)

labels = (risk_score > 0.40).astype(int)

data = pd.DataFrame({
    "missed": missed,
    "taken": taken,
    "adherence": adherence,
    "hour": hour,
    "weekday": weekday
})

X_train, X_test, y_train, y_test = train_test_split(
    data, labels, test_size=0.2, random_state=42,
    stratify=labels
)

model = make_pipeline(
    StandardScaler(),
    RandomForestClassifier(
        n_estimators=150,
        max_depth=8,
        random_state=42,
        class_weight="balanced"
    )
)

model.fit(X_train, y_train)

predictions = model.predict(X_test)

print("Model accuracy:", accuracy_score(y_test, predictions))

joblib.dump(model, "model.pkl")

print("Model saved successfully!")
