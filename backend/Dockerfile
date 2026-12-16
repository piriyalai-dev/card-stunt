FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive

WORKDIR /app

# System deps: libpq-dev สำหรับ asyncpg, build-essential สำหรับ bcrypt/cffi
# Pillow ใช้ FriBidi ตอนวาดสระและวรรณยุกต์ไทยใน PDF ผ่าน Raqm
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libfribidi0 \
    curl \
    qpdf \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# /data/media ต้องมีอยู่และเป็นของ appuser ก่อน mount named volume
# (Docker จะ copy ownership ของ mountpoint ลง volume เปล่าให้)
RUN adduser --disabled-password --gecos "" appuser && \
    mkdir -p /data/media /data/exports && \
    chown -R appuser /app /data
USER appuser

COPY --chown=appuser:appuser . .

# commit ที่ build image นี้ — pull_all.sh / setup.sh ส่ง IMAGE_TAG เข้ามา
# วางหลัง COPY เพื่อให้ชั้น apt/pip cache ไม่แตกทุก commit
ARG GIT_SHA=unknown
ENV GIT_SHA=${GIT_SHA}
LABEL xyz.singto1597.pixelstand.stand-writer-contract="031"

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
