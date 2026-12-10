"""Jalankan konfigurasi Fiveclock yang telah dikunci pada seluruh arsip UFPR04."""
import argparse
from collections import defaultdict
from dataclasses import dataclass
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree

import cv2
import joblib
import numpy as np

from parking import SCENARIOS, SIZE, classical_stages, feature, mask_for, scores, write_csv

METHODS = (*SCENARIOS, "hog_svm")
UFPR04_SLOTS = tuple(map(str, range(1, 29)))
WEATHER = {"Sunny": "cerah", "Cloudy": "berawan", "Rainy": "hujan"}


@dataclass
class Calibration:
    reference: np.ndarray
    masks: dict
    polygons: dict
    region: np.ndarray


def load_calibration(dataset, profile):
    source = dataset / profile["reference"]
    image_bytes = source.read_bytes()
    if hashlib.sha256(image_bytes).hexdigest() != profile["sha256"]:
        raise ValueError(f"Checksum acuan UFPR04 berbeda: {source}")
    image = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None or image.shape[1::-1] != SIZE:
        raise ValueError(f"Resolusi citra acuan UFPR04 tidak valid: {source}")
    masks, polygons = {}, {}
    for slot, points in profile["polygons"].items():
        masks[slot], polygons[slot] = mask_for(points)
    return Calibration(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), masks, polygons,
                       np.logical_or.reduce(list(masks.values())))


def initialize(project, dataset, profiles):
    global calibrations, crops, parameters, model
    cv2.setNumThreads(1)
    manifest_path = project / "data/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    configuration = json.loads((project / "results/parameter.json").read_text())
    bundle = joblib.load(project / "results/hog_svm.joblib")
    if configuration["manifest_sha256"] != digest or bundle["manifest_sha256"] != digest:
        raise ValueError("Manifest, ambang dan model harus berasal dari evaluasi yang sama.")
    if tuple(configuration["work_size"]) != SIZE or tuple(bundle["work_size"]) != SIZE:
        raise ValueError("Ukuran kerja model, ambang dan pipeline berbeda.")
    if configuration["reference"] != manifest["reference"]["local"]:
        raise ValueError("Foto acuan tidak cocok dengan konfigurasi terkunci.")
    calibrations = {name: load_calibration(dataset, profile) for name, profile in profiles.items()}
    crops = {}
    for name, calibration in calibrations.items():
        crops[name] = []
        for slot in UFPR04_SLOTS:
            x, y, width, height = cv2.boundingRect(calibration.polygons[slot])
            bounds = (slice(y, y + height), slice(x, x + width))
            crops[name].append((bounds, calibration.masks[slot][bounds]))
    parameters = configuration["thresholds"]
    model = bundle["model"]


def read_annotations(path):
    parking = ElementTree.parse(path).getroot()
    if parking.tag != "parking" or parking.get("id", "").lower() != "ufpr04":
        raise ValueError(f"Anotasi bukan dari UFPR04: {path}")
    labels, polygons = {}, {}
    for space in parking.findall("space"):
        slot = str(int(space.attrib["id"]))
        if slot in polygons:
            raise ValueError(f"ID petak ganda: {path}, petak {slot}")
        polygon = tuple((int(point.attrib["x"]), int(point.attrib["y"]))
                        for point in space.findall("./contour/*") if point.tag.lower() == "point")
        if len(polygon) != 4:
            raise ValueError(f"Poligon petak tidak lengkap: {path}, petak {slot}")
        polygons[slot] = polygon
        occupied = space.get("occupied")
        labels[slot] = int(occupied) if occupied in {"0", "1"} else None
    if set(polygons) != set(UFPR04_SLOTS):
        raise ValueError(f"XML harus memuat petak 1–28: {path}")
    return labels, tuple(polygons[slot] for slot in UFPR04_SLOTS)


