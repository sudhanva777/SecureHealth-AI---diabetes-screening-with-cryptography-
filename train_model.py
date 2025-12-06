"""Utilities to train and persist the diabetes risk model."""
from __future__ import annotations

from pathlib import Path
from typing import List

import joblib
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "synthetic_diabetes_dataset.csv"
MODEL_PATH = BASE_DIR / "ml_model.pkl"
IMPUTER_PATH = BASE_DIR / "imputer.pkl"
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
TARGET_COLUMN = "Outcome"


def load_dataset(path: Path = DATA_PATH) -> pd.DataFrame:
    """Return the dataset, raising a helpful error when missing."""
    if not path.exists():
        raise FileNotFoundError(
            f"Expected dataset at {path}. Ensure the synthetic CSV is available."
        )
    return pd.read_csv(path)


def train_model(df: pd.DataFrame) -> tuple[LogisticRegression, SimpleImputer]:
    """Train LogisticRegression on the provided dataframe with imputation."""
    if TARGET_COLUMN not in df.columns:
        raise ValueError(f"Dataset must include '{TARGET_COLUMN}' column")

    # Add synthetic symptom columns
    print("Adding synthetic symptom columns...")
    df["frequent_urination"] = np.random.randint(0, 2, len(df))
    df["excessive_thirst"] = np.random.randint(0, 2, len(df))
    df["excessive_hunger"] = np.random.randint(0, 2, len(df))
    df["fatigue"] = np.random.randint(0, 2, len(df))
    df["blurred_vision"] = np.random.randint(0, 2, len(df))
    df["overweight"] = (df["BMI"] > 27).astype(int)
    df["family_history"] = np.random.randint(0, 2, len(df))
    df["high_blood_pressure"] = (df["BloodPressure"] > 130).astype(int)
    df["past_high_sugar_test"] = np.random.randint(0, 2, len(df))

    X = df[FEATURE_COLUMNS]
    y = df[TARGET_COLUMN]

    # Apply imputation
    print("Fitting imputer...")
    imputer = SimpleImputer(strategy="median")
    X_imputed = imputer.fit_transform(X)

    X_train, X_test, y_train, y_test = train_test_split(
        X_imputed, y, test_size=0.2, random_state=42, stratify=y
    )

    print("Training model...")
    model = LogisticRegression(max_iter=2000)
    model.fit(X_train, y_train)

    # Calculate accuracy
    train_score = model.score(X_train, y_train)
    test_score = model.score(X_test, y_test)
    print(f"Training accuracy: {train_score:.4f}")
    print(f"Test accuracy: {test_score:.4f}")

    return model, imputer


def main() -> None:
    df = load_dataset()
    model, imputer = train_model(df)
    
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    IMPUTER_PATH.parent.mkdir(parents=True, exist_ok=True)
    
    joblib.dump(model, MODEL_PATH)
    joblib.dump(imputer, IMPUTER_PATH)
    
    print(f"Model trained and saved to {MODEL_PATH}")
    print(f"Imputer saved to {IMPUTER_PATH}")


if __name__ == "__main__":
    main()
