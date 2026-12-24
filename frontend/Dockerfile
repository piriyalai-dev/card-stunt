# ==========================================
# Stage 1: Build (Node)
# ==========================================
FROM node:22-alpine AS build-stage
WORKDIR /app
COPY package*.json ./
RUN npm install
ARG VITE_API_BASE_URL
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
# ⚠️ แถบเตือน Staging — staging build ผ่าน --build-arg VITE_APP_ENV=staging
ARG VITE_OPS_ACTIVITY_HISTORY=false
ENV VITE_OPS_ACTIVITY_HISTORY=$VITE_OPS_ACTIVITY_HISTORY
ARG VITE_APP_ENV=production
ENV VITE_APP_ENV=$VITE_APP_ENV
# 🔗 ต้นทาง PIRIvoice (IdP) — production: www.pirivoice.com · staging: prsc-test.pirivoice.com
ARG VITE_PIRIVOICE_ORIGIN
ENV VITE_PIRIVOICE_ORIGIN=$VITE_PIRIVOICE_ORIGIN
# 🔗 origin ของเว็บ PIRIvoice (target ของ top-level bounce + postMessage)
ARG VITE_PIRIVOICE_WEB_ORIGIN
ENV VITE_PIRIVOICE_WEB_ORIGIN=$VITE_PIRIVOICE_WEB_ORIGIN
# 🧪 ยอมให้เปิด top-level (ไม่ bounce) — ใช้เฉพาะ E2E test
ARG VITE_ALLOW_TOP_LEVEL
ENV VITE_ALLOW_TOP_LEVEL=$VITE_ALLOW_TOP_LEVEL
# 🎨 Clean Workspace Studio preview toggle (default false; enable explicitly in staging)
ARG VITE_STAND_CLEAN_WORKSPACE=false
ENV VITE_STAND_CLEAN_WORKSPACE=$VITE_STAND_CLEAN_WORKSPACE
COPY . .
RUN npm run build

# ==========================================
# Stage 2: Serve (Nginx)
# ==========================================
FROM nginx:alpine AS production-stage
RUN rm -rf /usr/share/nginx/html/*
COPY --from=build-stage /app/dist /usr/share/nginx/html

# frame-ancestors inject จาก build arg (default อนุญาตเฉพาะ PIRIvoice)
ARG ALLOWED_FRAME_ANCESTORS="'self' https://www.pirivoice.com https://prsc-test.pirivoice.com"

# ⚠️ ไม่มี X-Frame-Options (ใช้ CSP frame-ancestors แทน)
# ⚠️ SPA fallback ใช้ `try_files $uri /index.html` · /assets/* cache immutable · index.html+sw.js no-store
RUN cat > /etc/nginx/conf.d/default.conf <<'NGINX'
server {
    listen 80;
    server_name _;
    root /usr/share/nginx/html;
    index index.html;

    location ~* ^/assets/ {
        add_header Cache-Control "public, max-age=31536000, immutable";
        try_files $uri =404;
    }
    location = /index.html {
        add_header Cache-Control "no-store, no-cache";
        try_files $uri =404;
    }
    location = /sw.js {
        add_header Cache-Control "no-store, no-cache";
        try_files $uri =404;
    }
    location / {
        add_header Content-Security-Policy "frame-ancestors __FRAME_ANCESTORS__";
        try_files $uri /index.html;
    }
}
NGINX
RUN sed -i "s|__FRAME_ANCESTORS__|${ALLOWED_FRAME_ANCESTORS}|" /etc/nginx/conf.d/default.conf

EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
