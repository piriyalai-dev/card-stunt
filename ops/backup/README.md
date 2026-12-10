# ops/backup — สำรองข้อมูลและซ้อมกู้คืน (Pixel Stand)

ชุดสคริปต์นี้อยู่ **ใน repo** เพื่อให้ย้ายเครื่องแล้วติดตั้งใหม่ได้ทันที
ไม่ต้อง sudo — ใช้เฉพาะ `docker` (user อยู่ใน group `docker`)

โครงเดียวกับ pirivoice `ops/backup/` · **multi-env**: อ่าน `ENV_NAME` จาก `.env`
ของ checkout นั้นเอง (`pixelstand_production` / `pixelstand_staging`) แล้วแยกโฟลเดอร์
backup ตาม env — รันจาก checkout ไหนก็ได้ ไม่ต้องส่งชื่อ env

| ไฟล์ | ใช้ทำอะไร | รันเมื่อไหร่ |
|---|---|---|
| `backup.sh` | pg_dump → media tar → retention → offsite (rclone) | cron วันละครั้ง |
| `check_disk.sh` | ดิสก์ 80/90% · อายุ backup · docker df · rclone quota | cron ทุกชั่วโมง |
| `restore.sh --dump …` | **ซ้อมกู้** บน scratch DB + scratch media (ไม่แตะของจริง) | ก่อนขึ้น production / เดือนละครั้ง |
| `purge_media.sh [--apply]` | ลบ reference/thumbnail ที่ soft-delete เกิน 30 วัน + orphan | cron วันละครั้ง (ใช้ `--apply`) |
| `../../backend/scripts/verify_media.py` | เทียบ path ใน DB กับไฟล์จริง | เรียกผ่าน `restore.sh` |

## ลำดับที่สำคัญ

1. **pg_dump ก่อน media เสมอ** — ไฟล์รูปถูกเขียนแบบ atomic และแถว DB ถูก INSERT
   หลังไฟล์อยู่ครบ ⇒ dump ที่ถ่ายก่อน tar ไม่มีทางอ้างรูปที่ "ยังไม่เกิด"
2. **offsite ไม่มี config = WARN + exit 0** — local backup ต้องไม่ล้มเพราะ rclone
   ยังไม่พร้อม · แต่ถ้ามี config แล้วอัปโหลดล้ม → exit 3 (cron เห็นว่าผิด)
3. **ชื่อ container/volume ผูกกับ `ENV_NAME`** — `${ENV_NAME}_infra_db`,
   `${ENV_NAME}_app_backend`, `${ENV_NAME}_media_data` (ดู `docker-compose.*.yml`)

## 1) ติดตั้ง cron (ไม่ต้อง sudo)

บน deploy host (`piriyalai-prod`, user `prscportal`) `crontab -e` แล้วเพิ่ม:

```cron
# Pixel Stand — backup production (03:00) / staging (อาทิตย์ 04:30)
# ⚠️ ไม่ต้องใส่ชื่อ env: สคริปต์อ่าน ENV_NAME จาก .env ของ checkout นั้นเอง
#    (พิมพ์ชื่อผิด เช่น "production" ทั้งที่ .env เป็น "pixelstand_production" → หา container ไม่เจอ)
0 3 * * *   /home/prscportal/pixel/prod/ops/backup/backup.sh >> /home/prscportal/backups/pixel/backup.log 2>&1
30 4 * * 0  /home/prscportal/pixel/test/ops/backup/backup.sh >> /home/prscportal/backups/pixel/backup-staging.log 2>&1
# เฝ้าดิสก์ทุกชั่วโมง (:45 — หลบ :15 ของ pirivoice)
45 * * * *  /home/prscportal/pixel/prod/ops/backup/check_disk.sh >> /home/prscportal/backups/pixel/disk.log 2>&1
# purge รูปที่ลบเกิน 30 วัน + orphan (05:30)
30 5 * * *  /home/prscportal/pixel/prod/ops/backup/purge_media.sh --apply >> /home/prscportal/backups/pixel/purge.log 2>&1
```

> ⚠️ cron มี PATH แคบ — สคริปต์เรียก `docker`, `find`, `tar`, `flock` จาก `/usr/bin`
> ทั้งหมด ถ้าย้าย path ของ repo ต้องแก้ cron ตาม

ผลลัพธ์: `~/backups/pixel/<ENV_NAME>/{db,media}/` + log ที่ `~/backups/pixel/*.log`
(retention 30 วัน)

