# Loads the trained model and builds the AI "Remarks" text for a patient.

import os
from datetime import date

import joblib
import pandas as pd


MODEL_FILE = "model/health_model.pkl"

# cache the model so we don't reload it on every request
_bundle = None


def load_model():
    global _bundle
    if _bundle is None:
        if not os.path.exists(MODEL_FILE):
            raise FileNotFoundError(
                "Model not found. Please run `python train_model.py` first."
            )
        _bundle = joblib.load(MODEL_FILE)
    return _bundle


def calculate_age(dob):
    today = date.today()
    age = today.year - dob.year
    # haven't had birthday yet this year
    if (today.month, today.day) < (dob.month, dob.day):
        age -= 1
    if age < 0:
        age = 0
    return age


def get_observations(glucose, haemoglobin, cholesterol):
    # simple range-based notes that we mix into the final remark
    notes = []

    if glucose >= 200:
        notes.append("glucose is markedly high")
    elif glucose >= 140:
        notes.append("glucose is elevated")
    elif glucose < 70:
        notes.append("glucose is low")

    if haemoglobin < 12:
        notes.append("haemoglobin is below the typical range")
    elif haemoglobin > 17.5:
        notes.append("haemoglobin is above the typical range")

    if cholesterol >= 240:
        notes.append("cholesterol is high")
    elif cholesterol >= 200:
        notes.append("cholesterol is borderline")

    return notes


def predict(dob, glucose, haemoglobin, cholesterol):
    bundle = load_model()
    model = bundle["model"]
    scaler = bundle["scaler"]
    features = bundle["features"]

    age = calculate_age(dob)
    row = pd.DataFrame(
        [[age, glucose, haemoglobin, cholesterol]],
        columns=features,
    )
    row_scaled = scaler.transform(row)

    probs = model.predict_proba(row_scaled)[0]
    classes = list(model.classes_)
    best = probs.argmax()
    condition = classes[best]
    confidence = float(probs[best])

    notes = get_observations(glucose, haemoglobin, cholesterol)
    if notes:
        observation = "; ".join(notes) + "."
    else:
        observation = "all values within typical ranges."

    if condition.lower() == "normal":
        remarks = (
            "AI Analysis: Indicators look normal "
            "(confidence " + format(confidence, ".0%") + "). "
            "Observation: " + observation + " "
            "Maintain healthy lifestyle and routine check-ups."
        )
    else:
        remarks = (
            "AI Analysis: " + condition + " detected "
            "(confidence " + format(confidence, ".0%") + "). "
            "Observation: " + observation + " "
            "Recommend consulting a physician for further evaluation."
        )

    return {
        "condition": condition,
        "confidence": confidence,
        "remarks": remarks,
    }
