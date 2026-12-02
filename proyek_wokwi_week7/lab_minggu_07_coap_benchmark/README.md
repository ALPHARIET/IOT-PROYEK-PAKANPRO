# Lab-5 Minggu 7: CoAP dan Benchmarking Protokol

## Hasil uji di folder ini

Hasil di `hasil_uji/` diukur di laptop Windows **tanpa Docker**. Server HTTP, MQTT, dan CoAP
dijalankan sungguhan, tetapi gangguan jaringan **ditiru** oleh `uji_tanpa_docker/net_emulator.py`,
bukan `tc netem`. Broker MQTT yang dipakai adalah `mini_broker.py`, bukan Mosquitto.

## Cara 1: tanpa Docker (sekitar 15 menit)

```powershell
pip install -r requirements.txt
```

```powershell
python uji_tanpa_docker/jalankan_uji.py --samples 100
```

```powershell
python plot_results.py hasil_uji/benchmark_results.csv hasil_uji
```

## Cara 2: Docker dan tc netem (belum dijalankan)

```bash
docker compose up -d --build
docker exec -it lab5_bench_client python3 coap_client_demo.py --host coap-server --mode discover
docker exec -it lab5_bench_client python3 coap_client_demo.py --host coap-server --mode put --payload ON
docker exec -it lab5_bench_client python3 coap_client_demo.py --host coap-server --mode observe

# Skenario A
docker exec -it lab5_bench_client python3 benchmark_protocols.py --http-host http-server --mqtt-host mosquitto --coap-host coap-server --samples 30 --label "A_baseline_0loss_0ms"
# Skenario B
docker exec -it lab5_bench_client tc qdisc add dev eth0 root netem delay 100ms 20ms loss 5%
docker exec -it lab5_bench_client python3 benchmark_protocols.py --http-host http-server --mqtt-host mosquitto --coap-host coap-server --samples 30 --label "B_cellular_5loss_100ms"
# Skenario C
docker exec -it lab5_bench_client tc qdisc change dev eth0 root netem delay 200ms 50ms loss 15%
docker exec -it lab5_bench_client python3 benchmark_protocols.py --http-host http-server --mqtt-host mosquitto --coap-host coap-server --samples 30 --label "C_poor_15loss_200ms"
# Wajib: hapus aturan netem
docker exec -it lab5_bench_client tc qdisc del dev eth0 root
docker cp lab5_bench_client:/app/benchmark_results.csv ./benchmark_results.csv
```
