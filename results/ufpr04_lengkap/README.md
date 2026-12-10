# Fiveclock pada seluruh UFPR04

Enam metode dijalankan pada **3.791 citra UFPR04** dan **106.148 observasi petak**.

| Berkas | Isi |
|---|---|
| [prediksi_per_citra.csv](prediksi_per_citra.csv) | Satu baris per citra, dengan tanggal, cuaca, profil ROI, prediksi 28 petak, dan total petak kosong untuk setiap metode. |
| [prediksi_per_petak.csv](prediksi_per_petak.csv) | Satu baris per foto–petak, beserta status anotasi XML dan rasio piksel aktif untuk metode klasik. Nilai 0 berarti kosong dan 1 berarti terisi. |
| [metrik_ufpr04.csv](metrik_ufpr04.csv) | Macro-F1, akurasi, dan dua arah kesalahan per cakupan evaluasi. Uji tanggal baru dirinci juga per cuaca. |
| [manifest_batch.json](manifest_batch.json) | Foto acuan, tanggal, koordinat profil ROI, dan SHA-256 konfigurasi/model. |

## Hasil evaluasi

| Skenario | 36 foto lama, 28 petak | Seluruh UFPR04, deskriptif | Tanggal baru |
|---|---:|---:|---:|
| Baseline | 0,9740 | 0,9151 | 0,8987 |
| Usulan lengkap | 0,3371 | 0,3060 | 0,3076 |
| Tanpa normalisasi | 0,3764 | 0,3402 | 0,3244 |
| Tanpa Canny | 0,3635 | 0,3187 | 0,3101 |
| Tanpa morfologi | 0,3371 | 0,3054 | 0,3076 |
| HOG + SVM | 0,6311 | 0,6351 | 0,6288 |

Seluruh kolom menampilkan Macro-F1. Skor deskriptif seluruh UFPR04 mencakup foto kalibrasi dan pengembangan. Uji tanggal baru mencakup **2.633 citra dari 20 tanggal** yang terpisah dari tanggal kalibrasi, pengembangan, dan uji proposal yang terdokumentasi. Skor dihitung pada **105.845 observasi berlabel** untuk seluruh korpus dan **73.531** untuk tanggal baru. Ada **303** observasi tanpa label okupansi valid di XML. Prediksi untuk observasi tersebut tetap tersedia.

Baseline dan HOG + SVM untuk petak 1–4 pada 36 foto proposal cocok dengan CSV sebelumnya. Hasil 28 petak pada 36 foto tersebut dihitung sebagai cakupan tersendiri karena normalisasi usulan memakai gabungan ROI. Macro-F1 usulan pada tanggal baru **0,3076**.

## Profil ROI dan foto acuan

| Profil | Citra | Acuan dengan 28 petak kosong |
|---|---:|---|
| `roi_2012_12_28` | 274 | `2012-12-28_09_00_04.jpg` |
| `roi_2013_01_15` | 1.251 | `2013-01-16_09_00_04.jpg` |
| `roi_proposal` | 2.266 | `2012-12-22_09_40_05.jpg` |

Arsip memuat tiga konfigurasi poligon untuk ID petak 1–28. Batch memakai poligon dari XML dan satu acuan kosong per konfigurasi. Acuan proposal dipertahankan untuk profil asal. Untuk profil lainnya, batch memilih citra paling awal dalam rentang 09:00–14:59 dengan semua 28 label XML kosong, pada tanggal yang belum dipakai. Acuan diperiksa visual. Seluruh tanggal acuan tambahan dikeluarkan dari uji tanggal baru. Ambang memakai konfigurasi proyek yang sebelumnya dikunci. HOG + SVM memakai model lama yang dilatih dengan petak 1–4.

## Membuka foto dalam aplikasi

Ekstrak folder `PKLot/PKLot/UFPR04` dari arsip resmi. Setelah dependensi proyek terpasang, jalankan dari folder proyek.

```bash
python app.py --dataset-ufpr04 "path/ke/UFPR04"
```

Gunakan pilihan tanggal dan cuaca untuk menemukan foto. Aplikasi memilih geometri dan acuan sesuai indeks hasil batch. CSV bisa dibuka tanpa arsip foto. Saat mengunggah foto, pilih profil ROI yang sesuai dengan posisi kamera saat pengambilan. Untuk membuat ulang CSV, jalankan `python batch_ufpr04.py "path/ke/UFPR04"`.

Dataset PKLot oleh de Almeida dkk. (2015), DOI 10.1016/j.eswa.2015.02.009, berlisensi CC BY 4.0. Arsip JPG/XML diverifikasi terhadap SHA-256 yang tercatat pada proyek. [Sumber resmi](https://web.inf.ufpr.br/vri/databases/parking-lot-database/) · [Lisensi](https://creativecommons.org/licenses/by/4.0/)
