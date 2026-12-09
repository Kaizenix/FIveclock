import base64
import csv
import json
from collections import defaultdict
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import app
from parking import SCENARIOS, SIZE, normalize, scores, xml_spaces


class FiveclockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parents[1]
        cls.engine = app.ParkingDemoEngine(cls.root)
        with (cls.root / "results/prediksi_uji.csv").open(newline="", encoding="utf-8") as handle:
            cls.predictions = list(csv.DictReader(handle))

    def test_reference_and_date_splits(self):
        manifest = json.loads((self.root / "data/manifest.json").read_text())
        reference = manifest["reference"]
        slots = [str(slot) for slot in manifest["slots"]]
        dimensions = (SIZE[1], SIZE[0])
        self.assertEqual(self.engine.reference.shape, dimensions)
        split_dates = defaultdict(set)
        for frame in manifest["frames"]:
            split_dates[frame["split"]].add(frame["date"])
        self.assertFalse(split_dates["dev"] & split_dates["test"])
        self.assertNotIn(reference["date"], split_dates["dev"] | split_dates["test"])
        for frame in [reference, *manifest["frames"]]:
            annotation = self.root / "data/annotations" / Path(frame["local"]).with_suffix(".xml").name
            self.assertEqual(xml_spaces(annotation, slots), frame["spaces"])
        self.assertTrue(all(item["label"] == 0 for item in reference["spaces"].values()))

    def test_percentile_normalization(self):
        uniform = np.full((10, 10), 55, dtype=np.uint8)
        self.assertTrue(np.array_equal(normalize(uniform, uniform > 0), uniform))
        gradient = np.arange(100, dtype=np.uint8).reshape(10, 10)
        region = (gradient >= 25) & (gradient < 75)
        result = normalize(gradient, region)
        self.assertEqual((int(result[0, 0]), int(result[-1, -1])), (0, 255))
        self.assertTrue(0 < int(result[5, 0]) < 255)

    def test_all_application_predictions_match_evaluation(self):
        grouped = defaultdict(list)
        for row in self.predictions:
            grouped[row["citra"]].append(row)
        self.assertEqual(len(grouped), 36)
        self.assertEqual(len(self.predictions), 144)
        self.assertEqual(set(grouped), set(self.engine.test_frames))
        with patch("app.encode_png_data_url", return_value=""):
            for local, rows in grouped.items():
                self.assertEqual(len(rows), 4)
                for method in (*SCENARIOS, "hog_svm"):
                    with self.subTest(local=local, method=method):
                        result = self.engine.predict_test_frame(local, method)
                        by_slot = {item["slot"]: item for item in result["slots"]}
                        self.assertEqual(set(by_slot), {row["petak"] for row in rows})
                        for row in rows:
                            item = by_slot[row["petak"]]
                            self.assertEqual(item["pred"], int(row[method]))
                            self.assertEqual(item["match"], row[method] == row["label"])
                        self.assertEqual(result["comparison"][method],
                                         [self.engine.classes[int(row[method])] for row in rows])
                        self.assertEqual(result["empty_count"], sum(row[method] == "0" for row in rows))

    def test_metrics_from_predictions(self):
        self.assertEqual(len(self.engine.metrics_rows), 6)
        labels = [int(row["label"]) for row in self.predictions]
        for metric in self.engine.metrics_rows:
            by_method = [int(row[metric["skenario"]]) for row in self.predictions]
            for name, value in scores(labels, by_method).items():
                self.assertAlmostEqual(float(metric[name]), value)

    def test_active_stages(self):
        local = next(iter(self.engine.test_frames))
        expected = {
            "baseline": set(),
            "klasik_lengkap": {"Normalisasi P5–P95", "Tepi baru Canny", "Gabungan OR", "Opening dan closing"},
            "tanpa_normalisasi": {"Tepi baru Canny", "Gabungan OR", "Opening dan closing"},
            "tanpa_canny": {"Normalisasi P5–P95", "Opening dan closing"},
            "tanpa_morfologi": {"Normalisasi P5–P95", "Tepi baru Canny", "Gabungan OR"},
        }
        optional = expected["klasik_lengkap"]
        for method, active in expected.items():
            result = self.engine.predict_test_frame(local, method, stage_slot="2")
            self.assertEqual(result["stage_slot"], "2")
            self.assertEqual({stage["title"] for stage in result["stages"]} & optional, active)
            self.assertTrue(result["annotated_data_url"].startswith("data:image/png;base64,"))

    def test_upload_and_invalid_inputs(self):
        local = next(iter(self.engine.test_frames))
        image = (self.root / local).read_bytes()
        result = self.engine.predict_uploaded_base64(base64.b64encode(image).decode(), "contoh.jpg")
        self.assertEqual(result["total_slots"], 4)
        self.assertIsNone(result["correct_count"])
        self.assertNotIn("ground_truth", result["slots"][0])
        for invalid in ("????", base64.b64encode(b"teks").decode()):
            with self.assertRaisesRegex(ValueError, "JPG atau PNG"):
                self.engine.predict_uploaded_base64(invalid)
        _, png = cv2.imencode(".png", np.zeros((32, 32, 3), dtype=np.uint8))
        with self.assertRaisesRegex(ValueError, "1280"):
            self.engine.predict_uploaded_base64(base64.b64encode(png).decode())
        with self.assertRaisesRegex(ValueError, "Metode"):
            self.engine.predict_test_frame(local, "invalid")
        with self.assertRaises(KeyError):
            self.engine.predict_test_frame("data/images/unknown.jpg")

    def test_missing_dataset_image(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data/images").mkdir(parents=True)
            (root / "results").mkdir()
            manifest_path = self.root / "data/manifest.json"
            manifest = json.loads(manifest_path.read_text())
            reference = Path(manifest["reference"]["local"])
            for relative in (Path("data/manifest.json"), reference,
                             Path("results/parameter.json"), Path("results/hog_svm.joblib")):
                (root / relative).write_bytes((self.root / relative).read_bytes())
            engine = app.ParkingDemoEngine(root)
            with self.assertRaises(FileNotFoundError):
                engine.predict_test_frame(next(iter(engine.test_frames)))

    def test_missing_configuration(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data").mkdir()
            (root / "data/manifest.json").write_bytes((self.root / "data/manifest.json").read_bytes())
            with self.assertRaisesRegex(FileNotFoundError, "parameter.json"):
                app.ParkingDemoEngine(root)


if __name__ == "__main__":
    unittest.main()
