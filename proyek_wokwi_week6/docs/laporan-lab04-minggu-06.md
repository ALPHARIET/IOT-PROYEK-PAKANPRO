# Laporan Praktikum Lab-4 — Minggu 6

## Identitas praktikan

- Nama / NPM:
  - Muhammad Iqbal Zafarullah (`G1A024007`)
  - Ariel Tiansyahrullah (`G1A024011`)
  - Achmad Apanza (`G1A024015`)
  - Alfarian Adisaputra (`G1A024039`)
- Kelompok / `GROUP_ID`: Kelompok 1 / `kel01-unib26`
- Tanggal eksperimen: 2 Desember 2026
- Host dan versi broker: `broker.hivemq.com:1883` (`3.122.130.24` / `3.123.152.41`, diuji via `paho-mqtt 2.2.0` dan inspeksi paket kontrol MQTT TCP)

## Tabel 3.1 — QoS dan LWT

| Skenario | Hasil terukur | Urutan paket / bukti log |
|---|---|---|
| Publikasi QoS 0 | `1 paket/pesan` (per hop, tanpa acknowledgement) | `C->B PUBLISH (topic=.../telemetry, qos=0, retain=0)` -> `B->C PUBLISH (qos=0)` |
| Publikasi QoS 1 | `2 paket/pesan` (publisher–broker) | `C->B PUBLISH (qos=1)` -> `B->C PUBACK (mid=2)` (di subscriber: `B->C PUBLISH qos=1` -> `C->B PUBACK mid=151`) |
| Publikasi QoS 2 | `4 paket/pesan` (publisher–broker) | `C->B PUBLISH (qos=2)` -> `B->C PUBREC (mid=2)` -> `C->B PUBREL (mid=2)` -> `B->C PUBCOMP (mid=2)` |
| Crash LWT, Keep-Alive 10 s | `t_crash = 16,757 s` (`23:05:21.166`), paket terakhir `23:05:18.162`, `t_LWT = 23:05:33.898`, `Δt = 15,74 detik` dari paket terakhir (`12,73 detik` dari titik penghentian) | Pada putus jaringan senyap tanpa TCP FIN, broker menunggu timeout Keep-Alive lalu mengirim `unib/kel01-unib26/python-sim-01/status qos=1: {"node_id":"python-sim-01","status":"offline","reason":"lwt_unexpected_disconnect"}`. *(Catatan: penghentian paksa langsung di Windows tanpa menahan soket mengirim TCP FIN sehingga broker mendeteksi putus lebih cepat < 1 detik.)* |

## Tabel 3.2 — Retained dan persistent session

| Pengujian | Hasil / flag aktual | Analisis berdasarkan pengamatan |
|---|---|---|
| Subscriber baru setelah retained LWT | `message.retain = True` (`[RETAINED]`) | Subscriber baru (`clean_session=True`) langsung menerima pesan LWT `status="offline"` bertanda `[RETAINED]`. Setelah dihapus dengan payload kosong dan `retain=True`, subscriber baru tidak menerima pesan apa pun. |
| Persistent session, 4 pesan QoS 1 saat subscriber offline | `session_present = True`; pesan diterima = `4 pesan` | Broker mempertahankan sesi `tim01-kel01-unib26-ps4` beserta langganannya dan mengantrekan 4 pesan QoS 1 (`sequence` 1–4) hingga subscriber terhubung kembali. |
| Persistent session, pesan QoS 0 saat subscriber offline | `session_present = True`; pesan diterima = `0 pesan` | Broker tidak menyimpan atau mengantrekan pesan QoS 0 untuk subscriber yang sedang offline. |

## Analisis C1–C6

### C1 — QoS 2 dan penghapusan retained message

Jabat tangan QoS 2 terdiri dari **PUBLISH → PUBREC → PUBREL → PUBCOMP** secara berurutan untuk menjamin pengiriman tepat satu kali (*exactly-once*). Untuk menghapus *Retained Message* yang tersimpan permanen di broker, publisher mengirim pesan dengan **payload kosong (0 byte)** ke topik yang sama disertai bendera **`retain=true`**, misalnya `mosquitto_pub -h 127.0.0.1 -t "unib/kel01-unib26/python-sim-01/status" -r -n` (terbukti pada uji: subscriber baru tidak lagi menerima pesan retained setelah pembersihan).

### C2 — Penutupan sopan dibanding crash

Saat penutupan normal (`Ctrl+C` atau `client.disconnect()`), klien mengirim paket kontrol `DISCONNECT` sehingga broker menutup sesi secara wajar dan tidak menerbitkan pesan Will/LWT (terbukti pada subscriber status setelah eksekusi normal hanya menerima `status="online"`, tanpa `status="offline"`). Sebaliknya, pada mode `--crash-after 15`, klien berhenti tanpa `DISCONNECT`; jika jalur jaringan putus senyap (tanpa TCP FIN), broker baru mendeteksi koneksi mati setelah timer Keep-Alive terlampaui lalu menerbitkan payload LWT.

### C3 — Waktu LWT dan QoS efektif

