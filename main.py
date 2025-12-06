"""FastAPI application for secure diabetes risk predictions."""
from __future__ import annotations

import base64
import io
import os
import uuid
from datetime import datetime, timedelta
from string import ascii_uppercase, digits
import random
from pathlib import Path
from typing import Dict, List, Optional, Union

import joblib
import numpy as np
import pandas as pd
import qrcode
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, FastAPI, HTTPException, Response, status, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, Field, validator
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import Column, DateTime, Float, Integer, String, create_engine, select
from sqlalchemy.orm import Session, declarative_base, sessionmaker

BASE_DIR = Path(__file__).resolve().parent
ENCRYPTED_DIR = BASE_DIR / "encrypted_files"
DECRYPTED_DIR = BASE_DIR / "decrypted_files"
REPORTS_DIR = BASE_DIR / "reports"
FRONTEND_DIR = BASE_DIR / "frontend"
MODEL_PATH = BASE_DIR / "ml_model.pkl"
LOGO_PATH = BASE_DIR / "logo.jpg"
DATABASE_URL = f"sqlite:///{BASE_DIR / 'health_records.db'}"
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
SECRET_KEY = os.getenv("SECRET_KEY", "securehealth-super-secret-key")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60
ALLOWED_ROLES = {"patient", "doctor", "admin"}
FEATURE_COLUMNS: List[str] = [
    "Pregnancies",
    "Glucose",
    "BloodPressure",
    "SkinThickness",
    "Insulin",
    "BMI",
    "DiabetesPedigreeFunction",
    "Age",
    "frequent_urination",
    "excessive_thirst",
    "excessive_hunger",
    "fatigue",
    "blurred_vision",
    "overweight",
    "family_history",
    "high_blood_pressure",
    "past_high_sugar_test",
]

ENCRYPTED_DIR.mkdir(parents=True, exist_ok=True)
DECRYPTED_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/login")


# Database setup
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class HealthRecord(Base):
    __tablename__ = "health_records"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    patient_name = Column(String, nullable=False)
    file_path = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    user_id = Column(String, nullable=True)
    risk_score = Column(Float, nullable=True)


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String, nullable=False)
    age = Column(Integer, nullable=False)
    phone = Column(String, nullable=False)
    nationality = Column(String, nullable=False)
    address = Column(String, nullable=False)
    email = Column(String, nullable=False, unique=True, index=True)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False, default="patient")
    created_at = Column(DateTime, default=datetime.utcnow)


Base.metadata.create_all(bind=engine)


# Load ML model and imputer once at startup
if not MODEL_PATH.exists():
    raise FileNotFoundError(
        f"Model artifact not found at {MODEL_PATH}. Run train_model.py first."
    )
MODEL = joblib.load(MODEL_PATH)
IMPUTER_PATH = BASE_DIR / "imputer.pkl"
if IMPUTER_PATH.exists():
    IMPUTER = joblib.load(IMPUTER_PATH)
else:
    IMPUTER = None


