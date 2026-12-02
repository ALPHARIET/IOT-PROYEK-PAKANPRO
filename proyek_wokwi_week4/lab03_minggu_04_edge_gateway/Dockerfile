FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY telemetry_pb2.py store_and_forward.py gateway_service.py ./

# Jalan sebagai pengguna biasa; grup dialout memberi izin membuka port serial.
RUN useradd --create-home --groups dialout gateway \
    && mkdir -p /app/data \
    && chown gateway:gateway /app/data
USER gateway

CMD ["python", "gateway_service.py"]