Berdasarkan Tabel 3.1, waktu terpicunya LWT dari aktivitas paket terakhir klien adalah `Δt = 23:05:33.898 − 23:05:18.162 = 15,74 detik`, mendekati acuan teoritis standar OASIS `1,5 × Keep-Alive = 1,5 × 10 = 15,0 detik` (selisih ~0,74 detik dipengaruhi latensi jaringan internet dan penjadwalan timer broker). Adapun QoS efektif yang diterima subscriber mengikuti rumus `min(QoS_publish, QoS_subscribe)`: saat publisher mengirim `qos=2` dan subscriber berlangganan `qos=1`, pesan diterima oleh subscriber dengan `qos=1` (terbukti pada topik `unib/kel01-unib26/+/telemetry`).

### C4 — Pesan persistent QoS 0 dan QoS 1

Pada mode *Persistent Session* (`clean_session=False`), broker menyimpan daftar *subscription* serta antrean pesan untuk `client_id` tetap selama sesi belum direset dengan `clean_session=True`. Pada Tabel 3.2, `session_present=True` mengonfirmasi sesi lama dipulihkan: 4 pesan QoS 1 yang dikirim saat subscriber offline seluruhnya diantrekan dan terkirim saat reconnect, sedangkan 4 pesan QoS 0 tidak diantrekan (0 pesan diterima) karena spesifikasi MQTT tidak menjamin penyimpanan pesan QoS 0 bagi klien offline.

### C5 — Evaluasi Keep-Alive 2 detik pada sensor baterai

Menetapkan `Keep-Alive = 2 detik` pada seluruh sensor kebun kopi berbaterai 18650 **tidak tepat**. Meskipun deteksi LWT secara teori dapat lebih cepat (`≈ 1,5 × 2 = 3 detik`, belum termasuk jitter jaringan), klien harus mengirim `PINGREQ` dan menerima `PINGRESP` setiap 2 detik saat tidak ada trafik lain (hingga 43.200 siklus ping/hari) serta menjaga modul radio Wi-Fi aktif terus-menerus. Hal ini menguras energi baterai 18650 secara drastis. Untuk sensor kebun yang tidak membutuhkan deteksi kegagalan dalam hitungan 3 detik, sebaiknya gunakan `Keep-Alive` yang lebih panjang (misal 60–300 detik) atau pola bangun berkala (*deep sleep*) dengan status terjadwal.

### C6 — Peringatan kering otomatis dan desain topik PjBL

Firmware `src/main.cpp` telah dikompilasi sukses dengan PlatformIO (`RAM 14,4%`, `Flash 68,7%`). Ketika `soil_moisture_pct < 30.0`, ESP32 langsung menyalakan pompa lokal (`GPIO 26` HIGH) dan menyiapkan pesan JSON darurat ke `unib/kel01-unib26/esp32-kebun-01/alert` dengan `retain=false`. Histeresis pemulihan pada `>= 35.0%` mencegah relai/pompa berkedip di sekitar ambang 30%. Selama otomasi kering aktif, perintah `OFF` manual tidak mematikan pompa; pompa kembali mati saat kelembapan `>= 35.0%` apabila tidak ada perintah `ON` manual. Wokwi terhubung ke `broker.hivemq.com:1883` karena lingkungan cloud Wokwi tidak dapat menjangkau `127.0.0.1` lokal komputer. Dokumen desain topik PjBL tercantum pada [docs/desain-topik-mqtt.md](desain-topik-mqtt.md).

> **Catatan bukti visual:** Screenshot antarmuka simulasi Wokwi di VS Code dan MQTT Explorer belum dapat diambil langsung dari sesi terminal latar belakang; ruang gambar telah disiapkan pada dokumen Word/PDF laporan untuk ditempel sebelum pengumpulan akhir.

## Kesimpulan

1. Pengujian protokol MQTT terhadap `broker.hivemq.com:1883` membuktikan secara nyata perbedaan jabat tangan QoS 0 (1 paket tanpa ACK), QoS 1 (2 paket `PUBLISH–PUBACK`), dan QoS 2 (4 paket `PUBLISH–PUBREC–PUBREL–PUBCOMP`), serta penurunan QoS efektif menjadi `min(QoS_pub, QoS_sub)`.
2. Mekanisme *Retained Message* dan penghapusannya dengan payload kosong `retain=true` berfungsi sesuai spesifikasi MQTT 3.1.1, sementara *Persistent Session* (`clean_session=False`, `session_present=True`) mengantrekan 4 pesan QoS 1 saat offline dan membuang pesan QoS 0.
3. Penutupan normal (`DISCONNECT`) tidak memicu LWT, sedangkan pemutusan mendadak tanpa `DISCONNECT` pada simulasi putus jaringan senyap (`Keep-Alive = 10 s`) memicu LWT setelah `Δt = 15,74 detik` dari paket terakhir klien (`≈ 1,5 × T_KA`).
4. Firmware ESP32 pada `src/main.cpp` terkompilasi tanpa galat dan mengimplementasikan kontrol pompa via MQTT, LWT, serta pengaman lokal C6 (`soil_moisture_pct < 30,0%` dengan histeresis `35,0%`).
