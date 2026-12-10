# Audit dan checklist finalisasi Fiveclock

Audit awal dilakukan pada `fitur/aplikasi-demo` di snapshot `ff9e2aa`. Branch `main` dipakai sebagai pembanding riwayat melalui `git diff origin/main...HEAD`. Snapshot lama mempunyai notebook November, dataset manifest, enam keluaran eksperimen, dan aplikasi web lokal. Hasil lama direplikasi sebelum implementasi diubah. CSV metrik dan prediksi lama sama byte per byte dengan keluaran repositori saat itu.

## Matriks kesesuaian

| Bagian | Temuan pada snapshot awal | Hasil finalisasi dan bukti |
|---|---|---|
| Dataset dan label | 64 JPG asli dan manifest dengan label turunan mirror. XML asli belum ada. | 61 pasangan JPG/XML aktif diperiksa terhadap arsip resmi. Empat foto acuan lama tetap tersedia untuk riwayat. [Data](../data/README.md) |
| Pemisahan data | 24 foto pengembangan dan 36 foto uji dengan tanggal terpisah. | Jumlah, tanggal, resolusi, label, checksum, dan ROI divalidasi program sebelum dipakai. [Manifest](../data/manifest.json) |
| Foto acuan | Empat acuan individual, salah satu petak kosong di tiap foto. | Foto 22 Desember 2012 dengan empat petak kosong dipakai untuk seluruh metode klasik. [Parameter](../results/parameter.json) |
| Resolusi dan pipeline | Foto asli 1280 × 720 diubah ke 960 × 540. Lima skenario klasik tersedia dan hasil lama dapat direplikasi. | Proses klasik berjalan di 1280 × 720, berbagi acuan, ROI, dan kode dengan aplikasi. Toleransi tepi satu piksel memakai radius Euclidean. [Kode](../parking.py) |
| Penalaan | Prediksi kandidat untuk semua data disiapkan lebih dahulu. Skor pemilihan memakai label pengembangan. | Kandidat dihitung pada pengembangan dan parameter disimpan sebelum inferensi uji. Ablasi mewarisi konfigurasi usulan. [Grid](../results/penalaan_dev.csv) |
| Metrik dan analisis | Metrik enam skenario sudah tersedia. Confusion matrix berbentuk gambar dan hasil lama mengacu pada empat foto acuan. | Perhitungan ulang mencakup 144 observasi per skenario, confusion matrix CSV/PNG, dua arah kesalahan, grafik, statistik cuaca, dan pembahasan. [Hasil](../results/README.md) |
| Aplikasi dan QA | Demo sudah memiliki tiga pilihan model, unggahan, dan ekspor. Tiga ablasi belum dapat dipilih. Beberapa angka dan status dihardcode. | Demo menjalankan enam skenario. Tahapan mengikuti metode. Perbandingan tersedia pada satu foto dan pada hasil agregat. Uji browser memeriksa unggahan, ekspor, dan perilaku saat file tidak valid. [QA](qa.md) |
| Dokumentasi pengumpulan | README masih menyatakan demo belum tersedia. Laporan final, presentasi, dan panduan demo belum ada. | README, laporan, PPTX, notebook akhir, panduan, rekaman demo, dan bukti pengujian tersedia. [Daftar berkas](../README.md) |

Hasil akhir memakai set uji November yang pernah dilihat tim. Pemilihan foto acuan mengikuti kriteria kalibrasi, tanggal, dan label kosong. Hasil akhir dilaporkan sebagai evaluasi ulang protokol dengan data uji yang sama.

## Bukti per tanggung jawab

| Anggota | Tanggung jawab | Hasil aktual | Bukti | Status |
|---|---|---|---|---|
| Muhamad Arif Ardani | Koordinasi dan integrasi | Laporan, slide, panduan, checklist, dan integrasi branch | [Laporan](Fiveclock_Laporan_Akhir.pdf), [slide](Fiveclock_Presentasi.pptx) | Artefak tersedia |
| Cikal Galih Nur Arifin | Data dan anotasi | Sumber resmi, manifest, pembagian tanggal, cek 61 foto/XML, dan catatan foto historis | [Panduan data](../data/README.md) | Validasi teknis lulus |
| Govin Kurniawansyah | Computer vision | Lima metode klasik, parameter hasil grid, dan visualisasi pipeline | [Pipeline](../parking.py), [tahapan](../results/tahapan.png) | Lima metode diuji |
| Raisya Syifa S | Evaluasi dan QA | Metrik, confusion matrix, analisis cuaca dan kesalahan, serta pengujian aplikasi | [Hasil](../results/README.md), [QA](qa.md) | Hasil dapat direplikasi |
| Marvin Karyanda | Aplikasi demo | Enam pilihan, empat petak, tahap, label XML, perbandingan, unggah, PNG/CSV | [Aplikasi](../app.py), [rekaman](Fiveclock_Demo.mp4), [panduan](panduan_demo.md) | Pengujian browser lulus |

