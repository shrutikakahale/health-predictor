# Health Predictor - Flask backend with SQLite + ML predictions

import os
import re
import sqlite3
from datetime import date, datetime

from flask import Flask, render_template, request, jsonify, g
from email_validator import validate_email, EmailNotValidError

import ml_predictor


app = Flask(__name__)

# make sure the instance folder exists for the SQLite file
os.makedirs(app.instance_path, exist_ok=True)
DB_PATH = os.path.join(app.instance_path, "patients.db")


# ---------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------
def get_db():
    # one connection per request, stored on Flask's `g` object
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row  # so we can access columns by name
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db():
    # create the patients table on first run
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS patients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            date_of_birth TEXT NOT NULL,
            email TEXT NOT NULL,
            glucose REAL NOT NULL,
            haemoglobin REAL NOT NULL,
            cholesterol REAL NOT NULL,
            remarks TEXT,
            predicted_condition TEXT,
            confidence REAL,
            created_at TEXT,
            updated_at TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def row_to_dict(row):
    # turn a sqlite3.Row into a plain dict for JSON
    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "date_of_birth": row["date_of_birth"],
        "email": row["email"],
        "glucose": row["glucose"],
        "haemoglobin": row["haemoglobin"],
        "cholesterol": row["cholesterol"],
        "remarks": row["remarks"],
        "predicted_condition": row["predicted_condition"],
        "confidence": row["confidence"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


# ---------------------------------------------------------------
# Validation
# ---------------------------------------------------------------
# letters, spaces, dots, apostrophes, hyphens; must start with a letter
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'-]{1,119}$")


def validate_patient(data):
    """Validate the form/JSON payload. Returns (cleaned_dict, errors_list)."""
    errors = []

    name = (data.get("full_name") or "").strip()
    if not name:
        errors.append("Full name is required.")
    elif not NAME_RE.match(name):
        errors.append("Full name must be 2-120 letters/spaces and start with a letter.")

    dob_raw = (data.get("date_of_birth") or "").strip()
    dob = None
    if not dob_raw:
        errors.append("Date of birth is required.")
    else:
        try:
            dob = datetime.strptime(dob_raw, "%Y-%m-%d").date()
            if dob > date.today():
                errors.append("Date of birth cannot be in the future.")
            elif dob.year < 1900:
                errors.append("Date of birth is too far in the past.")
        except ValueError:
            errors.append("Date of birth must be in YYYY-MM-DD format.")

    email_raw = (data.get("email") or "").strip()
    email = None
    if not email_raw:
        errors.append("Email is required.")
    else:
        try:
            email = validate_email(email_raw, check_deliverability=False).normalized
        except EmailNotValidError as e:
            errors.append("Invalid email: " + str(e))

    def check_number(field, low, high):
        raw = data.get(field)
        if raw is None or raw == "":
            errors.append(field.capitalize() + " is required.")
            return None
        try:
            val = float(raw)
        except (TypeError, ValueError):
            errors.append(field.capitalize() + " must be a number.")
            return None
        if val < low or val > high:
            errors.append(
                field.capitalize() + " must be between " + str(low) + " and " + str(high) + "."
            )
            return None
        return val

    glucose = check_number("glucose", 20, 600)
    haemoglobin = check_number("haemoglobin", 2, 25)
    cholesterol = check_number("cholesterol", 50, 600)

    if errors:
        return None, errors

    cleaned = {
        "full_name": name,
        "date_of_birth": dob,
        "email": email,
        "glucose": glucose,
        "haemoglobin": haemoglobin,
        "cholesterol": cholesterol,
    }
    return cleaned, []


# ---------------------------------------------------------------
# Routes
# ---------------------------------------------------------------
@app.route("/")
def home():
    return render_template("index.html")


@app.get("/api/patients")
def list_patients():
    db = get_db()
    rows = db.execute(
        "SELECT * FROM patients ORDER BY created_at DESC"
    ).fetchall()
    return jsonify([row_to_dict(r) for r in rows])


@app.get("/api/patients/<int:pid>")
def get_patient(pid):
    db = get_db()
    row = db.execute("SELECT * FROM patients WHERE id = ?", (pid,)).fetchone()
    if row is None:
        return jsonify({"error": "Patient not found."}), 404
    return jsonify(row_to_dict(row))


@app.post("/api/patients")
def create_patient():
    data = request.get_json(silent=True) or {}
    cleaned, errors = validate_patient(data)
    if errors:
        return jsonify({"errors": errors}), 400

    pred = ml_predictor.predict(
        dob=cleaned["date_of_birth"],
        glucose=cleaned["glucose"],
        haemoglobin=cleaned["haemoglobin"],
        cholesterol=cleaned["cholesterol"],
    )

    now = datetime.utcnow().isoformat()
    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO patients
            (full_name, date_of_birth, email, glucose, haemoglobin, cholesterol,
             remarks, predicted_condition, confidence, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            cleaned["full_name"],
            cleaned["date_of_birth"].isoformat(),
            cleaned["email"],
            cleaned["glucose"],
            cleaned["haemoglobin"],
            cleaned["cholesterol"],
            pred["remarks"],
            pred["condition"],
            pred["confidence"],
            now,
            now,
        ),
    )
    db.commit()
    new_id = cursor.lastrowid

    row = db.execute("SELECT * FROM patients WHERE id = ?", (new_id,)).fetchone()
    return jsonify(row_to_dict(row)), 201


