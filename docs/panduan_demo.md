# Panduan demo Fiveclock

Sediakan Python 3.11/3.12, pasang paket dari `requirements.txt`, lalu jalankan `python app.py`. Buka [localhost:8000](http://127.0.0.1:8000). Untuk memakai port lain jalankan `python app.py --port 8001 --no-browser` dan buka alamat dengan port tersebut.

[Rekaman singkat dari aplikasi yang berjalan](Fiveclock_Demo.mp4) memperlihatkan pemilihan metode, tahapan, evaluasi, unggahan, dan ekspor.

## Urutan demo empat menit

| Waktu | Langkah | Yang ditunjukkan |
|---|---|---|
| 0:00–0:40 | Pilih **Foto Uji**, lalu pilih foto pertama atau gunakan filter cuaca. | Empat poligon tetap, warna status, jumlah kosong, dan kecocokan terhadap label XML. |
| 0:40–1:35 | Pilih **Metode usulan lengkap** dan buka **Detail Proses**. | Foto acuan, grayscale ternormalisasi, selisih, mask, Canny, OR, dan opening/closing. Ganti petak untuk melihat crop. |
| 1:35–2:20 | Pada foto yang sama, pilih baseline dan salah satu ablasi. | Tahap yang ditiadakan hilang dari tampilan. Rasio dan status mengikuti skenario yang dipilih. |
| 2:20–3:05 | Buka **Ringkasan Evaluasi & Keterbatasan**. | Bandingkan Macro-F1 lima skenario proposal dan HOG + SVM. Tunjukkan target 0,85 khusus metode usulan. |
| 3:05–4:00 | Buka **Unggah Foto**, pilih JPG UFPR04 1280 × 720 dari `data/images/`, lalu buka **Hasil Deteksi**. Unduh PNG dan CSV. | Hasil empat petak dapat diekspor. Label acuan tampil pada pilihan foto dataset. |

Untuk menjalankan contoh dengan label acuan, gunakan `2012-12-14_07_35_02.jpg`. Jika file hasil atau konfigurasi hilang, jalankan `python parking.py` untuk perhitungan ulang setelah memastikan isi folder `data/` lengkap. Jika unggahan gagal, periksa format, resolusi 1280 × 720, dan batas ukuran file 14 MB.

## Pembagian presentasi

| Anggota | Pokok yang dibawakan |
|---|---|
| Muhamad Arif Ardani | Masalah, tujuan, dan kesimpulan |
| Cikal Galih Nur Arifin | PKLot, label XML, kalibrasi, dan pemisahan tanggal |
| Govin Kurniawansyah | Metode klasik dan tiga ablasi |
| Raisya Syifa S | Metrik, confusion matrix, cuaca, dan keterbatasan |
| Marvin Karyanda | Arsitektur aplikasi dan demo langsung |

Alur demo dapat dijalankan luring sesudah dependensi terpasang dan repositori tersedia secara lokal. Simpan presentasi dan salinan hasil ekspor untuk cadangan saat presentasi.
