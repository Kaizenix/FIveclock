"""Aplikasi demo web lokal untuk deteksi status petak parkir PKLot UFPR04 (Fiveclock).

Tidak memerlukan library tambahan di luar requirements.txt.
Jalankan:
    python app.py
Lalu buka http://127.0.0.1:8000 di browser.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import csv
import hashlib
import json
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import cv2
import joblib
import numpy as np

from batch_ufpr04 import Calibration, UFPR04_SLOTS, load_calibration
from parking import (CLASS_NAMES, OCCUPANCIES, SCENARIOS, SIZE, THRESHOLDS,
                     classical_stages, extract_patch_64, feature, mask_for, read_frame)

ROOT = Path(__file__).resolve().parent
WEATHER_LABELS = {
    "sunny": "Cerah",
    "cloudy": "Berawan",
    "rainy": "Hujan",
}

COLOR_EMPTY_BGR = (80, 190, 50)
COLOR_OCCUPIED_BGR = (60, 60, 230)


def encode_png_data_url(image: np.ndarray) -> str:
    """Mengonversi citra BGR atau grayscale ke data URL PNG base64."""
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise RuntimeError("Gagal mengodekan gambar ke PNG.")
    b64 = base64.b64encode(encoded.tobytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def draw_overlay(resized_bgr: np.ndarray, results: list[dict], polygons: dict[str, np.ndarray]) -> np.ndarray:
    """Menggambar poligon, nomor, dan status petak pada foto."""
    overlay = resized_bgr.copy()
    canvas = resized_bgr.copy()

    for item in results:
        pts = polygons[item["slot"]]
        color = COLOR_OCCUPIED_BGR if item["pred"] == 1 else COLOR_EMPTY_BGR
        cv2.fillPoly(overlay, [pts], color)

    cv2.addWeighted(overlay, 0.28, canvas, 0.72, 0, canvas)

    for item in results:
        slot = item["slot"]
        pts = polygons[slot]
        color = COLOR_OCCUPIED_BGR if item["pred"] == 1 else COLOR_EMPTY_BGR
        cv2.polylines(canvas, [pts], True, color, 2, cv2.LINE_AA)

        if len(results) > 4:
            cx, cy = map(int, pts.mean(axis=0))
            (tw, th), _ = cv2.getTextSize(slot, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
            cv2.rectangle(canvas, (cx - tw // 2 - 3, cy - th - 1),
                          (cx + tw // 2 + 3, cy + 4), color, -1)
            cv2.putText(canvas, slot, (cx - tw // 2, cy), cv2.FONT_HERSHEY_SIMPLEX,
                        0.45, (255, 255, 255), 1, cv2.LINE_AA)
            continue

        short_status = "Mobil" if item["pred"] == 1 else "Kosong"
        text = f"P{slot}: {short_status}"
        x, y = pts.min(axis=0)
        x = int(max(4, min(x, canvas.shape[1] - 130)))
        y = int(max(22, y - 6))

        (tw, th), baseline = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.52, 1)
        cv2.rectangle(canvas, (x - 4, y - th - 4), (x + tw + 4, y + baseline + 2), color, -1)
        cv2.putText(
            canvas,
            text,
            (x, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

    return canvas


class ParkingDemoEngine:
    """Memuat model, data manifest, dan menjalankan inferensi status petak."""

    def __init__(self, root: Path = ROOT, dataset_ufpr04: Path | None = None) -> None:
        self.root = Path(root)
        manifest_bytes = (self.root / "data" / "manifest.json").read_bytes()
        digest = hashlib.sha256(manifest_bytes).hexdigest()
        manifest = json.loads(manifest_bytes)
        self.params = json.loads((self.root / "results" / "parameter.json").read_text(encoding="utf-8"))
        if self.params.get("manifest_sha256") != digest:
            raise ValueError("Parameter tidak sesuai dengan manifest. Jalankan `python parking.py`.")

        self.work_size = SIZE
        self.classes = CLASS_NAMES
        self.slots = [str(slot) for slot in manifest["slots"]]
        ref = manifest["reference"]
        self.masks, self.polygons = {}, {}
        for slot in self.slots:
            self.masks[slot], self.polygons[slot] = mask_for(ref["spaces"][slot]["polygon"])
        self.region = np.logical_or.reduce(list(self.masks.values()))
        self.reference = cv2.cvtColor(read_frame(self.root, ref), cv2.COLOR_BGR2GRAY)
        self.original_calibration = Calibration(self.reference, self.masks, self.polygons, self.region)

        thresholds = self.params.get("thresholds", {})
        for scenario in SCENARIOS:
            values = thresholds.get(scenario, {})
            if (values.get("difference_threshold") not in THRESHOLDS
                    or values.get("occupancy_threshold") not in OCCUPANCIES):
                raise ValueError(f"Parameter {scenario} tidak valid. Jalankan `python parking.py`.")

        model_path = self.root / "results" / "hog_svm.joblib"
        if not model_path.is_file():
            raise FileNotFoundError(
                f"Model tidak ditemukan: {model_path}. Jalankan `python parking.py`."
            )
        bundle = joblib.load(model_path)
        if bundle.get("manifest_sha256") != digest or tuple(bundle["work_size"]) != SIZE:
            raise ValueError("Model tidak sesuai dengan data. Jalankan `python parking.py`.")
        self.model = bundle["model"]

        self.metrics_rows: list[dict] = []
        metrics_path = self.root / "results" / "metrik.csv"
        if metrics_path.is_file():
            with metrics_path.open(encoding="utf-8") as handle:
                self.metrics_rows = list(csv.DictReader(handle))

        self.evaluated_predictions: dict[str, dict[str, dict[str, int]]] = {}
        svm_failed_images: set[str] = set()
        preds_path = self.root / "results" / "prediksi_uji.csv"
        if preds_path.is_file():
            with preds_path.open(encoding="utf-8") as handle:
                for row in csv.DictReader(handle):
                    by_slot = self.evaluated_predictions.setdefault(row["citra"], {})
                    by_slot[row["petak"]] = {method: int(row[method]) for method in (*SCENARIOS, "hog_svm")}
                    if int(row["label"]) != int(row["hog_svm"]):
                        svm_failed_images.add(row["citra"])

        self.test_frames: dict[str, dict] = {}
        self.test_frame_list: list[dict] = []
        for frame in manifest["frames"]:
            if frame["split"] == "test":
                self.test_frames[frame["local"]] = frame
                self.test_frame_list.append(
                    {
                        "local": frame["local"],
                        "name": Path(frame["local"]).name,
                        "date": frame["date"],
                        "weather": frame["weather"],
                        "weather_label": WEATHER_LABELS.get(frame["weather"], frame["weather"]),
                        "svm_failed": frame["local"] in svm_failed_images,
                    }
                )

        self.full_dataset = dataset_ufpr04 is not None
        self.upload_profiles = []
        if dataset_ufpr04 is not None:
            self.load_full_dataset(dataset_ufpr04)

    def load_full_dataset(self, dataset_root: Path) -> None:
        dataset_root = dataset_root.resolve()
        results = self.root / "results/ufpr04_lengkap"
        weather_keys = {"cerah": "sunny", "berawan": "cloudy", "hujan": "rainy"}
        batch = json.loads((results / "manifest_batch.json").read_text())
        if batch["slots"] != len(UFPR04_SLOTS):
            raise ValueError("Hasil batch harus memuat semua 28 petak UFPR04. Jalankan batch_ufpr04.py.")
        for filename in ("parameter.json", "hog_svm.joblib"):
            digest = hashlib.sha256((self.root / "results" / filename).read_bytes()).hexdigest()
            if digest != batch["input_config"][filename]:
                raise ValueError("Konfigurasi deteksi sudah berubah. Jalankan kembali batch_ufpr04.py.")

        self.ufpr04_calibrations = {
            name: load_calibration(dataset_root, profile) for name, profile in batch["roi_profiles"].items()
        }

        self.test_frames.clear()
        self.test_frame_list.clear()
        self.evaluated_predictions.clear()
        with (results / "prediksi_per_petak.csv").open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                local = row["citra"]
                frame = self.test_frames.get(local)
                if frame is None:
                    source = (dataset_root / local).resolve()
                    if not source.is_relative_to(dataset_root) or not source.is_file():
                        raise ValueError(f"Citra UFPR04 tidak ditemukan di folder dataset: {local}")
                    frame = self.test_frames[local] = dict(
                        local=local, path=source, date=row["tanggal"], weather=weather_keys[row["cuaca"]],
                        spaces={}, roi_profile=row["profil_roi"],
                    )
                slot = row["petak"]
                if row["label_xml"]:
                    frame["spaces"][slot] = {"label": int(row["label_xml"])}
                self.evaluated_predictions.setdefault(local, {})[slot] = {
                    method: int(row[method]) for method in (*SCENARIOS, "hog_svm")
                }
        if len(self.test_frames) != 3791:
            raise ValueError("CSV UFPR04 lengkap harus memuat 3.791 foto.")
        for local, frame in self.test_frames.items():
            preds = self.evaluated_predictions[local]
            if set(preds) != set(UFPR04_SLOTS):
                raise ValueError(f"Prediksi 28 petak belum lengkap: {local}")
            self.test_frame_list.append(dict(
                local=local, name=Path(local).name, date=frame["date"], weather=frame["weather"],
                weather_label=WEATHER_LABELS[frame["weather"]],
                svm_failed=any(preds[slot]["hog_svm"] != label["label"] for slot, label in frame["spaces"].items()),
            ))
        for name in sorted(self.ufpr04_calibrations, key=lambda name: name != "roi_proposal"):
            dates = [frame["date"] for frame in self.test_frames.values() if frame["roi_profile"] == name]
            self.upload_profiles.append(dict(id=name, label=f"{min(dates)} s.d. {max(dates)}"))

        with (results / "metrik_ufpr04.csv").open(newline="", encoding="utf-8") as handle:
            self.metrics_rows = [row for row in csv.DictReader(handle)
                                 if row["cakupan"] == "tanggal_baru" and row["cuaca"] == "semua"]

    def predict_bgr(
        self,
        bgr_image: np.ndarray,
        method: str = "klasik_lengkap",
        frame_meta: dict | None = None,
        stage_slot: str = "1",
        source_name: str = "unggahan",
        calibration: Calibration | None = None,
    ) -> dict:
        """Memprediksi status petak dan mengembalikan hasil siap tampil (JSON)."""
        if method != "hog_svm" and method not in SCENARIOS:
            raise ValueError(f"Metode tidak dikenal: {method}")
        calibration = calibration or self.original_calibration
        slots = tuple(calibration.masks)
        if stage_slot not in calibration.masks:
            stage_slot = slots[0]

        if bgr_image.shape[1::-1] != self.work_size:
            raise ValueError("Foto harus berukuran 1280 × 720 piksel.")
        gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)

        slot_results: list[dict] = []
        stage_images: list[dict] = []

        if method == "hog_svm":
            for slot in slots:
                mask = calibration.masks[slot]
                vec = feature(gray, mask).reshape(1, -1)
                pred = int(self.model.predict(vec)[0])
                margin = float(self.model.decision_function(vec)[0])
                patch = extract_patch_64(gray, mask)
                slot_results.append(
                    {
                        "slot": slot,
                        "pred": pred,
                        "status": self.classes[pred],
                        "indicator_name": "Skor margin SVM",
                        "indicator_value": f"{margin:+.3f}",
                        "patch_data_url": encode_png_data_url(patch),
                    }
                )
        else:
            scenario_params = SCENARIOS[method]
            diff_thresh = self.params["thresholds"][method]["difference_threshold"]
            occ_thresh = self.params["thresholds"][method]["occupancy_threshold"]
            current, diff, changes, new_edges, combined, final_mask = classical_stages(
                gray, calibration.reference, calibration.region, scenario_params, diff_thresh
            )
            for slot in slots:
                mask = calibration.masks[slot]
                ratio = float(final_mask[mask].mean())
                pred = int(ratio >= occ_thresh)
                slot_results.append(
                    {
                        "slot": slot,
                        "pred": pred,
                        "status": self.classes[pred],
                        "indicator_name": f"Rasio piksel aktif (ambang {occ_thresh:.0%})",
                        "indicator_value": f"{ratio:.1%}",
                        "patch_data_url": encode_png_data_url(extract_patch_64(gray, mask)),
                    }
                )
            normalized, edges, morphology = scenario_params
            stages = [
                ("Acuan kosong", calibration.reference),
                ("Normalisasi P5–P95" if normalized else "Grayscale", current),
                ("Selisih absolut", diff),
                (f"Mask selisih (>{diff_thresh})", changes * 255),
            ]
            if edges:
                stages.extend([("Tepi baru Canny", new_edges * 255), ("Gabungan OR", combined * 255)])
            if morphology:
                stages.append(("Opening dan closing", final_mask * 255))
            x, y, width, height = cv2.boundingRect(calibration.polygons[stage_slot])
            stage_images = [
                {"title": title, "data_url": encode_png_data_url(image[y:y + height, x:x + width])}
                for title, image in stages
            ]

        known_labels = frame_meta["spaces"] if frame_meta is not None else {}
        correct_count = 0
        for item in slot_results:
            label = known_labels.get(item["slot"])
            if label is not None:
                gt = int(label["label"])
                item["ground_truth"] = self.classes[gt]
                item["match"] = gt == item["pred"]
                correct_count += int(item["match"])

        annotated = draw_overlay(bgr_image, slot_results, calibration.polygons)
        empty_count = sum(1 for item in slot_results if item["pred"] == 0)
        occupied_count = len(slot_results) - empty_count

        return {
            "source_name": source_name,
            "method": method,
            "work_size": list(self.work_size),
            "empty_count": empty_count,
            "occupied_count": occupied_count,
            "total_slots": len(slot_results),
            "weather": WEATHER_LABELS.get(frame_meta["weather"], frame_meta["weather"]) if frame_meta else None,
            "date": frame_meta["date"] if frame_meta else None,
            "correct_count": correct_count if known_labels else None,
            "labeled_count": len(known_labels),
            "annotated_data_url": encode_png_data_url(annotated),
            "slots": slot_results,
            "stage_slot": stage_slot,
            "stages": stage_images,
        }

    def predict_test_frame(self, local_path: str, method: str = "klasik_lengkap", stage_slot: str = "1") -> dict:
        """Memprediksi foto dari manifest proposal atau indeks UFPR04 lengkap."""
        if local_path not in self.test_frames:
            raise KeyError(f"Foto uji tidak ditemukan: {local_path}")
        frame = self.test_frames[local_path]
        img = cv2.imread(str(frame["path"])) if self.full_dataset else read_frame(self.root, frame)
        if img is None:
            raise ValueError(f"Citra gagal dibaca: {local_path}")
        calibration = self.ufpr04_calibrations[frame["roi_profile"]] if self.full_dataset else None
        result = self.predict_bgr(
            bgr_image=img,
            method=method,
            frame_meta=frame,
            stage_slot=stage_slot,
            source_name=Path(frame["local"]).name,
            calibration=calibration,
        )
        stored = self.evaluated_predictions.get(local_path, {})
        slots = [item["slot"] for item in result["slots"]]
        if set(stored) == set(slots):
            result["comparison"] = {
                name: [self.classes[stored[slot][name]] for slot in slots]
                for name in (*SCENARIOS, "hog_svm")
            }
        return result

    def predict_uploaded_base64(
        self,
        image_base64: str,
        filename: str = "unggahan.jpg",
        method: str = "klasik_lengkap",
        stage_slot: str = "1",
        roi_profile: str | None = None,
    ) -> dict:
        """Memprediksi citra yang diunggah pengguna dalam format base64/data URL."""
        raw_b64 = image_base64.split(",", 1)[1] if "," in image_base64 else image_base64
        invalid_image = "File yang diunggah harus berupa JPG atau PNG yang valid."
        try:
            raw_bytes = base64.b64decode(raw_b64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(invalid_image) from exc
        if not raw_bytes.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
            raise ValueError(invalid_image)
        arr = np.frombuffer(raw_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(invalid_image)
        calibration = None
        if self.full_dataset:
            calibration = self.ufpr04_calibrations.get(roi_profile or "roi_proposal")
            if calibration is None:
                raise ValueError("Pilih profil ROI UFPR04 yang valid.")
        return self.predict_bgr(
            bgr_image=img,
            method=method,
            frame_meta=None,
            stage_slot=stage_slot,
            source_name=filename,
            calibration=calibration,
        )


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Fiveclock — Demo Deteksi Status Slot Parkir</title>
  <style>
    :root {
      --bg: #f6f7f9;
      --surface: #ffffff;
      --border: #e2e8f0;
      --text: #0f172a;
      --muted: #475569;
      --accent: #2563eb;
      --accent-soft: #eff6ff;
      --green: #15803d;
      --green-bg: #dcfce7;
      --red: #b91c1c;
      --red-bg: #fee2e2;
      --amber: #92400e;
      --amber-bg: #fef3c7;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    .layout {
      display: grid;
      grid-template-columns: 325px 1fr;
      min-height: 100vh;
    }
    aside {
      background: var(--surface);
      border-right: 1px solid var(--border);
      padding: 20px;
      display: flex;
      flex-direction: column;
      gap: 16px;
    }
    main {
      padding: 24px 28px 40px;
      max-width: 1220px;
      width: 100%;
    }
    h1 { margin: 0 0 4px; font-size: 1.45rem; }
    h2 { margin: 0 0 10px; font-size: 1.05rem; }
    h3 { margin: 0 0 8px; font-size: 0.95rem; }
    .subtitle { margin: 0 0 20px; color: var(--muted); font-size: 0.92rem; }
    label {
      display: block;
      font-size: 0.82rem;
      font-weight: 600;
      color: var(--muted);
      margin-bottom: 6px;
      text-transform: uppercase;
      letter-spacing: 0.03em;
    }
    select, input[type="file"], button {
      width: 100%;
      font: inherit;
      border-radius: 8px;
    }
    select, input[type="file"] {
      padding: 9px 10px;
      border: 1px solid var(--border);
      background: #fff;
      color: var(--text);
      font-size: 0.9rem;
    }
    .radio-group {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
    }
    .radio-btn {
      border: 1px solid var(--border);
      background: #fff;
      padding: 8px 10px;
      font-size: 0.86rem;
      font-weight: 600;
      cursor: pointer;
      color: var(--muted);
      transition: all 0.15s ease;
    }
    .radio-btn.active {
      background: var(--accent-soft);
      border-color: var(--accent);
      color: var(--accent);
    }
    .notice {
      background: var(--amber-bg);
      color: var(--amber);
      border-radius: 8px;
      padding: 10px 12px;
      font-size: 0.82rem;
    }
    .legend {
      border-top: 1px solid var(--border);
      padding-top: 12px;
      font-size: 0.86rem;
      color: var(--muted);
    }
    .dot {
      display: inline-block;
      width: 10px;
      height: 10px;
      border-radius: 50%;
      margin-right: 6px;
    }
    .dot.empty { background: #32be50; }
    .dot.occupied { background: #e63c3c; }
    .metrics-grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
      margin-bottom: 20px;
    }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 16px;
    }
    .metric-label { font-size: 0.8rem; color: var(--muted); font-weight: 600; }
    .metric-val { font-size: 1.55rem; font-weight: 700; margin-top: 4px; }
    .metric-sub { font-size: 0.8rem; color: var(--muted); margin-top: 2px; }
    .tabs {
      display: flex;
      gap: 8px;
      border-bottom: 1px solid var(--border);
      margin-bottom: 18px;
    }
    .tab-btn {
      width: auto;
      background: transparent;
      border: none;
      border-bottom: 2px solid transparent;
      border-radius: 0;
      padding: 10px 14px;
      cursor: pointer;
      font-weight: 600;
      color: var(--muted);
      font-size: 0.9rem;
    }
    .tab-btn.active {
      color: var(--accent);
      border-bottom-color: var(--accent);
    }
    .tab-panel { display: none; }
    .tab-panel.active { display: block; }
    .result-grid {
      display: grid;
      grid-template-columns: 1.45fr 1fr;
      gap: 18px;
      align-items: start;
    }
    .preview-img {
      width: 100%;
      border-radius: 8px;
      border: 1px solid var(--border);
      display: block;
      background: #111827;
    }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.88rem;
      margin-top: 6px;
    }
    th, td {
      text-align: left;
      padding: 9px 10px;
      border-bottom: 1px solid var(--border);
    }
    th {
      color: var(--muted);
      font-size: 0.78rem;
      text-transform: uppercase;
      letter-spacing: 0.03em;
    }
    .badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 600;
      white-space: nowrap;
    }
    .nowrap { white-space: nowrap; }
    .table-scroll { overflow-x: auto; }
    .badge.empty { background: var(--green-bg); color: var(--green); }
    .badge.occupied { background: var(--red-bg); color: var(--red); }
    .badge.ok { background: var(--green-bg); color: var(--green); }
    .badge.fail { background: var(--red-bg); color: var(--red); }
    .actions {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
      margin-top: 14px;
    }
    .btn-secondary {
      border: 1px solid var(--border);
      background: #fff;
      padding: 9px 12px;
      cursor: pointer;
      font-size: 0.86rem;
      font-weight: 600;
      color: var(--text);
    }
    .btn-secondary:hover { background: #f8fafc; }
    .patches-grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
      margin-top: 10px;
    }
    .stages-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
      margin-top: 12px;
    }
    .thumb-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px;
      text-align: center;
      font-size: 0.82rem;
    }
    .thumb-card img {
      width: 100%;
      image-rendering: pixelated;
      border-radius: 6px;
      border: 1px solid var(--border);
      margin-bottom: 6px;
      display: block;
    }
    .muted { color: var(--muted); font-size: 0.86rem; }
    .hidden { display: none !important; }
    .error-banner {
      background: var(--red-bg);
      color: var(--red);
      padding: 10px 12px;
      border-radius: 8px;
      margin-bottom: 14px;
      font-size: 0.88rem;
    }
    ul { padding-left: 18px; margin: 8px 0 0; }
    li { margin-bottom: 8px; font-size: 0.9rem; }
    @media (max-width: 960px) {
      .layout { grid-template-columns: 1fr; }
      aside { border-right: none; border-bottom: 1px solid var(--border); }
      .metrics-grid { grid-template-columns: repeat(2, 1fr); }
      .result-grid { grid-template-columns: 1fr; }
      .patches-grid { grid-template-columns: repeat(2, 1fr); }
      .stages-grid { grid-template-columns: repeat(2, 1fr); }
    }
  </style>
</head>
<body>
  <div class="layout">
    <aside>
      <div>
        <h2>Pengaturan Demo</h2>
        <p class="muted" style="margin:0;">Fiveclock · PKLot UFPR04</p>
      </div>

      <div>
        <label>Sumber Foto</label>
        <div class="radio-group">
          <button id="modeDatasetBtn" class="radio-btn active" type="button">Foto Uji (36)</button>
          <button id="modeUploadBtn" class="radio-btn" type="button">Unggah Foto</button>
        </div>
      </div>

      <div>
        <label for="methodSelect">Metode Klasifikasi</label>
        <select id="methodSelect">
          <option value="klasik_lengkap">Metode usulan lengkap</option>
          <option value="baseline">Baseline</option>
          <option value="tanpa_normalisasi">Ablasi tanpa normalisasi</option>
          <option value="tanpa_canny">Ablasi tanpa Canny</option>
          <option value="tanpa_morfologi">Ablasi tanpa morfologi</option>
          <option value="hog_svm">HOG + SVM (pembanding tambahan)</option>
        </select>
      </div>

      <div id="datasetControls">
        <div style="margin-bottom: 12px;">
          <label for="filterSelect">Filter Foto</label>
          <select id="filterSelect">
            <option value="all">Semua foto uji (36)</option>
            <option value="sunny">Cerah (sunny)</option>
            <option value="cloudy">Berawan (cloudy)</option>
            <option value="rainy">Hujan (rainy)</option>
            <option value="svm_failed">Kasus gagal SVM</option>
          </select>
        </div>
        <div id="dateControls" class="hidden" style="margin-bottom: 12px;">
          <label for="dateSelect">Tanggal</label>
          <select id="dateSelect"><option value="">Semua tanggal</option></select>
        </div>
        <div>
          <label for="frameSelect">Pilih Foto</label>
          <select id="frameSelect"></select>
        </div>
      </div>

      <div id="uploadControls" class="hidden">
        <label for="fileInput">Pilih File Gambar (.jpg / .png)</label>
        <input id="fileInput" type="file" accept="image/jpeg,image/png" />
        <div id="uploadProfileControls" class="hidden">
          <label for="uploadProfile">Profil ROI sesuai posisi kamera</label>
          <select id="uploadProfile"></select>
        </div>
        <div class="notice" style="margin-top: 10px;">
          Gunakan JPG atau PNG 1280 × 720 dari kamera UFPR04 dengan posisi yang sesuai profil ROI.
        </div>
      </div>

      <div class="legend">
        <strong>Legenda Warna</strong>
        <div style="margin-top:6px;"><span class="dot empty"></span>Hijau: Kosong (0)</div>
        <div><span class="dot occupied"></span>Merah: Terisi mobil (1)</div>
      </div>
    </aside>

    <main>
      <h1>Fiveclock — Deteksi Status Slot Parkir Mobil</h1>
      <p class="subtitle">
        Periksa status setiap petak dan jumlah petak kosong pada foto kamera UFPR04.
      </p>

      <div id="errorBox" class="error-banner hidden" role="alert"></div>

      <div class="metrics-grid">
        <div class="card">
          <div class="metric-label">Petak Kosong</div>
          <div id="metricEmpty" class="metric-val">-</div>
          <div class="metric-sub" id="monitoredSlots">Petak terpantau</div>
        </div>
        <div class="card">
          <div class="metric-label">Terisi Mobil</div>
          <div id="metricOccupied" class="metric-val">-</div>
          <div class="metric-sub">Status kelas 1</div>
        </div>
        <div class="card">
          <div class="metric-label">Metode Aktif</div>
          <div id="metricMethod" class="metric-val" style="font-size:1.25rem;">-</div>
          <div id="metricMethodSub" class="metric-sub">–</div>
        </div>
        <div class="card">
          <div class="metric-label">Info Foto / Acuan</div>
          <div id="metricMatch" class="metric-val" style="font-size:1.25rem;">-</div>
          <div id="metricWeather" class="metric-sub">-</div>
        </div>
      </div>

      <div class="tabs">
        <button class="tab-btn active" data-tab="resultTab" type="button">Hasil Deteksi</button>
        <button class="tab-btn" data-tab="processTab" type="button">Detail Proses (Patch &amp; Mask)</button>
        <button class="tab-btn" data-tab="evalTab" type="button">Ringkasan Evaluasi &amp; Keterbatasan</button>
      </div>

      <section id="resultTab" class="tab-panel active">
        <div class="result-grid">
          <div class="card">
            <img id="annotatedImg" class="preview-img" alt="Hasil prediksi petak parkir" />
            <div id="imageCaption" class="muted" style="margin-top:8px;"></div>
          </div>
          <div class="card">
            <h2>Status Petak</h2>
            <table>
              <thead>
                <tr>
                  <th>Petak</th>
                  <th>Prediksi</th>
                  <th id="indicatorHeader">Indikator</th>
                  <th id="gtHeader">Label Acuan</th>
                </tr>
              </thead>
              <tbody id="slotsTableBody"></tbody>
            </table>
            <div id="mismatchNotice" class="notice hidden" style="margin-top:12px;"></div>
            <div class="actions">
              <button id="downloadPngBtn" class="btn-secondary" type="button" disabled>Unduh Gambar PNG</button>
              <button id="downloadCsvBtn" class="btn-secondary" type="button" disabled>Unduh Status CSV</button>
            </div>
          </div>
        </div>
      </section>

      <section id="processTab" class="tab-panel">
        <div class="card" style="margin-bottom: 16px;">
          <h2>Potongan petak (64 × 64)</h2>
          <p class="muted" style="margin:0;">
            Area di luar poligon diisi nilai median piksel di dalam petak agar mobil di petak sebelah tidak mengganggu fitur.
          </p>
          <div id="patchesGrid" class="patches-grid"></div>
        </div>

        <div class="card">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap;">
            <div>
              <h2 style="margin-bottom:2px;">Tahapan Pengolahan Metode Klasik</h2>
              <p class="muted" style="margin:0;">Tampilan dibatasi pada kotak pembatas petak yang dipilih.</p>
            </div>
            <div style="width:160px;">
              <select id="stageSlotSelect" aria-label="Petak untuk visualisasi tahapan">
                <option value="1">Petak 1</option>
                <option value="2">Petak 2</option>
                <option value="3">Petak 3</option>
                <option value="4">Petak 4</option>
              </select>
            </div>
          </div>
          <div id="stagesEmptyInfo" class="muted" style="margin-top:12px;">
            Pilih salah satu metode klasik untuk melihat tahap pengolahan citra.
          </div>
          <div id="stagesGrid" class="stages-grid hidden"></div>
        </div>
      </section>

      <section id="evalTab" class="tab-panel">
        <div class="card" style="margin-bottom: 16px;">
          <h2 id="metricsHeading">Perbandingan Enam Skenario (144 Observasi Uji · 36 Foto)</h2>
          <table>
            <thead>
              <tr>
                <th>Skenario</th>
                <th>Macro-F1</th>
                <th>Akurasi</th>
                <th>Kosong Terbaca Mobil</th>
                <th>Mobil Terbaca Kosong</th>
              </tr>
            </thead>
            <tbody id="metricsTableBody"></tbody>
          </table>
        </div>

        <div id="frameComparison" class="card hidden" style="margin-bottom: 16px;">
          <h2>Prediksi per metode pada foto ini</h2>
          <p id="comparisonCaption" class="muted"></p>
          <div class="table-scroll">
            <table>
              <thead><tr id="frameComparisonHeader"></tr></thead>
              <tbody id="frameComparisonBody"></tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <h2>Kendala &amp; Keterbatasan Sistem</h2>
          <ul>
            <li id="proposalTarget">Target proposal untuk metode lengkap adalah Macro-F1 ≥ 0,85.</li>
            <li>HOG + SVM merupakan pembanding tambahan. Hasil per cuaca bergantung pada jumlah sampel.</li>
            <li>Koordinat petak mengikuti anotasi kamera UFPR04. HOG + SVM dilatih dengan petak 1–4.</li>
          </ul>
          <p class="muted" style="margin-top:14px; border-top:1px solid var(--border); padding-top:10px;">
            <strong>Sumber Dataset &amp; Lisensi:</strong> PKLot (UFPR04) — de Almeida dkk. (2015), <em>Expert Systems with Applications</em> 42(11), 4937–4949 ·
            <a href="https://web.inf.ufpr.br/vri/databases/parking-lot-database/" target="_blank" rel="noopener">Sumber resmi UFPR</a> ·
            <a href="https://huggingface.co/datasets/Voxel51/PKLot" target="_blank" rel="noopener">Mirror Voxel51/PKLot</a> ·
            Lisensi CC BY 4.0.
          </p>
        </div>
      </section>
    </main>
  </div>

  <script>
    const state = {
      mode: "dataset",
      frames: [],
      uploadedDataUrl: null,
      uploadedFilename: "",
      lastResult: null,
      requestId: 0,
    };

    const el = (id) => document.getElementById(id);

    const METHOD_NAMES = {
      hog_svm: "HOG + SVM",
      baseline: "Baseline",
      klasik_lengkap: "Metode usulan lengkap",
      tanpa_normalisasi: "Tanpa normalisasi",
      tanpa_canny: "Tanpa Canny",
      tanpa_morfologi: "Tanpa morfologi",
    };

    function showError(msg) {
      const box = el("errorBox");
      if (!msg) {
        box.classList.add("hidden");
        box.textContent = "";
      } else {
        box.textContent = msg;
        box.classList.remove("hidden");
      }
    }

    function populateFrameSelect() {
      const filter = el("filterSelect").value;
      const date = el("dateSelect").value;
      const filtered = state.frames.filter((f) => {
        if (date && f.date !== date) return false;
        if (filter === "all") return true;
        if (filter === "svm_failed") return f.svm_failed;
        return f.weather === filter;
      });
      const select = el("frameSelect");
      select.innerHTML = "";
      filtered.forEach((f) => {
        const opt = document.createElement("option");
        opt.value = f.local;
        opt.textContent = `${f.name} · ${f.weather_label}${f.svm_failed ? " (gagal SVM)" : ""}`;
        select.appendChild(opt);
      });
      if (state.mode === "dataset") {
        runPrediction();
      }
    }

    async function runPrediction() {
      const requestId = ++state.requestId;
      state.lastResult = null;
      el("downloadPngBtn").disabled = true;
      el("downloadCsvBtn").disabled = true;
      el("annotatedImg").removeAttribute("src");
      ["imageCaption", "slotsTableBody", "patchesGrid", "stagesGrid", "mismatchNotice"].forEach(
        (id) => el(id).textContent = ""
      );
      el("mismatchNotice").classList.add("hidden");
      el("stagesGrid").classList.add("hidden");
      el("stagesEmptyInfo").classList.remove("hidden");
      el("frameComparison").classList.add("hidden");
      ["metricEmpty", "metricOccupied", "metricMethod", "metricMethodSub", "metricMatch", "metricWeather"]
        .forEach((id) => el(id).textContent = "–");
      showError("");
      const method = el("methodSelect").value;
      const stage_slot = el("stageSlotSelect").value;
      let payload;

      if (state.mode === "dataset") {
        const local = el("frameSelect").value;
        if (!local) return;
        payload = { mode: "dataset", local, method, stage_slot };
      } else {
        if (!state.uploadedDataUrl) return;
        payload = {
          mode: "upload",
          image_base64: state.uploadedDataUrl,
          filename: state.uploadedFilename,
          roi_profile: el("uploadProfile").value || null,
          method,
          stage_slot,
        };
      }

      try {
        const resp = await fetch("/api/predict", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (requestId !== state.requestId) return;
        if (!resp.ok) {
          throw new Error(data.error || "Terjadi kesalahan saat memproses gambar.");
        }
        state.lastResult = data;
        renderResult(data);
        el("downloadPngBtn").disabled = false;
        el("downloadCsvBtn").disabled = false;
      } catch (err) {
        if (requestId === state.requestId) showError(err.message);
      }
    }

    function renderResult(data) {
      el("metricEmpty").textContent = `${data.empty_count} / ${data.total_slots}`;
      el("monitoredSlots").textContent = `Dari ${data.total_slots} petak terpantau`;
      el("metricOccupied").textContent = `${data.occupied_count} / ${data.total_slots}`;
      el("metricMethod").textContent = METHOD_NAMES[data.method] || data.method;
      el("metricMethodSub").textContent = `Ukuran kerja ${data.work_size[0]}×${data.work_size[1]}`;

      if (data.correct_count !== null && data.correct_count !== undefined) {
        el("metricMatch").textContent = `${data.correct_count} / ${data.labeled_count} cocok`;
        el("metricWeather").textContent = `Tanggal ${data.date} · Cuaca: ${data.weather}`;
      } else {
        el("metricMatch").textContent = data.date ? "Label XML belum ada" : "Unggahan";
        el("metricWeather").textContent = data.source_name;
      }

      el("annotatedImg").src = data.annotated_data_url;
      el("imageCaption").textContent = `${data.source_name} · ${METHOD_NAMES[data.method]} · ${data.empty_count} petak kosong`;

      const hasGt = data.correct_count !== null && data.correct_count !== undefined;
      el("gtHeader").classList.toggle("hidden", !hasGt);
      el("indicatorHeader").textContent = data.slots[0]?.indicator_name || "Indikator";

      const tbody = el("slotsTableBody");
      tbody.innerHTML = "";
      data.slots.forEach((s) => {
        const tr = document.createElement("tr");
        const statusClass = s.pred === 1 ? "occupied" : "empty";
        let gtCell = "";
        if (hasGt) {
          const matchClass = s.match ? "ok" : "fail";
          const matchText = s.match ? "Benar" : "Salah";
          gtCell = s.ground_truth === undefined
            ? "<td>—</td>"
            : `<td>${s.ground_truth} <span class="badge ${matchClass}">${matchText}</span></td>`;
        }
        tr.innerHTML = `
          <td class="nowrap"><strong>Petak ${s.slot}</strong></td>
          <td class="nowrap"><span class="badge ${statusClass}">${s.status}</span></td>
          <td class="nowrap">${s.indicator_value}</td>
          ${gtCell}
        `;
        tbody.appendChild(tr);
      });

      const mismatch = el("mismatchNotice");
      if (hasGt && data.correct_count < data.labeled_count) {
        mismatch.textContent = `Terdapat ${data.labeled_count - data.correct_count} petak yang prediksinya berbeda dari label acuan pada foto ini.`;
        mismatch.classList.remove("hidden");
      } else {
        mismatch.classList.add("hidden");
      }

      const comparison = el("frameComparison");
      comparison.classList.toggle("hidden", !data.comparison);
      if (data.comparison) {
        el("comparisonCaption").textContent = data.source_name;
        const header = el("frameComparisonHeader");
        header.textContent = "";
        ["Skenario", ...data.slots.map((slot) => `Petak ${slot.slot}`)].forEach((label) => {
          const th = document.createElement("th");
          th.textContent = label;
          header.appendChild(th);
        });
        const rows = el("frameComparisonBody");
        rows.textContent = "";
        const addComparisonRow = (name, statuses) => {
          const row = rows.insertRow();
          [name, ...statuses].forEach((value) => row.insertCell().textContent = value);
        };
        addComparisonRow("Label XML", data.slots.map((slot) => slot.ground_truth ?? "—"));
        Object.entries(data.comparison).forEach(([method, statuses]) =>
          addComparisonRow(METHOD_NAMES[method], statuses)
        );
      }

      const patchesGrid = el("patchesGrid");
      patchesGrid.innerHTML = "";
      data.slots.forEach((s) => {
        const div = document.createElement("div");
        div.className = "thumb-card";
        div.innerHTML = `<img src="${s.patch_data_url}" alt="Patch petak ${s.slot}" /><strong>Petak ${s.slot}</strong><div class="muted">${s.status}</div>`;
        patchesGrid.appendChild(div);
      });

      const stagesGrid = el("stagesGrid");
      const stagesEmpty = el("stagesEmptyInfo");
      if (data.stages && data.stages.length > 0) {
        stagesEmpty.classList.add("hidden");
        stagesGrid.classList.remove("hidden");
        stagesGrid.innerHTML = "";
        data.stages.forEach((st) => {
          const div = document.createElement("div");
          div.className = "thumb-card";
          div.innerHTML = `<img src="${st.data_url}" alt="${st.title}" /><div>${st.title}</div>`;
          stagesGrid.appendChild(div);
        });
      } else {
        stagesGrid.classList.add("hidden");
        stagesEmpty.classList.remove("hidden");
      }
    }

    function downloadPng() {
      if (!state.lastResult) return;
      const a = document.createElement("a");
      a.href = state.lastResult.annotated_data_url;
      a.download = `prediksi_${state.lastResult.source_name.replace(/\.[^.]+$/, "")}_${state.lastResult.method}.png`;
      a.click();
    }

    function downloadCsv() {
      if (!state.lastResult) return;
      const d = state.lastResult;
      const hasGt = d.correct_count !== null && d.correct_count !== undefined;
      const header = hasGt
        ? ["petak", "prediksi", "indikator", "label_acuan", "sesuai"]
        : ["petak", "prediksi", "indikator"];
      const lines = [header.join(",")];
      d.slots.forEach((s) => {
        const cols = hasGt
          ? [s.slot, s.status, s.indicator_value, s.ground_truth ?? "", s.match === undefined ? "" : (s.match ? "Benar" : "Salah")]
          : [s.slot, s.status, s.indicator_value];
        lines.push(cols.map((v) => `"${String(v).replaceAll('"', '""')}"`).join(","));
      });
      const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `status_${d.source_name.replace(/\.[^.]+$/, "")}_${d.method}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    }

    async function init() {
      const [framesResp, metricsResp] = await Promise.all([
        fetch("/api/frames"),
        fetch("/api/metrics"),
      ]);
      const framesData = await framesResp.json();
      const metricsData = await metricsResp.json();
      state.frames = framesData.frames || [];
      if (framesData.full_dataset) {
        el("modeDatasetBtn").textContent = `UFPR04 (${framesData.slot_ids.length} petak)`;
        el("filterSelect").options[0].textContent = "Semua foto UFPR04";
        el("metricsHeading").textContent = "Perbandingan Enam Skenario · Tanggal Baru UFPR04";
        el("dateControls").classList.remove("hidden");
        el("uploadProfileControls").classList.remove("hidden");
        framesData.upload_profiles.forEach(({id, label}) => el("uploadProfile").add(new Option(label, id)));
        el("stageSlotSelect").replaceChildren(
          ...framesData.slot_ids.map((id) => new Option(`Petak ${id}`, id))
        );
        [...new Set(state.frames.map((frame) => frame.date))].sort().forEach((date) =>
          el("dateSelect").add(new Option(date, date))
        );
      }
      populateFrameSelect();

      const mBody = el("metricsTableBody");
      mBody.innerHTML = "";
      (metricsData.metrics || []).forEach((m) => {
        if (m.skenario === "klasik_lengkap") {
          const score = Number(m.macro_f1);
          el("proposalTarget").textContent =
            framesData.full_dataset
              ? `Macro-F1 usulan pada tanggal baru UFPR04 ${score.toFixed(4)}.`
              : `Macro-F1 usulan ${score.toFixed(4)} • target 0,85 ${score >= 0.85 ? "tercapai" : "belum tercapai"}.`;
        }
        const tr = document.createElement("tr");
        tr.innerHTML = `
          <td><strong>${METHOD_NAMES[m.skenario]}</strong></td>
          <td>${Number(m.macro_f1).toFixed(4)}</td>
          <td>${(Number(m.accuracy) * 100).toFixed(2)}%</td>
          <td>${m.kosong_dibaca_mobil}</td>
          <td>${m.mobil_dibaca_kosong}</td>
        `;
        mBody.appendChild(tr);
      });
    }

    el("modeDatasetBtn").addEventListener("click", () => {
      state.mode = "dataset";
      el("modeDatasetBtn").classList.add("active");
      el("modeUploadBtn").classList.remove("active");
      el("datasetControls").classList.remove("hidden");
      el("uploadControls").classList.add("hidden");
      runPrediction();
    });

    el("modeUploadBtn").addEventListener("click", () => {
      state.mode = "upload";
      el("modeUploadBtn").classList.add("active");
      el("modeDatasetBtn").classList.remove("active");
      el("datasetControls").classList.add("hidden");
      el("uploadControls").classList.remove("hidden");
      runPrediction();
    });

    el("filterSelect").addEventListener("change", populateFrameSelect);
    el("dateSelect").addEventListener("change", populateFrameSelect);
    el("frameSelect").addEventListener("change", runPrediction);
    el("methodSelect").addEventListener("change", runPrediction);
    el("uploadProfile").addEventListener("change", runPrediction);
    el("stageSlotSelect").addEventListener("change", runPrediction);
    el("downloadPngBtn").addEventListener("click", downloadPng);
    el("downloadCsvBtn").addEventListener("click", downloadCsv);

    el("fileInput").addEventListener("change", (event) => {
      const file = event.target.files?.[0];
      if (!file) return;
      state.uploadedDataUrl = null;
      runPrediction();
      if (file.size > 14 * 1024 * 1024) {
        showError("Ukuran foto maksimal 14 MB.");
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        if (event.target.files?.[0] !== file) return;
        state.uploadedFilename = file.name;
        state.uploadedDataUrl = reader.result;
        if (state.mode === "upload") runPrediction();
      };
      reader.onerror = () => showError("File gagal dibaca.");
      reader.readAsDataURL(file);
    });

    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
        document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
        btn.classList.add("active");
        el(btn.dataset.tab).classList.add("active");
      });
    });

    init().catch((err) => showError(err.message));
  </script>
</body>
</html>
"""


