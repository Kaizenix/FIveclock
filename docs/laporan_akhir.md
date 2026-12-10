---
title: "Deteksi Status Slot Parkir dari Citra Statis"
subtitle: "Normalisasi pencahayaan, background subtraction, deteksi tepi, dan morfologi"
lang: id
---

**Laporan akhir tugas besar Pengolahan Citra Digital (IF25-40410)**\
Kelompok Fiveclock · Kelas RA · Topik 2 · Institut Teknologi Sumatera · 2026\
Dosen pengampu — Andika Setiawan, S.Kom., M.Cs.

| NIM | Nama | Peran |
|---|---|---|
| 123140186 | Muhamad Arif Ardani | Project Lead |
| 123140109 | Cikal Galih Nur Arifin | Data Engineer & Annotator |
| 124140025 | Govin Kurniawansyah | Computer Vision Engineer |
| 123140169 | Raisya Syifa S | Evaluation & QA Analyst |
| 123140185 | Marvin Karyanda | Application Engineer |

## Abstrak

Prototipe Fiveclock menentukan status empat petak parkir dari citra statis satu kamera PKLot UFPR04. Metode usulan menggabungkan normalisasi persentil, selisih terhadap acuan kosong, tepi Canny, dan morfologi. Protokol memakai satu acuan dengan empat petak kosong, 24 foto pengembangan, dan 36 foto uji yang terpisah menurut tanggal. Masing-masing skenario menghasilkan 144 prediksi uji. Baseline mencapai Macro-F1 **0,9552**, sedangkan metode lengkap dan tiga ablasi masing-masing mencapai **0,3793**. Metode lengkap dan tiga ablasi menandai semua petak uji sebagai terisi pada ambang terkunci. Aplikasi web lokal menampilkan status, tahapan, perbandingan metode, dan ekspor hasil. Target Macro-F1 **0,85** untuk metode usulan belum tercapai.

## 1. Latar belakang, rumusan masalah, dan tujuan

Kamera tetap memungkinkan sistem menilai beberapa petak parkir dalam satu foto. Selisih piksel terhadap kondisi kosong memberikan aturan klasifikasi yang sederhana. Bayangan, perubahan pencahayaan, dan kemiripan warna mobil dengan aspal dapat menggeser rasio selisih meskipun status petak sama. Normalisasi pencahayaan dan bukti dari tepi kendaraan diuji sebagai tahapan tambahan.

Penelitian menjawab dua pertanyaan. Pertama, berapa Macro-F1 metode gabungan dan selisihnya terhadap baseline selisih citra? Kedua, bagaimana skor berubah ketika normalisasi, deteksi tepi, atau morfologi masing-masing ditiadakan? Tujuan aplikasinya adalah memperlihatkan status empat petak dan jumlah petak kosong. Target eksperimen untuk metode lengkap adalah Macro-F1 ≥ 0,85.

## 2. Penelitian terkait

Shoumi dkk. [1] menggunakan selisih citra dan tepi Sobel dengan logika AND untuk deteksi petak kosong. Fiveclock menggunakan Canny [6] dan logika OR agar sinyal dari satu jalur tetap dapat masuk ke mask gabungan. Tinjauan de Almeida dkk. [2] membandingkan pendekatan visi komputer pada dataset publik. Grbić dan Koch [3] menguji lokalisasi serta klasifikasi petak secara otomatis. Yuldashev dkk. [4] menggunakan MobileNetV3 untuk klasifikasi okupansi, sedangkan Saenong dan Rahmat [5] memanfaatkan ROI dan SVM. Penelitian ini membatasi perbandingan utama pada lima skenario proposal dengan petak tetap dan pembagian tanggal yang sama.

## 3. Dataset dan pembagian data

Foto berasal dari PKLot UFPR04 [7], dengan resolusi 1280 × 720, satu kamera, dan ROI poligon ID 1–4. Label kosong (0) dan terisi (1) diambil dari atribut `occupied` XML asli. Empat poligon dicocokkan antara acuan dan seluruh foto aktif. Seluruh 61 JPG cocok dengan checksum byte dari arsip asli.

