from datetime import datetime
import os
from pathlib import Path
import threading
import uuid
import joblib
import numpy as np
import pandas as pd
from loguru import logger
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

from services.forecast_cache import ForecastResultCache

MODEL_DIR = Path(__file__).resolve().parent.parent / "models"
MODEL_PATH = MODEL_DIR / "crop_price_v2.joblib"
SCALER_PATH = MODEL_DIR / "scaler_v2.joblib"
METADATA_PATH = MODEL_DIR / "metadata_v2.joblib"

MIN_TRAINING_ROWS = 20
MAX_TRAINING_ROWS = 100_000
TRAINING_SOURCE_SYNTHETIC = "synthetic_baseline"
TRAINING_SOURCE_UPLOADED = "uploaded_csv"

# Realistic crop baseline multipliers (relative to Wheat = 1.0 benchmark ~ 2500 INR/quintal)
CROP_BENCHMARKS_INR = {
    "wheat": 2450.0,
    "rice": 3250.0,
    "maize": 2150.0,
    "corn": 2150.0,
    "cotton": 6900.0,
    "soybean": 4600.0,
    "turmeric": 8400.0,
    "ginger": 4900.0,
    "tomato": 1650.0,
    "onion": 1850.0,
    "potato": 1450.0,
    "groundnut": 5950.0,
    "mustard": 5400.0,
    "sugarcane": 360.0,
    "tea": 17500.0,
    "coffee": 21500.0,
    "black pepper": 46000.0,
    "apple": 8200.0,
    "mango": 5800.0,
    "banana": 2400.0,
    "orange": 4100.0,
    "barley": 2100.0,
    "sorghum": 2950.0,
    "pearl millet": 2650.0,
    "finger millet": 3850.0,
    "garlic": 6800.0,
    "chili pepper": 11500.0,
    "cumin": 23500.0,
    "cardamom": 115000.0,
}


def get_crop_baseline(crop_name: str) -> float:
    key = crop_name.strip().lower()
    if key in CROP_BENCHMARKS_INR:
        return CROP_BENCHMARKS_INR[key]
    crop_hash = sum(ord(ch) for ch in key)
    return float(1800 + (crop_hash % 45) * 110)


def get_model_storage_dir() -> Path:
    configured = os.getenv("MODEL_STORAGE_PATH", "").strip()
    if configured:
        return Path(configured)
    return MODEL_DIR