# FastAPI setup
app = FastAPI(title="Secure Health Record Encryption API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class HealthDataRequest(BaseModel):
    patient_name: str = Field(..., min_length=1, max_length=120)
    Pregnancies: int
    Glucose: int
    BloodPressure: int
    SkinThickness: int
    Insulin: int
    BMI: float
    DiabetesPedigreeFunction: float
    Age: int
    symptoms: Dict[str, int] = Field(default_factory=dict)

    @validator(
        "Pregnancies",
        "Glucose",
        "BloodPressure",
        "SkinThickness",
        "Insulin",
        "Age",
    )
    def non_negative_ints(cls, value: int) -> int:
        if value < 0:
            raise ValueError("Numeric values must be non-negative")
        return value

    @validator("BMI", "DiabetesPedigreeFunction")
    def non_negative_float(cls, value: float) -> float:
        if value < 0:
            raise ValueError("Numeric values must be non-negative")
        return value

    @validator("symptoms")
    def validate_symptoms(cls, value: Dict[str, int]) -> Dict[str, int]:
        required_symptoms = [
            "frequent_urination",
            "excessive_thirst",
            "excessive_hunger",
            "fatigue",
            "blurred_vision",
            "overweight",
            "family_history",
            "high_blood_pressure",
            "past_high_sugar_test",
        ]
        # Ensure all symptoms are present, default to 0 if missing
        for symptom in required_symptoms:
            if symptom not in value:
                value[symptom] = 0
            elif value[symptom] not in [0, 1]:
                value[symptom] = 1 if value[symptom] > 0 else 0
        return value


class DecryptRequest(BaseModel):
    file_id: str
    encryption_key: str


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    age: int = Field(..., ge=1, le=120)
    phone: str = Field(..., min_length=6, max_length=20)
    nationality: str = Field(..., min_length=2, max_length=80)
    address: str = Field(..., min_length=5, max_length=200)
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    role: str = Field(default="patient")

    @validator("role")
    def validate_role(cls, value: str) -> str:
        value_lower = value.lower()
        if value_lower not in ALLOWED_ROLES:
            raise ValueError("Invalid role selected.")
        return value_lower


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    nationality: Optional[str] = None
    address: Optional[str] = None
    age: Optional[int] = Field(default=None, ge=1, le=120)

def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    return pwd_context.verify(plain_password, password_hash)


def create_access_token(data: Dict[str, str], expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str | None = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.get(User, user_id)
    if not user:
        raise credentials_exception
    return user


def resolve_user_from_token(token: str, db: Session) -> User:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: Optional[str] = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    except JWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc

    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    return user


def resolve_user_from_token(raw_token: str, db: Session) -> User:
    try:
        payload = jwt.decode(raw_token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: Optional[str] = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Could not validate credentials.")
    except JWTError:
        raise HTTPException(status_code=401, detail="Could not validate credentials.")

    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=401, detail="Could not validate credentials.")
    return user


@app.post("/api/submit")
def submit_health_data(
    payload: HealthDataRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, str]:
    """Encrypt incoming health data and provide QR + metadata."""
    # Build ordered dictionary with all features including symptoms
    payload_dict = payload.dict()
    symptoms_dict = payload_dict.pop("symptoms", {})
    
    # Ensure all symptom fields are present (default to 0 if missing)
    symptom_columns = [
        "frequent_urination",
        "excessive_thirst",
        "excessive_hunger",
        "fatigue",
        "blurred_vision",
        "overweight",
        "family_history",
        "high_blood_pressure",
        "past_high_sugar_test",
    ]
    for symptom in symptom_columns:
        if symptom not in symptoms_dict:
            symptoms_dict[symptom] = 0
        # Ensure values are 0 or 1
        symptoms_dict[symptom] = 1 if symptoms_dict[symptom] > 0 else 0
    
    # Build dataframe with correct column order (vitals first, then symptoms)
    ordered_data = {
        "patient_name": payload_dict["patient_name"],
        "Pregnancies": payload_dict.get("Pregnancies", 0),
        "Glucose": payload_dict.get("Glucose", 0),
        "BloodPressure": payload_dict.get("BloodPressure", 0),
        "SkinThickness": payload_dict.get("SkinThickness", 0),
        "Insulin": payload_dict.get("Insulin", 0),
        "BMI": payload_dict.get("BMI", 0.0),
        "DiabetesPedigreeFunction": payload_dict.get("DiabetesPedigreeFunction", 0.0),
        "Age": payload_dict.get("Age", 0),
    }
    # Add symptoms in correct order
    ordered_data.update(symptoms_dict)
    # Add any additional fields (height_cm, weight_kg) if present
    if "height_cm" in payload_dict:
        ordered_data["height_cm"] = payload_dict["height_cm"]
    if "weight_kg" in payload_dict:
        ordered_data["weight_kg"] = payload_dict["weight_kg"]
    
    df = pd.DataFrame([ordered_data])
    csv_bytes = df.to_csv(index=False).encode("utf-8")

    encryption_key = Fernet.generate_key()
    cipher = Fernet(encryption_key)
    encrypted_payload = cipher.encrypt(csv_bytes)

    file_id = str(uuid.uuid4())
    encrypted_path = ENCRYPTED_DIR / f"{file_id}.bin"
    encrypted_path.write_bytes(encrypted_payload)

    record = HealthRecord(
        id=file_id,
        patient_name=payload.patient_name,
        file_path=str(encrypted_path),
        user_id=current_user.id,
    )
    db.add(record)
    db.commit()

    qr_url = f"{BASE_URL}/?file_id={file_id}&key={encryption_key.decode()}"
    qr_base64 = generate_qr_base64(qr_url)

    return {
        "file_id": file_id,
        "encryption_key": encryption_key.decode(),
        "qr_base64": qr_base64,
        "qr_url": qr_url,
    }


@app.post("/api/decrypt")
def decrypt_health_data(
    payload: DecryptRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Union[str, float]]:
    """Decrypt stored data, run ML prediction, and generate PDF report."""
    record = db.get(HealthRecord, payload.file_id)
    if not record:
        raise HTTPException(status_code=404, detail="File ID not found.")

    encrypted_path = Path(record.file_path)
    if not encrypted_path.exists():
        raise HTTPException(status_code=404, detail="Encrypted file missing on server.")

    encrypted_bytes = encrypted_path.read_bytes()

    try:
        cipher = Fernet(payload.encryption_key.encode())
        decrypted_bytes = cipher.decrypt(encrypted_bytes)
    except (ValueError, InvalidToken):
        raise HTTPException(status_code=400, detail="Invalid encryption key provided.")

    DECRYPTED_DIR.mkdir(parents=True, exist_ok=True)
    decrypted_path = DECRYPTED_DIR / f"{payload.file_id}.csv"
    decrypted_path.write_bytes(decrypted_bytes)

    df = pd.read_csv(io.StringIO(decrypted_bytes.decode("utf-8")))
    
    # Extract symptoms if present, otherwise default to 0
    symptoms_dict = {}
    symptom_columns = [
        "frequent_urination",
        "excessive_thirst",
        "excessive_hunger",
        "fatigue",
        "blurred_vision",
        "overweight",
        "family_history",
        "high_blood_pressure",
        "past_high_sugar_test",
    ]
    for symptom in symptom_columns:
        if symptom in df.columns:
            symptoms_dict[symptom] = int(df[symptom].iloc[0]) if pd.notna(df[symptom].iloc[0]) else 0
        else:
            symptoms_dict[symptom] = 0
    
    # Check for missing core columns
    core_columns = [col for col in FEATURE_COLUMNS if col not in symptom_columns]
    missing_columns = set(core_columns) - set(df.columns)
    if missing_columns:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Missing columns: {', '.join(sorted(missing_columns))}",
        )

    # Build feature values with symptoms in correct order
    feature_values = {}
    for col in FEATURE_COLUMNS:
        if col in df.columns:
            val = df[col].iloc[0]
            # Convert to NaN if empty or invalid
            if pd.isna(val) or val == "":
                feature_values[col] = float("nan")
            else:
                feature_values[col] = float(val)
        elif col in symptoms_dict:
            feature_values[col] = float(symptoms_dict[col])
        else:
            # Default to 0 for symptoms, NaN for vitals
            if col in symptom_columns:
                feature_values[col] = 0.0
            else:
                feature_values[col] = float("nan")
    
    risk = predict_risk(feature_values)

    pdf_path = REPORTS_DIR / f"{payload.file_id}.pdf"
    generate_pdf_report(
        pdf_path=pdf_path,
        patient_name=record.patient_name,
        file_id=payload.file_id,
        encryption_key=payload.encryption_key,
        inputs=feature_values,
        risk_percentage=risk,
        symptoms=symptoms_dict,
    )
    record.risk_score = risk
    db.add(record)
    db.commit()

    return {
        "risk": risk,
        "report_url": f"/api/report/{payload.file_id}",
        "status": "success",
    }


@app.get("/api/report/{file_id}")
def get_report(
    file_id: str, current_user: User = Depends(get_current_user)
) -> FileResponse:
    pdf_path = REPORTS_DIR / f"{file_id}.pdf"
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="Report not found.")
    return FileResponse(
        path=pdf_path,
        media_type="application/pdf",
        filename=f"diabetes_report_{file_id}.pdf",
    )