def predict(item):
    path, relative, date, hour, weather, subset, profile, annotations = item
    calibration = calibrations[profile]
    tiles = crops[profile]
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None or img.shape[1::-1] != SIZE:
        raise ValueError(f"Citra gagal dibaca pada resolusi {SIZE}: {path}")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    ratios, predictions = {}, {}
    for method, flags in SCENARIOS.items():
        thresholds = parameters[method]
        mask = classical_stages(gray, calibration.reference, calibration.region,
                                flags, thresholds["difference_threshold"])[-1]
        values = [float(mask[bounds][slot_mask].mean()) for bounds, slot_mask in tiles]
        ratios[method] = values
        predictions[method] = [int(value >= thresholds["occupancy_threshold"]) for value in values]
    predictions["hog_svm"] = model.predict(np.stack([feature(gray[bounds], mask) for bounds, mask in tiles])).tolist()
    shared = dict(citra=relative, tanggal=date, jam=hour, cuaca=weather, kelompok=subset, profil_roi=profile)
    rows = []
    for i, slot in enumerate(UFPR04_SLOTS):
        label = annotations[slot]
        status = "valid" if label is not None else "label_xml_kosong"
        rows.append(dict(**shared, petak=slot, label_xml=label, status_anotasi=status,
                         **{method: predictions[method][i] for method in METHODS},
                         **{f"rasio_{method}": round(ratios[method][i], 8) for method in SCENARIOS}))
    by_image = dict(**shared, jumlah_petak=len(rows),
                    jumlah_label_xml_valid=sum(row["label_xml"] is not None for row in rows))
    for method in METHODS:
        by_image[f"kosong_{method}"] = predictions[method].count(0)
        for i, slot in enumerate(UFPR04_SLOTS):
            by_image[f"petak_{slot}_{method}"] = predictions[method][i]
    return rows, by_image


