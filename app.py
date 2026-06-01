# Health Predictor - Flask backend with SQLite + ML predictions

import os
import re
from datetime import date, datetime

from flask import Flask, render_template, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from email_validator import validate_email, EmailNotValidError

import ml_predictor


app = Flask(__name__)

# make sure the instance folder exists for the SQLite file
os.makedirs(app.instance_path, exist_ok=True)
db_path = os.path.join(app.instance_path, "patients.db")

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + db_path
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["JSON_SORT_KEYS"] = False

db = SQLAlchemy(app)


# ---------------------------------------------------------------
# Database model
# ---------------------------------------------------------------
class Patient(db.Model):
    __tablename__ = "patients"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    date_of_birth = db.Column(db.Date, nullable=False)
    email = db.Column(db.String(120), nullable=False)
    glucose = db.Column(db.Float, nullable=False)
    haemoglobin = db.Column(db.Float, nullable=False)
    cholesterol = db.Column(db.Float, nullable=False)
    remarks = db.Column(db.Text)
    predicted_condition = db.Column(db.String(60))
    confidence = db.Column(db.Float)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    def to_dict(self):
        return {
            "id": self.id,
            "full_name": self.full_name,
            "date_of_birth": self.date_of_birth.isoformat(),
            "email": self.email,
            "glucose": self.glucose,
            "haemoglobin": self.haemoglobin,
            "cholesterol": self.cholesterol,
            "remarks": self.remarks,
            "predicted_condition": self.predicted_condition,
            "confidence": self.confidence,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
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
    patients = Patient.query.order_by(Patient.created_at.desc()).all()
    return jsonify([p.to_dict() for p in patients])


@app.get("/api/patients/<int:pid>")
def get_patient(pid):
    p = db.session.get(Patient, pid)
    if not p:
        return jsonify({"error": "Patient not found."}), 404
    return jsonify(p.to_dict())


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

    p = Patient(
        full_name=cleaned["full_name"],
        date_of_birth=cleaned["date_of_birth"],
        email=cleaned["email"],
        glucose=cleaned["glucose"],
        haemoglobin=cleaned["haemoglobin"],
        cholesterol=cleaned["cholesterol"],
        remarks=pred["remarks"],
        predicted_condition=pred["condition"],
        confidence=pred["confidence"],
    )
    db.session.add(p)
    db.session.commit()
    return jsonify(p.to_dict()), 201


@app.put("/api/patients/<int:pid>")
def update_patient(pid):
    p = db.session.get(Patient, pid)
    if not p:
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

    p.full_name = cleaned["full_name"]
    p.date_of_birth = cleaned["date_of_birth"]
    p.email = cleaned["email"]
    p.glucose = cleaned["glucose"]
    p.haemoglobin = cleaned["haemoglobin"]
    p.cholesterol = cleaned["cholesterol"]
    p.remarks = pred["remarks"]
    p.predicted_condition = pred["condition"]
    p.confidence = pred["confidence"]

    db.session.commit()
    return jsonify(p.to_dict())


@app.delete("/api/patients/<int:pid>")
def delete_patient(pid):
    p = db.session.get(Patient, pid)
    if not p:
        return jsonify({"error": "Patient not found."}), 404
    db.session.delete(p)
    db.session.commit()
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


# create tables on first run
with app.app_context():
    db.create_all()


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
