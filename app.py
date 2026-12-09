"""Aplikasi demo web lokal untuk deteksi status empat petak parkir PKLot UFPR04 (Fiveclock).

Tidak memerlukan library tambahan di luar requirements.txt.
Jalankan:
    python app.py
Lalu buka http://127.0.0.1:8000 di browser.
"""
from __future__ import annotations

import argparse
import base64
import csv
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

from parking import SCENARIOS, classical_stages, feature

ROOT = Path(__file__).resolve().parent
MODEL_PATH = ROOT / "results" / "hog_svm.joblib"
MANIFEST_PATH = ROOT / "data" / "manifest.json"
PARAMS_PATH = ROOT / "results" / "parameter.json"
METRICS_PATH = ROOT / "results" / "metrik.csv"
PREDICTIONS_PATH = ROOT / "results" / "prediksi_uji.csv"

WEATHER_LABELS = {
    "sunny": "Cerah",
    "cloudy": "Berawan",
    "rainy": "Hujan",
}

COLOR_EMPTY_BGR = (80, 190, 50)
COLOR_OCCUPIED_BGR = (60, 60, 230)


def mask_from_polygon(points: np.ndarray, work_size: tuple[int, int]) -> np.ndarray:
    """Membuat mask boolean dari koordinat poligon piksel pada ukuran kerja."""
    mask = np.zeros((work_size[1], work_size[0]), dtype=np.uint8)
    cv2.fillPoly(mask, [np.asarray(points, dtype=np.int32)], 1)
    return mask.astype(bool)