@app.get("/api/download_pdf/{record_id}")
def download_pdf(
    record_id: str,
    token: Optional[str] = None,
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> FileResponse:
    user: User
    if token:
        user = resolve_user_from_token(token, db)
    elif authorization and authorization.lower().startswith("bearer "):
        bearer_token = authorization.split(" ", 1)[1]
        user = resolve_user_from_token(bearer_token, db)
    else:
        raise HTTPException(status_code=401, detail="Could not validate credentials.")

    record = db.query(HealthRecord).filter(
        HealthRecord.id == record_id,
        HealthRecord.user_id == user.id,
    ).first()
    if not record:
        raise HTTPException(status_code=404, detail="Record not found.")

    pdf_path = REPORTS_DIR / f"{record_id}.pdf"
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="Report not found.")
    return FileResponse(
        path=pdf_path,
        media_type="application/pdf",
        filename=f"diabetes_report_{record_id}.pdf",
    )


@app.delete("/api/delete_report/{record_id}")
def delete_report(
    record_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, str]:
    record = (
        db.query(HealthRecord)
        .filter(HealthRecord.id == record_id, HealthRecord.user_id == current_user.id)
        .first()
    )
    if not record:
        raise HTTPException(status_code=404, detail="Record not found")

    db.delete(record)
    db.commit()
    pdf_path = REPORTS_DIR / f"{record_id}.pdf"
    if pdf_path.exists():
        pdf_path.unlink()
    return {"status": "deleted"}


