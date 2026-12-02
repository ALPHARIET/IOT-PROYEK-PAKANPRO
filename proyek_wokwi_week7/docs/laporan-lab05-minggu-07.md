# Laporan Praktikum Minggu 7 (Lab-5): CoAP dan Benchmarking Protokol

## BAB I: PENDAHULUAN

### 1.1 Latar Belakang

Perangkat IoT di lapangan sering memakai jaringan yang lambat dan mudah kehilangan paket. Pilihan protokol menentukan berapa lama data sampai, berapa banyak yang hilang, dan seberapa cepat baterai habis. HTTP mudah dipakai tetapi besar. MQTT ringan tetapi memerlukan broker. CoAP (RFC 7252) dirancang khusus untuk perangkat kecil dan berjalan di atas UDP.

Praktikum Minggu Ke-7 (Lab-5) membuat server dan klien CoAP, lalu membandingkan HTTP, MQTT, dan CoAP pada tiga kondisi jaringan: normal, sedang, dan buruk. Hasil pengukuran dipakai untuk memilih protokol berdasarkan bukti.

### 1.2 Tujuan Praktikum

1. Membuat dan menguji server/klien CoAP dengan aiocoap: Resource Discovery, pesan CON/NON, kendali aktuator PUT, dan Observe (RFC 7641).

2. Membandingkan HTTP/1.1, MQTT (QoS 0/1), dan CoAP (CON/NON) pada jaringan yang terganggu.

3. Menyajikan tabel dan grafik Mean, P50, P95 RTT, Delivery Ratio, dan ukuran header, lalu menyusun rekomendasi protokol.

### 1.3 Alat dan Bahan

Alat dan bahan dirangkum pada Tabel 1.1.

*Tabel 1.1 Alat dan Bahan beserta Padanannya*

| No | Pada Modul | Yang Digunakan | Fungsi |
|---|---|---|---|
| 1 | Docker Compose (4 kontainer) | Proses langsung di Windows 11 (tanpa Docker) | Menjalankan server dan klien |
| 2 | http-server FastAPI | FastAPI 0.165.0 + uvicorn | Server HTTP port 8000 |
| 3 | Mosquitto | mini_broker.py (broker uji Python) | Broker MQTT port 1883 |
| 4 | coap-server aiocoap | aiocoap 0.4.17 | Server CoAP UDP port 5683 |
| 5 | tc netem | net_emulator.py (emulasi) | Menunda dan membuang paket |
| 6 | matplotlib | matplotlib 3.11.2, Python 3.15.2 | Membuat grafik |

## BAB II: DASAR TEORI

### 2.1 CoAP (RFC 7252): Pesan CON dan NON

CoAP memakai metode seperti HTTP (GET, POST, PUT, DELETE), tetapi pesannya biner dan berjalan di atas UDP. Header dasarnya hanya 4 byte.

- CON (Confirmable): pengirim menunggu ACK. Jika ACK tidak datang dalam 2 sampai 3 detik, pesan dikirim ulang dan waktu tunggunya dilipatduakan.

- NON (Non-confirmable): pesan dikirim sekali tanpa ACK dan tanpa kirim ulang. Jika hilang, pesan tidak diulang.

### 2.2 Resource Discovery (RFC 6690) dan Observe (RFC 7641)

Resource Discovery memungkinkan klien bertanya daftar resource melalui GET /.well-known/core. Observe memungkinkan klien berlangganan ke satu resource. Setelah itu, server mengirim notifikasi sendiri setiap kali nilainya berubah.

### 2.3 HTTP/1.1 dan MQTT

HTTP dan MQTT berjalan di atas TCP. TCP harus membuka koneksi dulu (handshake) dan otomatis mengirim ulang data yang hilang. HTTP Close membuka koneksi baru setiap pesan, sedangkan Keep-Alive memakai koneksi yang sama berulang kali.

