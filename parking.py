"""Evaluasi klasifikasi okupansi empat petak PKLot UFPR04."""
import argparse
import csv
import hashlib
import json
from collections import Counter
from xml.etree import ElementTree
from pathlib import Path

import cv2
import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC

SIZE = (1280, 720)
THRESHOLDS = (15, 25, 35)
OCCUPANCIES = (0.10, 0.20, 0.30)
CLASS_NAMES = ("Kosong", "Terisi mobil")
SCENARIOS = {
    "baseline": (False, False, False),
    "klasik_lengkap": (True, True, True),
    "tanpa_normalisasi": (False, True, True),
    "tanpa_canny": (True, False, True),
    "tanpa_morfologi": (True, True, False),
}
HOG = cv2.HOGDescriptor((64, 64), (16, 16), (8, 8), (8, 8), 9)


def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def normalize(gray, region):
    low, high = np.percentile(gray[region], (5, 95))
    if high <= low:
        return gray.copy()
    return np.clip((gray.astype(np.float32) - low) * 255 / (high - low), 0, 255).astype(np.uint8)


def mask_for(points):
    points = np.round(np.asarray(points) * SIZE).astype(np.int32)
    mask = np.zeros(SIZE[::-1], np.uint8)
    cv2.fillPoly(mask, [points], 1)
    if not mask.any():
        raise ValueError("Poligon kosong.")
    return mask.astype(bool), points


def extract_patch_64(gray, mask):
    y, x = np.where(mask)
    pixels = gray.copy()
    pixels[~mask] = int(np.median(pixels[mask]))
    patch = pixels[y.min():y.max()+1, x.min():x.max()+1]
    return cv2.resize(patch, (64, 64), interpolation=cv2.INTER_AREA)


def feature(gray, mask):
    return HOG.compute(extract_patch_64(gray, mask)).ravel()


def classical_stages(gray, reference, region, parameters, threshold):
    use_normalize, use_canny, use_morphology = parameters
    current = normalize(gray, region) if use_normalize else gray
    empty = normalize(reference, region) if use_normalize else reference
    difference = cv2.absdiff(current, empty)
    changes = (difference > threshold).astype(np.uint8)
    new_edges = np.zeros_like(changes)
    kernel = np.ones((3, 3), np.uint8)
    if use_canny:
        edges = cv2.Canny(current, 50, 150)
        radius = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        old_edges = cv2.dilate(cv2.Canny(empty, 50, 150), radius)
        new_edges = cv2.dilate(((edges > 0) & (old_edges == 0)).astype(np.uint8), kernel)
    combined = changes | new_edges
    final = combined
    if use_morphology:
        final = cv2.morphologyEx(final, cv2.MORPH_OPEN, kernel)
        final = cv2.morphologyEx(final, cv2.MORPH_CLOSE, kernel)
    return current, difference, changes, new_edges, combined, final


def scores(labels, predictions):
    matrix = confusion_matrix(labels, predictions, labels=[0, 1])
    return dict(
        macro_f1=float(f1_score(labels, predictions, labels=[0, 1], average="macro", zero_division=0)),
        accuracy=float(accuracy_score(labels, predictions)),
        kosong_dibaca_mobil=int(matrix[0, 1]),
        mobil_dibaca_kosong=int(matrix[1, 0]),
    )


def plot_comparisons(output, summaries, weather_rows):
    scenarios = [row["skenario"] for row in summaries]
    titles = ["Baseline", "Usulan lengkap", "Tanpa normalisasi", "Tanpa Canny",
              "Tanpa morfologi", "HOG + SVM"]
    colors = ["#547785", "#127568", "#547785", "#547785", "#547785", "#926320"]
    fig, axis = plt.subplots(figsize=(8, 3.8), layout="constrained")
    bars = axis.barh(titles, [row["macro_f1"] for row in summaries], color=colors)
    axis.bar_label(bars, fmt="%.3f", padding=5)
    axis.axvline(0.85, color="#8a4137", linestyle="--", label="Target usulan (0,85)")
    axis.set(xlim=(0, 1.13), xlabel="Macro-F1 pada 144 observasi uji")
    axis.invert_yaxis()
    axis.legend(loc="lower right")
    fig.savefig(output / "perbandingan_skenario.png", dpi=160)
    plt.close(fig)

    weather_names = {"cloudy": "Berawan", "rainy": "Hujan", "sunny": "Cerah"}
    weather = sorted({row["cuaca"] for row in weather_rows})
    by_key = {(row["skenario"], row["cuaca"]): row for row in weather_rows}
    fig, axis = plt.subplots(figsize=(8, 3.6), layout="constrained")
    plot = axis.imshow([[by_key[name, w]["macro_f1"] for w in weather] for name in scenarios],
                       vmin=0, vmax=1, cmap="YlGnBu", aspect="auto")
    for y, name in enumerate(scenarios):
        for x, w in enumerate(weather):
            score = by_key[name, w]["macro_f1"]
            axis.text(x, y, f"{score:.3f}", ha="center", va="center",
                      color="white" if score > 0.65 else "#132c35")
    axis.set(xticks=range(len(weather)), yticks=range(len(titles)), yticklabels=titles,
             xticklabels=[f"{weather_names[w]} ({by_key['baseline', w]['foto']} foto)" for w in weather],
             title="Macro-F1 menurut kondisi cuaca")
    fig.colorbar(plot, ax=axis)
    fig.savefig(output / "perbandingan_cuaca.png", dpi=160)
    plt.close(fig)