| Bagian | Tanggal (Des. 2012) | Foto | Kosong | Terisi |
|---|---|---:|---:|---:|
| Kalibrasi | 22 | 1 | 4 | 0 |
| Pengembangan | 8, 11, 12 | 24 | 28 | 68 |
| Pengujian | 14, 15, 16 | 36 | 56 | 88 |

Acuan `2012-12-22_09_40_05.jpg` dipilih sebagai kandidat paling awal dengan empat petak kosong setelah mengecualikan tanggal pengembangan dan uji dari pencarian. Anotasi XML dan pemeriksaan visual mengonfirmasi keempat petak kosong. Empat acuan per petak pada eksperimen November diganti dengan satu acuan sesuai proposal. Set pengembangan dan uji sebelumnya dipertahankan. Karena hasil November sudah pernah dilihat tim, evaluasi ini adalah evaluasi ulang dengan perbaikan protokol pada tanggal uji yang sama. Manifest, checksum, riwayat acuan, dan penelusuran sumber tersedia di [panduan data](../data/README.md).

## 4. Metodologi dan skenario

Metode lengkap mengonversi foto dan acuan ke grayscale. Untuk setiap citra, persentil P5 dan P95 dihitung dari gabungan empat poligon. Rentang tersebut dipetakan ke 0–255 dengan clipping. Bila P5 = P95, grayscale asli dipakai. Selisih absolut diberi ambang intensitas. Jalur Canny memakai ambang 50 dan 150. Tepi masukan yang berjarak hingga satu piksel dari tepi acuan dihapus, lalu tepi tersisa didilasi dengan kernel 3 × 3. Mask tepi dan mask selisih digabung dengan OR. Opening diikuti closing, keduanya memakai kernel 3 × 3. Petak diberi label terisi ketika rasio piksel aktif di dalam poligon mencapai ambang okupansi.

| Skenario | Normalisasi | Canny dan OR | Opening–closing |
|---|:---:|:---:|:---:|
| Baseline selisih grayscale | — | — | — |
| Metode lengkap | Ya | Ya | Ya |
| Tanpa normalisasi | — | Ya | Ya |
| Tanpa Canny | Ya | — | Ya |
| Tanpa morfologi | Ya | Ya | — |

Ambang dipilih terpisah untuk baseline dan usulan dengan Macro-F1 pengembangan. Kandidat ambang selisih adalah 15, 25, dan 35. Kandidat ambang okupansi adalah 10%, 20%, dan 30%. Baseline memilih 35 dan 30% dengan Macro-F1 pengembangan 0,9041. Kesembilan kombinasi usulan menghasilkan Macro-F1 pengembangan 0,4146. Aturan seri yang deterministik mengambil kombinasi pertama dalam urutan pencarian, yaitu 15 dan 10%. Ketiga ablasi memakai ambang tersebut. Parameter ditulis sebelum inferensi uji. [Grid pengembangan](../results/penalaan_dev.csv) · [Parameter](../results/parameter.json).

HOG + SVM linear merupakan pembanding tambahan dari repositori. Fitur HOG memakai crop poligon 64 × 64. Standardisasi dan model dengan C=1 serta bobot kelas seimbang dipelajari pada set pengembangan.

![Tahapan pengolahan metode lengkap pada foto pertama sesuai urutan manifest](../results/tahapan.png){width=96%}

## 5. Implementasi aplikasi

`parking.py` menjalankan pemrosesan dan evaluasi. `app.py` memakai fungsi pemrosesan dan konfigurasi yang sama melalui server HTTP Python lokal. Antarmuka HTML/JavaScript dapat memilih foto uji atau menerima JPG/PNG dari sudut dan resolusi kamera yang sama. Hasil meliputi status empat petak, jumlah kosong, rasio piksel aktif atau margin SVM, dan label XML untuk foto dataset.