MQTT mempertahankan satu koneksi ke broker. Pada QoS 0 pesan dikirim tanpa balasan. Pada QoS 1 broker membalas PUBACK.

### 2.4 Ukuran Kinerja

- RTT: waktu dari pesan dikirim sampai balasan diterima.

- P50: nilai tengah. Separuh pesan lebih cepat dari nilai ini.

- P95: 95% pesan lebih cepat dari nilai ini. Angka ini menunjukkan kasus terburuk yang masih sering terjadi.

- Delivery Ratio: persentase pesan yang berhasil dalam batas 4,5 detik.

## BAB III: METODOLOGI

### 3.1 Topologi Pengujian

Topologi yang dipakai ditunjukkan pada Gambar 3.1.

![Gambar 3.1 Topologi Pengujian dengan Emulator Jaringan](img/topologi.png)

*Gambar 3.1 Topologi Pengujian dengan Emulator Jaringan*

Docker dan tc netem tidak tersedia di laptop uji. Karena itu, ketiga server dijalankan langsung di Windows dan gangguan jaringan ditiru oleh program net_emulator.py. Jenis setiap hasil ditunjukkan pada Tabel 3.1.

*Tabel 3.1 Jenis Hasil pada Setiap Bagian Laporan*

| Bagian | Jenis Hasil |
|---|---|
| Discovery, GET, PUT, Observe, dan resource baterai C6 | Uji nyata dengan aiocoap, tanpa Docker |
| RTT dan Delivery Ratio skenario A, B, dan C | Pengukuran nyata melalui emulasi jaringan, bukan tc netem |
| Dockerfile dan docker-compose.yml | Sudah ditulis, belum dijalankan |

### 3.2 Cara Kerja Emulator

Sama seperti netem pada eth0 klien, hanya arah klien ke server yang diganggu.

- UDP (CoAP): paket benar-benar ditunda dan dibuang secara acak.

- TCP (HTTP dan MQTT): program tidak dapat membuang segmen TCP. Kehilangan paket ditiru sebagai waktu kirim ulang: 1 detik untuk SYN, dan RTT + 200 ms untuk data. Keduanya berlipat dua jika hilang lagi.

Akibatnya, angka HTTP dan MQTT pada skenario B dan C adalah hasil model, sehingga dapat berbeda dari tc netem yang sebenarnya.

### 3.3 Prosedur Eksperimen

1. Eksperimen 1: Menjalankan coap_server.py, lalu menguji discovery, GET CON/NON, PUT sirene, dan Observe dengan coap_client_demo.py.

2. Eksperimen 2: Menjalankan benchmark_protocols.py pada tiga skenario dengan 100 sampel per protokol, payload 60 byte, dan batas tunggu 4,5 detik. Modul mensyaratkan minimal 30 sampel.

3. Eksperimen 3: Membuat grafik dengan plot_results.py dan menambahkan resource /sensor/battery (C6).

*Tabel 3.2 Skenario Gangguan Jaringan*

| Skenario | Delay | Packet Loss |
|---|---|---|
| A (baseline) | 0 ms | 0% |
| B (seluler menengah) | 100 ms ± 20 ms | 5% |
| C (sinyal buruk) | 200 ms ± 50 ms | 15% |

RTT MQTT QoS 0 diukur dari pesan dikirim sampai pesan yang sama kembali melalui langganan, karena QoS 0 tidak memiliki balasan. RTT MQTT QoS 1 diukur sampai PUBACK.

### 3.4 Tambahan: Rangkaian Pos Pantau Air pada Wokwi

Rangkaian ini adalah tambahan di luar modul dan tidak memengaruhi hasil benchmarking. Susunannya ditunjukkan pada Gambar 3.2 dan alokasi pinnya pada Tabel 3.3.

![Gambar 3.2 Rangkaian Pos Pantau Air pada Simulator Wokwi](img/rangkaian_wokwi.png)

*Gambar 3.2 Rangkaian Pos Pantau Air pada Simulator Wokwi*

