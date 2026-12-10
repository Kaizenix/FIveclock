# Data evaluasi PKLot UFPR04

Evaluasi menggunakan foto asli 1280 × 720 dari satu kamera dan empat petak tetap, ID 1–4. Label mengikuti atribut `occupied` pada XML PKLot. Nilai 0 berarti kosong dan 1 berarti terisi.

| Bagian | Tanggal pada dataset | Foto | Kosong | Terisi |
|---|---|---:|---:|---:|
| Kalibrasi | 22 Desember 2012 | 1 | 4 | 0 |
| Pengembangan | 8, 11, 12 Desember 2012 | 24 | 28 | 68 |
| Pengujian | 14, 15, 16 Desember 2012 | 36 | 56 | 88 |

## Manifest dan verifikasi

- [manifest.json](manifest.json) mencatat foto, SHA-256, pembagian, tanggal, cuaca, poligon, dan empat label. [annotations/](annotations/) memuat XML asli bagi 61 foto aktif. Struktur direktori asli dapat direkonstruksi dari kamera UFPR04, cuaca, tanggal, dan nama berkas.
- Kandidat acuan difilter dari anotasi mirror Voxel51 pada tanggal di luar pengembangan dan uji. Foto 22 Desember pukul 09:40:05 dipilih sebagai kandidat berlabel empat petak kosong paling awal. Foto dan empat petak diperiksa secara visual. JPG tersebut identik dengan arsip resmi dan labelnya cocok dengan empat atribut XML. Pemilihan acuan didasarkan pada label kalibrasi, tanggal, dan pemeriksaan visual.
- Daftar 24 foto pengembangan dan 36 foto uji berasal dari pembagian November yang sudah tercatat. Seluruh JPG aktif dibandingkan byte per byte melalui SHA-256 dengan arsip resmi. Empat label dan poligon tiap foto aktif pada manifest diverifikasi ulang terhadap XML asli. Program membatalkan evaluasi jika checksum, label, ROI, resolusi, jumlah foto, atau pemisahan tanggal gagal diverifikasi.
- Empat foto acuan individual tanggal 7 Desember pada percobaan November dikeluarkan dari protokol aktif karena proposal memakai satu foto acuan dengan empat petak kosong. Foto tersebut tetap di folder untuk penelusuran hasil lama. Keseluruhan 60 foto pengembangan dan uji lolos validasi, sehingga tidak ada pengeluaran foto pada kedua bagian tersebut.
- `review_mobil.csv` dan `contact_0.jpg`–`contact_7.jpg` berasal dari kurasi visual November. Pemeriksa yang tercatat pada kurasi tersebut adalah asisten AI. Status evaluasi akhir mengikuti XML PKLot.

## Cuaca pada foto uji

| Cuaca | Foto | Observasi | Kosong | Terisi |
|---|---:|---:|---:|---:|
| Berawan | 22 | 88 | 43 | 45 |
| Cerah | 11 | 44 | 5 | 39 |
| Hujan | 3 | 12 | 8 | 4 |

Jumlah per kelas per cuaca tersedia pada [metrik_per_cuaca.csv](../results/metrik_per_cuaca.csv).

## Sumber dan lisensi

Foto dan anotasi berasal dari PKLot, oleh Paulo R. L. de Almeida, Luiz S. Oliveira, Eunelson J. da Silva Jr., Alceu S. Britto Jr., dan Alessandro L. Koerich. *Expert Systems with Applications*, 42(11), 4937–4949 (2015). DOI [10.1016/j.eswa.2015.02.009](https://doi.org/10.1016/j.eswa.2015.02.009).

Arsip dipublikasikan oleh [UFPR](https://web.inf.ufpr.br/vri/databases/parking-lot-database/) dengan lisensi [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Mirror Voxel51](https://huggingface.co/datasets/Voxel51/PKLot) digunakan untuk menelusuri kandidat dan asal manifest. Perubahan proyek meliputi pemilihan subset, pemetaan empat label dan poligon ke JSON, serta pembuatan visualisasi. Byte JPG dan XML aktif dipertahankan dari arsip asli.