Bukti di tabel menunjukkan hasil proyek sesuai pembagian proposal. Verifikasi ini mencakup pengujian teknis dan artefak yang tersedia. Kontribusi yang dikerjakan langsung oleh masing-masing mahasiswa serta latihan bersama memerlukan konfirmasi mereka.

## Checklist kriteria selesai

| Kriteria | Bukti | Status |
|---|---|---|
| Branch kerja `fitur/aplikasi-demo` | `git branch --show-current` | Lulus |
| Branch `main` tidak berubah | Remote `main` tetap pada `8aafeba` saat pemeriksaan | Lulus |
| Dataset dan anotasi tervalidasi | 61 JPG dan 61 XML, validasi kamera dan empat ROI | Lulus |
| Pembagian data dapat diulang | Manifest dan tanggal kalibrasi/dev/uji | Lulus |
| Baseline berjalan | Baris baseline pada metrik dan 144 prediksi | Lulus |
| Metode lengkap berjalan | Baris usulan pada metrik dan 144 prediksi | Lulus |
| Ablasi tanpa normalisasi berjalan | Baris ablasi dan visual tahap di aplikasi | Lulus |
| Ablasi tanpa Canny berjalan | Baris ablasi dan visual tahap di aplikasi | Lulus |
| Ablasi tanpa morfologi berjalan | Baris ablasi dan visual tahap di aplikasi | Lulus |
| Foto uji sama pada semua skenario | Satu tabel 144 pasangan foto–petak | Lulus |
| Macro-F1 tersedia | Metrik agregat dan F1 per kelas | Lulus |
| Confusion matrix tersedia | CSV dan PNG | Lulus |
| Analisis kesalahan tersedia | Laporan akhir bagian 6 | Lulus |
| Analisis cuaca tersedia | CSV cuaca dan laporan akhir bagian 6 | Lulus |
| Aplikasi dapat dijalankan | Server lokal dan hasil uji browser | Lulus |
| Seluruh pilihan metode berfungsi | 6 pilihan pada browser dan uji batch | Lulus |
| Pengujian aplikasi selesai | Log dan tangkapan browser | Lulus |
| Prediksi aplikasi konsisten dengan evaluasi | 864 keputusan metode–petak cocok | Lulus |
| Dokumentasi diperbarui | README, dokumentasi data, dan daftar hasil | Lulus |
| Laporan akhir tersedia | Markdown dan PDF | Lulus |
| Materi presentasi tersedia | PPTX dengan sepuluh slide dan catatan pembicara | Lulus |
| Panduan demo tersedia | Instruksi dan alur empat menit | Lulus |
| Bukti penyelesaian langsung tiap anggota | Artefak tersedia per peran. Konfirmasi mahasiswa dan latihan bersama masih terbuka. | Perlu konfirmasi |

Progres terverifikasi **22 dari 23 kriteria** (sekitar 96%). Target ilmiah Macro-F1 ≥ 0,85 untuk metode usulan belum tercapai. Nilainya **0,3793**. Pengujian dan pelaporan hasil telah dilakukan dengan parameter yang dikunci.


## Daftar berkas yang diubah atau dibuat

