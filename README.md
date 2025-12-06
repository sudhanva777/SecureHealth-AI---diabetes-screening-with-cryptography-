## Secure Health App

Secure Health App is a mini-project for managing and analysing health data with a strong focus on **data privacy** and **secure storage**.  
It combines a FastAPI backend, an HTML/CSS/JS frontend, and a machine‑learning model for diabetes‑related predictions.

### Features
- **Secure data handling**
  - CSV health records are **encrypted** and stored as `.bin` files in `encrypted_files/`.
  - Decrypted CSVs are written to `decrypted_files/` only when needed.
  - Generated PDF reports are stored in `reports/`.
- **Web interface**
  - Auth and profile pages in `frontend/` (`login.html`, `register.html`, `profile.html`, etc.).
  - Dashboard and reports pages for viewing predictions and generated reports.
- **Machine learning**
  - Trained diabetes prediction model stored in `ml_model.pkl`.
  - Training script in `train_model.py` (uses `synthetic_diabetes_dataset.csv`).
- **Persistence**
  - SQLite database in `health_records.db` for storing user and/or health‑record metadata.

---

### Project Structure

```text
secure_health_app/
├─ main.py                  # FastAPI application entrypoint (served with uvicorn)
├─ train_model.py           # ML model training script
├─ ml_model.pkl             # Trained model artifact
├─ health_records.db        # SQLite database
├─ synthetic_diabetes_dataset.csv
├─ frontend/                # Static frontend (HTML/CSS/JS)
├─ encrypted_files/         # Encrypted health data (.bin)
├─ decrypted_files/         # Temporary decrypted CSVs
├─ reports/                 # Generated PDF reports
├─ venv/                    # Python virtual environment (local use only)
└─ README.md                # You are here
```

---

### Prerequisites

- **Python** 3.11 (or compatible 3.10+)
- **pip** (Python package manager)
- **PowerShell** (for the provided commands on Windows)

> The project already includes a virtual environment in `venv/`.  
> If you prefer, you can delete it and create your own venv.

---

### Setup

1. **Open a terminal in the project directory**

   ```powershell
   cd "D:\MINI PROJECT\PBL\secure_health_app"
   ```

2. **(Optional) Create and activate your own virtual environment**

   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

3. **Install dependencies**

   If you have a `requirements.txt`, run:

   ```powershell
   pip install -r requirements.txt
   ```

   Otherwise, install the core stack (example):

   ```powershell
   pip install fastapi uvicorn[standard] pydantic numpy pandas scikit-learn reportlab cryptography
   ```

---

### Running the Secure Health App

With the virtual environment activated (either the existing one or a new one), run:

```powershell
cd "D:\MINI PROJECT\PBL\secure_health_app"
& "d:/MINI PROJECT/PBL/secure_health_app/venv/Scripts/Activate.ps1"
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Then open your browser and navigate to:

- **API docs**: `http://127.0.0.1:8000/docs`
- **Frontend HTML pages** (if served statically or via FastAPI static routes), for example:
  - `frontend/index.html`
  - `frontend/login.html`
  - `frontend/dashboard.html`

Depending on how `main.py` is configured, the frontend may be accessible under a path like `/` or `/static`.

---

### Training / Updating the ML Model

If you modify `synthetic_diabetes_dataset.csv` or want to retrain the model:

```powershell
cd "D:\MINI PROJECT\PBL\secure_health_app"
.\venv\Scripts\Activate.ps1
python train_model.py
```

This will regenerate `ml_model.pkl` used by the backend.

---

### Notes on Security and Data Handling

- Encrypted `.bin` files in `encrypted_files/` should be treated as **sensitive**; avoid committing real patient data to version control.
- `decrypted_files/` should be considered **temporary**; clear it when not needed.
- `reports/` PDFs may contain identifiable information; handle them with care.
- For production, always:
  - Use strong encryption keys and keep them out of the repository.
  - Run behind HTTPS.
  - Apply proper authentication and authorization on all endpoints.

---

### Troubleshooting

- **Port already in use**  
  Change the port in the `uvicorn` command, e.g.:

  ```powershell
  uvicorn main:app --reload --host 127.0.0.1 --port 8001
  ```

- **Virtual environment activation is blocked**  
  You may need to adjust the PowerShell execution policy (run as Administrator and set an appropriate policy, e.g. `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`).

---

### License / Usage

This project is intended as a **mini project / learning resource**.  
Before using it with real health data or in production, review all security, privacy, and compliance requirements (e.g., HIPAA/GDPR) and adapt accordingly.


