# Trains the health condition classifier on the CSV dataset.
# Run this once before starting the app:  python train_model.py

import os
import joblib
import pandas as pd

from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, classification_report


CSV_FILE = "health_dataset_500_rows.csv"
MODEL_FILE = "model/health_model.pkl"

FEATURES = ["age", "glucose", "haemoglobin", "cholesterol"]
TARGET = "condition"


def main():
    if not os.path.exists(CSV_FILE):
        raise FileNotFoundError("Could not find " + CSV_FILE)

    df = pd.read_csv(CSV_FILE)
    print("Loaded", len(df), "rows")

    X = df[FEATURES]
    y = df[TARGET]

    # 80/20 split, stratified so every class is represented in both sets
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    # scale features so different ranges don't bias the model
    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s = scaler.transform(X_test)

    model = RandomForestClassifier(
        n_estimators=300,
        max_depth=12,
        random_state=42,
        class_weight="balanced",
    )
    model.fit(X_train_s, y_train)

    preds = model.predict(X_test_s)
    print("Test accuracy:", round(accuracy_score(y_test, preds), 3))
    print(classification_report(y_test, preds))

    os.makedirs("model", exist_ok=True)
    bundle = {
        "model": model,
        "scaler": scaler,
        "features": FEATURES,
        "classes": list(model.classes_),
    }
    joblib.dump(bundle, MODEL_FILE)
    print("Saved model to", MODEL_FILE)


if __name__ == "__main__":
    main()