Tampilan tahapan menyesuaikan operasi metode yang dipilih. Tab evaluasi memuat skor agregat dan perbandingan enam metode pada foto uji yang dipilih. Ekspor menghasilkan PNG beranotasi serta CSV empat petak. [Panduan demo](panduan_demo.md) · [Bukti pengujian](qa.md).

## 6. Hasil eksperimen

Macro-F1 adalah rerata F1 kelas kosong dan terisi. Akurasi adalah proporsi petak yang diprediksi benar. Kolom Δ memakai baseline sebagai acuan untuk metode lengkap dan HOG + SVM, serta metode lengkap sebagai acuan untuk ablasi.

| Skenario | Akurasi | F1 kosong | F1 terisi | Macro-F1 | Δ Macro-F1 |
|---|---:|---:|---:|---:|---:|
| Baseline | 95,83% | 0,9434 | 0,9670 | 0,9552 | — |
| Metode lengkap | 61,11% | 0,0000 | 0,7586 | 0,3793 | −0,5759 |
| Tanpa normalisasi | 61,11% | 0,0000 | 0,7586 | 0,3793 | 0,0000 |
| Tanpa Canny | 61,11% | 0,0000 | 0,7586 | 0,3793 | 0,0000 |
| Tanpa morfologi | 61,11% | 0,0000 | 0,7586 | 0,3793 | 0,0000 |
| HOG + SVM | 95,14% | 0,9412 | 0,9586 | 0,9499 | −0,0053 |

Precision, recall, F1, dan support per kelas tersedia di [metrik_per_kelas.csv](../results/metrik_per_kelas.csv). Metode lengkap memiliki precision, recall, dan F1 kelas kosong sebesar 0. Untuk kelas terisi, precision 0,6111, recall 1,0000, dan F1 0,7586.

### Confusion matrix

| Skenario | Kosong → kosong | Kosong → terisi | Terisi → kosong | Terisi → terisi |
|---|---:|---:|---:|---:|
| Baseline | 50 | 6 | 0 | 88 |
| Metode lengkap | 0 | 56 | 0 | 88 |
| Tanpa normalisasi | 0 | 56 | 0 | 88 |
| Tanpa Canny | 0 | 56 | 0 | 88 |
| Tanpa morfologi | 0 | 56 | 0 | 88 |
| HOG + SVM | 56 | 0 | 7 | 81 |

Setiap baris menjumlah ke 144. Arah panah menunjukkan label XML menuju label prediksi. [Data confusion matrix](../results/confusion_matrix.csv) · [Prediksi per petak](../results/prediksi_uji.csv).

### Analisis kesalahan

Seluruh 56 petak kosong terbaca terisi oleh metode lengkap dan ketiga ablasi. Pada foto hujan `2012-12-14_07_35_02.jpg`, XML menandai keempat petak kosong. Rasio aktif usulan berkisar 70,1–93,9%, semuanya melampaui ambang 10%. Pada foto yang sama, rasio baseline berkisar 3,5–19,0%, di bawah ambang baseline 30%. Penghilangan normalisasi, Canny, atau morfologi mengubah rasio pada foto tersebut, tetapi semua rasio ablasi tetap melampaui ambang. Kesamaan skor ablasi mengukur keputusan setelah thresholding. Contoh ini menunjukkan bahwa perbedaan mask belum menghasilkan perubahan kelas.

Baseline salah menandai enam petak kosong, dua saat berawan dan empat saat cerah. HOG + SVM melewatkan tujuh petak terisi, enam saat berawan dan satu saat hujan. Data uji ini mendukung deskripsi arah kesalahan dan besarnya masalah ambang, tetapi penyebab fisik tiap kesalahan memerlukan eksperimen tambahan.

### Analisis menurut cuaca