*Tabel 3.3 Alokasi Pin Rangkaian Pos Pantau Air*

| Komponen | Pin Komponen | Pin ESP32 | Fungsi |
|---|---|---|---|
| Sensor jarak HC-SR04 | TRIG / ECHO | GPIO 23 / GPIO 22 | Mengukur tinggi air |
| LED merah + resistor 220 Ω | Anoda | GPIO 4 | Sirene peringatan |
| Potensiometer | SIG | GPIO 34 (ADC1) | Meniru tegangan baterai |
| HC-SR04 / Potensiometer | VCC / GND | 3V3 / GND | Catu daya |

Alur datanya: ESP32 mengirim JSON lewat serial setiap 3 detik. Program wokwi_bridge.py di laptop meneruskannya ke server CoAP dengan POST /sensor/water, lalu membaca /actuator/siren dan mengirim perintah ON atau OFF ke ESP32. LED juga menyala jika air mencapai 150 cm.

Program wokwi_bridge.py sudah diuji dengan serial tiruan: empat data diterima server dengan kode 2.01 Created. Program ESP32 belum dijalankan di Wokwi; Gambar 3.2 hanya menampilkan susunan rangkaian.

## BAB IV: HASIL DAN PEMBAHASAN

### 4.1 Eksperimen 1: CoAP Discovery, GET, PUT, dan Observe

Hasil uji GET dan PUT:

```text
$ python coap_client_demo.py --mode get
GET /sensor/water [CON] -> 2.05 Content (1.9 ms)
{"seq":1,"water_cm":138.4}

$ python coap_client_demo.py --mode get --non
GET /sensor/water [NON] -> 2.05 Content (4.2 ms)
{"seq":1,"water_cm":138.4}

$ python coap_client_demo.py --mode put --payload ON
PUT /actuator/siren [CON] -> 2.04 Changed (2.2 ms)
{"siren":"ON"}
```

Hasil uji Observe:

```text
$ python coap_client_demo.py --mode observe --count 5
[OBS AWAL] {"seq":1,"water_cm":138.4} observe=0
[OBS PUSH] + 0.04 s {"seq":2,"water_cm":155.7} observe=1
[OBS PUSH] + 3.06 s {"seq":3,"water_cm":169.3} observe=2
[OBS PUSH] + 6.06 s {"seq":4,"water_cm":164.4} observe=3
[OBS PUSH] + 9.07 s {"seq":5,"water_cm":153.4} observe=4
[OBS PUSH] +12.08 s {"seq":6,"water_cm":125.2} observe=5
```

- GET berhasil dengan pesan CON maupun NON.

- PUT mengubah sirene menjadi ON dengan kode 2.04 Changed.

- Notifikasi [OBS PUSH] datang sendiri setiap 3 detik dengan nomor observe yang terus naik.

### 4.2 Eksperimen 2: Benchmarking Tiga Skenario

*Tabel 4.1 Hasil Skenario A dan Skenario B (Tabel 3.1 Modul), Emulasi*

| Protokol | A: P50 (ms) | A: P95 (ms) | B: Sukses | B: P50 (ms) | B: P95 (ms) |
|---|---|---|---|---|---|
| HTTP POST (Close) | 10,20 | 18,76 | 100% | 225,2 | 580,9 |
| HTTP POST (Keep-Alive) | 5,70 | 9,89 | 100% | 116,7 | 401,5 |
| MQTT QoS 0 | 0,28 | 0,43 | 100% | 111,6 | 128,7 |
| MQTT QoS 1 | 0,30 | 0,49 | 100% | 111,5 | 128,3 |
| CoAP CON | 0,79 | 1,26 | 99% | 111,7 | 1.811,0 |
| CoAP NON | 0,71 | 1,16 | 95% | 106,4 | 128,0 |

*Tabel 4.2 Hasil Skenario C: Loss 15%, Delay 200 ms ± 50 ms (Tabel 3.2 Modul), Emulasi*