| Path | Fungsi |
|---|---|
| [.gitattributes](../.gitattributes) | Mempertahankan byte dan akhir baris XML resmi. |
| [README.md](../README.md) | Titik masuk instalasi, evaluasi, demo, dan berkas pengumpulan. |
| [app.py](../app.py) | Server lokal, inferensi, visualisasi, perbandingan, dan ekspor. |
| [parking.py](../parking.py) | Validasi dataset, penalaan, lima skenario klasik, pembanding SVM, serta keluaran evaluasi. |
| [Fiveclock_Evaluasi_Akhir.ipynb](../Fiveclock_Evaluasi_Akhir.ipynb) | Notebook yang menjalankan ulang protokol akhir. |
| [data/README.md](../data/README.md) | Pembagian, validasi, kurasi, dan atribusi dataset. |
| [data/manifest.json](../data/manifest.json) | Foto acuan, checksum, metadata, dan label/poligon empat petak. |
| [data/source.json](../data/source.json) | Asal arsip, checksum, revisi mirror, dan lisensi. |
| [data/images/2012-12-22_09_40_05.jpg](../data/images/2012-12-22_09_40_05.jpg) | Foto acuan dengan empat petak kosong. |
| [docs/Fiveclock_Demo.mp4](../docs/Fiveclock_Demo.mp4) | Rekaman penggunaan aplikasi lokal dari Chromium. |
| [docs/Fiveclock_Laporan_Akhir.pdf](../docs/Fiveclock_Laporan_Akhir.pdf) | Laporan siap dibaca dan dicetak. |
| [docs/Fiveclock_Presentasi.pptx](../docs/Fiveclock_Presentasi.pptx) | Sepuluh slide dan catatan pembicara. |
| [docs/laporan_akhir.md](../docs/laporan_akhir.md) | Sumber laporan yang dapat diedit. |
| [docs/panduan_demo.md](../docs/panduan_demo.md) | Perintah startup, urutan demo, dan pembagian presentasi. |
| [docs/qa.md](../docs/qa.md) | Perintah, hasil, dan bukti pengujian. |
| [docs/bukti/demo_hasil.png](../docs/bukti/demo_hasil.png) | Tampilan empat status dan hasil overlay. |
| [docs/bukti/demo_tahapan.png](../docs/bukti/demo_tahapan.png) | Tampilan tahap metode usulan berdasarkan petak. |
| [docs/bukti/demo_evaluasi.png](../docs/bukti/demo_evaluasi.png) | Tampilan skor agregat dan perbandingan foto yang sama. |
| [docs/bukti/qa_browser.log](../docs/bukti/qa_browser.log) | Catatan lulus pemeriksaan browser. |
| [docs/bukti/qa_python.log](../docs/bukti/qa_python.log) | Catatan delapan uji Python. |
| [progres/minggu13/README.md](../progres/minggu13/README.md) | Indeks historis yang menunjuk ke snapshot November. |
| [progres/minggu13/laporan_evaluasi.md](../progres/minggu13/laporan_evaluasi.md) | Pembahasan historis dan rujukan hasil lama. |
| [progres/minggu13/kasus_gagal_svm.png](../progres/minggu13/kasus_gagal_svm.png) | Gambar kesalahan SVM November, dipindah dari hasil aktif. |
| [progres/minggu14/README.md](../progres/minggu14/README.md) | Daftar hasil fase finalisasi per peran. |
| [results/README.md](../results/README.md) | Indeks keluaran eksperimen dan cara menjalankan ulang. |
| [results/confusion_matrix.csv](../results/confusion_matrix.csv) | Hitungan empat sel per skenario. |
| [results/confusion_matrix.png](../results/confusion_matrix.png) | Visualisasi confusion matrix. |
| [results/contoh_prediksi_svm.png](../results/contoh_prediksi_svm.png) | Overlay prediksi pembanding pada foto uji pertama. |
| [results/hog_svm.joblib](../results/hog_svm.joblib) | Model SVM hasil pelatihan pada pengembangan. |
| [results/jalankan_evaluasi.log](../results/jalankan_evaluasi.log) | Keluaran terminal dari eksekusi evaluasi. |
| [results/metrik.csv](../results/metrik.csv) | Macro-F1, akurasi, arah kesalahan, dan selisih skor. |
| [results/metrik_per_cuaca.csv](../results/metrik_per_cuaca.csv) | Jumlah foto/petak, komposisi kelas, dan metrik per cuaca. |
| [results/metrik_per_kelas.csv](../results/metrik_per_kelas.csv) | Precision, recall, F1, dan support setiap kelas. |
| [results/parameter.json](../results/parameter.json) | Parameter terkunci, acuan, tanggal, dan SHA-256 manifest. |
| [results/penalaan_dev.csv](../results/penalaan_dev.csv) | Dua grid pengembangan, masing-masing sembilan kombinasi. |
| [results/perbandingan_cuaca.png](../results/perbandingan_cuaca.png) | Grafik Macro-F1 menurut cuaca. |
| [results/perbandingan_skenario.png](../results/perbandingan_skenario.png) | Grafik Macro-F1 keseluruhan. |
| [results/prediksi_uji.csv](../results/prediksi_uji.csv) | Label dan prediksi per foto dan petak. |
| [results/tahapan.png](../results/tahapan.png) | Visualisasi tahap metode lengkap. |
| [tests/browser_smoke.py](../tests/browser_smoke.py) | Uji end-to-end dengan Chromium. |
| [tests/test_fiveclock.py](../tests/test_fiveclock.py) | Uji data, inferensi, perbandingan, dan penanganan input. |
| docs/audit_finalisasi.md | Matriks kesesuaian, checklist, dan indeks perubahan ini. |

