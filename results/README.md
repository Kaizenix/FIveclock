# Hasil evaluasi akhir

Keluaran di folder ini berasal dari `python parking.py` pada 36 foto PKLot UFPR04 dan 144 observasi. Foto acuan dan ROI sama pada semua metode klasik. HOG + SVM tercatat sebagai pembanding tambahan.

| Berkas | Isi |
|---|---|
| [parameter.json](parameter.json) | Ambang hasil pengembangan, tanggal, acuan, resolusi, dan SHA-256 manifest. |
| [penalaan_dev.csv](penalaan_dev.csv) | Dua grid ambang pengembangan dengan sembilan kombinasi per metode. |
| [metrik.csv](metrik.csv) | Akurasi, Macro-F1, selisih skor, dan dua arah kesalahan. |
| [metrik_per_kelas.csv](metrik_per_kelas.csv) | Precision, recall, F1, dan support tiap kelas. |
| [metrik_per_cuaca.csv](metrik_per_cuaca.csv) | Skor dan jumlah foto serta petak per kelas untuk setiap kondisi. |
| [prediksi_uji.csv](prediksi_uji.csv) | Label XML dan enam prediksi untuk setiap pasangan foto–petak. |
| [confusion_matrix.csv](confusion_matrix.csv) dan [gambar](confusion_matrix.png) | Baris adalah label acuan dan kolom adalah prediksi. |
| [Grafik skenario](perbandingan_skenario.png) dan [grafik cuaca](perbandingan_cuaca.png) | Perbandingan Macro-F1 dan konteks jumlah foto. |
| [tahapan.png](tahapan.png) | Tampilan tahapan metode usulan pada foto uji pertama. |
| [contoh_prediksi_svm.png](contoh_prediksi_svm.png) dan [hog_svm.joblib](hog_svm.joblib) | Contoh prediksi pembanding dan model yang dipakai aplikasi. |
| [jalankan_evaluasi.log](jalankan_evaluasi.log) | Ringkasan yang dicetak saat evaluasi. |

Baca [laporan akhir](../docs/laporan_akhir.md) untuk interpretasi. Gunakan `python parking.py --output hasil_percobaan` untuk menjalankan evaluasi tanpa menimpa keluaran di folder ini.