| Protokol | Sukses | Mean (ms) | P50 (ms) | P95 (ms) | AppHdr (B) |
|---|---|---|---|---|---|
| HTTP POST (Close) | 99% | 779,3 | 470,9 | 1.772,2 | ≈ 185 |
| HTTP POST (Keep-Alive) | 100% | 327,0 | 224,3 | 654,8 | ≈ 185 |
| MQTT QoS 0 | 100% | 302,3 | 222,6 | 638,2 | ≈ 32 |
| MQTT QoS 1 | 100% | 281,4 | 223,1 | 641,2 | ≈ 34 |
| CoAP CON | 96% | 779,3 | 223,8 | 3.132,6 | ≈ 18 |
| CoAP NON | 82% | 204,6 | 203,3 | 249,6 | ≈ 18 |

- Tanpa gangguan (A), semua pesan berhasil. HTTP paling lambat (P50 10,2 ms), sedangkan CoAP dan MQTT di bawah 1 ms.

- Pada skenario B, P50 HTTP Close (225 ms) sekitar dua kali CoAP CON (112 ms), karena HTTP Close harus membuka koneksi dulu.

- Pada skenario C, CoAP NON hanya berhasil 82% karena pesan yang hilang tidak dikirim ulang.

- Mean HTTP Close dan CoAP CON pada skenario C sama-sama 779,3 ms secara kebetulan. Data mentahnya berbeda: HTTP Close lambat merata, sedangkan CoAP CON cepat tetapi sesekali sangat lambat.

- Nilai header (AppHdr) adalah perkiraan dari modul, bukan hasil pengukuran.

### 4.3 Eksperimen 3: Grafik Perbandingan

Grafik P50/P95 dan Delivery Ratio ditampilkan pada Gambar 4.1 dan Gambar 4.2 sebagai jawaban C3.

![Gambar 4.1 Perbandingan P50 dan P95 RTT pada Skenario A, B, dan C](img/grafik_p50_p95.png)

*Gambar 4.1 Perbandingan P50 dan P95 RTT pada Skenario A, B, dan C*

![Gambar 4.2 Perbandingan Delivery Ratio pada Skenario A, B, dan C](img/grafik_delivery_ratio.png)

*Gambar 4.2 Perbandingan Delivery Ratio pada Skenario A, B, dan C*

### 4.4 Jawaban Pertanyaan Analisis (Level C1 – C6)

#### C1 – Mengingat: Resource Discovery

**Pertanyaan: Lampirkan keluaran Resource Discovery (GET /.well-known/core) dan jelaskan makna atribut obs, ct=50, serta rt sesuai standar RFC 6690 dan RFC 7252!**

**Jawaban:**

```text
$ python coap_client_demo.py --mode discover
GET /.well-known/core [CON] -> 2.05 Content (3.4 ms)
</.well-known/core>;ct="40",
</sensor/water>;title="Water Sensor";rt="unib.sensor.water";obs="";ct="50",
</sensor/battery>;title="Battery Sensor";rt="unib.sensor.battery";ct="50",
</actuator/siren>;title="Siren Actuator";rt="unib.actuator.siren";ct="50"
```

- obs: resource dapat di-observe, artinya klien boleh berlangganan notifikasi.

- ct=50: format isi resource. Angka 50 adalah kode Content-Format untuk application/json.

- rt: jenis resource (resource type), misalnya unib.sensor.water. Klien memakainya untuk mencari sensor yang tepat.

#### C2 – Memahami: Cara Kerja Observe

**Pertanyaan: Jelaskan bagaimana mekanisme CoAP Observe (RFC 7641) mampu mendorong notifikasi periodik setiap 3 detik di atas protokol UDP tanpa memerlukan broker terpusat seperti MQTT!**

**Jawaban:**

1. Klien mengirim GET dengan opsi Observe = 0 dan sebuah token. Artinya klien mendaftar sebagai pengamat.

