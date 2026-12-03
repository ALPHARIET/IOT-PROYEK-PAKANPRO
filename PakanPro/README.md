# Timbangan Pakan ESP32 DevKit

Program untuk timbangan pakan dengan ESP32 DevKit, modul HX711 dan load cell 5 kg, serta buzzer. Hasil berat dan status ditampilkan melalui Serial Monitor; rangkaian ini tidak menggunakan OLED atau tombol TARE. Tara dilakukan otomatis saat ESP32 dinyalakan. Kirim `T` dari Serial Monitor untuk menara ulang.

## Sambungan

| Dari | Ke |
| --- | --- |
| Load cell E+ | HX711 E+ |
| Load cell E- | HX711 E- |
| Load cell A- | HX711 A- |
| Load cell A+ | HX711 A+ |
| HX711 VCC | ESP32 3V3 |
| HX711 GND | ESP32 GND |
| HX711 DT / DOUT | ESP32 GPIO 18 |
| HX711 SCK / CLK | ESP32 GPIO 19 |
| PAS-0023 positif (+) | ESP32 3V3 |
| PAS-0023 negatif (-) | Kolektor transistor NPN (misalnya 2N2222) |
| Emitor transistor | ESP32 GND |
| Basis transistor | ESP32 D2 (GPIO2) melalui resistor 820 Ω |

Semua pin GND harus tersambung bersama. Nama terminal load cell/HX711 mengikuti tulisan pada modul; skema ini tidak mengandalkan warna kabel.

## Mengunggah dengan Arduino IDE

1. Pasang dukungan board ESP32 melalui Boards Manager Arduino IDE.
2. Buka `sketch.ino`.
3. Pasang **HX711 Arduino Library** oleh Bogde lewat Library Manager.
4. Sambungkan ESP32 dengan kabel USB data.
5. Pilih board **ESP32 Dev Module** dan port COM yang muncul.
6. Klik **Upload**. Jika proses berhenti pada `Connecting...`, tahan tombol BOOT pada ESP32 hingga proses upload dimulai.
7. Buka Serial Monitor pada baud rate **115200** untuk melihat berat dan status.

## Kalibrasi

`FAKTOR_KALIBRASI` saat ini `165484.0`, dihitung dari RAW sekitar 82742 dengan asumsi beban uji tepat 500 g. Jika massa uji berbeda, kalibrasikan lagi dengan massa yang diketahui. Buzzer mengeluarkan nada terus ketika berat di bawah 200 g dan berhenti pada 200 g atau lebih. Untuk menara nampan, pasang nampan kosong, lalu nyalakan board atau kirim `T` dari Serial Monitor. Isi nampan harus kosong saat tara dilakukan.

## Notifikasi Telegram di ESP32 fisik

ESP32 mengirim satu pesan jika berat bertahan di bawah 200 g selama 15 detik. Setelah berat bertahan minimal 200 g selama 5 detik, notifikasi siap dikirim lagi saat stok turun. Waktu tunggu 15 detik juga berlaku setelah tara, jadi pasang pakan setelah muncul pesan `Tara selesai`. Jika Wi-Fi putus, ESP32 menunggu sambungan kembali. Jika pengiriman gagal, ESP32 mencoba lagi selama pakan masih rendah. Timbangan dan buzzer tetap bekerja saat Telegram belum dikonfigurasi.

1. Buka [@BotFather](https://t.me/BotFather), kirim `/newbot`, lalu simpan token yang diberikan. Buka chat pribadi dengan bot baru dan tekan **Start**.
2. Untuk melihat ID chat, jalankan blok berikut di PowerShell. Masukkan token saat diminta, lalu salin angka yang ditampilkan. Jika hasil kosong, kirim pesan baru ke bot dan ulangi. Gunakan bot khusus untuk timbangan agar `getUpdates` tidak bentrok dengan aplikasi bot lain.

   ```powershell
   $token = Read-Host "Token bot Telegram" -AsSecureString
   $bot = [pscredential]::new("telegram", $token)
   try {
       $updates = Invoke-RestMethod ("https://api.telegram.org/bot{0}/getUpdates" -f $bot.GetNetworkCredential().Password) -ErrorAction Stop
       $updates.result | ForEach-Object { $_.message.chat } |
           Where-Object { $_.type -eq "private" } | Select-Object -ExpandProperty id -Unique
   } catch {
       Write-Host "Gagal mengambil ID chat. Cek token dan sambungan internet."
   } finally {
       Remove-Variable token,bot,updates -ErrorAction SilentlyContinue
   }
   ```

3. Salin `telegram_secrets.example.h` menjadi `telegram_secrets.h` di folder yang sama dengan `sketch.ino`. Isi nama dan sandi Wi-Fi **2,4 GHz**, token bot, dan ID chat di dalam tanda kutip. Simpan file itu secara lokal karena berisi kredensial.
4. Unggah environment **esp32dev**, lalu buka Serial Monitor pada **115200 baud**. Tunggu pesan `Telegram: notifikasi terkirim.` saat berat rendah. Gunakan nampan kosong selama tara.

## PlatformIO dan Wokwi

Konfigurasi PlatformIO memakai board `esp32dev`. File `diagram.json` menggambarkan koneksi simulasi yang sama. HX711 virtual Wokwi mencakup model load cell; pada perangkat fisik load cell disambungkan langsung ke terminal HX711.

Untuk simulasi di VS Code, build environment `wokwi` (`pio run -e wokwi`), lalu pilih **Wokwi: Start Simulator**. Environment ini memakai kalibrasi virtual 420 hitungan/kg. Mulai dengan beban 0 kg dan tunggu tara selesai. Pada 0,1 kg buzzer seharusnya berbunyi terus dan pada 0,2 kg buzzer seharusnya berhenti. Gunakan environment `esp32dev` saat mengunggah ke board fisik.
