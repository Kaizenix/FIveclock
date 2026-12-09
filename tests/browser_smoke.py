"""Smoke test Chromium pada server demo yang sudah berjalan."""
import argparse
import csv
import io
from pathlib import Path

import cv2
from playwright.sync_api import expect, sync_playwright


def run(url, chromium_path, evidence):
    if evidence:
        evidence.mkdir(parents=True, exist_ok=True)
    sample = Path(__file__).resolve().parents[1] / "data/images/2012-12-14_07_35_02.jpg"
    method_stages = {
        "klasik_lengkap": 7,
        "baseline": 4,
        "tanpa_normalisasi": 7,
        "tanpa_canny": 5,
        "tanpa_morfologi": 6,
        "hog_svm": 0,
    }

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chromium_path)
        page = browser.new_page(viewport={"width": 1440, "height": 1050}, accept_downloads=True)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        expect(page.locator("#frameSelect option")).to_have_count(36)
        expect(page.locator("#slotsTableBody tr")).to_have_count(4)
        expect(page.locator("#metricEmpty")).to_have_text("0 / 4")
        expect(page.locator("#gtHeader")).to_be_visible()
        print("PASS foto uji default, empat petak, dan label XML")

        page.select_option("#filterSelect", "rainy")
        expect(page.locator("#frameSelect option")).to_have_count(3)
        page.select_option("#frameSelect", "data/images/2012-12-14_08_50_04.jpg")
        expect(page.locator("#imageCaption")).to_contain_text("08_50_04")
        print("PASS pemilihan foto dan filter cuaca")

        page.locator('[data-tab="processTab"]').click()
        for method, stage_count in method_stages.items():
            page.select_option("#methodSelect", method)
            expect(page.locator("#patchesGrid img")).to_have_count(4)
            expect(page.locator("#stagesGrid img")).to_have_count(stage_count)
        page.select_option("#methodSelect", "klasik_lengkap")
        expect(page.locator("#stagesGrid img")).to_have_count(7)
        page.select_option("#stageSlotSelect", "4")
        expect(page.locator("#stagesGrid img")).to_have_count(7)
        if evidence:
            page.screenshot(path=evidence / "demo_tahapan.png", full_page=True)
        print("PASS enam pilihan dan visualisasi tahap yang sesuai")

        page.locator('[data-tab="evalTab"]').click()
        expect(page.locator("#metricsTableBody tr")).to_have_count(6)
        expect(page.locator("#frameComparisonBody tr")).to_have_count(7)
        expect(page.locator("#proposalTarget")).to_contain_text("belum tercapai")
        if evidence:
            page.screenshot(path=evidence / "demo_evaluasi.png", full_page=True)
        print("PASS ringkasan evaluasi dan perbandingan status foto yang sama")

        page.locator('[data-tab="resultTab"]').click()
        page.select_option("#methodSelect", "baseline")
        page.select_option("#frameSelect", "data/images/2012-12-14_07_35_02.jpg")
        expect(page.locator("#imageCaption")).to_contain_text("07_35_02")
        expect(page.locator("#slotsTableBody tr")).to_have_count(4)
        if evidence:
            page.screenshot(path=evidence / "demo_hasil.png")
        with page.expect_download() as png:
            page.locator("#downloadPngBtn").click()
        assert png.value.path().read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
        with page.expect_download() as csv_download:
            page.locator("#downloadCsvBtn").click()
        contents = csv_download.value.path().read_text()
        exported = list(csv.DictReader(io.StringIO(contents)))
        assert len(exported) == 4 and "label_acuan" in exported[0]
        print("PASS unduhan PNG dan CSV berisi empat baris data")

        page.locator("#modeUploadBtn").click()
        expect(page.locator("#downloadCsvBtn")).to_be_disabled()
        page.set_input_files("#fileInput", sample)
        expect(page.locator("#metricMatch")).to_have_text("Unggahan")
        expect(page.locator("#gtHeader")).to_be_hidden()
        expect(page.locator("#metricEmpty")).to_have_text("4 / 4")
        ok, png = cv2.imencode(".png", cv2.imread(str(sample)))
        assert ok
        page.set_input_files("#fileInput", {"name": "contoh.png", "mimeType": "image/png", "buffer": png.tobytes()})
        expect(page.locator("#imageCaption")).to_contain_text("contoh.png")
        page.set_input_files("#fileInput", {"name": "invalid.jpg", "mimeType": "image/jpeg", "buffer": b"not a jpg"})
        expect(page.locator("#errorBox")).to_contain_text("JPG atau PNG")
        expect(page.locator("#downloadPngBtn")).to_be_disabled()
        assert not errors, errors
        print("PASS unggah, jumlah kosong, dan file tidak valid")
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--chromium")
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    run(args.url, args.chromium, args.evidence)
