-- ==========================================================
-- DATABASE SISTEM INFORMASI RUMAH SAKIT
-- Berdasarkan ERD yang diberikan (12 tabel)
-- Kompatibel dengan MySQL / phpMyAdmin.
-- Catatan: data di bawah adalah data fiktif untuk latihan.
-- ==========================================================

CREATE DATABASE IF NOT EXISTS db_rumah_sakit
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
USE db_rumah_sakit;

-- Hapus tabel lama dalam urutan aman agar dapat di-import ulang.
SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS detail_resep;
DROP TABLE IF EXISTS detail_tindakan;
DROP TABLE IF EXISTS billing;
DROP TABLE IF EXISTS resep;
DROP TABLE IF EXISTS diagnosa;
DROP TABLE IF EXISTS pendaftaran;
DROP TABLE IF EXISTS obat;
DROP TABLE IF EXISTS tindakan_medis;
DROP TABLE IF EXISTS pasien;
DROP TABLE IF EXISTS ruangan_inap;
DROP TABLE IF EXISTS dokter;
DROP TABLE IF EXISTS spesialisasi;
SET FOREIGN_KEY_CHECKS = 1;

-- 1. SPESIALISASI
CREATE TABLE spesialisasi (
    id_spesialisasi INT AUTO_INCREMENT,
    nama_spesialisasi VARCHAR(100) NOT NULL,
    PRIMARY KEY (id_spesialisasi)
) ENGINE=InnoDB;