def extract_patch_64(gray: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Mengambil potongan 64x64 petak yang identik dengan input ekstraksi HOG."""
    y, x = np.where(mask)
    pixels = gray.copy()
    pixels[~mask] = int(np.median(pixels[mask]))
    patch = pixels[y.min() : y.max() + 1, x.min() : x.max() + 1]
    return cv2.resize(patch, (64, 64), interpolation=cv2.INTER_AREA)


def encode_png_data_url(image: np.ndarray) -> str:
    """Mengonversi citra BGR atau grayscale ke data URL PNG base64."""
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise RuntimeError("Gagal mengodekan gambar ke PNG.")
    b64 = base64.b64encode(encoded.tobytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def draw_overlay(resized_bgr: np.ndarray, results: list[dict], polygons: dict[str, np.ndarray]) -> np.ndarray:
    """Menggambar poligon semi-transparan dan label status empat petak pada foto."""
    overlay = resized_bgr.copy()
    canvas = resized_bgr.copy()

    for item in results:
        pts = polygons[item["slot"]]
        color = COLOR_OCCUPIED_BGR if item["pred"] == 1 else COLOR_EMPTY_BGR
        cv2.fillPoly(overlay, [pts], color)

    cv2.addWeighted(overlay, 0.28, canvas, 0.72, 0, canvas)

    compact = len(results) > 8
    font_scale = 0.38 if compact else 0.52

    for item in results:
        slot = item["slot"]
        pts = polygons[slot]
        color = COLOR_OCCUPIED_BGR if item["pred"] == 1 else COLOR_EMPTY_BGR
        cv2.polylines(canvas, [pts], True, color, 2, cv2.LINE_AA)

        if compact:
            text = f"{slot}:{'M' if item['pred'] == 1 else 'K'}"
        else:
            short_status = "Mobil" if item["pred"] == 1 else "Kosong"
            text = f"P{slot}: {short_status}"
        x, y = pts.min(axis=0)
        x = int(max(4, min(x, canvas.shape[1] - (55 if compact else 130))))
        y = int(max(16 if compact else 22, y - 4))

        (tw, th), baseline = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)
        cv2.rectangle(canvas, (x - 3, y - th - 3), (x + tw + 3, y + baseline + 2), color, -1)
        cv2.putText(
            canvas,
            text,
            (x, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

    return canvas


class ParkingDemoEngine:
    """Memuat model, data manifest, dan menjalankan inferensi status petak parkir."""

    def __init__(
        self,
        root: Path = ROOT,
        results_dir: str = "results",
        manifest_rel: str = "data/manifest.json",
    ) -> None:
        self.root = Path(root)
        res_path = self.root / results_dir
        model_path = res_path / "hog_svm.joblib"
        if not model_path.is_file():
            raise FileNotFoundError(
                f"Model tidak ditemukan di {model_path}. Jalankan skrip pelatihan terlebih dahulu."
            )

        bundle = joblib.load(model_path)
        self.model = bundle["model"]
        self.work_size = tuple(bundle["work_size"])
        self.classes = tuple(bundle["classes"])
        self.polygons = {
            str(slot): np.asarray(pts, dtype=np.int32)
            for slot, pts in bundle["polygons"].items()
        }
        self.slots = sorted(self.polygons.keys(), key=lambda s: int(s))
        self.masks = {slot: mask_from_polygon(self.polygons[slot], self.work_size) for slot in self.slots}
        self.region = np.logical_or.reduce([self.masks[slot] for slot in self.slots])

        self.manifest = json.loads((self.root / manifest_rel).read_text(encoding="utf-8"))
        self.params = json.loads((res_path / "parameter.json").read_text(encoding="utf-8"))

        self.references: dict[str, np.ndarray] = {}
        for slot, frame in self.manifest["references"].items():
            ref_path = self.root / frame["local"]
            ref_img = cv2.imread(str(ref_path))
            if ref_img is None:
                raise FileNotFoundError(f"Gagal membaca foto acuan: {ref_path}")
            resized_ref = cv2.resize(ref_img, self.work_size, interpolation=cv2.INTER_AREA)
            self.references[str(slot)] = cv2.cvtColor(resized_ref, cv2.COLOR_BGR2GRAY)

        self.metrics_rows: list[dict] = []
        metrics_path = res_path / "metrik.csv"
        if metrics_path.is_file():
            with metrics_path.open(encoding="utf-8") as handle:
                self.metrics_rows = list(csv.DictReader(handle))

        self.svm_failed_images: set[str] = set()
        preds_path = res_path / "prediksi_uji.csv"
        if preds_path.is_file():
            with preds_path.open(encoding="utf-8") as handle:
                for row in csv.DictReader(handle):
                    if int(row["label"]) != int(row["hog_svm"]):
                        self.svm_failed_images.add(row["citra"])

        self.test_frames: dict[str, dict] = {}
        self.test_frame_list: list[dict] = []
        for frame in self.manifest["frames"]:
            if frame["split"] == "test":
                self.test_frames[frame["local"]] = frame
                self.test_frame_list.append(
                    {
                        "local": frame["local"],
                        "name": Path(frame["local"]).name,
                        "date": frame["date"],
                        "weather": frame["weather"],
                        "weather_label": WEATHER_LABELS.get(frame["weather"], frame["weather"]),
                        "svm_failed": frame["local"] in self.svm_failed_images,
                    }
                )

    def predict_bgr(
        self,
        bgr_image: np.ndarray,
        method: str = "hog_svm",
        frame_meta: dict | None = None,
        stage_slot: str = "1",
        source_name: str = "unggahan",
    ) -> dict:
        """Memprediksi status empat petak dan mengembalikan hasil siap tampil (JSON)."""
        if method not in ("hog_svm", "baseline", "klasik_lengkap"):
            raise ValueError(f"Metode tidak dikenal: {method}")
        if stage_slot not in self.slots:
            stage_slot = self.slots[0]

        resized = cv2.resize(bgr_image, self.work_size, interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)

        slot_results: list[dict] = []
        stage_images: list[dict] = []

        if method == "hog_svm":
            for slot in self.slots:
                mask = self.masks[slot]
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
            for slot in self.slots:
                mask = self.masks[slot]
                stages = classical_stages(
                    gray,
                    self.references[slot],
                    self.region,
                    scenario_params,
                    diff_thresh,
                )
                ratio = float(stages[-1][mask].mean())
                pred = int(ratio >= occ_thresh)
                patch = extract_patch_64(gray, mask)
                slot_results.append(
                    {
                        "slot": slot,
                        "pred": pred,
                        "status": self.classes[pred],
                        "indicator_name": f"Rasio piksel aktif (ambang {occ_thresh:.0%})",
                        "indicator_value": f"{ratio:.1%}",
                        "patch_data_url": encode_png_data_url(patch),
                    }
                )
                if slot == stage_slot:
                    current, diff, changes, new_edges, combined, final_mask = stages
                    stage_defs = [
                        ("1. Citra Kerja / Normalisasi", current),
                        ("2. Selisih Absolut", diff),
                        (f"3. Mask Selisih (>{diff_thresh})", (changes * 255).astype(np.uint8)),
                        ("4. Tepi Baru (Canny)", (new_edges * 255).astype(np.uint8)),
                        ("5. Gabungan OR", (combined * 255).astype(np.uint8)),
                        ("6. Hasil Morfologi", (final_mask * 255).astype(np.uint8)),
                    ]
                    stage_images = [
                        {"title": title, "data_url": encode_png_data_url(img)}
                        for title, img in stage_defs
                    ]

        correct_count: int | None = None
        if frame_meta is not None:
            correct_count = 0
            for item in slot_results:
                gt = int(frame_meta["spaces"][item["slot"]]["label"])
                item["ground_truth"] = self.classes[gt]
                item["match"] = gt == item["pred"]
                if item["match"]:
                    correct_count += 1

        annotated = draw_overlay(resized, slot_results, self.polygons)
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
            "correct_count": correct_count,
            "annotated_data_url": encode_png_data_url(annotated),
            "slots": slot_results,
            "stage_slot": stage_slot,
            "stages": stage_images,
        }

    def predict_test_frame(self, local_path: str, method: str = "hog_svm", stage_slot: str = "1") -> dict:
        """Memprediksi salah satu dari 36 foto uji yang terdaftar di manifest."""
        if local_path not in self.test_frames:
            raise KeyError(f"Foto uji tidak ditemukan: {local_path}")
        frame = self.test_frames[local_path]
        img = cv2.imread(str(self.root / frame["local"]))
        if img is None:
            raise FileNotFoundError(f"Gagal membaca gambar: {frame['local']}")
        return self.predict_bgr(
            bgr_image=img,
            method=method,
            frame_meta=frame,
            stage_slot=stage_slot,
            source_name=Path(frame["local"]).name,
        )

    def predict_uploaded_base64(
        self,
        image_base64: str,
        filename: str = "unggahan.jpg",
        method: str = "hog_svm",
        stage_slot: str = "1",
    ) -> dict:
        """Memprediksi citra yang diunggah pengguna dalam format base64/data URL."""
        raw_b64 = image_base64.split(",", 1)[1] if "," in image_base64 else image_base64
        raw_bytes = base64.b64decode(raw_b64)
        arr = np.frombuffer(raw_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("File yang diunggah bukan gambar valid (JPG/PNG).")
        return self.predict_bgr(
            bgr_image=img,
            method=method,
            frame_meta=None,
            stage_slot=stage_slot,
            source_name=filename,
        )


HTML_PAGE = """<!DOCTYPE html>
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
        <p id="sidebarSubtitle" class="muted" style="margin:0;">Fiveclock · PKLot UFPR04 (4 petak)</p>
      </div>

      <div id="slotModeBox">
        <label for="slotModeSelect">Cakupan Petak</label>
        <select id="slotModeSelect">
          <option value="4_slots">4 Petak (Asli Proyek)</option>
        </select>
      </div>

      <div>
        <label>Sumber Foto</label>
        <div class="radio-group">
          <button id="modeDatasetBtn" class="radio-btn active" type="button">Foto Uji</button>
          <button id="modeUploadBtn" class="radio-btn" type="button">Unggah Foto</button>
        </div>
      </div>

      <div>
        <label for="methodSelect">Metode Klasifikasi</label>
        <select id="methodSelect">
          <option value="hog_svm">HOG + SVM (Utama · F1 0,957)</option>
          <option value="baseline">Baseline · Grayscale (F1 0,858)</option>
          <option value="klasik_lengkap">Klasik Lengkap (F1 0,470)</option>
        </select>
      </div>

      <div id="datasetControls">
        <div style="margin-bottom: 12px;">
          <label for="filterSelect">Filter Foto Uji</label>
          <select id="filterSelect">
            <option value="all">Semua foto uji (36)</option>
            <option value="sunny">Cerah (sunny)</option>
            <option value="cloudy">Berawan (cloudy)</option>
            <option value="rainy">Hujan (rainy)</option>
            <option value="svm_failed">Kasus gagal SVM</option>
          </select>
        </div>
        <div>
          <label for="frameSelect">Pilih Foto</label>
          <select id="frameSelect"></select>
        </div>
      </div>

      <div id="uploadControls" class="hidden">
        <label for="fileInput">Pilih File Gambar (.jpg / .png)</label>
        <input id="fileInput" type="file" accept="image/jpeg,image/png" />
        <div class="notice" style="margin-top: 10px;">
          Koordinat 4 poligon bersifat tetap untuk sudut kamera PKLot UFPR04. Foto dari sudut kamera lain tidak akan tepat.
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
        Aplikasi demo menampilkan prediksi kosong/terisi pada 4 petak parkir (ID 1–4) dan jumlah petak kosong dari citra kamera tetap PKLot UFPR04.
      </p>

      <div id="errorBox" class="error-banner hidden"></div>

      <div class="metrics-grid">
        <div class="card">
          <div class="metric-label">Petak Kosong</div>
          <div id="metricEmpty" class="metric-val">-</div>
          <div class="metric-sub">Dari 4 petak terpantau</div>
        </div>
        <div class="card">
          <div class="metric-label">Terisi Mobil</div>
          <div id="metricOccupied" class="metric-val">-</div>
          <div class="metric-sub">Status kelas 1</div>
        </div>
        <div class="card">
          <div class="metric-label">Metode Aktif</div>
          <div id="metricMethod" class="metric-val" style="font-size:1.25rem;">-</div>
          <div id="metricMethodSub" class="metric-sub">Ukuran kerja 960×540</div>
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
            <img id="annotatedImg" class="preview-img" alt="Hasil prediksi empat petak parkir" />
            <div id="imageCaption" class="muted" style="margin-top:8px;"></div>
          </div>
          <div class="card">
            <h2>Status Empat Petak</h2>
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
              <button id="downloadPngBtn" class="btn-secondary" type="button">Unduh Gambar PNG</button>
              <button id="downloadCsvBtn" class="btn-secondary" type="button">Unduh Status CSV</button>
            </div>
          </div>
        </div>
      </section>

      <section id="processTab" class="tab-panel">
        <div class="card" style="margin-bottom: 16px;">
          <h2>Potongan 4 Petak (64×64) untuk Ekstraksi Fitur HOG</h2>
          <p class="muted" style="margin:0;">
            Area di luar poligon diisi nilai median piksel di dalam petak agar mobil di petak sebelah tidak mengganggu fitur.
          </p>
          <div id="patchesGrid" class="patches-grid"></div>
        </div>

        <div class="card">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap;">
            <div>
              <h2 style="margin-bottom:2px;">Tahapan Pengolahan Metode Klasik</h2>
              <p class="muted" style="margin:0;">Tampil saat metode Baseline atau Metode Klasik Lengkap dipilih.</p>
            </div>
            <div style="width:160px;">
              <select id="stageSlotSelect">
                <option value="1">Petak 1</option>
                <option value="2">Petak 2</option>
                <option value="3">Petak 3</option>
                <option value="4">Petak 4</option>
              </select>
            </div>
          </div>
          <div id="stagesEmptyInfo" class="muted" style="margin-top:12px;">
            Ubah <strong>Metode Klasifikasi</strong> di panel kiri ke <strong>Baseline</strong> atau <strong>Metode Klasik Lengkap</strong> untuk melihat visualisasi mask tiap tahap.
          </div>
          <div id="stagesGrid" class="stages-grid hidden"></div>
        </div>
      </section>

      <section id="evalTab" class="tab-panel">
        <div class="card" style="margin-bottom: 16px;">
          <h2>Perbandingan Enam Skenario (144 Observasi Uji · 36 Foto)</h2>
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

        <div class="card">
          <h2>Kendala &amp; Keterbatasan Sistem</h2>
          <ul>
            <li><strong>Metode klasik lengkap belum mencapai target 0,85</strong> (Macro-F1 <strong>0,4696</strong>): 51 dari 56 petak kosong salah terbaca mobil karena normalisasi P5–P95 pada area gabungan 4 petak sensitif terhadap kehadiran mobil di petak sebelah, dan penggabungan OR dengan Canny menambah noise dari bayangan serta tekstur aspal.</li>
            <li><strong>Model utama (HOG + Linear SVM)</strong> mencapai Macro-F1 <strong>0,9569</strong> (138/144 benar), namun masih memiliki <strong>6 kesalahan</strong> (mobil terbaca kosong) yang seluruhnya terjadi pada kondisi <strong>berawan/redup</strong>.</li>
            <li><strong>Kamera &amp; cakupan objek tetap</strong>: koordinat poligon dan model disusun untuk 4 petak pada kamera tetap PKLot UFPR04 dan belum dilatih membedakan mobil dari motor atau objek lain.</li>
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
      slotMode: "4_slots",
      mode: "dataset",
      frames: [],
      uploadedDataUrl: null,
      uploadedFilename: "",
      lastResult: null,
    };

    const el = (id) => document.getElementById(id);

    const METHOD_NAMES = {
      hog_svm: "HOG + SVM",
      baseline: "Baseline",
      klasik_lengkap: "Klasik Lengkap",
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
      const filtered = state.frames.filter((f) => {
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
      if (filtered.length > 0 && state.mode === "dataset") {
        runPrediction();
      }
    }

    async function runPrediction() {
      showError("");
      const method = el("methodSelect").value;
      const stage_slot = el("stageSlotSelect").value;
      let payload;

      if (state.mode === "dataset") {
        const local = el("frameSelect").value;
        if (!local) return;
        payload = { slot_mode: state.slotMode, mode: "dataset", local, method, stage_slot };
      } else {
        if (!state.uploadedDataUrl) return;
        payload = {
          slot_mode: state.slotMode,
          mode: "upload",
          image_base64: state.uploadedDataUrl,
          filename: state.uploadedFilename,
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
        if (!resp.ok) {
          throw new Error(data.error || "Terjadi kesalahan saat memproses gambar.");
        }
        state.lastResult = data;
        renderResult(data);
      } catch (err) {
        showError(err.message);
      }
    }

    function renderResult(data) {
      el("metricEmpty").textContent = `${data.empty_count} / ${data.total_slots}`;
      el("metricOccupied").textContent = `${data.occupied_count} / ${data.total_slots}`;
      el("metricMethod").textContent = METHOD_NAMES[data.method] || data.method;
      el("metricMethodSub").textContent = `Ukuran kerja ${data.work_size[0]}×${data.work_size[1]}`;

      if (data.correct_count !== null && data.correct_count !== undefined) {
        el("metricMatch").textContent = `${data.correct_count} / ${data.total_slots} cocok`;
        el("metricWeather").textContent = `Tanggal ${data.date} · Cuaca: ${data.weather}`;
      } else {
        el("metricMatch").textContent = "Unggahan";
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
          gtCell = `<td>${s.ground_truth} <span class="badge ${matchClass}">${matchText}</span></td>`;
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
      if (hasGt && data.correct_count < data.total_slots) {
        mismatch.textContent = `Terdapat ${data.total_slots - data.correct_count} petak yang prediksinya berbeda dari label acuan pada foto ini.`;
        mismatch.classList.remove("hidden");
      } else {
        mismatch.classList.add("hidden");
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
      a.download = `prediksi_${state.lastResult.source_name.replace(/\\.[^.]+$/, "")}_${state.lastResult.method}.png`;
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
          ? [s.slot, s.status, s.indicator_value, s.ground_truth, s.match ? "Benar" : "Salah"]
          : [s.slot, s.status, s.indicator_value];
        lines.push(cols.map((v) => `"${String(v).replaceAll('"', '""')}"`).join(","));
      });
      const blob = new Blob([lines.join("\\n")], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `status_${d.source_name.replace(/\\.[^.]+$/, "")}_${d.method}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    }

    async function loadSlotMode(slotMode) {
      state.slotMode = slotMode;
      const [framesResp, metricsResp] = await Promise.all([
        fetch(`/api/frames?slot_mode=${encodeURIComponent(slotMode)}`),
        fetch(`/api/metrics?slot_mode=${encodeURIComponent(slotMode)}`),
      ]);
      const framesData = await framesResp.json();
      const metricsData = await metricsResp.json();
      state.frames = framesData.frames || [];

      const slots = framesData.slots || ["1", "2", "3", "4"];
      el("sidebarSubtitle").textContent = `Fiveclock · PKLot UFPR04 (${slots.length} petak)`;
      const stageSelect = el("stageSlotSelect");
      stageSelect.innerHTML = "";
      slots.forEach((s) => {
        const opt = document.createElement("option");
        opt.value = s;
        opt.textContent = `Petak ${s}`;
        stageSelect.appendChild(opt);
      });

      populateFrameSelect();

      const mBody = el("metricsTableBody");
      mBody.innerHTML = "";
      (metricsData.metrics || []).forEach((m) => {
        const tr = document.createElement("tr");
        tr.innerHTML = `
          <td><strong>${m.skenario}</strong></td>
          <td>${Number(m.macro_f1).toFixed(4)}</td>
          <td>${(Number(m.accuracy) * 100).toFixed(2)}%</td>
          <td>${m.kosong_dibaca_mobil}</td>
          <td>${m.mobil_dibaca_kosong}</td>
        `;
        mBody.appendChild(tr);
      });
    }

    async function init() {
      const modesResp = await fetch("/api/modes");
      const modesData = await modesResp.json();
      const select = el("slotModeSelect");
      select.innerHTML = "";
      (modesData.modes || []).forEach((m) => {
        const opt = document.createElement("option");
        opt.value = m.id;
        opt.textContent = m.label;
        select.appendChild(opt);
      });
      if ((modesData.modes || []).length <= 1) {
        el("slotModeBox").classList.add("hidden");
      }
      await loadSlotMode(select.value || "4_slots");
    }

    el("slotModeSelect").addEventListener("change", (e) => {
      loadSlotMode(e.target.value).catch((err) => showError(err.message));
    });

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
      if (state.uploadedDataUrl) runPrediction();
    });

    el("filterSelect").addEventListener("change", populateFrameSelect);
    el("frameSelect").addEventListener("change", runPrediction);
    el("methodSelect").addEventListener("change", runPrediction);
    el("stageSlotSelect").addEventListener("change", runPrediction);
    el("downloadPngBtn").addEventListener("click", downloadPng);
    el("downloadCsvBtn").addEventListener("click", downloadCsv);

    el("fileInput").addEventListener("change", (event) => {
      const file = event.target.files?.[0];
      if (!file) return;
      state.uploadedFilename = file.name;
      const reader = new FileReader();
      reader.onload = () => {
        state.uploadedDataUrl = reader.result;
        runPrediction();
      };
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


def create_handler(engines: dict[str, ParkingDemoEngine], mode_labels: dict[str, str]):
    """Membuat HTTP request handler yang terhubung ke ParkingDemoEngine."""

    def get_engine(slot_mode: str | None) -> ParkingDemoEngine:
        key = slot_mode if slot_mode in engines else "4_slots"
        return engines[key]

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
            parsed = urlparse(self.path)
            path = parsed.path
            from urllib.parse import parse_qs

            qs = parse_qs(parsed.query)
            slot_mode = qs.get("slot_mode", ["4_slots"])[0]
            if path in ("/", "/index.html"):
                self._send_html(HTML_PAGE)
            elif path == "/api/modes":
                self._send_json(
                    {
                        "modes": [
                            {"id": k, "label": mode_labels[k]}
                            for k in engines
                        ]
                    }
                )
            elif path == "/api/frames":
                eng = get_engine(slot_mode)
                self._send_json({"frames": eng.test_frame_list, "slots": eng.slots})
            elif path == "/api/metrics":
                eng = get_engine(slot_mode)
                self._send_json({"metrics": eng.metrics_rows})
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
                eng = get_engine(body.get("slot_mode"))
                mode = body.get("mode", "dataset")
                method = body.get("method", "hog_svm")
                stage_slot = str(body.get("stage_slot", "1"))

                if mode == "dataset":
                    result = eng.predict_test_frame(
                        local_path=body["local"],
                        method=method,
                        stage_slot=stage_slot,
                    )
                elif mode == "upload":
                    result = eng.predict_uploaded_base64(
                        image_base64=body["image_base64"],
                        filename=body.get("filename", "unggahan.jpg"),
                        method=method,
                        stage_slot=stage_slot,
                    )
                else:
                    raise ValueError(f"Mode tidak dikenal: {mode}")

                self._send_json(result)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)

        def log_message(self, format: str, *args) -> None:
            return

    return DemoHandler


def serve(host: str = "127.0.0.1", port: int = 8000, open_browser: bool = True) -> None:
    """Menjalankan server demo lokal Fiveclock."""
    engines: dict[str, ParkingDemoEngine] = {
        "4_slots": ParkingDemoEngine(ROOT, results_dir="results", manifest_rel="data/manifest.json"),
    }
    mode_labels = {
        "4_slots": "4 Petak (Asli Proyek)",
        "all_slots": "Semua 28 Petak (UFPR04 Lengkap)",
    }
    if (ROOT / "results_all_slots" / "hog_svm.joblib").is_file() and (
        ROOT / "data" / "manifest_all_slots.json"
    ).is_file():
        engines["all_slots"] = ParkingDemoEngine(
            ROOT,
            results_dir="results_all_slots",
            manifest_rel="data/manifest_all_slots.json",
        )

    server = ThreadingHTTPServer((host, port), create_handler(engines, mode_labels))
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
    args = parser.parse_args()
    serve(host=args.host, port=args.port, open_browser=not args.no_browser)
