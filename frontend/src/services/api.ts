import axios, { type AxiosResponse, type InternalAxiosRequestConfig } from 'axios';
import { accessToken } from './token';
import { sendToParent } from './hostBridge';
import { PIRIVOICE_WEB_ORIGIN } from '@/constants/pirivoice';
import { clearSavedRoute } from '@/lib/routeMemory';
import { useAuthStore } from '@/stores/auth';
import {
  buildCacheKey,
  clearQueryCache,
  deleteCacheEntry,
  getCacheEntry,
  invalidateForForbidden,
  invalidateForMutation,
  isCacheableData,
  isCurrentEntry,
  makeCachedResponse,
  markSynced,
  reconcile,
  writeCache,
} from './queryCache';

/**
 * Error ที่พก HTTP status มาด้วย
 *
 * ⚠️ **ทำไมต้องมี** — interceptor เดิมโยน `new Error(detail)` ล้วน ๆ ⇒ **status หายไป**
 *   ⇒ ผู้เรียกแยกไม่ออกระหว่าง "ไม่พบ/ถูกซ่อน" (404) กับ "เซิร์ฟเวอร์พัง" (500)
 *   ซึ่งเป็นเหตุผลที่บั๊ก #32 วินิจฉัยยาก: ทั้งสองอาการมาถึงหน้าเป็นข้อความก้อนเดียว
 *   ที่หน้าตาเหมือนกัน ⇒ ทางแก้ที่ปลายทางจึงมีได้แค่ "เด้งกลับหน้ารวม" ซึ่งผิดสำหรับ 500
 *
 * ✅ **เป็นส่วนเพิ่ม ไม่ใช่การเปลี่ยนสัญญา** — ยังเป็น `Error` จริง (`instanceof Error`
 *   ผ่านทุกที่) และ `.message` เหมือนเดิม ⇒ ผู้เรียกเดิมทั้งหมดไม่ต้องแก้แม้บรรทัดเดียว
 *
 * ⚠️ `status` เป็น `undefined` ได้ (เน็ตหลุด/timeout — ไม่มี response เลย)
 *   ⇒ ผู้เรียกต้องเทียบ `=== 404` ไม่ใช่ใช้ค่าตรง ๆ
 */
export interface ApiError extends Error {
  status?: number;
  detail?: unknown;
}

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
  // ส่ง cookie (refresh token httpOnly) ไปกับทุก request — ใช้กับ /auth/refresh
  withCredentials: true,
  headers: {
    'Accept': 'application/json',
    'Content-Type': 'application/json',
  },
});

/**
 * 🧠 cache hit → ตอบจาก memory ทันที (จบใน microtask ก่อน paint) แล้วค่อย revalidate เงียบ ๆ
 *
 * ⚠️ ห้าม cache คำขอที่ `responseType` ไม่ใช่ json (blob/arraybuffer) — ข้อมูลไบนารี
 *   ไม่ควรถูกห่อด้วย reactive proxy และมักเป็นการดาวน์โหลดที่ต้องสด
 */