2. Server menyimpan alamat IP, port, dan token klien. Server sendiri yang menjadi pencatat pelanggan, sehingga broker tidak diperlukan.

3. Setiap 3 detik server memanggil updated_state(). Server lalu mengirim pesan 2.05 Content dengan token yang sama ke setiap pengamat.

4. Nomor Observe naik pada setiap notifikasi. Klien memakainya untuk mengenali notifikasi yang datang terlambat atau tidak urut.

5. Langganan berhenti jika klien mengirim Observe = 1, membalas RST, atau tidak menjawab notifikasi CON.

#### C3 – Menerapkan: Grafik P50/P95 dan Delivery Ratio

**Pertanyaan: Berdasarkan data benchmark_results.csv, buatlah dua grafik batang terpisah menggunakan Python (matplotlib): (a) perbandingan P50 vs P95 RTT (ms) dan (b) Delivery Ratio (%) pada ketiga skenario A, B, dan C!**

**Jawaban:**

Grafik (a) ada pada Gambar 4.1 dan grafik (b) pada Gambar 4.2. Kode pembuatnya ada pada Lampiran C. Pada Gambar 4.1, skala tiap panel berbeda karena RTT skenario A jauh lebih kecil daripada B dan C.

#### C4 – Menganalisis: Kinerja pada Loss 15%

**Pertanyaan: Bandingkan data Tabel 3.2 antara HTTP POST (Close), MQTT QoS 1, CoAP CON, dan CoAP NON pada kondisi loss 15% / delay 200 ms. Analisislah mengapa HTTP POST (Close) mengalami degradasi terparah dan mengapa P95 RTT CoAP CON melonjak drastis di atas 2.000 ms!**

**Jawaban:**

HTTP Close memiliki P50 tertinggi, yaitu 471 ms, dibanding MQTT QoS 1 223 ms, CoAP CON 224 ms, dan CoAP NON 203 ms. Penyebabnya, setiap pesan harus membuka koneksi TCP baru. Jika SYN hilang, TCP menunggu 1 detik sebelum mengirim ulang. Header dan isi juga dikirim sebagai bagian terpisah, sehingga peluang kena gangguan lebih besar.

P95 CoAP CON mencapai 3.133 ms, padahal P50-nya hanya 224 ms. Penyebabnya adalah ACK_TIMEOUT: jika pesan hilang, CoAP menunggu 2 sampai 3 detik sebelum mengirim ulang. Dengan loss 15%, sekitar 15 dari 100 pesan mengalaminya, sehingga P95 pasti terkena.

MQTT QoS 1 lebih stabil (P95 641 ms) karena koneksinya sudah terbuka dan TCP mengirim ulang data jauh lebih cepat daripada CoAP. CoAP NON tidak pernah menunggu kirim ulang, sehingga P95-nya rendah (250 ms), tetapi hanya 82% pesan berhasil.

Catatan: perilaku kirim ulang CoAP berasal dari aiocoap yang sebenarnya, sedangkan kirim ulang TCP berasal dari model emulator.

#### C5 – Mengevaluasi: Rekomendasi Protokol

**Pertanyaan: Berdasarkan seluruh bukti eksperimen Anda, rumuskan rekomendasi protokol beserta justifikasi kuantitatifnya untuk: (a) jaringan peringatan dini banjir DAS Air Bengkulu (latensi alarm < 3 s), dan (b) 1.000 sensor baterai 5 tahun di perkebunan terpencil berbasis NB-IoT!**

**Jawaban:**

(a) Peringatan dini banjir: MQTT QoS 1. Pada skenario terburuk, 100% pesan berhasil dengan P95 641 ms, jauh di bawah batas 3.000 ms. CoAP CON memiliki P95 3.133 ms dan keberhasilan 96%, sehingga melewati batas 3.000 ms. CoAP NON tidak dipilih karena alarm dapat hilang.