| Cuaca | Foto | Kosong | Terisi | Baseline | Usulan dan tiap ablasi | HOG + SVM |
|---|---:|---:|---:|---:|---:|---:|
| Berawan | 22 | 43 | 45 | 0,9772 | 0,3383 | 0,9317 |
| Hujan | 3 | 8 | 4 | 1,0000 | 0,2500 | 0,8992 |
| Cerah | 11 | 5 | 39 | 0,6423 | 0,4699 | 1,0000 |

Skor merupakan Macro-F1 per cuaca. Pada cuaca cerah, baseline mencapai akurasi 90,91% tetapi hanya satu dari lima petak kosong terdeteksi benar, sehingga Macro-F1 turun menjadi 0,6423. Tiga foto hujan memberi 12 observasi sehingga skor hujan rentan berubah dengan sedikit tambahan sampel. [Metrik per cuaca](../results/metrik_per_cuaca.csv).

## 7. Pembahasan dan kesimpulan

Dengan satu acuan dan 36 foto uji tersebut, baseline menghasilkan Macro-F1 tertinggi, 0,9552. Metode usulan mencapai 0,3793, atau 0,4707 di bawah target 0,85. Pada ambang usulan yang dikunci dari pengembangan, ketiga ablasi menghasilkan klasifikasi yang sama dengan usulan. Hasil menyiratkan bahwa kontribusi masing-masing tahap tidak dapat dibedakan melalui label keluaran pada konfigurasi ini. Pemisahan set baru diperlukan bila perubahan metode dikembangkan setelah pemeriksaan hasil ini.

Kesimpulan berlaku pada ID petak 1–4, kamera PKLot UFPR04, dan tanggal yang diuji. Performa pada kamera lain, perpindahan kamera, dan kemampuan membedakan jenis kendaraan berada di luar cakupan evaluasi.

## Daftar pustaka

[1] M. N. Shoumi, R. Rismanto, dan A. R. Syulistyo, “Vacant car parks detection using digital image processing methods,” *Lontar Komputer*, 13(1), 11–22, 2022. [DOI](https://doi.org/10.24843/LKJITI.2022.v13.i01.p02).

[2] P. R. L. de Almeida, J. H. Alves, R. S. Parpinelli, dan J. P. Barddal, “A systematic review on computer vision-based parking lot management applied on public datasets,” *Expert Systems with Applications*, 198, 116731, 2022. [DOI](https://doi.org/10.1016/j.eswa.2022.116731).

[3] R. Grbić dan B. Koch, “Automatic vision-based parking slot detection and occupancy classification,” *Expert Systems with Applications*, 225, 120147, 2023. [DOI](https://doi.org/10.1016/j.eswa.2023.120147).

[4] Y. Yuldashev, M. Mukhiddinov, A. B. Abdusalomov, R. Nasimov, dan J. Cho, “Parking lot occupancy detection with improved MobileNetV3,” *Sensors*, 23(17), 7642, 2023. [DOI](https://doi.org/10.3390/s23177642).

[5] A. Saenong dan Rahmat, “Implementasi algoritma SVM untuk sistem deteksi dan pengawasan keamanan kendaraan di area parkir,” *Jurnal Sistem Informasi dan Sistem Komputer*, 9(2), 267–277, 2024. [DOI](https://doi.org/10.51717/siskom.v9i2.570).

[6] J. Canny, “A computational approach to edge detection,” *IEEE Transactions on Pattern Analysis and Machine Intelligence*, 8(6), 679–698, 1986. [DOI](https://doi.org/10.1109/TPAMI.1986.4767851).

[7] P. R. L. de Almeida, L. S. Oliveira, E. J. da Silva Jr., A. S. Britto Jr., dan A. L. Koerich, “PKLot: A robust dataset for parking lot classification,” *Expert Systems with Applications*, 42(11), 4937–4949, 2015. [DOI](https://doi.org/10.1016/j.eswa.2015.02.009) · [Sumber dataset UFPR](https://web.inf.ufpr.br/vri/databases/parking-lot-database/) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
