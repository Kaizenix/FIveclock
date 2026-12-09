# Fiveclock — Deteksi Status Slot Parkir Mobil

Repositori tugas besar Pengolahan Citra Digital, kelas RA, topik 2. Saya gunakan halaman ini sebagai pegangan pengerjaan kelompok. Pembaruan terakhir: **25 November 2026**.

Proyek menentukan status kosong atau terisi pada empat petak parkir mobil dari citra statis PKLot UFPR04. Evaluasi data asli sudah berjalan. Pemeriksaan anggota dan aplikasi demo masih dikerjakan.

| Keperluan | File yang dipakai |
|---|---|
| Melihat tugas anggota dan target minggu ini | [Progres Minggu 13](progres/minggu13/README.md) |
| Menjalankan pengujian lewat Colab | [Notebook evaluasi utama](https://colab.research.google.com/github/Kaizenix/FIveclock/blob/main/Fiveclock_Evaluasi_25_November.ipynb) |
| Mengubah metode atau menjalankan lewat Python | [parking.py](parking.py) |
| Menjalankan aplikasi demo interaktif | [app.py](app.py) |
| Membaca hasil, ablasi, dan keterbatasan | [Laporan evaluasi 25 November](progres/minggu13/laporan_evaluasi.md) |
| Memeriksa sumber, pembagian, dan label data | [Panduan data](data/README.md) |
| Mencari tabel nilai, prediksi, gambar, dan model | [Panduan hasil](results/README.md) |

**Untuk pengerjaan saat ini, gunakan notebook evaluasi di atas.** Notebook di folder Minggu 12 mencatat implementasi awal dengan data sintetis.

## File hasil yang bisa langsung dibuka

| Hasil | Gambar | Tabel |
|---|---|---|
| Minggu 12 — demo sintetis | [Tahapan dan prediksi](progres/minggu12/hasil/bukti_progres.png) | [Status empat petak](progres/minggu12/hasil/status_petak.csv) |
| Minggu 13 — foto PKLot asli | [Prediksi pada foto asli](results/contoh_prediksi_svm.png), [confusion matrix](results/confusion_matrix.png), [tahapan](results/tahapan.png) | [Metrik enam skenario](results/metrik.csv), [144 prediksi petak](results/prediksi_uji.csv) |

Berkas pada tabel sudah tersimpan di GitHub dan bisa dibuka tanpa menjalankan Colab. Saat notebook dijalankan ulang, keluaran barunya tersimpan di runtime; perubahan tersebut tidak otomatis masuk ke GitHub.

## Menjalankan pengujian

### Google Colab

1. Buka tautan notebook evaluasi utama pada tabel.
2. Sambungkan runtime Python dengan CPU.
3. Pilih **Runtime → Run all**. Sel persiapan mengambil repositori beserta data jika belum tersedia.
4. Tunggu enam skenario selesai. Tabel dan gambar hasil akan muncul di notebook; file hasil disimpan di folder `results` dalam runtime.

Keluaran yang sudah terlihat di notebook berasal dari pengujian 25 November. Jalankan ulang untuk menghasilkan keluaran pada runtime sendiri. Jika muncul pesan OpenCV tidak memiliki `HOGDescriptor`, pasang `opencv-python-headless==4.11.0.86`, mulai ulang runtime, lalu jalankan kembali.

### Komputer sendiri

Gunakan Python 3.11 atau 3.12. Jalankan dari folder repositori:

```bash
python -m pip install -r requirements.txt
python parking.py
```

Perintah tersebut menjalankan evaluasi dan menulis ulang hasil yang dihasilkan oleh `parking.py` dalam `results`. Untuk percobaan dengan folder keluaran terpisah:

```bash
python parking.py --output hasil_percobaan
```

### Aplikasi demo

Untuk membuka aplikasi demo web lokal yang memuat model `results/hog_svm.joblib` serta pembanding metode klasik (tanpa library tambahan di luar `requirements.txt`):

```bash
python -m pip install -r requirements.txt
python app.py
```

Aplikasi berjalan di `http://127.0.0.1:8000` dan menampilkan foto dengan poligon berwarna untuk empat petak, status tiap petak, jumlah petak kosong, potongan 64×64 input HOG, tahapan mask metode klasik, serta ringkasan evaluasi dan keterbatasan sistem.

## Pegangan tiap anggota

| Anggota | Bagian yang dipegang | Mulai dari |
|---|---|---|
| Ardan — Project Lead | Mengatur pekerjaan, menyatukan progres dan laporan, menyiapkan asistensi | Halaman ini dan [progres minggu ini](progres/minggu13/README.md) |
| Cikal — Data Engineer & Annotator | Memeriksa data, label, acuan kosong, dan pembagian tanggal | [data/README.md](data/README.md) |
| Govin — Computer Vision Engineer | Memeriksa implementasi dan kegagalan metode klasik | [parking.py](parking.py), [gambar tahapan](results/tahapan.png) |
| Raisya — Evaluation & QA Analyst | Memeriksa metrik, ablasi, dan kasus gagal | [results/README.md](results/README.md), [laporan evaluasi](progres/minggu13/laporan_evaluasi.md) |
| Marvin — Application Engineer | Membuat aplikasi demo dari hasil prediksi | [parking.py](parking.py), [model SVM](results/hog_svm.joblib) |

Rincian tugas dan target sampai 27 November ada di progres Minggu 13. Tabel ini menunjukkan penanggung jawab; pekerjaan yang selesai dicatat setelah hasilnya diperiksa. Aplikasi demo belum tersedia di repositori.

## Hasil terakhir

Dari 36 foto uji diperoleh 144 observasi petak. Macro-F1 baseline **0,8579**, metode klasik lengkap **0,4696**, dan HOG + SVM **0,9569**. Target 0,85 untuk metode klasik lengkap belum tercapai. Enam skenario beserta kesalahannya dibahas di [laporan evaluasi](progres/minggu13/laporan_evaluasi.md).

## Urutan pengerjaan

| Minggu | Hasil yang ditunjukkan | Bukti dan status |
|---|---|---|
| 11 · 9–13 November | Rancangan awal dan pembagian tugas; file proposal belum tersedia di repositori | [Hasil Minggu 11](progres/minggu11/README.md#bukti-hasil-minggu-ini) |
| 12 · 16–20 November | Notebook implementasi dan keluaran prediksi sintetis | [Hasil Minggu 12](progres/minggu12/README.md#bukti-hasil-minggu-ini) |
| 13 · 23–27 November | Data asli, metrik, confusion matrix, model, dan pembahasan evaluasi | [Hasil Minggu 13](progres/minggu13/README.md#bukti-hasil-minggu-ini) |
| 14 · 30 November–4 Desember | Target aplikasi demo, laporan akhir, slide, dan video | [Rencana Minggu 14](progres/minggu14/README.md) — belum selesai |

Setiap minggu saya catat hasil yang bisa diperiksa beserta tautan filenya. Tugas anggota dicatat sebagai selesai setelah hasilnya tersedia dan diperiksa. File yang sama cukup ditautkan dari halaman progres terkait.

Tahap berikutnya adalah aplikasi demo dan penyusunan laporan akhir, slide, serta video. Batas pengumpulan akhir: **6 Desember 2026, 23.59 WIB**.

Sumber dan lisensi foto dicatat pada [panduan data](data/README.md#sumber-dan-lisensi).