@app.put("/api/patients/<int:pid>")
def update_patient(pid):
    db = get_db()
    row = db.execute("SELECT * FROM patients WHERE id = ?", (pid,)).fetchone()
    if row is None:
        return jsonify({"error": "Patient not found."}), 404

    data = request.get_json(silent=True) or {}
    cleaned, errors = validate_patient(data)
    if errors:
        return jsonify({"errors": errors}), 400

    pred = ml_predictor.predict(
        dob=cleaned["date_of_birth"],
        glucose=cleaned["glucose"],
        haemoglobin=cleaned["haemoglobin"],
        cholesterol=cleaned["cholesterol"],
    )

    now = datetime.utcnow().isoformat()
    db.execute(
        """
        UPDATE patients SET
            full_name = ?, date_of_birth = ?, email = ?,
            glucose = ?, haemoglobin = ?, cholesterol = ?,
            remarks = ?, predicted_condition = ?, confidence = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            cleaned["full_name"],
            cleaned["date_of_birth"].isoformat(),
            cleaned["email"],
            cleaned["glucose"],
            cleaned["haemoglobin"],
            cleaned["cholesterol"],
            pred["remarks"],
            pred["condition"],
            pred["confidence"],
            now,
            pid,
        ),
    )
    db.commit()

    row = db.execute("SELECT * FROM patients WHERE id = ?", (pid,)).fetchone()
    return jsonify(row_to_dict(row))


@app.delete("/api/patients/<int:pid>")
def delete_patient(pid):
    db = get_db()
    row = db.execute("SELECT * FROM patients WHERE id = ?", (pid,)).fetchone()
    if row is None:
        return jsonify({"error": "Patient not found."}), 404

    db.execute("DELETE FROM patients WHERE id = ?", (pid,))
    db.commit()
    return jsonify({"status": "deleted", "id": pid})


@app.post("/api/predict-preview")
def predict_preview():
    # run a prediction without saving - used by the "Preview" button
    data = request.get_json(silent=True) or {}
    cleaned, errors = validate_patient(data)
    if errors:
        return jsonify({"errors": errors}), 400

    pred = ml_predictor.predict(
        dob=cleaned["date_of_birth"],
        glucose=cleaned["glucose"],
        haemoglobin=cleaned["haemoglobin"],
        cholesterol=cleaned["cholesterol"],
    )
    return jsonify(pred)


# create the table on first run
init_db()


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
