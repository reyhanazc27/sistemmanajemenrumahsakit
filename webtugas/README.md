# MediCare — Manajemen Rumah Sakit

Aplikasi web sederhana untuk mengelola data pasien menggunakan Python, Flask, HTML, CSS, dan MySQL/MariaDB Laragon.

## Fitur

- Dashboard ringkasan total pasien, pasien aktif, dan perawatan selesai.
- CRUD data pasien: tambah, lihat, cari, edit, dan hapus.
- Login dengan peran petugas/admin dan pasien; portal pasien hanya menampilkan data milik akun tersebut.
- Pendaftaran mandiri pasien sebelum login, dengan kata sandi minimal 5 karakter.
- Admin dapat membuat akun dokter dan mengatur katalog layanan, harga, serta durasi.
- CRUD dokter mencakup tambah, lihat, ubah profil/spesialisasi, nonaktifkan, dan hapus akun yang belum memiliki riwayat janji.
- Spesialisasi menjadi relasi data bersama antara dokter dan layanan.
- Pilihan spesialisasi umum disediakan otomatis dan dapat ditambah admin.
- Dokter membuka slot jadwal dan mengonfirmasi/menolak permintaan janji temu.
- Pasien memilih slot, dokter, dan jenis layanan; janji menunggu persetujuan dokter.
- Tagihan dibuat otomatis saat janji dikonfirmasi; dokter/admin mencatat pembayaran secara manual.
- Password disimpan dalam bentuk hash. Formulir POST dilindungi token CSRF.
- Admin dapat membuat akun pasien saat menambah atau mengedit data pasien.
- Database `rumah_sakit` dan tabel aplikasi dibuat otomatis saat aplikasi dimulai.
- Validasi formulir serta tampilan responsif.

## Menjalankan di Laragon

1. Jalankan Laragon, lalu start layanan **MySQL**.
2. Dari folder proyek, pasang dependency dan jalankan aplikasi:

   ```powershell
   python -m pip install -r req.txt
   python app.py
   ```

3. Buka `http://127.0.0.1:5000` di browser.

Pada inisialisasi pertama, aplikasi membuat akun admin `admin` dengan kata sandi acak dan menampilkannya **sekali** di terminal tempat `python app.py` berjalan. Simpan kata sandi tersebut. Untuk menentukan kredensial sendiri sebelum inisialisasi pertama:

```powershell
$env:ADMIN_USERNAME = "admin"
$env:ADMIN_PASSWORD = "kata-sandi-kuat-minimal-5-karakter"
python app.py
```

Masuk sebagai admin, lalu buat akun portal pada formulir tambah/edit pasien. Berikan kredensial pasien lewat saluran yang aman. Pasien masuk melalui halaman login yang sama dan hanya dapat melihat profilnya sendiri.

Untuk mengaktifkan janji temu, admin membuat pilihan pada menu **Spesialisasi**, lalu membuat akun dokter dan jenis layanan dengan spesialisasi yang sama. Dokter masuk dengan akunnya; pilihan layanan pada jadwal otomatis dibatasi ke spesialisasi dokter tersebut. Pasien memilih layanan dan hanya melihat dokter/slot dengan spesialisasi yang cocok. Setelah dokter mengonfirmasi, tagihan muncul di menu **Billing** dan pembayaran dapat dicatat dengan metode Tunai, Transfer, atau Kartu. Fitur ini tidak terhubung ke payment gateway.

Pada database demo lokal yang sudah disiapkan, akun admin adalah `admin` / `admin123` dan akun pasien contoh adalah `ani.wulandari` / `12345`. Kata sandi contoh ini sengaja sederhana untuk pengujian lokal saja; ganti sebelum sistem digunakan bersama atau untuk data nyata. Untuk database baru, aplikasi tetap membuat kata sandi admin acak kecuali `ADMIN_PASSWORD` ditentukan sebelum inisialisasi pertama.

Secara default aplikasi memakai host `127.0.0.1`, port MySQL `3306`, user `root`, kata sandi kosong, dan database `rumah_sakit`. Jika konfigurasi Laragon berbeda, atur `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, atau `DB_NAME` sebelum menjalankan `python app.py`. `DB_NAME` hanya boleh berisi huruf, angka, dan garis bawah.

Aplikasi ini untuk penggunaan lokal/demonstrasi, bukan sistem rekam medis produksi. Sebelum digunakan dengan data nyata, siapkan HTTPS, kebijakan akses dan kata sandi, pencadangan, audit, serta peninjauan keamanan dan privasi yang sesuai.