(b) 1.000 sensor NB-IoT: CoAP, dengan NON untuk data rutin dan CON untuk data penting. Satu pesan CoAP berukuran sekitar 78 B (60 B isi + 18 B header), MQTT QoS 1 94 B, dan HTTP 245 B. CoAP lebih kecil 68% daripada HTTP. CoAP juga tidak perlu menjaga koneksi, sehingga radio dapat lebih lama tidur dan baterai lebih hemat.

Contoh hitungan: jika setiap sensor mengirim tiap 15 menit, ada 1.000 × 96 × 30 = 2.880.000 pesan per bulan. Dibanding HTTP, CoAP menghemat 2.880.000 × 167 B ≈ 481 MB per bulan. Umur baterai 5 tahun tidak diukur dalam praktikum ini.

#### C6 – Mencipta: Resource /sensor/battery

**Pertanyaan: Modifikasilah coap_server.py dengan menambahkan resource baru /sensor/battery yang mendukung GET (mengembalikan tegangan baterai dan persentase daya) serta PUT untuk mengubah ambang batas peringatan baterai lemah (low_batt_v), lalu verifikasi kemunculannya pada /.well-known/core dan lampirkan kode beserta bukti pengujiannya!**

**Jawaban:**

Kode resource baterai:

```text
class BatteryResource(resource.Resource):
    """C6: GET membaca baterai, PUT mengubah ambang baterai lemah (low_batt_v)."""
    V_KOSONG, V_PENUH = 3.0, 4.2

    def __init__(self) -> None:
        super().__init__()
        self.battery_v = 3.72
        self.low_batt_v = 3.4

    def get_link_description(self) -> dict[str, str]:
        return {"title": "Battery Sensor", "rt": "unib.sensor.battery", "ct": "50"}

    def _status(self) -> dict:
        pct = (self.battery_v - self.V_KOSONG) / (self.V_PENUH - self.V_KOSONG) * 100
        return {"battery_v": self.battery_v, "battery_pct": round(pct, 1),
                "low_batt_v": self.low_batt_v, "low": self.battery_v < self.low_batt_v}

    async def render_get(self, request: aiocoap.Message) -> aiocoap.Message:
        return balas(aiocoap.CONTENT, self._status())

    async def render_put(self, request: aiocoap.Message) -> aiocoap.Message:
        try:
            nilai = float(json.loads(request.payload)["low_batt_v"])
        except (ValueError, KeyError, TypeError):
            return balas(aiocoap.BAD_REQUEST, {"error": "kirim JSON berisi low_batt_v"})
        if not self.V_KOSONG <= nilai <= self.V_PENUH:
            return balas(aiocoap.BAD_REQUEST, {"error": "low_batt_v harus 3.0 sampai 4.2"})
        self.low_batt_v = nilai
        return balas(aiocoap.CHANGED, self._status())
```

Bukti pengujian:

```text
$ python coap_client_demo.py --mode battery-get
GET /sensor/battery [CON] -> 2.05 Content (1.9 ms)
{"battery_v":3.72,"battery_pct":60.0,"low_batt_v":3.4,"low":false}

$ python coap_client_demo.py --mode battery-put --payload {"low_batt_v": 3.8}
PUT /sensor/battery [CON] -> 2.04 Changed (1.8 ms)
{"battery_v":3.72,"battery_pct":60.0,"low_batt_v":3.8,"low":true}

$ python coap_client_demo.py --mode battery-get
GET /sensor/battery [CON] -> 2.05 Content (1.7 ms)
{"battery_v":3.72,"battery_pct":60.0,"low_batt_v":3.8,"low":true}

$ python coap_client_demo.py --mode battery-put --payload {"low_batt_v": 9}
PUT /sensor/battery [CON] -> 4.00 Bad Request (2.0 ms)
{"error":"low_batt_v harus 3.0 sampai 4.2"}
```

- /sensor/battery muncul pada /.well-known/core (lihat jawaban C1).

- PUT 3,8 V mengubah ambang, dan status low menjadi true karena baterai 3,72 V.