## 2) Offsite Google Drive (rclone — owner ทำครั้งเดียว)

ใช้ remote `gdrive` ตัวเดียวกับ pirivoice (config อยู่ที่ `~/.config/rclone/rclone.conf`)
ปลายทาง `gdrive:PixelStandBackup/<ENV_NAME>` — ต่างจาก pirivoice แค่โฟลเดอร์ปลายทาง

```bash
docker run --rm --user "$(id -u):$(id -g)" \
  -v ~/.config/rclone:/config/rclone -e RCLONE_CONFIG=/config/rclone/rclone.conf -e HOME=/tmp \
  rclone/rclone:1.68.1 mkdir gdrive:PixelStandBackup
```

> ⚠️ mount **โฟลเดอร์** config แบบ read-write และรันด้วย uid ของเจ้าของ — rclone ต้อง
> refresh OAuth token แล้วเขียน `rclone.conf` กลับ
> ⚠️ `rclone copy` **ไม่ใช่ sync** และยังไม่ลบไฟล์เก่าฝั่ง remote — ดู `rclone about` เป็นระยะ

## 3) รันมือหนึ่งรอบ

```bash
cd /home/prscportal/pixel/prod
./ops/backup/backup.sh          # อ่าน ENV_NAME จาก .env ของ checkout นี้
tail -n 30 ~/backups/pixel/backup.log
```

## 4) ซ้อมกู้คืน (restore drill)

```bash
cd /home/prscportal/pixel/test  # หรือ prod — ใช้ DB scratch ของ env นั้น

ENV_NAME=$(grep -E '^ENV_NAME=' .env | cut -d= -f2-)
./ops/backup/restore.sh \
  --dump  "$(ls -t ~/backups/pixel/$ENV_NAME/db/*.dump | head -1)" \
  --media "$(ls -t ~/backups/pixel/$ENV_NAME/media/*.tgz | head -1)"
```

สิ่งที่สคริปต์ทำ:

1. สร้าง DB ชั่วคราว `<db>_drill_<timestamp>` ใน Postgres container เดียวกัน
2. `pg_restore --exit-on-error`
3. แตก media ลง `/tmp/pixelstand-restore-*`
4. รัน `verify_media.py` ใน container ของ backend image (อ่าน DB scratch + media ที่แตก)
5. ลบ scratch ทั้งหมด (เว้นแต่ `--keep`)

**ผ่าน** = `✅ ไม่มีไฟล์ขาด` และ exit 0
**ไม่ผ่าน** = รายการไฟล์ที่ขาด/orphan + exit 1 — **อย่าลบแถว DB อัตโนมัติ**
ให้ตรวจก่อนว่ากู้ dump กับ media มาจากเวลาเดียวกันหรือไม่

## 5) ตรวจสุขภาพประจำ

```bash
./ops/backup/check_disk.sh                  # 0 = ปกติ/เตือน · 1 = วิกฤต
CHECK_PATHS="/" BACKUP_ENVS="pixelstand_production" ./ops/backup/check_disk.sh
```

- `ALERT WARN` = 80% / backup เก่า / ไม่พบ backup ของ env นั้น
- `ALERT CRITICAL` = 90% หรือ dump ล่าสุดเก่ากว่า `BACKUP_MAX_AGE_HOURS` (default 30)

## 6) purge (ลบจริง)

```bash
./ops/backup/purge_media.sh             # dry-run — แสดงสิ่งที่จะลบ
./ops/backup/purge_media.sh --apply     # ลบจริง (นี่คือที่ cron เรียก)
```

- แถว `stunts` ที่ `deleted_at` เกิน `MEDIA_PURGE_AFTER_DAYS` (default 30) → ลบแถว **ก่อน** แล้วลบไฟล์
- ไฟล์ orphan ที่เก่ากว่า `--orphan-age-hours` (default 24) → ลบ (กันชนกับ upload ที่ยังไม่ commit)
- ทุกไฟล์ใต้ `media_data` ถูก tar ออกจาก `backup.sh` เหมือนกัน

## 7) สิ่งที่ backup **ไม่รวม**

- ไฟล์ `.env` (มีความลับ) — สำรองด้วยวิธีอื่นที่ปลอดภัย
- Docker images / build cache — สร้างใหม่ได้จาก `pull_all.sh`
- ไฟล์ใน `media/tmp/` — ไฟล์ชั่วคราวระหว่างประมวลผล (`--exclude=./tmp`)