class CropPriceModel:
    def __init__(
        self,
        model_dir: Path | None = None,
        auto_init: bool = True,
    ):
        self.model_dir = Path(model_dir) if model_dir else get_model_storage_dir()
        self.model_path = self.model_dir / "crop_price_v2.joblib"
        self.scaler_path = self.model_dir / "scaler_v2.joblib"
        self.metadata_path = self.model_dir / "metadata_v2.joblib"

        self._train_lock = threading.Lock()
        self._state_lock = threading.RLock()
        self.predict_cache = ForecastResultCache(namespace="ml_predict")

        self.model = None
        self.scaler = None
        self.features = ["rainfall", "temperature", "demand", "region_id"]
        self.version = "2.0.0"
        self.training_source = TRAINING_SOURCE_SYNTHETIC
        self.metadata = {
            "MAE": 0.0,
            "RMSE": 0.0,
            "R2": 0.0,
            "samples": 1200,
            "version": self.version,
            "training_source": self.training_source,
            "last_updated": datetime.now().isoformat(),
        }
        if auto_init:
            self._ensure_model_exists()
            self.load_all()

    def _ensure_model_exists(self):
        self.model_dir.mkdir(parents=True, exist_ok=True)
        if (
            not self.model_path.exists()
            or not self.scaler_path.exists()
            or not self.metadata_path.exists()
        ):
            logger.info("Training initial synthetic baseline RandomForest model...")
            self.train_initial_model()

    def train_initial_model(self):
        rng = np.random.default_rng(42)
        size = 1200

        rainfall = rng.uniform(250, 2200, size)
        temperature = rng.uniform(12, 44, size)
        demand = rng.uniform(1.0, 10.0, size)
        region_id = rng.integers(0, 6, size)

        optimal_rain_factor = -0.0012 * ((rainfall - 1050) ** 2)
        optimal_temp_factor = -4.5 * ((temperature - 25) ** 2)
        regional_premium = region_id * 110.0
        demand_lift = demand * 235.0
        noise = rng.normal(0, 65, size)

        price = np.clip(
            2350.0 + demand_lift + optimal_rain_factor + optimal_temp_factor + regional_premium + noise,
            950.0,
            6200.0,
        )

        df = pd.DataFrame(
            {
                "rainfall": rainfall,
                "temperature": temperature,
                "demand": demand,
                "region_id": region_id,
                "price": price,
            }
        )

        with self._train_lock:
            self._fit_and_persist(df, version="2.0.0", training_source=TRAINING_SOURCE_SYNTHETIC)
        logger.success(
            f"Baseline Model v{self.version} initialized (source={self.training_source}, R2={self.metadata['R2']})."
        )

    def _fit_and_persist(
        self,
        df: pd.DataFrame,
        version: str,
        training_source: str = TRAINING_SOURCE_UPLOADED,
    ):
        X = df[self.features]
        y = df["price"]

        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)

        model = RandomForestRegressor(n_estimators=160, max_depth=14, random_state=42, n_jobs=1)
        model.fit(X_train_scaled, y_train)

        preds = model.predict(X_test_scaled)
        mae = round(float(mean_absolute_error(y_test, preds)), 2)
        rmse = round(float(np.sqrt(mean_squared_error(y_test, preds))), 2)
        r2 = round(float(r2_score(y_test, preds)), 4)

        _ = model.predict(X_test_scaled[:1])

        metadata = {
            "MAE": mae,
            "RMSE": rmse,
            "R2": r2,
            "samples": int(len(df)),
            "version": version,
            "training_source": training_source,
            "last_updated": datetime.now().isoformat(),
        }

        self.model_dir.mkdir(parents=True, exist_ok=True)
        suffix = f".tmp.{uuid.uuid4().hex}"
        tmp_model = self.model_dir / f"{self.model_path.name}{suffix}"
        tmp_scaler = self.model_dir / f"{self.scaler_path.name}{suffix}"
        tmp_meta = self.model_dir / f"{self.metadata_path.name}{suffix}"

        try:
            joblib.dump(model, tmp_model)
            joblib.dump(scaler, tmp_scaler)
            joblib.dump(metadata, tmp_meta)

            with self._state_lock:
                os.replace(tmp_model, self.model_path)
                os.replace(tmp_scaler, self.scaler_path)
                os.replace(tmp_meta, self.metadata_path)
                self.model = model
                self.scaler = scaler
                self.metadata = metadata
                self.version = version
                self.training_source = training_source
            self.predict_cache.invalidate()
        finally:
            for tmp_file in (tmp_model, tmp_scaler, tmp_meta):
                if tmp_file.exists():
                    try:
                        tmp_file.unlink()
                    except OSError:
                        pass

    def load_all(self):
        with self._state_lock:
            if (
                self.model_path.exists()
                and self.scaler_path.exists()
                and self.metadata_path.exists()
            ):
                model = joblib.load(self.model_path)
                scaler = joblib.load(self.scaler_path)
                loaded_meta = dict(joblib.load(self.metadata_path))
                if float(loaded_meta.get("R2", 0.0)) < 0.5:
                    logger.warning(
                        "Detected underperforming legacy model (R2 < 0.5); rebuilding baseline v2.0.0 model."
                    )
                    self.train_initial_model()
                    return
                version = str(loaded_meta.get("version", "2.0.0"))
                inferred_source = (
                    TRAINING_SOURCE_SYNTHETIC if version == "2.0.0" else TRAINING_SOURCE_UPLOADED
                )
                training_source = str(loaded_meta.get("training_source") or inferred_source)
                loaded_meta["training_source"] = training_source

                self.model = model
                self.scaler = scaler
                self.metadata = loaded_meta
                self.version = version
                self.training_source = training_source
                self.predict_cache.invalidate()
            else:
                self.train_initial_model()

    def get_training_source(self) -> str:
        with self._state_lock:
            return str(self.metadata.get("training_source") or self.training_source)

    def get_provenance(self, for_model_info: bool = False) -> dict[str, object]:
        """Return consistent provenance metadata without mutating persisted artifacts."""
        with self._state_lock:
            source = str(self.metadata.get("training_source") or self.training_source)
            last_updated = self.metadata.get("last_updated")
        is_synthetic = source == TRAINING_SOURCE_SYNTHETIC
        model_updated_at = str(last_updated).strip() if last_updated else None
        provenance_status = "synthetic" if is_synthetic else "user_uploaded_unverified"
        is_verified_real_data = False
        # Model artifact timestamp reflects when weights were trained/saved, not agricultural observation date.
        as_of_date = None
        source_name = (
            "AgroPulse RandomForest (Synthetic Baseline)"
            if is_synthetic
            else "AgroPulse RandomForest (User-Uploaded CSV — Unverified Provenance)"
        )
        if is_synthetic:
            disclaimer = (
                "ML Prediction — Trained on Synthetic Data. Model metrics reflect synthetic baseline fit, not real-world market accuracy."
                if for_model_info
                else "ML Prediction — Trained on Synthetic Data. Forecast relies on synthetic baseline data and crop reference tiers, not live mandi history."
            )
        else:
            disclaimer = (
                "User-Uploaded CSV (Unverified Provenance). Uploaded dataset origin, observation dates, and real-world accuracy have not been verified."
                if for_model_info
                else "ML Prediction — User-Uploaded CSV (Unverified Provenance). Dataset origin and observation dates are unverified; not a verified or live mandi quote."
            )
        return {
            "data_classification": "MODEL_PREDICTION",
            "provenance_status": provenance_status,
            "is_verified_real_data": is_verified_real_data,
            "source_name": source_name,
            "as_of_date": as_of_date,
            "model_updated_at": model_updated_at,
            "is_synthetic": is_synthetic,
            "disclaimer": disclaimer,
        }

    def get_numeric_metrics(self) -> dict[str, float]:
        with self._state_lock:
            return {
                "mae": float(self.metadata.get("MAE", 0.0)),
                "rmse": float(self.metadata.get("RMSE", 0.0)),
                "r2": float(self.metadata.get("R2", 0.0)),
                "samples": float(self.metadata.get("samples", 0)),
            }

    def predict(self, rainfall: float, temperature: float, demand: float, region_id: int, crop_name: str = "Wheat"):
        with self._state_lock:
            if not self.model or not self.scaler:
                self.load_all()
            model = self.model
            scaler = self.scaler
            version = self.version
            training_source = self.get_training_source()
            last_updated = str(self.metadata.get("last_updated") or "")
            artifact_sig = (
                self.model_path.stat().st_mtime_ns if self.model_path.exists() else 0,
                self.model_path.stat().st_size if self.model_path.exists() else 0,
            )

        key_parts = {
            "crop_name": crop_name.strip().lower(),
            "rainfall": round(float(rainfall), 6),
            "temperature": round(float(temperature), 6),
            "demand": round(float(demand), 6),
            "region_id": int(region_id),
            "model_version": version,
            "training_source": training_source,
            "model_last_updated": last_updated,
            "artifact_sig": artifact_sig,
        }
        cached_val = self.predict_cache.get(key_parts)
        if cached_val is not None:
            return cached_val

        is_synthetic = training_source == TRAINING_SOURCE_SYNTHETIC

        input_df = pd.DataFrame(
            [[rainfall, temperature, demand, region_id]],
            columns=self.features,
        )
        scaled_input = scaler.transform(input_df)

        tree_preds = np.array([tree.predict(scaled_input)[0] for tree in model.estimators_])
        raw_pred = float(np.mean(tree_preds))
        tree_std = float(np.std(tree_preds))

        crop_base = get_crop_baseline(crop_name)
        calibration_ratio = crop_base / 3300.0
        predicted_price = max(150.0, raw_pred * calibration_ratio)

        source_note = (
            "Estimate derived from synthetic baseline model + crop tier multiplier (not trained on live mandi history)."
            if is_synthetic
            else "Estimate derived from user-uploaded CSV dataset (unverified provenance) + crop tier benchmark."
        )

        if predicted_price > crop_base * 1.04:
            trend = "Rising"
            recommendation = (
                f"Projected price for {crop_name} exceeds its reference tier (₹{crop_base:,.0f}/qtl). {source_note}"
            )
        elif predicted_price < crop_base * 0.96:
            trend = "Falling"
            recommendation = (
                f"Projected price for {crop_name} is softer than its reference tier (₹{crop_base:,.0f}/qtl). {source_note}"
            )
        else:
            trend = "Stable"
            recommendation = (
                f"{crop_name} estimate aligns closely with its reference tier (₹{crop_base:,.0f}/qtl). {source_note}"
            )

        cv = tree_std / max(raw_pred, 1.0)
        tree_agreement = round(float(np.clip(0.96 - cv * 0.65, 0.78, 0.97)), 2)

        spread = max(predicted_price * 0.045, tree_std * calibration_ratio)
        price_min = round(max(100.0, predicted_price - spread), 2)
        price_max = round(predicted_price + spread, 2)

        importance = {
            feat: round(float(val), 4)
            for feat, val in zip(self.features, model.feature_importances_)
        }

        provenance = self.get_provenance(for_model_info=False)
        result = {
            "predicted_price_inr": round(predicted_price, 2),
            "trend": trend,
            "confidence_score": tree_agreement,
            "model_version": version,
            "feature_importance": importance,
            "price_range_min": price_min,
            "price_range_max": price_max,
            "recommendation": recommendation,
            "training_source": training_source,
            "data_classification": provenance["data_classification"],
            "provenance_status": provenance["provenance_status"],
            "is_verified_real_data": provenance["is_verified_real_data"],
            "source_name": provenance["source_name"],
            "as_of_date": provenance["as_of_date"],
            "model_updated_at": provenance["model_updated_at"],
            "is_synthetic": is_synthetic,
            "disclaimer": provenance["disclaimer"],
        }
        self.predict_cache.set(key_parts, result)
        return result

    def _validate_and_prepare_dataframe(self, csv_path: str) -> pd.DataFrame:
        try:
            df = pd.read_csv(csv_path, encoding="utf-8")
        except UnicodeDecodeError:
            raise ValueError("CSV must be UTF-8 encoded text.")
        except pd.errors.EmptyDataError:
            raise ValueError("Uploaded CSV dataset is empty.")
        except pd.errors.ParserError:
            raise ValueError("Malformed CSV structure; unable to parse rows.")

        if df.empty or len(df.columns) == 0:
            raise ValueError("Uploaded CSV dataset contains no rows.")

        if len(df) > MAX_TRAINING_ROWS:
            raise ValueError(f"Dataset exceeds maximum row limit of {MAX_TRAINING_ROWS}.")

        df.columns = [str(c).strip().lower() for c in df.columns]

        aliases = {
            "rain": "rainfall",
            "rainfall_mm": "rainfall",
            "temp": "temperature",
            "temperature_c": "temperature",
            "demand_index": "demand",
            "demand_score": "demand",
            "region": "region_id",
            "modal_price": "price",
            "price_inr": "price",
            "rate": "price",
        }
        df = df.rename(columns={k: v for k, v in aliases.items() if k in df.columns and v not in df.columns})

        if "region_id" not in df.columns:
            df["region_id"] = 1

        required = ["rainfall", "temperature", "demand", "region_id", "price"]
        missing = [col for col in required if col not in df.columns]
        if missing:
            raise ValueError(f"CSV missing required columns: {', '.join(missing)}")

        total_rows = len(df)
        for col in required:
            df[col] = pd.to_numeric(df[col], errors="coerce")

        df[required] = df[required].replace([np.inf, -np.inf], np.nan)
        df = df.dropna(subset=required)

        if len(df) < MIN_TRAINING_ROWS:
            raise ValueError(
                f"Dataset must contain at least {MIN_TRAINING_ROWS} valid numeric rows for retraining (found {len(df)})."
            )

        if len(df) < total_rows * 0.5:
            raise ValueError("Too many malformed or non-numeric rows (>50% invalid); upload rejected.")

        valid_mask = (
            (df["rainfall"] >= 0) & (df["rainfall"] <= 5000)
            & (df["temperature"] >= -10) & (df["temperature"] <= 60)
            & (df["demand"] >= 0) & (df["demand"] <= 10)
            & (df["region_id"] >= 0) & (df["region_id"] <= 100)
            & (df["price"] > 0) & (df["price"] <= 1_000_000)
        )
        invalid_count = int((~valid_mask).sum())
        if invalid_count > 0:
            raise ValueError(
                f"Dataset contains {invalid_count} out-of-range values (rainfall 0-5000, temp -10..60, demand 0-10, region_id 0-100, price >0)."
            )

        if df["price"].nunique() < 2:
            raise ValueError("Target 'price' column must contain at least 2 distinct values.")

        return df[required].copy()

    def train_on_csv(self, csv_path: str):
        with self._train_lock:
            try:
                df = self._validate_and_prepare_dataframe(csv_path)

                with self._state_lock:
                    current_version = self.version

                parts = current_version.split(".")
                major, minor, patch = int(parts[0]), int(parts[1]), int(parts[2])
                new_version = f"{major}.{minor + 1}.{patch}"

                self._fit_and_persist(df, version=new_version, training_source=TRAINING_SOURCE_UPLOADED)
                return True, f"Model retrained to v{new_version} on {len(df)} rows"
            except ValueError as e:
                logger.warning(f"CSV validation failed: {e}")
                return False, str(e)
            except Exception as e:
                logger.error(f"Retraining failed unexpectedly: {e}")
                return False, "Model training failed due to an internal error; previous model preserved."


crop_model = CropPriceModel()
