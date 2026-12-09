# Presence load test (Phase 6)

`load_presence.py` จำลองผู้ชม N คนต่อ event: เปิด SSE, ตอบ pong, รับ `live`/`sync`
แล้วส่ง cue ACK พร้อมเก็บ latency ของ advance → applied, pong, ACK, readiness

## เตรียม token

ต้องมี:
- **viewer tokens** — JSON array ของ access token ที่ user อยู่ใน roster ของ event
  (ถ้าใช้ token ซ้ำ identity จะถูกแชร์; จำนวน identity = tokens ที่ไม่ซ้ำ)
- **admin token** — ผู้มีสิทธิ์ `CONTROL_LIVE` สำหรับยิง advance และ poll readiness

สร้าง token ชั่วคราวบน staging จาก `JWT_SECRET` + `users.token_version` ได้
(ดู `scripts`/runbook ใน docs) แล้วเก็บไฟล์เป็น mode 600 — **ห้าม commit token**

## รัน

```bash
pip install aiohttp
python ops/loadtest/load_presence.py \
  --base-url https://pixel-api-test.pirivoice.com \
  --slug event --event-id 1 \
  --clients 300 --tokens-file /tmp/tokens.json \
  --advance-token "$ADMIN_TOKEN" \
  --duration 120 --advance-interval 2 \
  --json-out /tmp/load-result.json
```

ตัวเลือกอื่น:
- `--connect-window 10` กระจายการเชื่อมต่อช่วงเปิดหน้า
- `--warmup 15` รอ connection/probe ก่อนเริ่ม advance
- `--drain 3` ให้เวลารับ advance รอบสุดท้ายก่อนตัด connection
- `--no-pong` ไม่ตอบ probe — จำลอง timeout/event-wide congestion
- `--host-header pixel-api-test.pirivoice.com` ใช้กับ `--base-url http://127.0.0.1`
  เพื่อทดสอบผ่าน Traefik ตรง ๆ (ตัด tunnel/อินเทอร์เน็ตออกจากตัวเลข)
- `--reconnect-every N` เปิดทดสอบ reconnect (ปิดเป็นค่าเริ่มต้น)

## อ่านผล

- `advance.delivery` = latency advance → client เห็น `live_seq` ใหม่
- `advance.per_advance[].delivered` = จำนวน client ที่ได้รับ seq นั้น
- `pong`, `ack`, `readiness` = p50/p95/p99/max
- `delivery_success_pct` = delivered / (clients × advances)
- `ack_throttled_429` = จำนวน ACK ที่โดน event ACK budget

เป้าหมายในแผน §9.3:
advance→applied normal p50/p95/p99 <0.5/2/3 วิ · congested <1/3/5 วิ ·
pong <10/50/150 ms · readiness <100/300/1000 ms · ACK <20/50/150 ms ·
delivery ≥99% normal / ≥95% congested

## ข้อควรระวัง

- ใช้ event staging/ทดสอบเท่านั้น; advance เปลี่ยน live state จริงของ event
- ถ้าใช้ token ซ้ำ ยังวัด transport/Redis/SSE ได้ แต่ไม่ทดสอบ 297 identity keys
- CPU/mem ต่อ replica วัดนอกสคริปต์: `docker stats --no-stream`
  (เป้า <20% ของ 1 core และ <150 MB)