api.interceptors.request.use(
  (config) => {
    const token = accessToken.value;
    if ((config as InternalAxiosRequestConfig & { __retried?: boolean }).__retried &&
        config.headers.Authorization !== `Bearer ${token}`) {
      throw new Error('เซสชันเปลี่ยนแล้ว กรุณาลองอีกครั้ง');
    }
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }

    const method = (config.method ?? 'get').toLowerCase();
    const responseType = config.responseType ?? 'json';
    if (method === 'get' && !config.noCache && !config.rawResponse && responseType === 'json' && config.url) {
      const key = buildCacheKey(config.url, config.params, token);
      config.__cacheKey = key;
      const entry = getCacheEntry(key);
      if (entry) {
        // แทน adapter = ไม่ยิง network เลย แต่ response ยังไหลผ่าน transform ปกติ
        config.adapter = () => Promise.resolve(makeCachedResponse(config, entry.data));
        config.__fromCache = true;
      }
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

/**
 * ยิงคำขอสดเบื้องหลังแล้ว reconcile ทับ proxy เดิมของ entry
 *
 * - dedupe ต่อ key ด้วย `entry.revalidating` (cache hit หลายครั้งรัว ๆ ไม่ยิงถี่กว่า 1)
 * - `isCurrentEntry` กันกรณี mutation ลบ entry ไปแล้วระหว่างรอ → ห้าม resurrect ข้อมูลเก่า
 * - 403/404 = ของหาย/ถูกซ่อนแล้ว ⇒ ลบ entry ไม่ให้หน้าโชว์ค้าง (401 มี interceptor จัดการ)
 */
function scheduleRevalidate(config: InternalAxiosRequestConfig, key: string): void {
  const entry = getCacheEntry(key);
  if (!entry || entry.revalidating) return;
  entry.revalidating = true;
  void (api.request({
    url: config.url,
    method: 'get',
    params: config.params,
    noCache: true,
  }) as unknown as Promise<unknown>)
    .then((fresh) => {
      if (!isCurrentEntry(key, entry) || !isCacheableData(fresh)) return;
      reconcile(entry.data, fresh);
      if (config.url) markSynced(config.url);
    })
    .catch((err: unknown) => {
      const status = (err as { status?: number }).status;
      if (status === 403 || status === 404) deleteCacheEntry(key);
    })
    .finally(() => {
      entry.revalidating = false;
    });
}

/**
 * ⚠️ ลำดับสำคัญมาก: cache miss ต้องคืน **proxy ตัวเดียวกับที่เก็บ** ไม่ใช่ `response.data`
 *   ดิบ ๆ — ไม่งั้น reconcile จะ mutate object ที่ไม่มีใครถือ reference แล้วหน้าจอไม่ขยับ
 */
function handleSuccess(response: AxiosResponse): unknown {
  const config = response.config;

  // opt-in: service ต้องเห็น status/headers เอง (เช่น readiness ETag/304)
  if (config.rawResponse) return response as unknown as typeof response;

  if (config.__fromCache && config.__cacheKey) {
    scheduleRevalidate(config, config.__cacheKey);
    return response.data;
  }

  const method = (config.method ?? 'get').toLowerCase();
  if (method !== 'get') {
    invalidateForMutation(config.url);
    return response.data;
  }

  if (config.__cacheKey && config.url && isCacheableData(response.data)) {
    markSynced(config.url);
    return writeCache(config.__cacheKey, config.url, response.data).data;
  }
  return response.data;
}

// Interceptor ขาเข้า: จัดการ Error และดักจับ 401
let isRedirectingToLogin = false;

api.interceptors.response.use(
  // ⚠️ signature ของ axios บังคับให้คืน `AxiosResponse` แต่ทั้งโปรเจกต์ใช้ค่าที่ unwrap แล้ว
  //   (`services/*` ทุกตัวคาดว่าได้ data ตรง ๆ) ⇒ cast ครั้งเดียวตรงจุดนี้เท่านั้น
  (response) => handleSuccess(response) as unknown as typeof response,
  async (error) => {
    if (error.response) {
      if (error.response.status === 401) {
        const config = error.config as InternalAxiosRequestConfig & { __retried?: boolean };
        const url = config?.url ?? '';
        const isAuthCall = url.includes('/auth/refresh') || url.includes('/auth/logout');
        const token = accessToken.value;
        const sentAuthorization = config?.headers.Authorization;
        const belongsToSession = token ? sentAuthorization === `Bearer ${token}` : !sentAuthorization;

        // access token หมดอายุ → ลอง silent refresh แล้ว retry ครั้งเดียว
        if (token && belongsToSession && !config.__retried && !isAuthCall) {
          const renewedToken = await useAuthStore().refreshAccessToken(token);
          if (renewedToken) {
            config.__retried = true;
            config.headers.Authorization = `Bearer ${renewedToken}`;
            return api.request(config);
          }
        }

        // refresh ล้มเหลว (ไม่มี cookie / ถูก revoke) → เคลียร์ session + กลับ login
        if (belongsToSession && accessToken.value === token) {
          clearQueryCache();
          clearSavedRoute();
          const auth = useAuthStore();
          auth.setToken(null);
          auth.setUser(null);
          if (!isRedirectingToLogin) {
            isRedirectingToLogin = true;
            const next = window.location.pathname + window.location.search;
            if (sendToParent({ type: 'PIXEL_REAUTH', next })) return Promise.reject(error);
            window.location.replace(
              `${PIRIVOICE_WEB_ORIGIN}/app/sso/pixel?next=${encodeURIComponent(next)}`,
            );
          }
        }
      }

      if (error.response.status === 403) {
        invalidateForForbidden(error.config?.url);
      }

      let detail = error.response.data?.detail || 'เกิดข้อผิดพลาดจาก API';

      // 🔍 ตอน responseType:'blob' (เช่น ดาวน์โหลดไฟล์) body ของ error เป็น Blob ไม่ใช่ JSON
      // → ต้องแกะ JSON จาก Blob เอง ไม่งั้น user เห็นข้อความรวมๆ แทนข้อความจริงจาก backend
      if (error.response.data instanceof Blob) {
        try {
          const text = await error.response.data.text();
          const parsed = JSON.parse(text) as { detail?: unknown };
          if (parsed?.detail) detail = parsed.detail;
        } catch {
          /* body ไม่ใช่ JSON — ใช้ข้อความ default ต่อไป */
        }
      }

      // ปลดล็อก Pydantic 422 Error ให้อ่านรู้เรื่อง!
      if (Array.isArray(detail)) {
        detail = detail.map((err) => {
          const field = err.loc ? err.loc[err.loc.length - 1] : 'Unknown';
          return `ฟิลด์ '${field}': ${err.msg}`;
        }).join('\n');
      }

      // ⭐ แนบ status + detail (ดิบ) ไปกับ Error — ดู `ApiError` ข้างบน (ผู้เรียกเดิมไม่กระทบ)
      const objectMessage =
        detail && typeof detail === 'object' && !Array.isArray(detail) && 'message' in detail
          && typeof (detail as { message?: unknown }).message === 'string'
          ? (detail as { message: string }).message
          : null;
      const apiError = new Error(
        typeof detail === 'string' ? detail : objectMessage ?? 'เกิดข้อผิดพลาดจาก API',
      ) as ApiError;
      apiError.status = error.response.status;
      apiError.detail = error.response.data?.detail;
      return Promise.reject(apiError);
    }
    // ไม่มี response เลย (เน็ตหลุด/timeout) ⇒ **ไม่ต้องใส่ status** ให้เป็น undefined
    // ผู้เรียกที่เทียบ `=== 404` จะได้ false ตามที่ควร — อย่าใส่ 0 หรือ -1 มั่ว ๆ
    return Promise.reject(new Error('ไม่สามารถเชื่อมต่อกับ Backend ได้: ' + error.message));
  }
);

export default api;