<details>
<summary>61 XML PKLot asli menurut bagian</summary>


**Kalibrasi** · Label okupansi dan poligon asli untuk foto berikut.

- [data/annotations/2012-12-22_09_40_05.xml](../data/annotations/2012-12-22_09_40_05.xml)

**Pengembangan** · Label okupansi dan poligon asli untuk foto berikut.

- [data/annotations/2012-12-08_07_30_02.xml](../data/annotations/2012-12-08_07_30_02.xml)
- [data/annotations/2012-12-08_09_10_04.xml](../data/annotations/2012-12-08_09_10_04.xml)
- [data/annotations/2012-12-08_10_50_06.xml](../data/annotations/2012-12-08_10_50_06.xml)
- [data/annotations/2012-12-08_12_30_08.xml](../data/annotations/2012-12-08_12_30_08.xml)
- [data/annotations/2012-12-08_14_10_09.xml](../data/annotations/2012-12-08_14_10_09.xml)
- [data/annotations/2012-12-08_15_50_11.xml](../data/annotations/2012-12-08_15_50_11.xml)
- [data/annotations/2012-12-08_17_30_13.xml](../data/annotations/2012-12-08_17_30_13.xml)
- [data/annotations/2012-12-08_20_00_16.xml](../data/annotations/2012-12-08_20_00_16.xml)
- [data/annotations/2012-12-11_14_51_07.xml](../data/annotations/2012-12-11_14_51_07.xml)
- [data/annotations/2012-12-11_16_06_08.xml](../data/annotations/2012-12-11_16_06_08.xml)
- [data/annotations/2012-12-11_16_56_09.xml](../data/annotations/2012-12-11_16_56_09.xml)
- [data/annotations/2012-12-11_17_41_10.xml](../data/annotations/2012-12-11_17_41_10.xml)
- [data/annotations/2012-12-11_18_31_11.xml](../data/annotations/2012-12-11_18_31_11.xml)
- [data/annotations/2012-12-11_19_16_12.xml](../data/annotations/2012-12-11_19_16_12.xml)
- [data/annotations/2012-12-11_20_06_13.xml](../data/annotations/2012-12-11_20_06_13.xml)
- [data/annotations/2012-12-11_20_51_14.xml](../data/annotations/2012-12-11_20_51_14.xml)
- [data/annotations/2012-12-12_10_00_05.xml](../data/annotations/2012-12-12_10_00_05.xml)
- [data/annotations/2012-12-12_11_25_06.xml](../data/annotations/2012-12-12_11_25_06.xml)
- [data/annotations/2012-12-12_12_50_08.xml](../data/annotations/2012-12-12_12_50_08.xml)
- [data/annotations/2012-12-12_14_15_10.xml](../data/annotations/2012-12-12_14_15_10.xml)
- [data/annotations/2012-12-12_15_40_11.xml](../data/annotations/2012-12-12_15_40_11.xml)
- [data/annotations/2012-12-12_17_05_13.xml](../data/annotations/2012-12-12_17_05_13.xml)
- [data/annotations/2012-12-12_18_30_15.xml](../data/annotations/2012-12-12_18_30_15.xml)
- [data/annotations/2012-12-12_19_55_16.xml](../data/annotations/2012-12-12_19_55_16.xml)

**Pengujian** · Label okupansi dan poligon asli untuk foto berikut.