@app.post("/api/register")
def register_user(payload: RegisterRequest, db: Session = Depends(get_db)) -> Dict[str, str]:
    """Register a new SecureHealth user with hashed password."""
    try:
        required_fields = [
            payload.name,
            payload.phone,
            payload.nationality,
            payload.address,
            payload.email,
            payload.password,
        ]
        if any(value is None or (isinstance(value, str) and not value.strip()) for value in required_fields):
            raise HTTPException(status_code=400, detail="Missing fields")
        if payload.age < 1 or payload.age > 120:
            raise HTTPException(status_code=400, detail="Invalid age")
        if len(payload.password) < 8:
            raise HTTPException(status_code=400, detail="Password too short")

        email_lower = payload.email.lower()
        existing = db.execute(select(User).where(User.email == email_lower)).scalar_one_or_none()
        if existing:
            raise HTTPException(status_code=409, detail="Email already exists")

        user = User(
            name=payload.name.strip(),
            age=payload.age,
            phone=payload.phone.strip(),
            nationality=payload.nationality.strip(),
            address=payload.address.strip(),
            email=email_lower,
            password_hash=get_password_hash(payload.password),
            role=payload.role,
        )
        db.add(user)
        db.commit()
    except HTTPException:
        raise
    except Exception as exc:  # pragma: no cover
        raise HTTPException(status_code=500, detail="Server error") from exc

    return {"message": "Registration successful. Please log in."}


@app.post("/api/login")
def login_user(
    payload: LoginRequest, db: Session = Depends(get_db)
) -> Dict[str, Union[str, Dict[str, Union[str, int]]]]:
    """Authenticate a user via email and password."""
    user = db.execute(select(User).where(User.email == payload.email.lower())).scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    access_token = create_access_token({"sub": user.id})
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
            "phone": user.phone,
            "nationality": user.nationality,
        },
    }


@app.get("/api/me")
def read_current_user(current_user: User = Depends(get_current_user)) -> Dict[str, Union[str, int]]:
    return {
        "id": current_user.id,
        "name": current_user.name,
        "email": current_user.email,
        "role": current_user.role,
        "age": current_user.age,
        "phone": current_user.phone,
        "nationality": current_user.nationality,
        "address": current_user.address,
        "created_at": current_user.created_at.isoformat(),
    }