def read_frame(root, frame):
    path = root / frame["local"]
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != frame["sha256"]:
        raise ValueError(f"Checksum citra berubah: {path}")
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None or image.shape[1::-1] != SIZE:
        raise ValueError(f"Citra harus berukuran {SIZE[0]} × {SIZE[1]}: {path}")
    return image


def xml_spaces(path, slots):
    parsed = {}
    parking = ElementTree.parse(path).getroot()
    if parking.tag != "parking" or parking.get("id", "").lower() != "ufpr04":
        raise ValueError(f"Anotasi harus berasal dari kamera UFPR04: {path}")
    for space in parking.findall("space"):
        slot = str(int(space.attrib["id"]))
        if slot not in slots:
            continue
        if slot in parsed or space.get("occupied") not in {"0", "1"}:
            raise ValueError(f"Label petak tidak valid: {path} / {slot}")
        polygon = [[int(point.attrib["x"]) / SIZE[0], int(point.attrib["y"]) / SIZE[1]]
                   for point in space.findall("./contour/point")]
        if len(polygon) < 3 or any(not 0 <= value <= 1 for point in polygon for value in point):
            raise ValueError(f"Poligon petak tidak valid: {path} / {slot}")
        parsed[slot] = {"label": int(space.attrib["occupied"]), "polygon": polygon}
    if set(parsed) != set(slots):
        raise ValueError(f"Anotasi empat petak tidak lengkap: {path}")
    return parsed


def validate_frame(root, frame, slots, reference):
    path = Path(frame["local"])
    annotation = root / "data" / "annotations" / path.with_suffix(".xml").name
    if xml_spaces(annotation, slots) != frame["spaces"]:
        raise ValueError(f"Manifest berbeda dari anotasi PKLot: {annotation}")
    if not path.stem.startswith(frame["date"] + "_") or frame["timestamp"][:10] != frame["date"]:
        raise ValueError(f"Tanggal tidak konsisten: {path}")
    for slot in slots:
        if frame["spaces"][slot]["polygon"] != reference["spaces"][slot]["polygon"]:
            raise ValueError(f"Koordinat ROI berubah: {path} / {slot}")


def occupancy_ratios(gray, reference, region, masks, parameters, threshold):
    final = classical_stages(gray, reference, region, parameters, threshold)[-1]
    return [float(final[mask].mean()) for mask in masks.values()]