def photos(dataset, configuration, manifest):
    known = {date: group for key, group in (("dev_dates", "tanggal_pengembangan"),
                                            ("test_dates", "tanggal_uji_proposal"),
                                            ("calibration_dates", "tanggal_kalibrasi"))
             for date in configuration[key]}
    known["2012-12-07"] = "tanggal_kalibrasi_historis"
    grouped = defaultdict(list)
    for path in sorted(dataset.glob("*/*/*.jpg")):
        weather, day, filename = path.relative_to(dataset).parts
        date, hour = path.stem.split("_", 1)
        if day != date or weather not in WEATHER:
            raise ValueError(f"Jalur citra tidak cocok dengan struktur arsip PKLot: {path}")
        labels, signature = read_annotations(path.with_suffix(".xml"))
        grouped[signature].append((path, f"{weather}/{day}/{filename}", date,
                                   hour.replace("_", ":"), WEATHER[weather], labels))

    profiles, frames = {}, []
    original = manifest["reference"]
    for signature, items in grouped.items():
        first_date = min(item[2] for item in items)
        original_refs = [item for item in items if item[0].name == Path(original["local"]).name]
        if original_refs:
            name = "roi_proposal"
            anchor = original_refs[0]
        else:
            name = "roi_" + first_date.replace("-", "_")
            candidates = [
                item for item in items if item[2] not in known and "09:00:00" <= item[3] < "15:00:00"
                and all(label == 0 for label in item[-1].values())
            ]
            if not candidates:
                raise ValueError(f"Tidak ada citra acuan kosong untuk {name}.")
            anchor = min(candidates, key=lambda item: (item[2], item[3], item[1]))
            known[anchor[2]] = "tanggal_kalibrasi_tambahan"

        path, relative, date, _, _, labels = anchor
        if any(label != 0 for label in labels.values()):
            raise ValueError(f"Seluruh petak pada acuan harus kosong: {path}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if original_refs and digest != original["sha256"]:
            raise ValueError("Acuan di arsip berbeda dari citra pada proposal.")
        if name in profiles:
            raise ValueError(f"Nama profil ROI berulang: {name}")
        profiles[name] = dict(reference=relative, calibration_date=date, photos=len(items), sha256=digest,
                              polygons={slot: [[x / SIZE[0], y / SIZE[1]] for x, y in polygon]
                                        for slot, polygon in zip(UFPR04_SLOTS, signature)})
        for item in items:
            frames.append((*item[:-1], name, item[-1]))
    return [(*item[:-2], known.get(item[2], "tanggal_baru"), *item[-2:])
            for item in sorted(frames)], profiles


def summarize(name, rows, weather="semua"):
    labels = [row["label_xml"] for row in rows]
    return [dict(cakupan=name, cuaca=weather,
                 foto_berlabel=len({row["citra"] for row in rows}),
                 jumlah_tanggal=len({row["tanggal"] for row in rows}),
                 petak_berlabel=len(rows), petak_kosong=labels.count(0), petak_terisi=labels.count(1),
                 skenario=method, **scores(labels, [row[method] for row in rows]))
            for method in METHODS]

def verify_previous(project, rows):
    with (project / "results/prediksi_uji.csv").open(newline="") as handle:
        previous = list(csv.DictReader(handle))
    by_key = {(Path(row["citra"]).name, row["petak"]): row for row in rows}
    for row in previous:
        new = by_key[Path(row["citra"]).name, row["petak"]]
        if new["label_xml"] != int(row["label"]):
            raise ValueError(f"Label XML berubah: {row['citra']}, petak {row['petak']}")
        # Baseline dan SVM tidak memakai normalisasi gabungan ROI.
        if any(new[method] != int(row[method]) for method in ("baseline", "hog_svm")):
            raise ValueError(f"Prediksi baseline atau SVM berubah: {row['citra']}, petak {row['petak']}")
    return {Path(row["citra"]).name for row in previous}

def write_metadata(project, output, profiles):
    files = (project / "results/parameter.json", project / "results/hog_svm.joblib")
    experiment = {
        "dataset": "PKLot UFPR04",
        "photos": 3791,
        "slots": len(UFPR04_SLOTS),
        "roi_profiles": profiles,
        "input_config": {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in files},
    }
    (output / "manifest_batch.json").write_text(json.dumps(experiment, indent=2) + "\n", encoding="utf-8")


def run(project, dataset, output, workers):
    configuration = json.loads((project / "results/parameter.json").read_text())
    manifest = json.loads((project / "data/manifest.json").read_text())
    items, profiles = photos(dataset, configuration, manifest)
    if len(items) != 3791:
        raise ValueError(f"Gunakan arsip UFPR04 lengkap. Ditemukan {len(items)} dari 3.791 JPG.")
    per_slot, per_frame = [], []
    with ProcessPoolExecutor(max_workers=workers, initializer=initialize, initargs=(project, dataset, profiles)) as pool:
        for count, (records, image) in enumerate(pool.map(predict, items, chunksize=16), 1):
            per_slot.extend(records)
            per_frame.append(image)
            if count % 500 == 0:
                print(f"{count}/{len(items)} citra selesai.", flush=True)
    previous = verify_previous(project, per_slot)
    valid = [row for row in per_slot if row["label_xml"] is not None]
    groups = defaultdict(list)
    for row in valid:
        groups[row["kelompok"]].append(row)
    result = summarize("seluruh_ufpr04_deskriptif", valid)
    result += summarize("36_foto_proposal_semua_petak", [row for row in valid if Path(row["citra"]).name in previous])
    for name, rows in sorted(groups.items()):
        result += summarize(name, rows)
    fresh = groups["tanggal_baru"]
    for weather in sorted(WEATHER.values()):
        result += summarize("tanggal_baru", [row for row in fresh if row["cuaca"] == weather], weather)
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / "prediksi_per_citra.csv", per_frame)
    write_csv(output / "prediksi_per_petak.csv", per_slot)
    write_csv(output / "metrik_ufpr04.csv", result)
    write_metadata(project, output, profiles)
    for scope in ("seluruh_ufpr04_deskriptif", "tanggal_baru"):
        print(scope, [(r["skenario"], round(r["macro_f1"], 4)) for r in result
                      if r["cakupan"] == scope and r["cuaca"] == "semua"])
    print(f"Citra {len(per_frame)}, observasi {len(per_slot)}, label XML valid {len(valid)}.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, help="Folder UFPR04 dari arsip asli (berisi Sunny, Cloudy, Rainy)")
    parser.add_argument("--output", type=Path, default=Path("results/ufpr04_lengkap"))
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    run(Path(__file__).resolve().parent, args.dataset.resolve(), args.output.resolve(), args.workers)