- [data/annotations/2012-12-14_07_35_02.xml](../data/annotations/2012-12-14_07_35_02.xml)
- [data/annotations/2012-12-14_08_50_04.xml](../data/annotations/2012-12-14_08_50_04.xml)
- [data/annotations/2012-12-14_10_00_05.xml](../data/annotations/2012-12-14_10_00_05.xml)
- [data/annotations/2012-12-14_11_15_07.xml](../data/annotations/2012-12-14_11_15_07.xml)
- [data/annotations/2012-12-14_12_30_08.xml](../data/annotations/2012-12-14_12_30_08.xml)
- [data/annotations/2012-12-14_13_40_10.xml](../data/annotations/2012-12-14_13_40_10.xml)
- [data/annotations/2012-12-14_14_55_11.xml](../data/annotations/2012-12-14_14_55_11.xml)
- [data/annotations/2012-12-14_16_05_13.xml](../data/annotations/2012-12-14_16_05_13.xml)
- [data/annotations/2012-12-14_17_20_14.xml](../data/annotations/2012-12-14_17_20_14.xml)
- [data/annotations/2012-12-14_18_35_15.xml](../data/annotations/2012-12-14_18_35_15.xml)
- [data/annotations/2012-12-14_19_45_17.xml](../data/annotations/2012-12-14_19_45_17.xml)
- [data/annotations/2012-12-14_21_00_18.xml](../data/annotations/2012-12-14_21_00_18.xml)
- [data/annotations/2012-12-15_07_30_02.xml](../data/annotations/2012-12-15_07_30_02.xml)
- [data/annotations/2012-12-15_08_10_03.xml](../data/annotations/2012-12-15_08_10_03.xml)
- [data/annotations/2012-12-15_08_50_04.xml](../data/annotations/2012-12-15_08_50_04.xml)
- [data/annotations/2012-12-15_09_30_05.xml](../data/annotations/2012-12-15_09_30_05.xml)
- [data/annotations/2012-12-15_12_25_08.xml](../data/annotations/2012-12-15_12_25_08.xml)
- [data/annotations/2012-12-15_13_05_09.xml](../data/annotations/2012-12-15_13_05_09.xml)
- [data/annotations/2012-12-15_13_40_10.xml](../data/annotations/2012-12-15_13_40_10.xml)
- [data/annotations/2012-12-15_14_20_11.xml](../data/annotations/2012-12-15_14_20_11.xml)
- [data/annotations/2012-12-15_15_00_11.xml](../data/annotations/2012-12-15_15_00_11.xml)
- [data/annotations/2012-12-15_15_40_12.xml](../data/annotations/2012-12-15_15_40_12.xml)
- [data/annotations/2012-12-15_16_20_13.xml](../data/annotations/2012-12-15_16_20_13.xml)
- [data/annotations/2012-12-15_17_25_14.xml](../data/annotations/2012-12-15_17_25_14.xml)
- [data/annotations/2012-12-16_11_20_07.xml](../data/annotations/2012-12-16_11_20_07.xml)
- [data/annotations/2012-12-16_12_10_07.xml](../data/annotations/2012-12-16_12_10_07.xml)
- [data/annotations/2012-12-16_12_55_08.xml](../data/annotations/2012-12-16_12_55_08.xml)
- [data/annotations/2012-12-16_13_45_10.xml](../data/annotations/2012-12-16_13_45_10.xml)
- [data/annotations/2012-12-16_14_30_10.xml](../data/annotations/2012-12-16_14_30_10.xml)
- [data/annotations/2012-12-16_15_20_12.xml](../data/annotations/2012-12-16_15_20_12.xml)
- [data/annotations/2012-12-16_16_05_12.xml](../data/annotations/2012-12-16_16_05_12.xml)
- [data/annotations/2012-12-16_16_55_13.xml](../data/annotations/2012-12-16_16_55_13.xml)
- [data/annotations/2012-12-16_17_40_14.xml](../data/annotations/2012-12-16_17_40_14.xml)
- [data/annotations/2012-12-16_18_30_15.xml](../data/annotations/2012-12-16_18_30_15.xml)
- [data/annotations/2012-12-16_19_15_16.xml](../data/annotations/2012-12-16_19_15_16.xml)
- [data/annotations/2012-12-16_20_05_17.xml](../data/annotations/2012-12-16_20_05_17.xml)

</details>