def run(root, output):
    root, output = Path(root), Path(output)
    manifest_bytes = (root / "data/manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    manifest_digest = hashlib.sha256(manifest_bytes).hexdigest()
    slots = [str(slot) for slot in manifest["slots"]]
    if len(slots) != 4 or len(set(slots)) != 4:
        raise ValueError("Manifest harus memuat empat ID petak unik.")
    frames = manifest["frames"]
    if Counter(f["split"] for f in frames) != {"dev": 24, "test": 36}:
        raise ValueError("Diperlukan 24 foto pengembangan dan 36 foto uji.")
    if len({f["local"] for f in frames}) != len(frames):
        raise ValueError("Manifest memuat foto yang sama lebih dari sekali.")
    dates = {part: {f["date"] for f in frames if f["split"] == part} for part in ("dev", "test")}
    ref = manifest["reference"]
    calibration = {ref["date"]}
    if dates["dev"] & dates["test"] or calibration & (dates["dev"] | dates["test"]):
        raise ValueError("Tanggal kalibrasi, pengembangan, dan uji harus terpisah.")

    validate_frame(root, ref, slots, ref)
    if any(ref["spaces"][slot]["label"] != 0 for slot in slots):
        raise ValueError("Keempat petak pada foto acuan harus kosong.")
    reference = cv2.cvtColor(read_frame(root, ref), cv2.COLOR_BGR2GRAY)
    masks, polygons = {}, {}
    for slot in slots:
        masks[slot], polygons[slot] = mask_for(ref["spaces"][slot]["polygon"])
    region = np.logical_or.reduce(list(masks.values()))
    output.mkdir(parents=True, exist_ok=True)

    dev = [f for f in frames if f["split"] == "dev"]
    test = [f for f in frames if f["split"] == "test"]

    def prepare(part):
        examples = []
        images = {}
        for frame in part:
            validate_frame(root, frame, slots, ref)
            image = read_frame(root, frame)
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            images[frame["local"]] = image, gray
            for slot in slots:
                examples.append(dict(frame=frame, slot=slot, label=frame["spaces"][slot]["label"],
                                     features=feature(gray, masks[slot])))
        if {e["label"] for e in examples} != {0, 1}:
            raise ValueError(f"Kedua kelas harus terwakili di {part[0]['split']}.")
        return examples, images

    dev_examples, dev_images = prepare(dev)
    dev_labels = np.asarray([e["label"] for e in dev_examples])
    tuned = {}
    tuning_rows = []
    for scenario in ("baseline", "klasik_lengkap"):
        candidates = []
        for threshold in THRESHOLDS:
            ratios = np.asarray([ratio for frame in dev for ratio in occupancy_ratios(
                dev_images[frame["local"]][1], reference, region, masks, SCENARIOS[scenario], threshold)])
            for occupancy in OCCUPANCIES:
                metric = scores(dev_labels, ratios >= occupancy)["macro_f1"]
                candidates.append((metric, threshold, occupancy))
                tuning_rows.append(dict(skenario=scenario, ambang_selisih=threshold,
                                        ambang_okupansi=occupancy, dev_macro_f1=metric))
        # Urutan kandidat memutus tie secara deterministik.
        score, threshold, occupancy = max(candidates, key=lambda candidate: candidate[0])
        tuned[scenario] = dict(difference_threshold=threshold, occupancy_threshold=occupancy,
                               dev_macro_f1=score)
    for scenario in ("tanpa_normalisasi", "tanpa_canny", "tanpa_morfologi"):
        tuned[scenario] = {key: tuned["klasik_lengkap"][key]
                           for key in ("difference_threshold", "occupancy_threshold")}
        tuned[scenario]["inherited_from"] = "klasik_lengkap"

    write_csv(output / "penalaan_dev.csv", tuning_rows)
    parameter = dict(thresholds=tuned, svm_C=1.0, source="PKLot UFPR04",
                     manifest_sha256=manifest_digest, reference=ref["local"], work_size=SIZE,
                     dev_dates=sorted(dates["dev"]), test_dates=sorted(dates["test"]),
                     calibration_dates=sorted(calibration))
    (output / "parameter.json").write_text(json.dumps(parameter, indent=2) + "\n", encoding="utf-8")

    model = make_pipeline(StandardScaler(), LinearSVC(C=1.0, class_weight="balanced", random_state=42,
                                                      max_iter=20000))
    model.fit(np.stack([e["features"] for e in dev_examples]), dev_labels)
    examples, test_images = prepare(test)
    predictions = {}
    for scenario, parameters in SCENARIOS.items():
        threshold = tuned[scenario]["difference_threshold"]
        ratios = np.asarray([ratio for frame in test for ratio in occupancy_ratios(
            test_images[frame["local"]][1], reference, region, masks, parameters, threshold)])
        predictions[scenario] = (ratios >= tuned[scenario]["occupancy_threshold"]).astype(int)

    predictions["hog_svm"] = model.predict(np.stack([e["features"] for e in examples]))
    joblib.dump(dict(model=model, polygons=polygons, work_size=SIZE, classes=CLASS_NAMES,
                     manifest_sha256=manifest_digest), output / "hog_svm.joblib")
    test_labels = np.asarray([e["label"] for e in examples])
    baseline_f1 = scores(test_labels, predictions["baseline"])["macro_f1"]
    full_f1 = scores(test_labels, predictions["klasik_lengkap"])["macro_f1"]
    summaries, details, weather_rows, matrices = [], [], [], []
    fig, axes = plt.subplots(2, 3, figsize=(11, 7), constrained_layout=True)
    for ax, (scenario, pred) in zip(axes.flat, predictions.items()):
        metric = scores(test_labels, pred)
        summaries.append(dict(skenario=scenario, observasi=len(pred),
                             **metric, selisih_terhadap_baseline=metric["macro_f1"]-baseline_f1,
                             selisih_terhadap_lengkap=metric["macro_f1"]-full_f1))
        matrix = confusion_matrix(test_labels, pred, labels=[0, 1])
        matrices.append(dict(skenario=scenario, kosong_ke_kosong=int(matrix[0, 0]),
                             kosong_ke_terisi=int(matrix[0, 1]), terisi_ke_kosong=int(matrix[1, 0]),
                             terisi_ke_terisi=int(matrix[1, 1])))
        ax.imshow(matrix, cmap="Blues", vmin=0, vmax=len(pred))
        for (y, x), value in np.ndenumerate(matrix):
            ax.text(x, y, str(value), ha="center", va="center", fontsize=15)
        ax.set(xticks=[0,1], yticks=[0,1], xticklabels=["Kosong","Mobil"],
               yticklabels=["Kosong","Mobil"], xlabel="Prediksi", ylabel="Acuan",
               title=f"{scenario}\nMacro-F1 {metric['macro_f1']:.3f}")
        precision, recall, f1, support = precision_recall_fscore_support(test_labels, pred,
                                                                       labels=[0,1], zero_division=0)
        for c in (0,1):
            details.append(dict(skenario=scenario,kelas=CLASS_NAMES[c],precision=float(precision[c]),
                                recall=float(recall[c]),f1=float(f1[c]),support=int(support[c])))
        for weather in sorted({e["frame"]["weather"] for e in examples}):
            subset = [j for j, e in enumerate(examples) if e["frame"]["weather"] == weather]
            if subset:
                weather_rows.append(dict(skenario=scenario,cuaca=weather,foto=len(subset) // len(slots),observasi=len(subset),
                    kelas_kosong=int((test_labels[subset]==0).sum()),
                    kelas_mobil=int((test_labels[subset]==1).sum()),**scores(test_labels[subset], pred[subset])))
    fig.suptitle("PKLot UFPR04 asli · Empat petak · Tanggal uji terpisah")
    fig.savefig(output / "confusion_matrix.png", dpi=160)
    plt.close(fig)
    write_csv(output / "metrik.csv", summaries)
    write_csv(output / "metrik_per_kelas.csv", details)
    write_csv(output / "metrik_per_cuaca.csv", weather_rows)
    write_csv(output / "confusion_matrix.csv", matrices)
    plot_comparisons(output, summaries, weather_rows)
    records = []
    for j, e in enumerate(examples):
        records.append(dict(citra=e["frame"]["local"],tanggal=e["frame"]["date"],
                            cuaca=e["frame"]["weather"],petak=e["slot"],label=e["label"],
                            **{name:int(pred[j]) for name,pred in predictions.items()}))
    write_csv(output / "prediksi_uji.csv", records)
    # Foto contoh dipilih berdasarkan urutan manifest.
    frame = test[0]
    image, gray = test_images[frame["local"]]
    image = image.copy()
    for slot in slots:
        row = next(row for row in records if row["citra"]==frame["local"] and row["petak"]==slot)
        color=(30,30,230) if row["hog_svm"] else (0,200,0)
        cv2.polylines(image,[polygons[slot]],True,color,2)
        x,y=polygons[slot].min(axis=0)
        cv2.putText(image,f"{slot}: {'Mobil' if row['hog_svm'] else 'Kosong'}",(int(x),int(y)),
                    cv2.FONT_HERSHEY_SIMPLEX,0.4,color,1,cv2.LINE_AA)
    cv2.imwrite(str(output / "contoh_prediksi_svm.png"),image)
    stages=classical_stages(gray,reference,region,SCENARIOS["klasik_lengkap"],
                            tuned["klasik_lengkap"]["difference_threshold"])
    fig,axes=plt.subplots(2,4,figsize=(13,6),constrained_layout=True)
    shown=[("Foto uji",cv2.cvtColor(test_images[frame["local"]][0],cv2.COLOR_BGR2RGB)),
           ("Acuan empat petak",reference),
           *zip(["Normalisasi","Selisih","Mask selisih","Tepi baru","OR","Morfologi"],stages)]
    for ax,(title,image) in zip(axes.flat,shown):
        ax.imshow(image,cmap="gray");ax.set_title(title);ax.axis("off")
    fig.suptitle("Tahapan pada data asli · "+Path(frame["local"]).name)
    fig.savefig(output / "tahapan.png",dpi=140);plt.close(fig)
    print(json.dumps(summaries,indent=2))
    return summaries


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parent)
    parser.add_argument("--output",type=Path,default=None)
    args=parser.parse_args()
    run(args.root,args.output or args.root/"results")
