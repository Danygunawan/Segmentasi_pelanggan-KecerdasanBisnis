"""Pembacaan paket beku hasil analisis terbaru (Tahap 07–10) dan fungsi perhitungan dashboard; tidak melakukan cleaning/modeling saat aplikasi dibuka."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
ID = 'id_pelanggan_kerja'
START = date(2006, 12, 8)
END = date(2026, 9, 10)
REFERENCE = date(2026, 9, 11)

# Palet khas desain referensi Zahir ONE
COLORS = {
    'C01': '#181B20',
    'C02': '#16649E',
    'C03': '#C8102E',
    'Tanpa cluster': '#64748B',
    'Parsial': '#64748B',
    'Tertunda': '#94A3B8',
}

PACKAGES = ['Personal', 'Small Business', 'Flexy Trade', 'Standard', 'Enterprise']
PACKAGES_10 = [
    'Flexy Trade', 'Small Business', 'Personal', 'Zahir POS', 'Standard / Standar',
    'Flexy GL', 'Zahir Online', 'Report Server', 'Enterprise', 'Flexy Money',
    'Payroll / Simply / Lainnya'
]
DISCOUNT_OPTIONS_ACC6 = ['Belum dipilih', '0%', '15%', '20%', '25%', '30%', '40%', '50%']
DISCOUNT_RATES_ACC6 = {'0%': 0, '15%': 15, '20%': 20, '25%': 25, '30%': 30, '40%': 40, '50%': 50}
ONLINE_BONUS_OPTIONS = ['Belum dipilih', '+3 bulan masa aktif', '+6 bulan masa aktif', 'Tanpa tambahan masa aktif (0 bulan)']
ONLINE_BONUS_MONTHS = {'+3 bulan masa aktif': 3, '+6 bulan masa aktif': 6, 'Tanpa tambahan masa aktif (0 bulan)': 0}

EXPECTED = {
    'total': 2747,
    'model': 2112,
    'nonmodel': 635,
    'parsial': 538,
    'tertunda': 97,
    'ranked_f_complete': 2153,
    'product_role_complete_10': 2112,
    'product_role_parsial_10': 532,
    'product_role_tertunda_10': 103,
    'clusters': {'C01': 934, 'C02': 805, 'C03': 373},
    'M_sen': 1594605465673,
    'orders_total': 7120,
    'orders_f_countable': 6206,
    'items_working_total': 19609,
    'items_root_total': 19596,
    'items_root_positive': 18264,
}

# Daftar tabel yang dikemas dengan allowlist kolom eksplisit
TABLES = {
    'customers_09': ('09_pelanggan_dashboard_terbatas.csv', '''id_pelanggan_kerja status_kesiapan masuk_model cluster nama_segmen_bisnis
        alasan_belum_siap status_R status_F status_M R_hari F_pembelian M_rupiah R_hari_teramati F_pembelian_teramati M_rupiah_teramati
        tanggal_pembelian_pertama_teramati tanggal_pembelian_terakhir_teramati status_tanggal_pertama status_tanggal_terakhir
        lama_teramati_hari status_lama_teramati AOV_rupiah status_AOV basis_M kategori_basis_pajak status_produk order_produk_diketahui
        tanggal_acuan kategori_R_deskriptif produk_teramati_json paket_disebut_teramati_json paket_biasa_teramati_json status_paket_09
        rancangan_tindak_lanjut alasan_berdasarkan_data kode_aturan_json informasi_belum_tersedia pertimbangan_riwayat_loyalitas
        pertimbangan_volume pertimbangan_bisnis_khusus_09 potensi_anak_perusahaan konteks_kebijakan_09 besaran_penawaran
        alasan_besaran_kosong skenario_label_berubah_json status_rekomendasi'''.split()),
    'customers_10': ('10_profil_internal_pelanggan.csv', '''id_pelanggan_kerja nama_tampilan_internal jumlah_variasi_nama_asli
        peringkat_F_kompetisi peringkat_F_padat jumlah_pelanggan_F_sama masuk_peringkat_F_lengkap
        F_pembelian F_pembelian_teramati tanggal_pembelian_terakhir_teramati
        R_hari R_hari_teramati M_rupiah M_rupiah_teramati lama_teramati_hari AOV_rupiah
        paket_pembelian_langsung_json paket_rujukan_pendukung_json paket_produk_teramati_json peran_item_teramati_json
        status_kelengkapan_peran_produk status_ketersediaan_paket_spesifik
        cluster nama_tampilan_cluster penjelasan_cluster
        status_kesiapan kode_kualitas_data_fitur penjelasan_kualitas_data_fitur status_kualitas_fitur alasan_belum_siap
        status_penggunaan_produk_saat_ini prioritas_tindak_lanjut alasan_prioritas usulan_tindakan_sales
        kewenangan_dan_aturan_diskon besaran_penawaran catatan_urutan_peringkat'''.split()),
    'rankings_10': ('10_peringkat_pelanggan_frekuensi_lengkap.csv', '''id_pelanggan_kerja jumlah_variasi_nama_asli
        peringkat_F_kompetisi peringkat_F_padat jumlah_pelanggan_F_sama masuk_peringkat_F_lengkap
        F_pembelian F_pembelian_teramati tanggal_pembelian_terakhir_teramati
        R_hari R_hari_teramati M_rupiah M_rupiah_teramati lama_teramati_hari AOV_rupiah
        paket_pembelian_langsung_json paket_rujukan_pendukung_json paket_produk_teramati_json peran_item_teramati_json
        status_kelengkapan_peran_produk status_ketersediaan_paket_spesifik
        cluster nama_tampilan_cluster penjelasan_cluster
        status_kesiapan kode_kualitas_data_fitur penjelasan_kualitas_data_fitur status_kualitas_fitur alasan_belum_siap
        status_penggunaan_produk_saat_ini prioritas_tindak_lanjut alasan_prioritas usulan_tindakan_sales
        kewenangan_dan_aturan_diskon besaran_penawaran catatan_urutan_peringkat'''.split()),
    'cluster_profiles_10': ('10_profil_kelompok_agglomerative.csv', '''cluster nama_tampilan_singkat penjelasan_komposisi_internal
        n_pelanggan persen_pelanggan_dari_2112 n_F_sama_1 n_F_sama_2 n_F_sama_3 n_F_4_ke_atas
        n_pembeli_berulang_F_min_2 persen_berulang_dalam_cluster F_q25 F_median F_q75
        R_hari_q25 R_hari_median R_hari_q75 R_tahun_median
        n_R_maks_365_hari n_R_366_sd_730_hari n_R_maks_730_hari persen_R_maks_730_hari n_R_lebih_730_hari persen_R_lebih_730_hari
        M_rupiah_q25 M_rupiah_median M_rupiah_q75 M_total_kelompok_rp persen_kontribusi_M_dari_peserta
        total_order_unik_kelompok total_baris_item_berbayar_kelompok lama_teramati_median_tahun'''.split()),
    'item_evidence_10': ('10_bukti_pemetaan_item_produk.csv', '''id_order_kerja id_pelanggan_kerja nomor_baris_item halaman_sumber
        halaman_ditautkan dipakai_rincian_induk F_dapat_dihitung item_positif_06 item_berbayar_valid_10
        jumlah unit harga_satuan diskon_item_persen subtotal_item
        jenis_item_09 aturan_09 paket_disebut_json status_pemetaan_paket
        peran_item aturan_cocok status_kepastian_peran status_paket_item
        paket_pembelian_langsung_json paket_rujukan_pendukung_json paket_asal_upgrade paket_tujuan_upgrade'''.split()),
    'product_completeness_10': ('10_status_kelengkapan_produk_pelanggan.csv', '''id_pelanggan_kerja F_pembelian F_pembelian_teramati
        order_produk_diketahui_06 status_produk_06 order_peran_produk_diketahui_10
        status_kelengkapan_peran_produk_10 status_ketersediaan_paket_spesifik_10
        paket_pembelian_langsung_json paket_rujukan_pendukung_json seluruh_paket_teramati_json
        peran_item_berbayar_teramati_json alasan_status_kelengkapan_peran_10'''.split()),
    'package_summary_10': ('10_ringkasan_kategori_paket_berulang.csv', '''kategori_paket n_order_valid_terkait_paket
        n_order_pembelian_langsung_paket n_pelanggan_teramati_total n_pelanggan_pembelian_langsung
        n_pelanggan_hanya_rujukan_upgrade_layanan n_pelanggan_F_lengkap
        berulang_keseluruhan_F_lengkap_n persen_berulang_keseluruhan_dari_F_lengkap
        berulang_keseluruhan_teramati_n persen_berulang_keseluruhan_dari_teramati
        berulang_membeli_paket_ini_n persen_berulang_membeli_paket_ini berulang_pembelian_langsung_paket_ini_n'''.split()),
    'role_summary_10': ('10_ringkasan_peran_item_berulang.csv', '''peran_item baris_detail_induk_total
        baris_terpetakan_eksplisit baris_normalisasi_ejaan_ocr baris_berbayar_valid
        n_order_berbayar_valid n_pelanggan_berbayar_teramati n_pelanggan_F_lengkap
        berulang_keseluruhan_F_lengkap_n persen_berulang_keseluruhan_F_lengkap
        berulang_peran_ini_n persen_berulang_peran_ini'''.split()),
    'priority_summary_10': ('10_ringkasan_prioritas_tindak_lanjut.csv', '''prioritas_tindak_lanjut alasan_prioritas
        usulan_tindakan_sales n_pelanggan n_peserta_model_K1 n_F_R_lengkap_M_parsial_K2
        n_F_parsial_R_lengkap_K3 n_F_R_parsial_K4 n_tertunda_nonbayar_K5
        F_teramati_median M_teramati_median_rp n_nonmodel persen_dari_2747'''.split()),
    'priority_thresholds_10': ('10_dasar_batas_angka_prioritas.csv', '''batas_angka digunakan_pada_tier
        nilai_aktual_acuan dasar_empiris_dan_alasan status_penetapan'''.split()),
    'offer_params_10': ('10_parameter_pertimbangan_penawaran.csv', '''parameter definisi sumber alasan
        kondisi_penggunaan keterbatasan'''.split()),
    'discount_policy_10': ('10_kerangka_kebijakan_diskon_ditinjau.csv', '''lini_produk opsi_historis_cabang
        kewenangan aturan_penggunaan_usulan prinsip_pengendalian status_penetapan'''.split()),
    'mapping_quality_10': ('10_perbandingan_kualitas_pemetaan_produk.csv', '''metrik_kualitas_pemetaan
        tahap_06_09_lama perbaikan_notebook_utama penjelasan_perubahan'''.split()),
    'linkage_experiment_10': ('10_eksperimen_perbandingan_linkage.csv', '''linkage jarak k silhouette
        davies_bouldin calinski_harabasz distribusi_ukuran_cluster anggota_terkecil
        proporsi_terkecil_persen ARI_vs_ward_k3 penilaian_metodologis'''.split()),
    'cleaning_summary_10': ('10_ringkasan_cleaning_dan_identitas.csv', '''tahap record_faktur_atau_order
        baris_detail nominal_tercetak_rp perubahan_dan_alasan bagian'''.split()),
    'feature_readiness_10': ('10_ringkasan_kesiapan_fitur.csv', '''dimensi_kesiapan jumlah_pelanggan
        persen_dari_2747 keterangan_metodologis'''.split()),
    'findings_10': ('10_temuan_pembelian_data.csv', '''kode_temuan aspek temuan_faktual implikasi_bisnis'''.split()),
    'orders': ('09_order_dashboard_terbatas.csv', '''id_order_kerja id_pelanggan_kerja tanggal_order nominal_akhir_tercetak
        nilai_M_dapat_dihitung F_dapat_dihitung M_dapat_dihitung produk_dapat_dihitung nonberbayar_terjelaskan_data basis_pajak
        basis_komisi keluarga_produk paket_disebut_teramati_json paket_biasa_teramati_json jenis_item_teramati_json
        status_paket_09 item_trial_terkonfirmasi_n'''.split()),
    'profiles': ('09_profil_interpretasi_bisnis.csv', '''cluster nama_segmen_bisnis n_pelanggan persen_pelanggan F_pembelian_median
        R_hari_median M_rupiah_median M_total_rupiah persen_M_total_peserta penyebut_persen_jumlah_pelanggan
        penyebut_kontribusi_M_rupiah status'''.split()),
    'detail_profiles': ('08_profil_bisnis_segmen.csv', '''cluster n_pelanggan pelanggan_satu_n persen_satu pelanggan_berulang_n
        persen_berulang penyebut_satu_berulang lama_teramati_median_hari lama_teramati_median_tahun AOV_n_tersedia AOV_median_rupiah
        AOV_q25_rupiah AOV_q75_rupiah R_hari_q25 R_hari_median R_hari_q75 F_pembelian_q25 F_pembelian_median F_pembelian_q75
        M_rupiah_q25 M_rupiah_median M_rupiah_q75'''.split()),
    'packages': ('09_profil_paket_teramati.csv', '''kelompok paket pelanggan_paket_disebut_n pelanggan_item_paket_biasa_n
        order_paket_disebut_n order_item_paket_biasa_n penyebut_pelanggan_kelompok penyebut_pelanggan_ada_paket_eksplisit
        persen_dari_pelanggan_ada_paket_eksplisit catatan'''.split()),
    'coverage': ('09_cakupan_pemetaan_produk.csv', '''kelompok n_pelanggan_kelompok n_pelanggan_ada_paket_eksplisit
        n_pelanggan_belum_ada_paket_eksplisit persen_pelanggan_ada_paket_eksplisit n_order_kandidat n_order_layak_produk06
        n_order_ada_paket_eksplisit persen_order_terpetakan_dari_layak06'''.split()),
    'recency': ('08_konteks_keterbaruan.csv', '''kelompok kategori_R n penyebut_kelompok persen_dalam_kelompok tanggal_acuan sifat_batas'''.split()),
    'rules': ('08_aturan_tindak_lanjut.csv', '''kode_aturan kondisi tindak_lanjut dasar n_pelanggan_memenuhi
        penyebut_seluruh_pelanggan jenis bukan_kelayakan_otomatis'''.split()),
    'policy': ('09_kebijakan_penawaran_terbaru.csv', 'topik catatan08 konteks09 status'.split()),
    'evaluation': ('07_evaluasi_agglomerative.csv', '''transformasi k silhouette davies_bouldin calinski_harabasz jumlah_pelanggan
        anggota_min proporsi_min anggota_max kandidat_kestabilan dipilih_sementara subsample_ARI_median subsample_ARI_min
        subsample_ARI_max subsample_pengulangan'''.split()),
    'stability': ('07_kestabilan_subsampling.csv', 'k pengulangan seed fraksi n_subsampel ARI_vs_baseline_ID_sama'.split()),
    'sensitivity': ('07_sensitivitas.csv', '''skenario k n ARI_vs_baseline persen_label_sama_setelah_selaras batas_cap_rp pelanggan_dicap
        silhouette davies_bouldin calinski_harabasz'''.split()),
    'bi_behavior': ('paket_bi_01_ringkasan_perilaku.csv', '''kelompok_perilaku jumlah_pelanggan persen_dari_penyebut penyebut_acuan
        n_peserta_model_K1 n_M_parsial_K2 F_median R_hari_median n_R_maks_365_hari n_R_366_730_hari n_R_lebih_730_hari
        n_M_lengkap M_lengkap_median_rp M_lengkap_total_rp M_teramati_median_rp catatan_penanganan_M'''.split()),
    'bi_substatus': ('paket_bi_01b_substatus_kualitas.csv', '''kode_kualitas substatus_kualitas status_kesiapan status_F status_M
        jumlah_pelanggan persen_dari_2747 penjelasan_substatus_kualitas'''.split()),
    'bi_products': ('paket_bi_02_produk_berulang_dan_peran.csv', '''kategori_paket n_order_valid_terkait_paket n_order_pembelian_langsung_paket
        n_pelanggan_teramati_total n_pelanggan_pembelian_langsung n_pelanggan_hanya_rujukan_upgrade_layanan n_pelanggan_F_lengkap
        berulang_keseluruhan_F_lengkap_n persen_berulang_keseluruhan_dari_F_lengkap berulang_keseluruhan_teramati_n
        persen_berulang_keseluruhan_dari_teramati berulang_membeli_paket_ini_n persen_berulang_membeli_paket_ini
        berulang_pembelian_langsung_paket_ini_n persen_beli_langsung_dari_teramati
        persen_hanya_rujukan_dari_teramati selisih_berulang_umum_vs_paket_sama_n catatan_penyebut_dan_batas'''.split()),
    'bi_roles': ('paket_bi_02b_peran_item_efektif.csv', '''peran_item baris_detail_induk_total baris_terpetakan_eksplisit
        baris_normalisasi_ejaan_ocr baris_berbayar_valid n_order_berbayar_valid n_pelanggan_berbayar_teramati
        n_pelanggan_F_lengkap berulang_keseluruhan_F_lengkap_n persen_berulang_keseluruhan_F_lengkap
        berulang_peran_ini_n persen_berulang_peran_ini'''.split()),
    'bi_followup_anon': ('paket_bi_03_daftar_tindak_lanjut_sales_anonim.csv', '''id_pelanggan_kerja kode_prioritas prioritas_tindak_lanjut
        alasan_prioritas kode_cluster nama_tampilan_cluster kode_kualitas substatus_kualitas F_pembelian F_pembelian_teramati
        status_F F_tampilan_dan_status R_hari R_hari_teramati tanggal_pembelian_terakhir_teramati status_R R_tampilan_dan_status
        M_rupiah_sen M_rupiah_teramati_sen status_M M_tampilan_dan_status paket_pembelian_langsung paket_rujukan_pendukung
        peran_item_teramati status_kelengkapan_peran_produk status_ketersediaan_paket_spesifik usulan_tindakan_sales
        informasi_perlu_dikonfirmasi status_penggunaan_produk_saat_ini potensi_anak_perusahaan besaran_penawaran'''.split()),
    'bi_followup_internal': ('paket_bi_03b_daftar_tindak_lanjut_sales_internal_terbatas.csv', '''id_pelanggan_kerja nama_tampilan_internal
        kode_prioritas prioritas_tindak_lanjut alasan_prioritas kode_cluster nama_tampilan_cluster kode_kualitas substatus_kualitas
        F_pembelian F_pembelian_teramati status_F F_tampilan_dan_status R_hari R_hari_teramati tanggal_pembelian_terakhir_teramati
        status_R R_tampilan_dan_status M_rupiah_sen M_rupiah_teramati_sen status_M M_tampilan_dan_status paket_pembelian_langsung
        paket_rujukan_pendukung peran_item_teramati status_kelengkapan_peran_produk status_ketersediaan_paket_spesifik
        usulan_tindakan_sales informasi_perlu_dikonfirmasi status_penggunaan_produk_saat_ini potensi_anak_perusahaan besaran_penawaran'''.split()),
    'bi_sensitivity': ('paket_bi_04_sensitivitas_dan_perpindahan_prioritas.csv', '''kode_skenario jenis_skenario deskripsi_perubahan_parameter
        F_utama R_maks_hari M_tunggal_min M_obs_parsial_min P1 P2 P3 P4 P5 P6
        n_pelanggan_berpindah_dari_baseline persen_berpindah_dari_2747 rincian_arah_perpindahan'''.split()),
    'bi_transitions': ('paket_bi_04b_matriks_perpindahan_prioritas.csv', '''kode_skenario jenis_skenario dari_prioritas_baseline
        ke_prioritas_skenario jumlah_pelanggan_berpindah persen_dari_2747 penjelasan_penyebab'''.split()),
    'bi_findings': ('paket_bi_05_kesimpulan_bisnis_5_temuan.csv', '''no_temuan judul_temuan angka_dan_cakupan
        tindakan_yang_dapat_dipertimbangkan_sales'''.split()),
}

NUMERIC = {
    'customers_09': 'R_hari F_pembelian M_rupiah R_hari_teramati F_pembelian_teramati M_rupiah_teramati lama_teramati_hari AOV_rupiah order_produk_diketahui',
    'customers_10': 'jumlah_variasi_nama_asli peringkat_F_kompetisi peringkat_F_padat jumlah_pelanggan_F_sama F_pembelian F_pembelian_teramati R_hari R_hari_teramati M_rupiah M_rupiah_teramati lama_teramati_hari AOV_rupiah',
    'rankings_10': 'jumlah_variasi_nama_asli peringkat_F_kompetisi peringkat_F_padat jumlah_pelanggan_F_sama F_pembelian F_pembelian_teramati R_hari R_hari_teramati M_rupiah M_rupiah_teramati lama_teramati_hari AOV_rupiah',
    'cluster_profiles_10': 'n_pelanggan persen_pelanggan_dari_2112 n_F_sama_1 n_F_sama_2 n_F_sama_3 n_F_4_ke_atas n_pembeli_berulang_F_min_2 persen_berulang_dalam_cluster F_q25 F_median F_q75 R_hari_q25 R_hari_median R_hari_q75 R_tahun_median n_R_maks_365_hari n_R_366_sd_730_hari n_R_maks_730_hari persen_R_maks_730_hari n_R_lebih_730_hari persen_R_lebih_730_hari M_rupiah_q25 M_rupiah_median M_rupiah_q75 M_total_kelompok_rp persen_kontribusi_M_dari_peserta total_order_unik_kelompok total_baris_item_berbayar_kelompok lama_teramati_median_tahun',
    'item_evidence_10': 'nomor_baris_item halaman_sumber jumlah harga_satuan diskon_item_persen subtotal_item',
    'product_completeness_10': 'F_pembelian F_pembelian_teramati order_produk_diketahui_06 order_peran_produk_diketahui_10',
    'package_summary_10': 'n_order_valid_terkait_paket n_order_pembelian_langsung_paket n_pelanggan_teramati_total n_pelanggan_pembelian_langsung n_pelanggan_hanya_rujukan_upgrade_layanan n_pelanggan_F_lengkap berulang_keseluruhan_F_lengkap_n persen_berulang_keseluruhan_dari_F_lengkap berulang_keseluruhan_teramati_n persen_berulang_keseluruhan_dari_teramati berulang_membeli_paket_ini_n persen_berulang_membeli_paket_ini berulang_pembelian_langsung_paket_ini_n',
    'role_summary_10': 'baris_detail_induk_total baris_terpetakan_eksplisit baris_normalisasi_ejaan_ocr baris_berbayar_valid n_order_berbayar_valid n_pelanggan_berbayar_teramati n_pelanggan_F_lengkap berulang_keseluruhan_F_lengkap_n persen_berulang_keseluruhan_F_lengkap berulang_peran_ini_n persen_berulang_peran_ini',
    'priority_summary_10': 'n_pelanggan n_peserta_model_K1 n_F_R_lengkap_M_parsial_K2 n_F_parsial_R_lengkap_K3 n_F_R_parsial_K4 n_tertunda_nonbayar_K5 F_teramati_median M_teramati_median_rp n_nonmodel persen_dari_2747',
    'priority_thresholds_10': '',
    'offer_params_10': '',
    'discount_policy_10': '',
    'mapping_quality_10': '',
    'linkage_experiment_10': 'k silhouette davies_bouldin calinski_harabasz anggota_terkecil proporsi_terkecil_persen ARI_vs_ward_k3',
    'cleaning_summary_10': 'record_faktur_atau_order baris_detail',
    'feature_readiness_10': 'jumlah_pelanggan persen_dari_2747',
    'findings_10': '',
    'orders': 'nominal_akhir_tercetak nilai_M_dapat_dihitung item_trial_terkonfirmasi_n',
    'profiles': 'n_pelanggan persen_pelanggan F_pembelian_median R_hari_median M_rupiah_median M_total_rupiah persen_M_total_peserta penyebut_persen_jumlah_pelanggan penyebut_kontribusi_M_rupiah',
    'detail_profiles': '',
    'packages': '',
    'coverage': '',
    'recency': 'n penyebut_kelompok persen_dalam_kelompok',
    'rules': 'n_pelanggan_memenuhi penyebut_seluruh_pelanggan',
    'evaluation': 'k silhouette davies_bouldin calinski_harabasz jumlah_pelanggan anggota_min proporsi_min anggota_max subsample_ARI_median subsample_ARI_min subsample_ARI_max subsample_pengulangan',
    'stability': 'k pengulangan seed fraksi n_subsampel ARI_vs_baseline_ID_sama',
    'sensitivity': 'k n ARI_vs_baseline persen_label_sama_setelah_selaras batas_cap_rp pelanggan_dicap silhouette davies_bouldin calinski_harabasz',
    'policy': '',
    'bi_behavior': 'jumlah_pelanggan persen_dari_penyebut penyebut_acuan n_peserta_model_K1 n_M_parsial_K2 F_median R_hari_median n_R_maks_365_hari n_R_366_730_hari n_R_lebih_730_hari n_M_lengkap',
    'bi_substatus': 'jumlah_pelanggan persen_dari_2747',
    'bi_products': 'n_order_valid_terkait_paket n_order_pembelian_langsung_paket n_pelanggan_teramati_total n_pelanggan_pembelian_langsung n_pelanggan_hanya_rujukan_upgrade_layanan n_pelanggan_F_lengkap berulang_keseluruhan_F_lengkap_n persen_berulang_keseluruhan_dari_F_lengkap berulang_keseluruhan_teramati_n persen_berulang_keseluruhan_dari_teramati berulang_membeli_paket_ini_n persen_berulang_membeli_paket_ini berulang_pembelian_langsung_paket_ini_n persen_beli_langsung_dari_teramati persen_hanya_rujukan_dari_teramati selisih_berulang_umum_vs_paket_sama_n',
    'bi_roles': 'baris_detail_induk_total baris_terpetakan_eksplisit baris_normalisasi_ejaan_ocr baris_berbayar_valid n_order_berbayar_valid n_pelanggan_berbayar_teramati n_pelanggan_F_lengkap berulang_keseluruhan_F_lengkap_n persen_berulang_keseluruhan_F_lengkap berulang_peran_ini_n persen_berulang_peran_ini',
    'bi_followup_anon': 'F_pembelian F_pembelian_teramati R_hari R_hari_teramati M_rupiah_sen M_rupiah_teramati_sen',
    'bi_followup_internal': 'F_pembelian F_pembelian_teramati R_hari R_hari_teramati M_rupiah_sen M_rupiah_teramati_sen',
    'bi_sensitivity': 'P1 P2 P3 P4 P5 P6 n_pelanggan_berpindah_dari_baseline persen_berpindah_dari_2747',
    'bi_transitions': 'jumlah_pelanggan_berpindah persen_dari_2747',
    'bi_findings': 'no_temuan',
}
for key, skip in [('detail_profiles', {'cluster'}), ('packages', {'kelompok', 'paket', 'catatan'}), ('coverage', {'kelompok'})]:
    NUMERIC[key] = ' '.join(c for c in TABLES[key][1] if c not in skip)

BOOLS = {
    'customers_09': ['masuk_model'],
    'customers_10': ['masuk_peringkat_F_lengkap'],
    'rankings_10': ['masuk_peringkat_F_lengkap'],
    'item_evidence_10': ['halaman_ditautkan', 'dipakai_rincian_induk', 'F_dapat_dihitung', 'item_positif_06', 'item_berbayar_valid_10'],
    'orders': ['F_dapat_dihitung', 'M_dapat_dihitung', 'produk_dapat_dihitung', 'nonberbayar_terjelaskan_data'],
    'rules': ['bukan_kelayakan_otomatis'],
    'evaluation': ['kandidat_kestabilan', 'dipilih_sementara'],
}
DATES = {
    'customers_09': ['tanggal_acuan', 'tanggal_pembelian_pertama_teramati', 'tanggal_pembelian_terakhir_teramati'],
    'customers_10': ['tanggal_pembelian_terakhir_teramati'],
    'rankings_10': ['tanggal_pembelian_terakhir_teramati'],
    'orders': ['tanggal_order'],
    'recency': ['tanggal_acuan'],
}


class PackageError(ValueError):
    """Kesalahan paket ditampilkan tanpa isi data sensitif."""


def sha256(path: Path) -> str:
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def integer(value) -> str:
    if value is None or pd.isna(value):
        return 'Belum tersedia'
    return f'{float(value):,.0f}'.replace(',', '.')


def decimal_id(value, digits=1) -> str:
    if value is None or pd.isna(value):
        return 'Belum tersedia'
    return f'{float(value):,.{digits}f}'.replace(',', '_').replace('.', ',').replace('_', '.')


def cents(value):
    if value is None or str(value).strip() == '' or pd.isna(value):
        return None
    number = Decimal(str(value))
    if not number.is_finite() or number != number.quantize(Decimal('.01')):
        raise PackageError('Nominal paket bukan angka finite dengan presisi rupiah/sen yang didukung.')
    return int(number * 100)


def money_cents(value, digits=2) -> str:
    if value is None or pd.isna(value):
        return 'Belum tersedia'
    amount = (Decimal(int(value)) / 100).quantize(Decimal('1') if digits == 0 else Decimal('.01'), rounding=ROUND_HALF_UP)
    return 'Rp' + f'{amount:,.{digits}f}'.replace(',', '_').replace('.', ',').replace('_', '.')


def money(value, digits=0) -> str:
    if value is None or pd.isna(value):
        return 'Belum tersedia'
    return money_cents(int((Decimal(str(value)) * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP)), digits)


MONTHS = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember']


def date_id(value) -> str:
    if value is None or pd.isna(value):
        return 'Belum tersedia'
    value = pd.Timestamp(value)
    return f'{value.day} {MONTHS[value.month - 1]} {value.year}'


def array(value):
    if not str(value).strip():
        return []
    parsed = json.loads(value)
    if not isinstance(parsed, list) or not all(isinstance(v, str) for v in parsed):
        raise PackageError('Konteks daftar pada paket tidak valid.')
    return parsed


def verify_release(base: Path = BASE) -> dict:
    try:
        manifest = json.loads((base / 'release_manifest.json').read_text(encoding='utf-8'))
        if manifest.get('format_version') != 1:
            raise PackageError('Versi manifest paket tidak didukung.')
        for item in manifest['bundle_files']:
            relative = Path(item['path'])
            if relative.is_absolute() or '..' in relative.parts:
                raise PackageError('Path dalam manifest paket tidak valid.')
            target = base / relative
            if not target.is_file():
                raise PackageError(f'Berkas paket belum tersedia: {relative.as_posix()}.')
            if sha256(target) != item['sha256']:
                raise PackageError(f'Versi berkas paket tidak cocok: {relative.as_posix()}.')
        required = {'data/' + v[0] for v in TABLES.values()} | {
            'data/07_konfigurasi_model.json',
            'data/09_manifest_validasi.json',
            'data/10_manifest_notebook_utama.json',
            'data/bi_manifest_paket_dashboard.json',
        }
        if not required.issubset({v['path'] for v in manifest['bundle_files']}):
            raise PackageError('Manifest belum memuat seluruh tabel wajib.')
        return manifest
    except (OSError, KeyError, json.JSONDecodeError) as exc:
        raise PackageError('Manifest paket hilang atau tidak valid. Pulihkan paket rilis yang lengkap.') from exc


@dataclass
class Bundle:
    tables: dict
    config: dict
    provenance: dict
    manifest_10: dict
    release: dict
    manifest_bi: dict = None

    def __getitem__(self, key):
        return self.tables[key]


def _enrich_customers_and_orders(tables: dict):
    """Gabungkan tabel pelanggan 09, profil internal 10, dan status kelengkapan produk 10 secara 1-ke-1,
    serta agregasikan bukti pemetaan item 10 ke tingkat order tanpa menggandakan baris order."""
    c09 = tables['customers_09'].copy()
    c10 = tables['customers_10'].copy()
    p10 = tables['product_completeness_10'].copy()

    if len(c09) != len(c10) or not c09[ID].is_unique or not c10[ID].is_unique:
        raise PackageError('Kunci id_pelanggan_kerja pada tabel pelanggan 09/10 tidak unik atau berbeda ukuran.')

    extra_cols_10 = [
        ID, 'nama_tampilan_internal', 'jumlah_variasi_nama_asli',
        'peringkat_F_kompetisi', 'peringkat_F_padat', 'jumlah_pelanggan_F_sama', 'masuk_peringkat_F_lengkap',
        'paket_pembelian_langsung_json', 'paket_rujukan_pendukung_json',
        'paket_produk_teramati_json', 'peran_item_teramati_json',
        'status_kelengkapan_peran_produk', 'status_ketersediaan_paket_spesifik',
        'nama_tampilan_cluster', 'penjelasan_cluster',
        'kode_kualitas_data_fitur', 'penjelasan_kualitas_data_fitur', 'status_kualitas_fitur',
        'status_penggunaan_produk_saat_ini', 'prioritas_tindak_lanjut', 'alasan_prioritas',
        'usulan_tindakan_sales', 'kewenangan_dan_aturan_diskon', 'catatan_urutan_peringkat',
    ]
    prod_cols_10 = [
        ID, 'order_peran_produk_diketahui_10', 'alasan_status_kelengkapan_peran_10'
    ]
    merged_c = c09.merge(c10[extra_cols_10], on=ID, how='inner', validate='one_to_one')
    merged_c = merged_c.merge(p10[prod_cols_10], on=ID, how='inner', validate='one_to_one')
    tables['customers'] = merged_c

    # Agregasikan bukti item 10 (hanya baris detail induk) ke tingkat id_order_kerja tanpa menduplikasi baris order
    items_root = tables['item_evidence_10']
    items_root = items_root[items_root['dipakai_rincian_induk']].copy()

    pkg_direct_order = {}
    pkg_ref_order = {}
    pkg_all_order = {}
    role_order = {}
    upg_order = {}
    n_items_order = items_root.groupby('id_order_kerja').size().to_dict()

    paid_items = items_root[items_root['item_positif_06'] & ~items_root['peran_item'].isin(['bonus_uji_coba_terkonfirmasi', 'penanda_gratis_uji_coba_tertulis'])]
    for oid, grp in paid_items.groupby('id_order_kerja', sort=False):
        d_set = sorted(set().union(*(set(x) for x in grp['paket_pembelian_langsung_json'])))
        r_set = sorted(set().union(*(set(x) for x in grp['paket_rujukan_pendukung_json'])))
        pkg_direct_order[oid] = d_set
        pkg_ref_order[oid] = r_set
        pkg_all_order[oid] = sorted(set(d_set) | set(r_set))
        role_order[oid] = sorted(set(grp['peran_item']) - {'ambigu_belum_terpetakan'})

    upg_rows = items_root[items_root['peran_item'].eq('upgrade_tertulis')]
    for oid, grp in upg_rows.groupby('id_order_kerja', sort=False):
        notes = []
        for _, r in grp.iterrows():
            a, t, st_u = r['paket_asal_upgrade'], r['paket_tujuan_upgrade'], r['status_paket_item']
            if st_u == 'upgrade_antar_paket_asal_dan_tujuan_terbaca':
                notes.append(f'Upgrade {a} → {t}')
            elif st_u == 'upgrade_versi_pada_paket_sama':
                notes.append(f'Upgrade versi {a}')
            elif st_u == 'upgrade_paket_tujuan_terpotong_hanya_asal_terbaca':
                notes.append(f'Upgrade dari {a} (tujuan terpotong)')
            else:
                notes.append('Upgrade tertulis')
        upg_order[oid] = '; '.join(sorted(set(notes)))

    orders_df = tables['orders'].copy()
    orders_df['paket_langsung_10_json'] = pd.Series([pkg_direct_order.get(oid, []) for oid in orders_df['id_order_kerja']], index=orders_df.index, dtype=object)
    orders_df['paket_rujukan_10_json'] = pd.Series([pkg_ref_order.get(oid, []) for oid in orders_df['id_order_kerja']], index=orders_df.index, dtype=object)
    orders_df['paket_teramati_10_json'] = pd.Series([pkg_all_order.get(oid, []) for oid in orders_df['id_order_kerja']], index=orders_df.index, dtype=object)
    orders_df['peran_item_10_json'] = pd.Series([role_order.get(oid, []) for oid in orders_df['id_order_kerja']], index=orders_df.index, dtype=object)
    orders_df['ringkasan_upgrade_10'] = pd.Series([upg_order.get(oid, '') for oid in orders_df['id_order_kerja']], index=orders_df.index, dtype='string')
    orders_df['jumlah_baris_item_induk'] = pd.Series([int(n_items_order.get(oid, 0)) for oid in orders_df['id_order_kerja']], index=orders_df.index, dtype=int)
    tables['orders'] = orders_df


def load_bundle(base: Path = BASE, verify=True) -> Bundle:
    base = Path(base)
    release = verify_release(base) if verify else {}
    tables = {}
    try:
        for key, (name, columns) in TABLES.items():
            frame = pd.read_csv(base / 'data' / name, dtype='string', keep_default_na=False, encoding='utf-8-sig')
            if list(frame.columns) != columns:
                raise PackageError(f'Skema kolom tidak cocok: {name}.')
            if key in ('customers_09', 'customers_10', 'rankings_10'):
                for column in ['M_rupiah', 'M_rupiah_teramati']:
                    frame[column + '_sen'] = pd.array([cents(v) for v in frame[column]], dtype='Int64')
            if key == 'orders':
                frame['nilai_M_sen'] = pd.array([cents(v) for v in frame['nilai_M_dapat_dihitung']], dtype='Int64')
                frame['nominal_tercetak_sen'] = pd.array([cents(v) for v in frame['nominal_akhir_tercetak']], dtype='Int64')
            for column in NUMERIC[key].split():
                vals = pd.to_numeric(frame[column].replace('', pd.NA), errors='raise').astype(float)
                if not np.isfinite(vals.dropna()).all():
                    raise PackageError(f'Nilai numerik non-finite pada {name}.')
                frame[column] = vals
            for column in BOOLS.get(key, []):
                if not set(frame[column]).issubset({'True', 'False'}):
                    raise PackageError(f'Penanda boolean tidak valid pada {name}.')
                frame[column] = frame[column].eq('True').astype(bool)
            for column in DATES.get(key, []):
                frame[column] = pd.to_datetime(frame[column].replace('', pd.NA), format='%Y-%m-%d', errors='raise')
            for column in frame:
                if column.endswith('_json'):
                    frame[column] = pd.Series([array(v) for v in frame[column]], index=frame.index, dtype=object)
            tables[key] = frame
        _enrich_customers_and_orders(tables)
        config = json.loads((base / 'data/07_konfigurasi_model.json').read_text(encoding='utf-8'))
        provenance = json.loads((base / 'data/09_manifest_validasi.json').read_text(encoding='utf-8'))
        manifest_10 = json.loads((base / 'data/10_manifest_notebook_utama.json').read_text(encoding='utf-8'))
        manifest_bi = json.loads((base / 'data/bi_manifest_paket_dashboard.json').read_text(encoding='utf-8'))
    except (OSError, ValueError, KeyError, TypeError, InvalidOperation) as exc:
        if isinstance(exc, PackageError):
            raise
        raise PackageError('Isi paket tidak dapat dibaca sesuai skema. Periksa laporan validasi rilis.') from exc
    bundle = Bundle(tables, config, provenance, manifest_10, release, manifest_bi)
    validate_bundle(bundle)
    return bundle


def validate_bundle(bundle: Bundle):
    c, o, p = bundle['customers'], bundle['orders'], bundle['profiles']
    rk, cp10, ie10, pc10 = bundle['rankings_10'], bundle['cluster_profiles_10'], bundle['item_evidence_10'], bundle['product_completeness_10']

    def check(condition, message):
        if not condition:
            raise PackageError(message)

    check(len(c) == EXPECTED['total'] and c[ID].is_unique and c[ID].ne('').all(), 'Jumlah/ID pelanggan berbeda dari acuan 2.747.')
    check(c.masuk_model.sum() == EXPECTED['model'], 'Peserta model berbeda dari acuan 2.112.')
    check((~c.masuk_model).sum() == EXPECTED['nonmodel'], 'Jumlah pelanggan tanpa cluster berbeda dari acuan 635.')
    check(c.loc[c.masuk_model, 'cluster'].value_counts().to_dict() == EXPECTED['clusters'], 'Anggota cluster berbeda dari C01=934, C02=805, C03=373.')
    check(c.loc[~c.masuk_model, 'cluster'].eq('').all(), 'Pelanggan nonmodel memiliki label cluster yang tidak sesuai.')
    for status in ['parsial', 'tertunda']:
        check(c.status_kesiapan.eq(status).sum() == EXPECTED[status], f'Status kesiapan {status} berbeda dari acuan.')
    check(len(rk) == EXPECTED['ranked_f_complete'] and int(c.masuk_peringkat_F_lengkap.sum()) == EXPECTED['ranked_f_complete'],
          'Jumlah pelanggan dalam peringkat frekuensi lengkap berbeda dari 2.153.')
    check(int((pc10.status_kelengkapan_peran_produk_10 == 'lengkap_peran_produk_arsip').sum()) == EXPECTED['product_role_complete_10'],
          'Jumlah pelanggan dengan peran produk lengkap berbeda dari 2.112.')
    check(int((pc10.status_kelengkapan_peran_produk_10 == 'parsial').sum()) == EXPECTED['product_role_parsial_10'],
          'Jumlah pelanggan dengan peran produk parsial berbeda dari 532.')
    check(int((pc10.status_kelengkapan_peran_produk_10 == 'tertunda').sum()) == EXPECTED['product_role_tertunda_10'],
          'Jumlah pelanggan dengan peran produk tertunda berbeda dari 103.')
    # Pastikan 2.112 peserta model dan 2.112 pelanggan peran produk lengkap adalah dua himpunan yang berbeda (irisan = 2.071)
    overlap_model_prod = int((c.masuk_model & c.status_kelengkapan_peran_produk.eq('lengkap_peran_produk_arsip')).sum())
    check(overlap_model_prod == 2071, 'Hubungan himpunan peserta model vs kelengkapan peran produk tidak sesuai bukti analisis.')
    check(len(ie10) == EXPECTED['items_working_total'] and int(ie10.dipakai_rincian_induk.sum()) == EXPECTED['items_root_total'],
          'Jumlah baris bukti pemetaan item tidak cocok dengan 19.609 / 19.596.')
    check(len(o) == EXPECTED['orders_total'] and o.id_order_kerja.is_unique and set(o[ID]) == set(c[ID]),
          'Relasi pelanggan/order pada paket tidak valid.')
    check(o.tanggal_order.min().date() == START and o.tanggal_order.max().date() == END, 'Rentang tanggal order berbeda.')
    check(c.tanggal_acuan.eq(pd.Timestamp(REFERENCE)).all(), 'Tanggal acuan R berbeda.')
    main = c[c.masuk_model]
    check(main[['R_hari', 'F_pembelian', 'M_rupiah']].notna().all().all(), 'RFM peserta tidak lengkap.')
    check(main.F_pembelian.gt(0).all() and main.F_pembelian.mod(1).eq(0).all() and main.M_rupiah.gt(0).all(), 'F/M peserta tidak sesuai.')
    check(int(main.M_rupiah_sen.sum()) == EXPECTED['M_sen'], 'Nominal peserta tidak cocok dengan Rp15.946.054.656,73.')
    eligible = o[o[ID].isin(main[ID]) & o.M_dapat_dihitung]
    check(eligible.nilai_M_sen.notna().all() and int(eligible.nilai_M_sen.sum()) == EXPECTED['M_sen'], 'Nominal order tidak dapat direkonsiliasi.')
    check(not (o.nonberbayar_terjelaskan_data & (o.F_dapat_dihitung | o.M_dapat_dihitung)).any(), 'Penanda order nonberbayar bertentangan.')
    frequency = o[o.F_dapat_dihitung].groupby(ID).size()
    check(np.array_equal(main[ID].map(frequency), main.F_pembelian), 'F peserta tidak cocok dengan order layak.')
    for code, g in main.groupby('cluster'):
        r = p.set_index('cluster').loc[code]
        r10 = cp10.set_index('cluster').loc[code]
        check(int(r.n_pelanggan) == len(g) == int(r10.n_pelanggan), 'Jumlah anggota profil cluster tidak cocok.')
        check(r.F_pembelian_median == g.F_pembelian.median() == r10.F_median, 'Median F profil cluster tidak cocok.')
        check(abs(r.M_total_rupiah - g.M_rupiah.sum()) < .01 and abs(r10.M_total_kelompok_rp - g.M_rupiah.sum()) < .01,
              'Total M profil cluster tidak cocok.')
    check(bundle.config['baseline']['k_selected_provisional'] == 3 and bundle.config['baseline']['linkage'] == 'Ward', 'Konfigurasi model berbeda.')
    check(bundle.config['baseline']['metric'] == 'Euclidean' and bundle.config['baseline']['transforms'] == ['identity', 'log1p', 'log1p'], 'Transformasi model berbeda.')
    check(c.potensi_anak_perusahaan.eq('belum diketahui').all(), 'Konteks potensi anak perusahaan berbeda.')
    # Validasi paket kontrak data Kecerdasan Bisnis (BI)
    bfa, bfi = bundle['bi_followup_anon'], bundle['bi_followup_internal']
    bsub, bprod, brole, bfind = bundle['bi_substatus'], bundle['bi_products'], bundle['bi_roles'], bundle['bi_findings']
    check(len(bfa) == EXPECTED['total'] and len(bfi) == EXPECTED['total'], 'Ukuran daftar tindak lanjut BI berbeda dari 2.747.')
    check(int(bsub['jumlah_pelanggan'].sum()) == EXPECTED['total'], 'Total substatus kualitas BI berbeda dari 2.747.')
    k5a_n = int(bsub.loc[bsub['substatus_kualitas'].str.startswith('K5A'), 'jumlah_pelanggan'].sum())
    k5b_n = int(bsub.loc[bsub['substatus_kualitas'].str.startswith('K5B'), 'jumlah_pelanggan'].sum())
    check(k5a_n == 75 and k5b_n == 22, 'Pemisahan substatus K5A (75) dan K5B (22) pada paket BI tidak cocok.')
    check(len(bfind) == 5, 'Jumlah temuan kesimpulan bisnis BI harus 5 temuan.')
    temuan3_txt = str(bfind.loc[bfind['no_temuan'] == 3, 'angka_dan_cakupan'].iloc[0])
    pkg_idx = bprod.set_index('kategori_paket')
    role_idx = brole.set_index('peran_item')
    for pkg_name in ['Flexy Trade', 'Small Business', 'Zahir POS', 'Zahir Online']:
        exp_n = integer(pkg_idx.loc[pkg_name, 'n_pelanggan_teramati_total'])
        check(f'{pkg_name} ({exp_n} pelanggan total' in temuan3_txt, f'Angka narasi BI untuk {pkg_name} tidak cocok dengan tabel sumber ({exp_n}).')
    exp_mod = integer(role_idx.loc['addon_plugin_modul', 'n_pelanggan_berbayar_teramati'])
    exp_svc = integer(role_idx.loc['layanan_dukungan_pelatihan', 'n_pelanggan_berbayar_teramati'])
    check(f'{exp_mod} pelanggan pernah membeli modul/add-on' in temuan3_txt and f'{exp_svc} pelanggan pernah membeli layanan/pelatihan' in temuan3_txt,
          'Angka narasi BI untuk peran modul/layanan tidak cocok dengan tabel sumber.')


def customer_subset(customers, cluster=None, packages=None, priority=None, package_col='paket_disebut_teramati_json'):
    frame = customers
    if cluster is not None and cluster != 'ALL':
        if cluster == 'Tanpa cluster':
            frame = frame[frame.cluster.eq('')]
        elif cluster == 'Parsial':
            frame = frame[frame.status_kesiapan.eq('parsial')]
        elif cluster == 'Tertunda':
            frame = frame[frame.status_kesiapan.eq('tertunda')]
        elif cluster == 'K2_F_Lengkap_Tanpa_Cluster':
            frame = frame[(~frame.masuk_model) & frame.masuk_peringkat_F_lengkap]
        elif cluster == 'Peringkat_F_Lengkap':
            frame = frame[frame.masuk_peringkat_F_lengkap]
        else:
            frame = frame[frame.cluster.eq(cluster)]
    if priority is not None and priority != 'ALL':
        frame = frame[frame.prioritas_tindak_lanjut.str.startswith(priority)]
    if packages is not None:
        wanted = set(packages)
        col = package_col if package_col in frame.columns else 'paket_disebut_teramati_json'
        frame = frame[frame[col].map(lambda vals: bool(wanted.intersection(vals)))]
    return frame.copy()


def search_customers(customers: pd.DataFrame, query: str = '', allow_names: bool = True) -> pd.DataFrame:
    """Cari pelanggan berdasarkan kode id_pelanggan_kerja dan (bila akses internal berwenang) nama_tampilan_internal."""
    q = str(query or '').strip()
    if not q:
        return customers.copy()
    q_low = q.casefold()
    mask = customers[ID].str.casefold().str.contains(q_low, regex=False, na=False)
    if allow_names and 'nama_tampilan_internal' in customers.columns:
        mask = mask | customers['nama_tampilan_internal'].str.casefold().str.contains(q_low, regex=False, na=False)
    return customers[mask].copy()


def find_customer(customers, code):
    matches = customers[customers[ID].eq(str(code).strip().upper())]
    return None if matches.empty else matches.iloc[0]


def check_rfm_completeness(row) -> dict:
    """Periksa kelengkapan R, F, dan M secara terpisah (tidak menggunakan R kosong sebagai satu-satunya penentu)."""
    r_ok = pd.notna(row.R_hari) and getattr(row, 'status_R', '') == 'lengkap_arsip_asumsi_order'
    f_ok = pd.notna(row.F_pembelian) and getattr(row, 'status_F', '') == 'lengkap_arsip_asumsi_order'
    m_ok = pd.notna(row.M_rupiah_sen) and getattr(row, 'status_M', '') == 'lengkap_arsip_basis_dokumen'
    aov_ok = f_ok and m_ok and float(row.F_pembelian) > 0 and pd.notna(row.AOV_rupiah)
    return {
        'R_lengkap': bool(r_ok),
        'F_lengkap': bool(f_ok),
        'M_lengkap': bool(m_ok),
        'AOV_lengkap': bool(aov_ok),
        'semua_lengkap_model': bool(row.masuk_model),
        'F_positif_lengkap': bool(f_ok and float(row.F_pembelian) > 0),
        'F_nol_nonberbayar': bool(f_ok and float(row.F_pembelian) == 0),
    }


def order_history(orders, code, start=START, end=END, year_filter='ALL'):
    if pd.Timestamp(start) > pd.Timestamp(end):
        return orders.iloc[0:0].copy()
    sub = orders[orders[ID].eq(code) & orders.tanggal_order.between(pd.Timestamp(start), pd.Timestamp(end))].copy()
    if year_filter and year_filter != 'ALL':
        years = sub.tanggal_order.dt.year
        if year_filter == '2026':
            sub = sub[years.eq(2026)]
        elif year_filter == '2025':
            sub = sub[years.eq(2025)]
        elif year_filter == '<=2024':
            sub = sub[years.le(2024)]
        elif str(year_filter).isdigit():
            sub = sub[years.eq(int(year_filter))]
    return sub.sort_values(['tanggal_order', 'id_order_kerja'], ascending=[False, True]).copy()


def history_summary(history):
    valued = history[history.M_dapat_dihitung]
    return {
        'rows': len(history),
        'purchases': int(history.F_dapat_dihitung.sum()),
        'valued_orders': len(valued),
        'M_sen': int(valued.nilai_M_sen.sum()) if len(valued) else None,
        'unresolved_rows': int((~history.F_dapat_dihitung & ~history.nonberbayar_terjelaskan_data).sum()),
        'free_rows': int(history.nonberbayar_terjelaskan_data.sum()),
    }


def repeat_summary(customers):
    eligible = customers[customers.F_pembelian.notna() & customers.F_pembelian.gt(0)]
    repeated = int(eligible.F_pembelian.ge(2).sum())
    return repeated, len(eligible), 100 * repeated / len(eligible) if len(eligible) else None


def simulate_accounting6_offer(price_before_discount, discount_choice: str) -> dict:
    """Hitung simulasi diskon Zahir Accounting 6 tanpa mengubah data analisis dan tanpa memilih otomatis dari cluster.
    Harga sebelum diskon adalah untuk pembelian berikutnya, bukan total M historis."""
    if discount_choice not in DISCOUNT_OPTIONS_ACC6:
        raise ValueError(f'Pilihan diskon tidak dikenali: {discount_choice}')
    if price_before_discount is None or str(price_before_discount).strip() == '' or pd.isna(price_before_discount):
        price_dec = Decimal('0')
    else:
        price_dec = Decimal(str(price_before_discount))
    if price_dec < 0:
        raise ValueError('Harga sebelum diskon tidak boleh negatif.')
    price_sen = int((price_dec * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    if discount_choice == 'Belum dipilih':
        return {
            'status_pilihan': 'Belum dipilih',
            'persen_diskon': None,
            'harga_sebelum_sen': price_sen,
            'potongan_sen': None,
            'harga_setelah_sen': None,
            'harga_sebelum_rp': money_cents(price_sen, 0),
            'potongan_rp': 'Belum dipilih',
            'harga_setelah_rp': 'Belum dipilih',
            'catatan': 'Simulasi. Keputusan penawaran oleh Zahir Surabaya.',
        }
    rate = DISCOUNT_RATES_ACC6[discount_choice]
    discount_sen = int((Decimal(price_sen) * Decimal(rate) / Decimal(100)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    final_sen = price_sen - discount_sen
    return {
        'status_pilihan': discount_choice,
        'persen_diskon': rate,
        'harga_sebelum_sen': price_sen,
        'potongan_sen': discount_sen,
        'harga_setelah_sen': final_sen,
        'harga_sebelum_rp': money_cents(price_sen, 0),
        'potongan_rp': money_cents(discount_sen, 0),
        'harga_setelah_rp': money_cents(final_sen, 0),
        'catatan': 'Simulasi. Keputusan penawaran oleh Zahir Surabaya.',
    }


def simulate_zahir_online_offer(base_months: int, subscription_price, bonus_choice: str) -> dict:
    """Hitung simulasi tambahan masa aktif Zahir Online (3 atau 6 bulan) secara terpisah dari diskon harga Accounting 6."""
    if bonus_choice not in ONLINE_BONUS_OPTIONS:
        raise ValueError(f'Pilihan tambahan masa aktif tidak dikenali: {bonus_choice}')
    base_m = max(int(base_months or 0), 0)
    price_dec = Decimal(str(subscription_price or 0))
    if price_dec < 0:
        raise ValueError('Harga langganan tidak boleh negatif.')
    price_sen = int((price_dec * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    if bonus_choice == 'Belum dipilih':
        return {
            'status_pilihan': 'Belum dipilih',
            'durasi_dasar_bulan': base_m,
            'tambahan_bulan': None,
            'total_masa_aktif_bulan': None,
            'harga_langganan_sen': price_sen,
            'harga_langganan_rp': money_cents(price_sen, 0),
            'catatan': 'Simulasi. Keputusan penawaran oleh Zahir Surabaya.',
        }
    bonus_m = ONLINE_BONUS_MONTHS[bonus_choice]
    return {
        'status_pilihan': bonus_choice,
        'durasi_dasar_bulan': base_m,
        'tambahan_bulan': bonus_m,
        'total_masa_aktif_bulan': base_m + bonus_m,
        'harga_langganan_sen': price_sen,
        'harga_langganan_rp': money_cents(price_sen, 0),
        'catatan': 'Simulasi. Keputusan penawaran oleh Zahir Surabaya.',
    }