- Nilai yang tidak masuk akal (9 V) ditolak dengan 4.00 Bad Request.

### 4.5 Ceklis Verifikasi Praktikum

*Tabel 4.3 Ceklis Verifikasi Laboratorium Lab-5 (Tabel 3.3 Modul)*

| No | Unjuk Kerja yang Diverifikasi Asisten Laboratorium | Status Uji Mandiri | Bukti Verifikasi |
|---|---|---|---|
| 1 | Empat kontainer Lab-5 aktif; uji /.well-known/core, PUT /actuator/siren, dan Observe berjalan tanpa galat. | Uji CoAP LULUS tanpa Docker; kontainer belum dijalankan | Subbab 4.1 & C1 |
| 2 | Eksperimen tc netem (Skenario A, B, C) dijalankan, data tersimpan ke CSV, dan aturan tc di-reset. | EMULASI (bukan tc netem); data CSV tersimpan | Tabel 4.1 & 4.2 |
| 3 | Grafik P50/P95 RTT & Delivery Ratio (C3) tersaji lengkap dan interpretasinya valid. | LULUS (data emulasi) | Gambar 4.1 & 4.2 |
| 4 | Resource baru C6 (/sensor/battery) terdaftar di /.well-known/core dan kode + laporan di-push ke Git. | LULUS | C1, C6 & repositori kelompok |

## BAB V: KESIMPULAN DAN SARAN

### 5.1 Kesimpulan

1. Server dan klien CoAP berhasil dibuat. Discovery, CON/NON, PUT, dan Observe setiap 3 detik berjalan tanpa galat.

2. Pada skenario C, MQTT QoS 1 paling seimbang: 100% berhasil dengan P95 641 ms.

3. CoAP NON cepat tetapi dapat kehilangan data (82% berhasil). CoAP CON lebih andal (96%), tetapi P95-nya 3.133 ms karena waktu tunggu kirim ulang.

4. MQTT QoS 1 direkomendasikan untuk peringatan banjir, sedangkan CoAP untuk sensor baterai NB-IoT.

5. Gangguan jaringan pada laporan ini adalah emulasi. Pengujian dengan Docker dan tc netem belum dilakukan.

### 5.2 Saran

1. Ulangi pengujian dengan Docker dan tc netem untuk memastikan hasil emulasi, terutama angka HTTP dan MQTT.

2. Turunkan ACK_TIMEOUT CoAP jika alarm harus cepat sampai, dengan memperhatikan risiko kemacetan jaringan.

3. Tambahkan DTLS pada CoAP dan TLS pada MQTT sebelum dipakai di lapangan, lalu ukur ulang kinerjanya.

## DAFTAR PUSTAKA

aiocoap. (t.t.). aiocoap Documentation. https://aiocoap.readthedocs.io/

Hartke, K. (2015). Observing Resources in the Constrained Application Protocol (CoAP) (RFC 7641). IETF. https://www.rfc-editor.org/rfc/rfc7641

Laboratorium Jaringan Komputer & Sistem Tertanam FT UNIB. (2026). Panduan Praktikum Minggu Ke-7 Teknologi Internet of Things: Server/Klien CoAP (aiocoap) & Benchmarking Tiga Protokol. Program Studi S1 Informatika, Fakultas Teknik, Universitas Bengkulu.

OASIS. (2014). MQTT Version 3.1.1. https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/mqtt-v3.1.1.html

Paxson, V., Allman, M., Chu, J., & Sargent, M. (2011). Computing TCP's Retransmission Timer (RFC 6298). IETF. https://www.rfc-editor.org/rfc/rfc6298

Shelby, Z. (2012). Constrained RESTful Environments (CoRE) Link Format (RFC 6690). IETF. https://www.rfc-editor.org/rfc/rfc6690

Shelby, Z., Hartke, K., & Bormann, C. (2014). The Constrained Application Protocol (CoAP) (RFC 7252). IETF. https://www.rfc-editor.org/rfc/rfc7252
