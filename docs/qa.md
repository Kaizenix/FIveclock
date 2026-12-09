# Pengujian Fiveclock

Uji dilakukan pada Python 3.12, paket dari `requirements.txt`, dan Chromium headless. Aplikasi memakai 36 foto uji PKLot UFPR04 serta konfigurasi yang dihasilkan oleh evaluasi akhir.

| Pemeriksaan | Hasil | Bukti |
|---|---|---|
| Evaluasi November sebelum perubahan | CSV metrik dan 144 prediksi petak sama byte per byte dengan snapshot awal | Riwayat audit |
| Evaluasi akhir | 61 JPG/XML tervalidasi dan 144 prediksi di setiap skenario | [Log evaluasi](../results/jalankan_evaluasi.log) |
| Evaluasi ulang ke direktori terpisah | Seluruh 13 keluaran yang ditulis `parking.py` identik dengan folder hasil akhir | [Daftar hasil](../results/README.md) |
| Uji Python | 8 uji lulus, termasuk pemisahan tanggal, label/ROI XML, normalisasi konstan, file hilang, metode, dan unggahan | [Log Python](bukti/qa_python.log) · [Source](../tests/test_fiveclock.py) |
| Kecocokan aplikasi dan evaluasi | 36 foto × 4 petak × 6 metode menghasilkan 864 keputusan yang sama dengan CSV. Jumlah kosong dan kecocokan label XML juga diperiksa. | [Uji batch](../tests/test_fiveclock.py) |
| Uji browser | Foto uji, filter cuaca, enam metode, tahap per petak, label XML, perbandingan, unggah JPG/PNG, penolakan file invalid, PNG dan CSV lulus. CSV berisi empat baris data. | [Log browser](bukti/qa_browser.log) · [Source](../tests/browser_smoke.py) |
| Bukti visual | Hasil, tahapan, dan tab evaluasi diambil dari aplikasi yang berjalan saat pengujian Chromium. | [Hasil dan overlay](bukti/demo_hasil.png) · [Tahapan](bukti/demo_tahapan.png) · [Evaluasi](bukti/demo_evaluasi.png) |

## Perintah pengulangan

```bash
python -m pip install -r requirements.txt
python parking.py --output hasil_percobaan
python -m unittest discover -s tests -v
python app.py --no-browser --port 8765
```

Pada terminal lain jalankan uji browser. Playwright diperlukan hanya untuk pengujian browser.

```bash
python -m pip install playwright
python -m playwright install chromium
python tests/browser_smoke.py --url http://127.0.0.1:8765
```

Gunakan `--chromium /path/ke/browser` jika Chromium sudah tersedia, atau `--evidence hasil_percobaan/bukti` untuk menyimpan tangkapan. Pada lingkungan awal, wrapper Chromium tidak membawa executable dan unduhan Playwright ditolak CDN. Uji Chromium selesai setelah memakai executable headless dari paket npm `@sparticuz/chromium`.

Notebook akhir divalidasi sesuai format Jupyter dan selnya dijalankan menggunakan IPython lokal. Pemeriksaan antarmuka aplikasi dilakukan pada Chromium. Latihan presentasi tim dan penggunaan pada komputer masing-masing anggota memerlukan konfirmasi kelompok.