-- 2. DOKTER
CREATE TABLE dokter (
    id_dokter INT AUTO_INCREMENT,
    id_spesialisasi INT NOT NULL,
    nama_dokter VARCHAR(100) NOT NULL,
    no_telepon VARCHAR(20) NOT NULL,
    PRIMARY KEY (id_dokter),
    INDEX idx_dokter_spesialisasi (id_spesialisasi),
    CONSTRAINT fk_dokter_spesialisasi
      FOREIGN KEY (id_spesialisasi)
      REFERENCES spesialisasi (id_spesialisasi)
      ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

-- 3. PASIEN
CREATE TABLE pasien (
    id_pasien INT AUTO_INCREMENT,
    nama VARCHAR(100) NOT NULL,
    nik VARCHAR(16) NOT NULL,
    alamat VARCHAR(255) NOT NULL,
    no_telepon VARCHAR(20) NOT NULL,
    tanggal_lahir DATE NOT NULL,
    jenis_kelamin VARCHAR(20) NOT NULL,
    PRIMARY KEY (id_pasien),
    UNIQUE KEY uq_pasien_nik (nik)
) ENGINE=InnoDB;

-- 4. RUANGAN_INAP
CREATE TABLE ruangan_inap (
    id_ruangan INT AUTO_INCREMENT,
    nama_ruangan VARCHAR(100) NOT NULL,
    kelas VARCHAR(30) NOT NULL,
    tarif_per_hari DECIMAL(12,2) NOT NULL,
    status VARCHAR(30) NOT NULL,
    PRIMARY KEY (id_ruangan)
) ENGINE=InnoDB;

-- 5. TINDAKAN_MEDIS
CREATE TABLE tindakan_medis (
    id_tindakan INT AUTO_INCREMENT,
    nama_tindakan VARCHAR(100) NOT NULL,
    biaya DECIMAL(12,2) NOT NULL,
    PRIMARY KEY (id_tindakan)
) ENGINE=InnoDB;

-- 6. OBAT
CREATE TABLE obat (
    id_obat INT AUTO_INCREMENT,
    nama_obat VARCHAR(100) NOT NULL,
    harga DECIMAL(12,2) NOT NULL,
    stok INT NOT NULL DEFAULT 0,
    PRIMARY KEY (id_obat)
) ENGINE=InnoDB;

-- 7. PENDAFTARAN
CREATE TABLE pendaftaran (
    id_pendaftaran INT AUTO_INCREMENT,
    id_pasien INT NOT NULL,
    id_dokter INT NOT NULL,
    id_ruangan INT NOT NULL,
    tanggal_masuk DATE NOT NULL,
    tanggal_keluar DATE DEFAULT NULL,
    jenis_layanan VARCHAR(50) NOT NULL,
    status VARCHAR(30) NOT NULL,
    PRIMARY KEY (id_pendaftaran),
    INDEX idx_pendaftaran_pasien (id_pasien),
    INDEX idx_pendaftaran_dokter (id_dokter),
    INDEX idx_pendaftaran_ruangan (id_ruangan),
    CONSTRAINT fk_pendaftaran_pasien
      FOREIGN KEY (id_pasien)
      REFERENCES pasien (id_pasien)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_pendaftaran_dokter
      FOREIGN KEY (id_dokter)
      REFERENCES dokter (id_dokter)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_pendaftaran_ruangan
      FOREIGN KEY (id_ruangan)
      REFERENCES ruangan_inap (id_ruangan)
      ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

-- 8. DIAGNOSA
CREATE TABLE diagnosa (
    id_diagnosa INT AUTO_INCREMENT,
    id_pendaftaran INT NOT NULL,
    id_dokter INT NOT NULL,
    keterangan TEXT NOT NULL,
    tanggal_diagnosa DATE NOT NULL,
    PRIMARY KEY (id_diagnosa),
    INDEX idx_diagnosa_pendaftaran (id_pendaftaran),
    INDEX idx_diagnosa_dokter (id_dokter),
    CONSTRAINT fk_diagnosa_pendaftaran
      FOREIGN KEY (id_pendaftaran)
      REFERENCES pendaftaran (id_pendaftaran)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_diagnosa_dokter
      FOREIGN KEY (id_dokter)
      REFERENCES dokter (id_dokter)
      ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

-- 9. RESEP
CREATE TABLE resep (
    id_resep INT AUTO_INCREMENT,
    id_pendaftaran INT NOT NULL,
    id_dokter INT NOT NULL,
    tanggal_resep DATE NOT NULL,
    PRIMARY KEY (id_resep),
    INDEX idx_resep_pendaftaran (id_pendaftaran),
    INDEX idx_resep_dokter (id_dokter),
    CONSTRAINT fk_resep_pendaftaran
      FOREIGN KEY (id_pendaftaran)
      REFERENCES pendaftaran (id_pendaftaran)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_resep_dokter
      FOREIGN KEY (id_dokter)
      REFERENCES dokter (id_dokter)
      ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

-- 10. BILLING
CREATE TABLE billing (
    id_billing INT AUTO_INCREMENT,
    id_pendaftaran INT NOT NULL,
    total_biaya DECIMAL(12,2) NOT NULL,
    tanggal_tagihan DATE NOT NULL,
    status_pembayaran VARCHAR(30) NOT NULL,
    PRIMARY KEY (id_billing),
    INDEX idx_billing_pendaftaran (id_pendaftaran),
    CONSTRAINT fk_billing_pendaftaran
      FOREIGN KEY (id_pendaftaran)
      REFERENCES pendaftaran (id_pendaftaran)
      ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

-- 11. DETAIL_TINDAKAN
CREATE TABLE detail_tindakan (
    id_detail_tindakan INT AUTO_INCREMENT,
    id_pendaftaran INT NOT NULL,
    id_tindakan INT NOT NULL,
    jumlah INT NOT NULL,
    PRIMARY KEY (id_detail_tindakan),
    INDEX idx_detail_tindakan_pendaftaran (id_pendaftaran),
    INDEX idx_detail_tindakan_master (id_tindakan),
    CONSTRAINT fk_detail_tindakan_pendaftaran
      FOREIGN KEY (id_pendaftaran)
      REFERENCES pendaftaran (id_pendaftaran)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_detail_tindakan_master
      FOREIGN KEY (id_tindakan)
      REFERENCES tindakan_medis (id_tindakan)
      ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

-- 12. DETAIL_RESEP
CREATE TABLE detail_resep (
    id_detail_resep INT AUTO_INCREMENT,
    id_resep INT NOT NULL,
    id_obat INT NOT NULL,
    jumlah INT NOT NULL,
    aturan_pakai VARCHAR(150) NOT NULL,
    PRIMARY KEY (id_detail_resep),
    INDEX idx_detail_resep_resep (id_resep),
    INDEX idx_detail_resep_obat (id_obat),
    CONSTRAINT fk_detail_resep_resep
      FOREIGN KEY (id_resep)
      REFERENCES resep (id_resep)
      ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_detail_resep_obat
      FOREIGN KEY (id_obat)
      REFERENCES obat (id_obat)
      ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

-- ==========================================================
-- DATA CONTOH (5 BARIS PADA SETIAP TABEL)
-- ==========================================================

-- SPESIALISASI (5 data)
INSERT INTO spesialisasi
(id_spesialisasi, nama_spesialisasi) VALUES
(1, 'Penyakit Dalam'),
(2, 'Anak'),
(3, 'Kandungan'),
(4, 'Bedah'),
(5, 'Jantung');

-- DOKTER (5 data)
INSERT INTO dokter
(id_dokter, id_spesialisasi, nama_dokter, no_telepon) VALUES
(1, 1, 'dr. Andi Pratama', '081234560001'),
(2, 2, 'dr. Budi Santoso', '081234560002'),
(3, 3, 'dr. Citra Lestari', '081234560003'),
(4, 4, 'dr. Dimas Saputra', '081234560004'),
(5, 5, 'dr. Eka Putri', '081234560005');

-- PASIEN (5 data; NIK contoh 16 digit dan unik)
INSERT INTO pasien
(id_pasien, nama, nik, alamat, no_telepon, tanggal_lahir, jenis_kelamin) VALUES
(1, 'Ani Wulandari', '3374010101900001', 'Jl. Melati No. 1, Surakarta', '081300000001', '1990-01-01', 'Perempuan'),
(2, 'Bagas Firmansyah', '3374010202850002', 'Jl. Mawar No. 2, Surakarta', '081300000002', '1985-02-02', 'Laki-laki'),
(3, 'Citra Maharani', '3374010303950003', 'Jl. Kenanga No. 3, Sukoharjo', '081300000003', '1995-03-03', 'Perempuan'),
(4, 'Doni Kurniawan', '3374010410800004', 'Jl. Anggrek No. 4, Klaten', '081300000004', '1980-04-04', 'Laki-laki'),
(5, 'Evi Susanti', '3374010507000005', 'Jl. Cempaka No. 5, Boyolali', '081300000005', '2000-05-05', 'Perempuan');

-- RUANGAN_INAP (status sesuai kondisi pendaftaran)
INSERT INTO ruangan_inap
(id_ruangan, nama_ruangan, kelas, tarif_per_hari, status) VALUES
(1, 'Mawar 101', 'VIP', 750000.00, 'Tersedia'),
(2, 'Melati 201', 'Kelas I', 500000.00, 'Terisi'),
(3, 'Anggrek 301', 'Kelas II', 350000.00, 'Tersedia'),
(4, 'Kenanga 401', 'Kelas III', 200000.00, 'Terisi'),
(5, 'Dahlia 501', 'VIP', 800000.00, 'Tersedia');

-- TINDAKAN_MEDIS (5 data)
INSERT INTO tindakan_medis
(id_tindakan, nama_tindakan, biaya) VALUES
(1, 'Pemeriksaan umum', 100000.00),
(2, 'Pemeriksaan darah', 150000.00),
(3, 'Rontgen', 250000.00),
(4, 'USG', 300000.00),
(5, 'Perawatan luka', 175000.00);

-- OBAT (5 data)
INSERT INTO obat
(id_obat, nama_obat, harga, stok) VALUES
(1, 'Paracetamol 500 mg', 5000.00, 100),
(2, 'Amoxicillin 500 mg', 8000.00, 80),
(3, 'Vitamin C 500 mg', 4000.00, 120),
(4, 'Antasida', 6000.00, 90),
(5, 'Ibuprofen 200 mg', 7000.00, 75);

-- PENDAFTARAN (5 data)
-- Status Selesai memiliki tanggal_keluar; Dirawat belum memiliki tanggal_keluar.
INSERT INTO pendaftaran
(id_pendaftaran, id_pasien, id_dokter, id_ruangan, tanggal_masuk, tanggal_keluar, jenis_layanan, status) VALUES
(1, 1, 1, 1, '2026-11-25', '2026-11-27', 'Rawat Inap', 'Selesai'),
(2, 2, 2, 2, '2026-11-26', NULL, 'Rawat Inap', 'Dirawat'),
(3, 3, 3, 3, '2026-11-27', '2026-11-29', 'Rawat Inap', 'Selesai'),
(4, 4, 4, 4, '2026-11-28', NULL, 'Rawat Inap', 'Dirawat'),
(5, 5, 5, 5, '2026-11-29', '2026-12-01', 'Rawat Inap', 'Selesai');

-- DIAGNOSA (5 data; dokter sama dengan dokter pada pendaftaran)
INSERT INTO diagnosa
(id_diagnosa, id_pendaftaran, id_dokter, keterangan, tanggal_diagnosa) VALUES
(1, 1, 1, 'Gastritis', '2026-11-25'),
(2, 2, 2, 'Demam', '2026-11-26'),
(3, 3, 3, 'Anemia ringan', '2026-11-27'),
(4, 4, 4, 'Luka pada tangan', '2026-11-28'),
(5, 5, 5, 'Hipertensi', '2026-11-29');

-- RESEP (5 data; dokter sama dengan dokter pada pendaftaran)
INSERT INTO resep
(id_resep, id_pendaftaran, id_dokter, tanggal_resep) VALUES
(1, 1, 1, '2026-11-25'),
(2, 2, 2, '2026-11-26'),
(3, 3, 3, '2026-11-27'),
(4, 4, 4, '2026-11-28'),
(5, 5, 5, '2026-11-29');

-- DETAIL_TINDAKAN (5 data)
INSERT INTO detail_tindakan
(id_detail_tindakan, id_pendaftaran, id_tindakan, jumlah) VALUES
(1, 1, 1, 1),
(2, 2, 2, 1),
(3, 3, 4, 1),
(4, 4, 5, 2),
(5, 5, 3, 1);

-- DETAIL_RESEP (5 data)
INSERT INTO detail_resep
(id_detail_resep, id_resep, id_obat, jumlah, aturan_pakai) VALUES
(1, 1, 4, 10, '3 kali sehari sesudah makan'),
(2, 2, 1, 10, '3 kali sehari bila demam'),
(3, 3, 3, 10, '1 kali sehari'),
(4, 4, 2, 15, '3 kali sehari sesudah makan'),
(5, 5, 5, 10, '2 kali sehari sesudah makan');

-- BILLING (5 data)
-- Perhitungan contoh:
-- 1: kamar 2 hari (1.500.000) + tindakan 100.000 + obat 60.000 = 1.660.000
-- 2: kamar sementara 1 hari (500.000) + tindakan 150.000 + obat 50.000 = 700.000
-- 3: kamar 2 hari (700.000) + tindakan 300.000 + obat 40.000 = 1.040.000
-- 4: kamar sementara 1 hari (200.000) + tindakan 350.000 + obat 120.000 = 670.000
-- 5: kamar 2 hari (1.600.000) + tindakan 250.000 + obat 70.000 = 1.920.000
INSERT INTO billing
(id_billing, id_pendaftaran, total_biaya, tanggal_tagihan, status_pembayaran) VALUES
(1, 1, 1660000.00, '2026-11-27', 'Lunas'),
(2, 2, 700000.00, '2026-11-27', 'Belum Lunas'),
(3, 3, 1040000.00, '2026-11-29', 'Lunas'),
(4, 4, 670000.00, '2026-11-29', 'Belum Lunas'),
(5, 5, 1920000.00, '2026-12-01', 'Lunas');

-- ==========================================================
-- PEMERIKSAAN SINGKAT SETELAH IMPORT
-- Hasil query pertama seharusnya menampilkan 5 pada tiap tabel.
-- ==========================================================
SELECT 'spesialisasi' AS nama_tabel, COUNT(*) AS jumlah_data FROM spesialisasi
UNION ALL SELECT 'dokter', COUNT(*) FROM dokter
UNION ALL SELECT 'pasien', COUNT(*) FROM pasien
UNION ALL SELECT 'ruangan_inap', COUNT(*) FROM ruangan_inap
UNION ALL SELECT 'tindakan_medis', COUNT(*) FROM tindakan_medis
UNION ALL SELECT 'obat', COUNT(*) FROM obat
UNION ALL SELECT 'pendaftaran', COUNT(*) FROM pendaftaran
UNION ALL SELECT 'diagnosa', COUNT(*) FROM diagnosa
UNION ALL SELECT 'resep', COUNT(*) FROM resep
UNION ALL SELECT 'billing', COUNT(*) FROM billing
UNION ALL SELECT 'detail_tindakan', COUNT(*) FROM detail_tindakan
UNION ALL SELECT 'detail_resep', COUNT(*) FROM detail_resep;

-- Contoh melihat data pendaftaran beserta nama pasien, dokter, dan ruangan.
SELECT
    p.id_pendaftaran,
    ps.nama AS nama_pasien,
    d.nama_dokter,
    r.nama_ruangan,
    p.tanggal_masuk,
    p.tanggal_keluar,
    p.jenis_layanan,
    p.status
FROM pendaftaran AS p
JOIN pasien AS ps ON ps.id_pasien = p.id_pasien
JOIN dokter AS d ON d.id_dokter = p.id_dokter
JOIN ruangan_inap AS r ON r.id_ruangan = p.id_ruangan
ORDER BY p.id_pendaftaran;