@app.get("/api/my_reports")
def list_my_reports(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, List[Dict[str, Union[str, float]]]]:
    statement = (
        select(HealthRecord)
        .where(HealthRecord.user_id == current_user.id)
        .order_by(HealthRecord.created_at.desc())
    )
    records = db.execute(statement).scalars().all()
    response: List[Dict[str, Union[str, float]]] = []
    for record in records:
        response.append(
            {
                "id": record.id,
                "file_id": record.id,
                "timestamp": record.created_at.isoformat() if record.created_at else None,
                "risk_score": record.risk_score if record.risk_score is not None else None,
                "report_url": f"/api/report/{record.id}",
            }
        )
    return {"reports": response}


@app.post("/api/update_profile")
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, str]:
    updated = False
    if payload.name:
        current_user.name = payload.name.strip()
        updated = True
    if payload.phone:
        current_user.phone = payload.phone.strip()
        updated = True
    if payload.nationality:
        current_user.nationality = payload.nationality.strip()
        updated = True
    if payload.address:
        current_user.address = payload.address.strip()
        updated = True
    if payload.age is not None:
        if payload.age < 1 or payload.age > 120:
            raise HTTPException(status_code=400, detail="Invalid age")
        current_user.age = payload.age
        updated = True

    if not updated:
        raise HTTPException(status_code=400, detail="Missing fields")

    db.add(current_user)
    db.commit()
    return {"message": "Profile updated successfully."}


@app.get("/")
def serve_index() -> FileResponse:
    """Serve the frontend entry point."""
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=500, detail="Frontend not found.")
    return FileResponse(index_path)


@app.get("/login")
def serve_login_page() -> FileResponse:
    login_path = FRONTEND_DIR / "login.html"
    if not login_path.exists():
        raise HTTPException(status_code=404, detail="Login page not found.")
    return FileResponse(login_path)


@app.get("/register")
def serve_register_page() -> FileResponse:
    register_path = FRONTEND_DIR / "register.html"
    if not register_path.exists():
        raise HTTPException(status_code=404, detail="Register page not found.")
    return FileResponse(register_path)


@app.get("/dashboard")
def serve_dashboard_page() -> FileResponse:
    dashboard_path = FRONTEND_DIR / "dashboard.html"
    if not dashboard_path.exists():
        raise HTTPException(status_code=404, detail="Dashboard page not found.")
    return FileResponse(dashboard_path)


@app.get("/profile")
def serve_profile_page() -> FileResponse:
    profile_path = FRONTEND_DIR / "profile.html"
    if not profile_path.exists():
        raise HTTPException(status_code=404, detail="Profile page not found.")
    return FileResponse(profile_path)


@app.get("/reports")
def serve_reports_page() -> FileResponse:
    reports_path = FRONTEND_DIR / "reports.html"
    if not reports_path.exists():
        raise HTTPException(status_code=404, detail="Reports page not found.")
    return FileResponse(reports_path)


@app.get("/logo.jpg")
def serve_logo() -> FileResponse:
    if not LOGO_PATH.exists():
        raise HTTPException(status_code=404, detail="Logo not found.")
    return FileResponse(LOGO_PATH)


app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
app.mount("/frontend", StaticFiles(directory=FRONTEND_DIR), name="frontend")


def generate_qr_base64(data: str) -> str:
    """Return a base64 PNG of the provided data encoded as a QR code."""
    qr_image = qrcode.make(data)
    buffer = io.BytesIO()
    qr_image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


def predict_risk(features: Dict[str, float]) -> float:
    """Run the ML model and return the diabetes risk percentage."""
    # Build feature vector in correct order
    feature_vector = []
    for col in FEATURE_COLUMNS:
        val = features.get(col, float("nan"))
        feature_vector.append(val)
    
    # Convert to numpy array and reshape for imputer
    X_raw = np.array([feature_vector])
    
    # Apply imputer if available
    if IMPUTER is not None:
        X = IMPUTER.transform(X_raw)
    else:
        X = X_raw
        # Simple fallback: replace NaN with median-like values
        X = np.nan_to_num(X, nan=0.0)
    
    probability = MODEL.predict_proba(X)[0][1]
    return round(float(probability) * 100, 2)


