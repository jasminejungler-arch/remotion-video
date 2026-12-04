# Standar Produksi Video Shorts Dokumenter (Bang Motion)

Standar default yang berlaku untuk seluruh produksi video vertikal 9:16 berikutnya:

1. **Voice Over Default (`Gacrux`)**:
   - Model: Google AI Studio Gemini TTS (`gemini-2.5-flash-preview-tts`), suara `Gacrux`.
   - Gaya vokal default: [scripts/gacrux-default-style.txt](gacrux-default-style.txt) (narator wanita dewasa *close-mic*, hangat, jernih, berwibawa).

2. **Pacing Shorts & Penyelarasan Real-Time (`scripts/shorts_vo_tighten_align.py`)**:
   - Kompresi jeda napas internal berlebih (`> 0.34s` → `0.24s` dengan *crossfade* 15ms agar ekor suku kata tetap alami).
   - Percepatan halus ramah wibawa: **`atempo=1.10`** (~140–145 WPM, manis untuk retensi Shorts tanpa terdengar terburu-buru).
   - Jeda antar-berkas rapat (`0.26–0.35s`), intro `0.35s`, penutup `1.20–1.30s`.
   - Wajib ekstraksi *timestamp* aktual tingkat frasa/klausa (`phrases` di `cues.json`) melalui kombinasi deteksi jeda *waveform* + Gemini audio alignment.

3. **Sinkronisasi Tipografi & Visual 1:1 (Zero Early Spoilers)**:
   - Tipografi utama (`say()`), *stamp*, grafik pembanding, dan *reveal* visual hanya muncul **tepat saat narator mengucapkan klausa terkait** (`±0.06s`), tidak pernah muncul 2–6 detik sebelumnya.
   - Pertanyaan retoris tidak boleh membocorkan visual/teks jawaban sebelum kalimat jawaban mulai diucapkan.

4. **Penggunaan 3D Selektif Sesuai Topik**:
   - WebGL Three.js hanya dipakai pada momen yang memang membutuhkan dimensi spasial/geografis/struktural sesuai topik.
   - Segmen arsip, dokumen, perbandingan editorial, dan papan bukti tetap menggunakan 2D editorial datar yang tajam.

5. **Render & QC**:
   - 100% render melalui GitHub Cloud Actions (`render-bang-motion-film.yml`, 10 chunks), audio broadcast `-14 LUFS`, diikuti verifikasi *frame* QC visual sebelum dikirim ke user.