def create_handler(engine: ParkingDemoEngine):
    """Membuat HTTP request handler yang terhubung ke ParkingDemoEngine."""

    class DemoHandler(BaseHTTPRequestHandler):
        def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, html: str) -> None:
            body = html.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                self._send_html(HTML_PAGE)
            elif path == "/api/frames":
                self._send_json({"frames": engine.test_frame_list, "full_dataset": engine.full_dataset,
                                 "slot_ids": list(UFPR04_SLOTS) if engine.full_dataset else engine.slots,
                                 "upload_profiles": engine.upload_profiles})
            elif path == "/api/metrics":
                self._send_json({"metrics": engine.metrics_rows})
            else:
                self._send_json({"error": "Endpoint tidak ditemukan."}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path != "/api/predict":
                self._send_json({"error": "Endpoint tidak ditemukan."}, status=HTTPStatus.NOT_FOUND)
                return

            try:
                content_length = int(self.headers.get("Content-Length", "0"))
                if content_length <= 0 or content_length > 20 * 1024 * 1024:
                    raise ValueError("Ukuran permintaan tidak valid (maksimal 20 MB).")
                raw = self.rfile.read(content_length)
                body = json.loads(raw.decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError("Permintaan harus berupa objek JSON.")
                mode = body.get("mode", "dataset")
                method = body.get("method", "klasik_lengkap")
                stage_slot = str(body.get("stage_slot", "1"))

                if mode == "dataset":
                    result = engine.predict_test_frame(
                        local_path=body["local"],
                        method=method,
                        stage_slot=stage_slot,
                    )
                elif mode == "upload":
                    result = engine.predict_uploaded_base64(
                        image_base64=body["image_base64"],
                        filename=body.get("filename", "unggahan.jpg"),
                        method=method,
                        stage_slot=stage_slot,
                        roi_profile=body.get("roi_profile"),
                    )
                else:
                    raise ValueError(f"Mode tidak dikenal: {mode}")

                self._send_json(result)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)

        def log_message(self, format: str, *args) -> None:
            return

    return DemoHandler


def serve(
    host: str = "127.0.0.1", port: int = 8000, open_browser: bool = True,
    dataset_ufpr04: Path | None = None,
) -> None:
    """Menjalankan server demo lokal Fiveclock."""
    engine = ParkingDemoEngine(ROOT, dataset_ufpr04=dataset_ufpr04)
    server = ThreadingHTTPServer((host, port), create_handler(engine))
    url = f"http://{host}:{port}"
    print(f"Fiveclock Demo berjalan di {url} (tekan Ctrl+C untuk berhenti)")
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer dihentikan.")
    finally:
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Jalankan aplikasi demo Fiveclock.")
    parser.add_argument("--host", default="127.0.0.1", help="Alamat host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port server lokal (default: 8000)")
    parser.add_argument("--no-browser", action="store_true", help="Jangan buka browser secara otomatis")
    parser.add_argument("--dataset-ufpr04", type=Path, help="Folder UFPR04 lengkap dari arsip PKLot")
    args = parser.parse_args()
    try:
        serve(host=args.host, port=args.port, open_browser=not args.no_browser, dataset_ufpr04=args.dataset_ufpr04)
    except (OSError, KeyError, ValueError) as exc:
        parser.exit(1, f"Demo gagal dimulai: {exc}\n")