def generate_pdf_report(
    pdf_path: Path,
    patient_name: str,
    file_id: str,
    encryption_key: str,
    inputs: Dict[str, float],
    risk_percentage: float,
    symptoms: Optional[Dict[str, int]] = None,
) -> None:
    """Generate a hospital-grade diagnostic PDF with branding and structured tables."""

    def _watermark(canvas_obj, doc):  # type: ignore[override]
        canvas_obj.saveState()
        canvas_obj.setFont("Helvetica-Bold", 80)
        canvas_obj.setFillColor(colors.HexColor("#E5E5E5"))
        if hasattr(canvas_obj, "setFillAlpha"):
            canvas_obj.setFillAlpha(0.12)
        canvas_obj.drawCentredString(letter[0] / 2, letter[1] / 2, "SecureHealth")
        canvas_obj.restoreState()

    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    report_id = "".join(random.choices(ascii_uppercase + digits, k=6))
    timestamp = datetime.utcnow()
    collection_date = timestamp.strftime("%d %b %Y %H:%M UTC")
    report_date = timestamp.strftime("%d %b %Y %H:%M UTC")

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=letter,
        leftMargin=48,
        rightMargin=48,
        topMargin=54,
        bottomMargin=40,
    )
    styles = getSampleStyleSheet()
    body_style = styles["BodyText"]
    body_style.fontName = "Helvetica"
    body_style.fontSize = 10
    body_style.leading = 14
    muted_style = ParagraphStyle(
        name="Muted",
        parent=body_style,
        textColor=colors.HexColor("#6B7280"),
    )
    title_style = ParagraphStyle(
        name="TitleCenter",
        parent=styles["Heading1"],
        fontSize=16,
        leading=20,
        alignment=1,
        textColor=colors.HexColor("#1F2937"),
    )

    story: List = []
    if risk_percentage < 35:
        risk_label = "LOW RISK"
    elif risk_percentage < 65:
        risk_label = "MODERATE RISK"
    else:
        risk_label = "HIGH RISK"

    if risk_percentage >= 50:
        diagnosis = "DIABETES DETECTED"
        diagnosis_message = (
            "Based on the AI prediction and provided vitals, there is a high likelihood of diabetes.\n"
            "Immediate medical consultation is advised."
        )
    else:
        diagnosis = "NO DIABETES DETECTED"
        diagnosis_message = (
            "Based on current vitals, the AI model does not detect signs of diabetes.\n"
            "Regular health check-ups are still recommended."
        )

    logo_flowable: Image | Paragraph
    if LOGO_PATH.exists():
        logo_flowable = Image(str(LOGO_PATH))
        logo_flowable.drawWidth = 70
        aspect = logo_flowable.imageHeight / logo_flowable.imageWidth
        logo_flowable.drawHeight = logo_flowable.drawWidth * aspect
    else:
        logo_flowable = Paragraph("<b>SecureHealth</b>", styles["Heading2"])

    header_table = Table(
        [
            [
                logo_flowable,
                Paragraph(
                    "<b>SecureHealth Labs</b><br/><font size=12 color='#6B7280'>AI-Powered Diagnostics</font>",
                    ParagraphStyle(
                        "HeaderCenter",
                        parent=styles["Normal"],
                        alignment=1,
                        fontSize=22,
                        leading=24,
                    ),
                ),
                Paragraph(
                    "📧 securehealth.ai@gmail.com<br/>"
                    "📞 +91 9876543210<br/>"
                    "🌐 https://securehealth.ai",
                    ParagraphStyle("HeaderRight", parent=styles["Normal"], alignment=2),
                ),
            ]
        ],
        colWidths=[90, 260, 150],
    )
    header_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (1, 0), (1, 0), 0),
                ("RIGHTPADDING", (1, 0), (1, 0), 0),
            ]
        )
    )
    story.append(header_table)
    story.append(Spacer(1, 8))
    story.append(
        Table(
            [[""]],
            colWidths=[doc.width],
            style=TableStyle(
                [
                    ("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                ]
            ),
        )
    )
    story.append(Spacer(1, 12))

    patient_info_data = [
        [
            Paragraph("<b>Name:</b> " + patient_name, body_style),
            Paragraph("<b>Patient ID:</b> " + file_id, body_style),
        ],
        [
            Paragraph("<b>Age/Gender:</b> " + f"{inputs.get('Age', 'N/A')} / N/A", body_style),
            Paragraph("<b>Report ID:</b> " + report_id, body_style),
        ],
        [
            Paragraph("<b>Referred By:</b> Self", body_style),
            Paragraph("<b>Collection Date:</b> " + collection_date, body_style),
        ],
        [
            Paragraph("<b>Phone:</b> N/A", body_style),
            Paragraph("<b>Report Date:</b> " + report_date, body_style),
        ],
    ]
    patient_table = Table(
        patient_info_data,
        colWidths=[doc.width / 2, doc.width / 2],
        style=TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
                ("BACKGROUND", (0, 0), (-1, -1), colors.whitesmoke),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        ),
    )
    story.append(patient_table)
    story.append(Spacer(1, 18))

    story.append(
        Table(
            [[Paragraph("<b>PATIENT VITALS</b>", ParagraphStyle("VitalsHeader", parent=title_style, fontSize=12))]],
            colWidths=[doc.width],
            style=TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#E0F2FE")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ]
            ),
        )
    )
    story.append(Spacer(1, 8))

    story.append(
        Paragraph(
            "<b>BIOCHEMISTRY</b>",
            ParagraphStyle(
                "BioTitle",
                parent=title_style,
                fontSize=14,
                leading=18,
            ),
        )
    )
    story.append(
        Paragraph(
            "<b>DIABETES RISK PREDICTION</b>",
            ParagraphStyle(
                "RiskTitle",
                parent=title_style,
                fontSize=16,
            ),
        )
    )
    story.append(Spacer(1, 8))
    story.append(
        Table(
            [[""]],
            colWidths=[doc.width],
            style=TableStyle(
                [
                    ("LINEBELOW", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5F5")),
                ]
            ),
        )
    )
    story.append(Spacer(1, 16))

    results_table = Table(
        [
            [
                Paragraph("<b>TEST DESCRIPTION</b>", body_style),
                Paragraph("<b>RESULT</b>", body_style),
                Paragraph("<b>REF. RANGE</b>", body_style),
                Paragraph("<b>UNIT</b>", body_style),
            ],
            [
                "Diabetes Risk Score",
                f"{risk_percentage}%",
                "Normal < 30%",
                "%",
            ],
        ],
        colWidths=[doc.width * 0.35, doc.width * 0.2, doc.width * 0.25, doc.width * 0.2],
        style=TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E5E7EB")),
                ("GRID", (0, 0), (-1, -1), 0.7, colors.HexColor("#D1D5DB")),
                ("ALIGN", (1, 1), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        ),
    )
    story.append(results_table)
    story.append(Spacer(1, 18))

    story.append(
        Paragraph(
            f"<b>Risk Classification:</b> {risk_label}",
            ParagraphStyle("RiskLabel", parent=styles["Heading3"], textColor=colors.HexColor("#E04646")),
        )
    )
    story.append(Spacer(1, 12))

    reference_table = Table(
        [
            [Paragraph("<b>Metric</b>", body_style), Paragraph("<b>Reference Range</b>", body_style)],
            ["Glucose", "70 - 140 mg/dL"],
            ["BMI", "18.5 - 24.9"],
            ["Blood Pressure", "90/60 - 120/80 mmHg"],
        ],
        colWidths=[doc.width * 0.4, doc.width * 0.6],
        style=TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E5E7EB")),
                ("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#D1D5DB")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        ),
    )
    story.append(reference_table)
    story.append(Spacer(1, 18))

    story.append(
        Paragraph(
            "<b>Interpretation:</b> The diabetes risk score represents the probability of "
            "developing diabetes based on patient health parameters using a machine "
            "learning model.",
            body_style,
        )
    )
    story.append(Spacer(1, 12))

    interpretation_table = Table(
        [
            [
                Paragraph("<b>Result Category</b>", body_style),
                Paragraph("<b>Risk Level (%)</b>", body_style),
            ],
            ["Normal", "0–30%"],
            ["Borderline High", "30–60%"],
            ["High", "60–100%"],
        ],
        colWidths=[doc.width / 2, doc.width / 2],
        style=TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E5E7EB")),
                ("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#D1D5DB")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        ),
    )
    story.append(interpretation_table)
    story.append(Spacer(1, 18))

    parameter_rows = [
        [Paragraph("<b>Parameter</b>", body_style), Paragraph("<b>Value</b>", body_style)]
    ]
    for key in FEATURE_COLUMNS:
        parameter_rows.append([key, str(inputs.get(key, "N/A"))])

    parameters_table = Table(
        parameter_rows,
        colWidths=[doc.width * 0.5, doc.width * 0.5],
        style=TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E5E7EB")),
                ("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#D1D5DB")),
                ("ALIGN", (1, 1), (-1, -1), "CENTER"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        ),
    )
    story.append(parameters_table)
    story.append(Spacer(1, 24))

    # Add Symptom Summary Section
    if symptoms:
        story.append(
            Table(
                [[Paragraph("<b>SYMPTOM SUMMARY</b>", ParagraphStyle("SymptomHeader", parent=title_style, fontSize=12))]],
                colWidths=[doc.width],
                style=TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#E0F2FE")),
                        ("LEFTPADDING", (0, 0), (-1, -1), 8),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ]
                ),
            )
        )
        story.append(Spacer(1, 8))

        symptom_labels = {
            "frequent_urination": "Frequent urination",
            "excessive_thirst": "Excessive thirst",
            "excessive_hunger": "Excessive hunger",
            "fatigue": "Fatigue",
            "blurred_vision": "Blurred vision",
            "overweight": "Overweight",
            "family_history": "Family history of diabetes",
            "high_blood_pressure": "High blood pressure",
            "past_high_sugar_test": "Past high sugar test",
        }

        symptom_rows = [
            [Paragraph("<b>Symptom</b>", body_style), Paragraph("<b>Response</b>", body_style)]
        ]
        for key, label in symptom_labels.items():
            response = "YES" if symptoms.get(key, 0) == 1 else "NO"
            symptom_rows.append([label, response])

        symptom_table = Table(
            symptom_rows,
            colWidths=[doc.width * 0.6, doc.width * 0.4],
            style=TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E5E7EB")),
                    ("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#D1D5DB")),
                    ("ALIGN", (1, 1), (-1, -1), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            ),
        )
        story.append(symptom_table)
        story.append(Spacer(1, 12))

        story.append(
            Paragraph(
                "This screening combines biometric vitals and patient-reported symptoms. "
                "YES responses increase estimated diabetes risk based on medical correlations.",
                muted_style,
            )
        )
        story.append(Spacer(1, 18))

    story.append(Paragraph(f"<b>Final Diagnosis:</b> {diagnosis}", styles["Heading2"]))
    story.append(Paragraph(diagnosis_message, body_style))
    story.append(Spacer(1, 18))

    story.append(
        Paragraph(
            "Model: LogisticRegression (max_iter=2000) | Dataset: Synthetic Diabetes",
            muted_style,
        )
    )
    story.append(Spacer(1, 16))
    story.append(
        Paragraph(
            "<font color='#9CA3AF'>~~ End of Report ~~</font>",
            ParagraphStyle(
                "Footer",
                parent=styles["Normal"],
                alignment=1,
                fontSize=10,
            ),
        )
    )

    doc.build(story, onFirstPage=_watermark, onLaterPages=_watermark)


# Uvicorn entry point
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", 8000)),
        reload=False,
    )
