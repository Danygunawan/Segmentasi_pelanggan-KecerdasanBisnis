# Analisis Segmentasi Pelanggan dan Kecerdasan Bisnis

Proyek magang ini mengolah riwayat transaksi Zahir Surabaya untuk memahami perilaku pembelian dan menyusun prioritas tindak lanjut bagi tim penjualan.

1. [Analisis segmentasi pelanggan](../notebook_publik/Analisis_Segmentasi_Pelanggan_Zahir.ipynb) membahas pembentukan fitur RFM dan profil tiga klaster.
2. [Pemodelan Agglomerative](../notebook_publik/07_agglomerative_seluruh_riwayat.ipynb) memperlihatkan pemilihan jumlah klaster dan pengujian kestabilan.
3. [Kecerdasan bisnis](../notebook_publik/Kecerdasan_Bisnis_Pelanggan_Zahir.ipynb) membangun lapisan analitis SQLite, menguji aturan prioritas, dan menyiapkan tabel untuk dashboard.
4. [Kode dashboard](../Dashboard_Streamlit) memuat backend Python dan antarmuka web untuk menelusuri ringkasan pembelian, produk dan prioritas.

Dari 2.747 pelanggan kerja, 2.112 memenuhi syarat model dan 2.153 mempunyai frekuensi pembelian lengkap dan positif. Pada kelompok terakhir, 1.312 pelanggan membeli sekali dan 841 membeli berulang. Aturan prioritas dasar menempatkan 48 pelanggan pada kelompok tindak lanjut awal (P1).

Notebook publik dapat dibaca langsung di GitHub. Eksekusi analisis dan dashboard membutuhkan data internal serta paket hasil olahan yang tidak didistribusikan. Keluaran sel dan pengenal faktur individual disisihkan dari salinan publik.
