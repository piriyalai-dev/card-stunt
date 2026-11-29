"""
🌐 ดึง IP จริงของ client — กัน spoof ผ่าน trusted-proxy allowlist

ปัญหา: header `CF-Connecting-IP` / `X-Forwarded-For` **ปลอมได้** ถ้ามีใครยิงเข้า origin
ตรง ๆ (ข้าม Cloudflare/Traefik) ⇒ ใช้ปลอม IP เพื่อล้าง rate-limit (brute-force access code,
login, bulk op) ได้

ทางแก้ (fail-closed): เชื่อถือ header เหล่านั้น**เฉพาะเมื่อ** `request.client.host` (peer ที่
ต่อตรงเข้ามา) อยู่ใน `TRUSTED_PROXY_CIDRS` (เช่น subnet overlay ของ Traefik `10.0.0.0/8`)
⇒ ถ้าไม่ตั้ง CIDR (default ว่าง) จะใช้ `request.client.host` ตรง ๆ เสมอ = ปลอดภัยแต่ rate-limit
จะนับต่อ IP ของ proxy (ต้องตั้ง CIDR ใน production จริง)
"""
import ipaddress

from fastapi import Request

from core.config import settings


def _trusted_proxy_networks() -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    out = []
    for part in settings.TRUSTED_PROXY_CIDRS.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            out.append(ipaddress.ip_network(part))
        except ValueError:
            continue
    return out


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else ""

    # peer อยู่ใน allowlist ไหม — ถ้าใช่ ค่อยเชื่อ header ที่ proxy ต่อท้ายให้
    try:
        addr = ipaddress.ip_address(peer)
    except ValueError:
        addr = None
    trusted = addr is not None and any(addr in net for net in _trusted_proxy_networks())

    if trusted:
        cf = request.headers.get("cf-connecting-ip")
        if cf:
            return cf.strip()
        xff = request.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()
        xr = request.headers.get("x-real-ip")
        if xr:
            return xr.strip()

    return peer or "unknown"
