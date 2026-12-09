# Fiveclock — Deteksi status empat petak parkir

Tugas besar Pengolahan Citra Digital, kelas RA, topik 2, Institut Teknologi Sumatera. Aplikasi menentukan jumlah dan status petak kosong atau terisi dari satu foto PKLot UFPR04 berukuran 1280 × 720 dengan empat ROI tetap.

## Jalankan aplikasi lokal

Gunakan Python 3.11 atau 3.12 dari folder repositori.

```bash
python -m pip install -r requirements.txt
python app.py
```

Buka [aplikasi lokal](http://127.0.0.1:8000). Pilih salah satu dari 36 foto uji atau unggah JPG/PNG 1280 × 720 dari kamera UFPR04 dengan posisi dan framing yang sama. Aplikasi menampilkan hasil empat petak, label acuan untuk foto uji, tahapan pengolahan, perbandingan metrik, serta unduhan PNG dan CSV. Lima metode klasik dapat dipilih dan HOG + SVM tersedia sebagai pembanding tambahan.

## Keluaran seluruh UFPR04

[Hasil lengkap](results/ufpr04_lengkap/README.md) memuat prediksi 3.791 foto dan 15.164 observasi dari empat petak yang sama. Batch memakai satu acuan kosong untuk setiap susunan ROI yang tercatat pada XML. CSV tersedia langsung di folder hasil.

Untuk melihat foto, unduh arsip PKLot dari [UFPR](https://web.inf.ufpr.br/vri/databases/parking-lot-database/), lalu ekstrak folder `PKLot/PKLot/UFPR04`. Aplikasi menampilkan foto lengkap beserta pilihan tanggal/cuaca jika dijalankan dengan folder tersebut.

```bash
python app.py --dataset-ufpr04 "path/ke/UFPR04"
```

Untuk mengulangi prediksi batch dengan ambang dan model proyek:

```bash
python batch_ufpr04.py "path/ke/UFPR04"
```

## Ulangi evaluasi

```bash
python parking.py --output hasil_percobaan
python -m unittest discover -s tests -v
```

Evaluasi memverifikasi checksum citra, label dan poligon XML, serta pemisahan tanggal. Ambang baseline dan metode usulan dipilih pada 24 foto pengembangan lalu dikunci sebelum inferensi pada 36 foto uji. Ketiga ablasi mewarisi ambang metode usulan. Untuk memperbarui keluaran yang dibaca aplikasi, jalankan `python parking.py` dari folder repositori.

| Keperluan | Berkas |
|---|---|
| Laporan akhir dan pembahasan | [Laporan akhir PDF](docs/Fiveclock_Laporan_Akhir.pdf) · [Sumber Markdown](docs/laporan_akhir.md) |
| Presentasi kelompok | [Fiveclock_Presentasi.pptx](docs/Fiveclock_Presentasi.pptx) |
| Langkah demo | [Panduan demo](docs/panduan_demo.md) · [Rekaman demo](docs/Fiveclock_Demo.mp4) |
| Audit dan bukti QA | [Audit finalisasi](docs/audit_finalisasi.md), [Laporan QA](docs/qa.md) |
| Sumber, pembagian, anotasi, dan lisensi | [Panduan data](data/README.md) |
| Metrik, confusion matrix, cuaca, dan prediksi petak | [Panduan hasil](results/README.md) |
| Progres kelompok | [Minggu 14](progres/minggu14/README.md) |
| Notebook akhir | [Fiveclock_Evaluasi_Akhir.ipynb](Fiveclock_Evaluasi_Akhir.ipynb) |
| Eksperimen November | [Laporan historis](progres/minggu13/laporan_evaluasi.md) dan [notebook pada snapshot November](https://github.com/Kaizenix/FIveclock/blob/ff9e2aaeaef251db46140575b048ae9b3cdb310f/Fiveclock_Evaluasi_25_November.ipynb) |

Kesimpulan berlaku untuk satu kamera dan petak ID 1–4. Evaluasi menurut cuaca bersifat deskriptif. Foto PKLot digunakan dengan atribusi dan lisensi CC BY 4.0 sebagaimana dirinci pada panduan data.
