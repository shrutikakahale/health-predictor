# Health Predictor

A small web app to manage patient records and predict possible health risks
from basic blood-test values. Built with Flask, SQLite, scikit-learn and
Bootstrap 5.

For each patient the app stores:

- Full Name
- Date of Birth
- Email
- Glucose
- Haemoglobin
- Cholesterol
- Remarks (auto-filled by the ML model)

The ML model is a Random Forest trained on `health_dataset_500_rows.csv`.
It predicts one of `Normal`, `Anemia Risk`, `Diabetes Risk`, `Heart Risk` or
`Multiple Risks` and writes a short note into the Remarks column whenever a
patient is created or updated.

## Project structure

```
shrutika-project/
├── app.py                       # Flask app + REST API + validation
├── ml_predictor.py              # Loads the model, builds the remarks text
├── train_model.py               # Trains and saves model/health_model.pkl
├── requirements.txt
├── health_dataset_500_rows.csv
├── model/health_model.pkl       # created by train_model.py
├── instance/patients.db         # created on first run
├── templates/index.html
└── static/
    ├── css/style.css
    └── js/app.js
```

## Setup

You need Python 3.10 or newer.

```powershell
cd C:\study\shrutika-project

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

.\.venv\Scripts\python.exe train_model.py
.\.venv\Scripts\python.exe app.py
```

Then open <http://127.0.0.1:5000> in your browser.

> Tip: you don't have to activate the virtual environment, just call
> `.\.venv\Scripts\python.exe` directly.

On macOS / Linux the steps are the same except you use
`python3 -m venv .venv` and then `.venv/bin/python` instead of
`.\.venv\Scripts\python.exe`.

## How it works

1. The user fills in the form and the JS does basic checks (valid email,
   DOB not in the future, numeric ranges).
2. On submit, the data is sent to `/api/patients` which re-validates it
   on the server (so bad data can't slip through if someone bypasses the JS).
3. The Flask handler asks `ml_predictor.predict(...)` for a result. The
   predictor calculates age from DOB, scales the input, runs the Random
   Forest, and returns the predicted condition + a remarks string that
   includes a short observation (e.g. "glucose is markedly high").
4. The patient row plus the AI remarks is saved to SQLite.

## REST API

| Method | Path                       | What it does                            |
| ------ | -------------------------- | --------------------------------------- |
| GET    | `/api/patients`            | List all patients                       |
| GET    | `/api/patients/<id>`       | Get one patient                         |
| POST   | `/api/patients`            | Create patient (runs prediction)        |
| PUT    | `/api/patients/<id>`       | Update patient (re-runs prediction)     |
| DELETE | `/api/patients/<id>`       | Delete patient                          |
| POST   | `/api/predict-preview`     | Run a prediction without saving         |

Sample JSON body:

```json
{
  "full_name": "Jane Doe",
  "date_of_birth": "1985-04-12",
  "email": "jane@example.com",
  "glucose": 210,
  "haemoglobin": 9.2,
  "cholesterol": 260
}
```

## Notes

- The predictions are for demonstration only and should not be treated as
  actual medical advice.
- To use a different ML / health API, change the body of
  `ml_predictor.predict()` so it returns
  `{"condition": ..., "confidence": ..., "remarks": ...}`.
- Re-train any time with `python train_model.py`.
