# Panduan Render Full di Cloud GitHub (Zero Beban Perangkat)

Seluruh proses berat (**generate aset, TTS `edge-tts`, sintesis audio, render frame Python/PIL paralel, Remotion Chromium, dan encoding FFmpeg `-14 LUFS`**) kini siap dijalankan sepenuhnya di server **GitHub Actions (`ubuntu-latest`)**.

---

## 1. Hubungkan ke GitHub (Sekali Saja dari Termux)

1. Login GitHub CLI di Termux:
   ```bash
   gh auth login
   ```
   *(Pilih: `GitHub.com` → `HTTPS` → `Yes` → `Login with a web browser`, lalu ikuti kode di browser).*

2. Commit & buat repository baru di GitHub (otomatis *push*, file `.mp4`/`.wav`/sementara sudah otomatis di-ignore lewat `.gitignore` sehingga upload sangat ringan):
   ```bash
   git add .
   git commit -m "Setup GitHub Cloud rendering pipeline (Kaz + Remotion)"
   gh repo create remotion-video --private --source=. --remote=origin --push
   ```
   *(Ganti `--private` ke `--public` jika ingin repo publik — repo publik mendapat menit GitHub Actions **unlimited/gratis**, sedangkan repo privat mendapat **2.000 menit/bulan gratis**).*

---

## 2. Menjalankan Render di Cloud

### Opsi A — Via Browser GitHub (Tanpa Ketik Perintah)
1. Buka repo Anda di GitHub → tab **Actions**.
2. Pilih workflow:
   * **Kaz Documentary Cloud Render** → klik **Run workflow** → isi `project_dir` (mis. `phoebus-cartel-short`).
   * **Remotion Cloud Render** → klik **Run workflow** → pilih `RomeEternalEvolution`, `ParisPaperDiorama`, dll.
3. Setelah selesai, unduh file `.mp4` + `qc_final.jpg` dari bagian **Artifacts** di halaman *run* tersebut (atau aktifkan `publish_release` agar muncul link download langsung di menu **Releases**).

### Opsi B — Via 1 Perintah dari Termux (Otomatis Memicu + Download Hasil)
```bash
# Render Kaz Documentary di cloud & otomatis unduh hasilnya
./cloud_render.sh kaz phoebus-cartel-short

# Render Remotion di cloud & otomatis unduh hasilnya
./cloud_render.sh remotion RomeEternalEvolution
```
*(Tambahkan `--release` untuk rilis ke GitHub Releases, atau `--gdrive` jika sudah mengatur Google Drive).*

---

## 3. (Opsional) Auto-Upload Hasil ke Google Drive

Jika ingin hasil `.mp4` otomatis masuk ke Google Drive setelah selesai render di GitHub:
1. Di komputer/Termux yang punya `rclone`, jalankan `rclone config` dan buat remote bernama **`gdrive`** (tipe *Google Drive*).
2. Salin isi konfigurasi (`rclone config show gdrive`) lalu simpan di GitHub Repo:
   **Settings → Secrets and variables → Actions → New repository secret**:
   * Nama: `RCLONE_GDRIVE_CONF` → Isi: teks konfigurasi `[gdrive]` tersebut.
   * *(Opsional)* Nama: `GDRIVE_DEST` → Isi: `gdrive:KazDocumentaryRenders` (folder tujuan di Drive).
3. Centang **`upload_gdrive`** saat menjalankan workflow (atau tambah flag `--gdrive`).

---

## 4. Menggunakan GitHub Codespaces (Studio & Render Interaktif di Cloud)

Project ini juga sudah dilengkapi konfigurasi `.devcontainer/devcontainer.json` + `.devcontainer/setup.sh` agar Anda bisa bekerja langsung di cloud lewat browser HP/PC:

1. Buka repository di GitHub → klik tombol hijau **`<> Code`** → tab **`Codespaces`** → **`Create codespace on master`**.
2. Saat pertama dibuat, Codespace otomatis menginstal `ffmpeg`, font dokumenter, Python (`numpy`, `pillow`, `edge-tts`), `pnpm`, dependensi Remotion, dan Chromium *headless*.
3. Di terminal Codespace, Anda bisa:
   * Membuka **Remotion Studio** di browser: `pnpm dev` (port `3000` otomatis di-*forward*).
   * Merender **Kaz Documentary** langsung di mesin cloud Codespace: `bash phoebus-cartel-short/render_all.sh`
   * Merender **Remotion** langsung di mesin cloud Codespace: `pnpm exec remotion render src/index.ts RomeEternalEvolution out/RomeEternalEvolution.mp4`
4. **Penting:** Matikan/Stop Codespace setelah selesai agar kuota gratis (**120 core-hours/bulan**) tidak habis sia-sia.

