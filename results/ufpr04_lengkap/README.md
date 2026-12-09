# Fiveclock pada seluruh UFPR04

Enam metode dijalankan pada **3.791 citra UFPR04** dan **15.164 observasi petak**.

| Berkas | Isi |
|---|---|
| [prediksi_per_citra.csv](prediksi_per_citra.csv) | Satu baris per citra, dengan tanggal, cuaca, profil ROI, prediksi empat petak, dan total petak kosong untuk setiap metode. |
| [prediksi_per_petak.csv](prediksi_per_petak.csv) | Satu baris per foto–petak, beserta status anotasi XML dan rasio piksel aktif untuk metode klasik. Nilai 0 berarti kosong dan 1 berarti terisi. |
| [metrik_ufpr04.csv](metrik_ufpr04.csv) | Macro-F1, akurasi, dan dua arah kesalahan per cakupan evaluasi. Uji tanggal baru dirinci juga per cuaca. |
| [manifest_batch.json](manifest_batch.json) | Foto acuan, tanggal, koordinat profil ROI, dan SHA-256 konfigurasi/model. |

## Hasil evaluasi

| Skenario | 36 foto proposal | Seluruh UFPR04, deskriptif | Tanggal baru |
|---|---:|---:|---:|
| Baseline | 0,9552 | 0,8636 | 0,8383 |
| Usulan lengkap | 0,3793 | 0,3407 | 0,3382 |
| Tanpa normalisasi | 0,3793 | 0,3662 | 0,3481 |
| Tanpa Canny | 0,3793 | 0,3518 | 0,3389 |
| Tanpa morfologi | 0,3793 | 0,3401 | 0,3382 |
| HOG + SVM | 0,9499 | 0,9461 | 0,9496 |

Seluruh kolom menampilkan Macro-F1. Skor deskriptif seluruh UFPR04 mencakup foto kalibrasi dan pengembangan. Uji tanggal baru mencakup **2.633 citra dari 20 tanggal** yang terpisah dari tanggal kalibrasi, pengembangan, dan uji proposal yang terdokumentasi. Skor dihitung pada **15.153 observasi berlabel** untuk seluruh korpus dan **10.525** untuk tanggal baru. Ada **11** observasi tanpa label okupansi valid di XML. Prediksi untuk observasi tersebut tetap tersedia.

Prediksi 36 foto proposal cocok dengan CSV sebelumnya untuk keenam metode. Macro-F1 usulan pada tanggal baru **0,3382**.

## Profil ROI dan foto acuan

| Profil | Citra | Acuan dengan empat petak kosong |
|---|---:|---|
| `roi_2012_12_28` | 274 | `2012-12-28_09_00_04.jpg` |
| `roi_2013_01_15` | 1.251 | `2013-01-16_09_00_04.jpg` |
| `roi_proposal` | 2.266 | `2012-12-22_09_40_05.jpg` |

Arsip memuat tiga konfigurasi poligon untuk ID petak 1–4. Batch memakai poligon dari XML dan satu acuan kosong per konfigurasi. Acuan proposal dipertahankan untuk profil asal. Untuk profil lainnya, batch memilih citra paling awal dalam rentang 09:00–14:59 dengan keempat label XML kosong, pada tanggal yang belum dipakai. Acuan diperiksa visual. Seluruh tanggal acuan tambahan dikeluarkan dari uji tanggal baru. Ambang dan model HOG + SVM tetap memakai konfigurasi proyek yang sebelumnya dikunci.

## Membuka foto dalam aplikasi

Ekstrak folder `PKLot/PKLot/UFPR04` dari arsip resmi. Setelah dependensi proyek terpasang, jalankan dari folder proyek.

```bash
python app.py --dataset-ufpr04 "path/ke/UFPR04"
```

Gunakan pilihan tanggal dan cuaca untuk menemukan foto. Aplikasi memilih geometri dan acuan sesuai indeks hasil batch. CSV bisa dibuka tanpa arsip foto. Untuk membuat ulang CSV, jalankan `python batch_ufpr04.py "path/ke/UFPR04"`.

Dataset PKLot oleh de Almeida dkk. (2015), DOI 10.1016/j.eswa.2015.02.009, berlisensi CC BY 4.0. Arsip JPG/XML diverifikasi terhadap SHA-256 yang tercatat pada proyek. [Sumber resmi](https://web.inf.ufpr.br/vri/databases/parking-lot-database/) · [Lisensi](https://creativecommons.org/licenses/by/4.0/)
