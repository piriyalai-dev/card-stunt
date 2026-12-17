import { expect, test, type Page } from '@playwright/test'
import { authUser, liveState, mockPublicApi, myEvents } from './fixtures'

test.beforeEach(async ({ page }) => {
  await mockPublicApi(page)
})

test('ผู้ชม: /e แสดงทุกงานของตัวเอง (ไม่ต้องกรอกรหัส) แล้วกดเข้าโพย', async ({ page }) => {
  await page.goto('/e')

  await expect(page.getByText('งานที่คุณมีชื่ออยู่ (2)')).toBeVisible()
  // งานที่ยังไม่เผยแพร่เห็นได้แต่ยังกดไม่ได้
  await expect(page.getByText('รอผู้ดูแลเผยแพร่')).toBeVisible()
  await expect(page.getByRole('button', { name: 'ออกจาก Pixel' })).toBeVisible()

  await page.getByRole('button', { name: /กีฬาสี 69 — โซนกลาง/ }).click()
  await expect(page).toHaveURL(/\/e\/sport69/)
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน A')
})

test('ผู้ชม: มีงานเดียวที่เปิดให้ดู → เข้าโฟกัสอัตโนมัติทันที', async ({ page }) => {
  // override ก่อน goto — route ที่ลงทะเบียนทีหลังชนะ mockPublicApi
  await page.route('**/api/v1/viewer/my-events', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify([myEvents[0]]),
    }),
  )
  await page.goto('/e')

  await expect(page).toHaveURL(/\/e\/sport69$/)
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน A')
  await expect(page.getByRole('button', { name: 'เปิดโหมดโฟกัส' })).toHaveCount(0)
})

test('ผู้ชม: เปิดหน้าเข้าสู่โฟกัสอัตโนมัติ แล้วเลือกฉากเองได้', async ({ page }) => {
  await page.goto('/e/sport69')

  // เปิดหน้าของตัวเอง = โหมดแข่งขันทันที ไม่ต้องกดปุ่ม
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน A')
  await expect(page.getByRole('button', { name: 'เปิดโหมดโฟกัส' })).toHaveCount(0)

  const back = page.getByRole('button', { name: 'กลับ PIRIvoice' })
  await expect(back).toBeVisible()
  // ปิดโฟกัส → list (manual fallback)
  await page.getByRole('button', { name: 'ปิดโหมดโฟกัส' }).click()
  await expect(page.getByRole('heading', { name: 'แถว A · ที่นั่ง 1' })).toBeVisible()
  await expect(back).toBeVisible()
  await expect(page.getByText('นาย ตัวอย่าง')).toBeVisible()
  await expect(page.getByText('เปิดตัว').first()).toBeVisible()

  // แตะแถวฉาก = กลับเข้าโฟกัส
  await page.getByRole('button', { name: /เปิดตัว/ }).first().click()
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน A')
  await expect(page.getByTestId('next-cue')).toContainText('02 (ขาว)')

  await page.getByRole('button', { name: 'ฉากถัดไป' }).click()
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน B')
  await expect(page.getByTitle('02 ขาว').first()).toHaveCSS('box-shadow', 'rgb(194, 201, 210) 0px 0px 0px 1px inset')
  await expect(page.getByTestId('next-cue')).toContainText('01 (แดงสด)')
})

test('viewer: ปุ่มกลับ PIRIvoice เปิดหน้าหลักจากเบราว์เซอร์โดยตรง', async ({ page }) => {
  await page.route('https://www.pirivoice.com/app/home', (route) => route.fulfill({
    contentType: 'text/html',
    body: '<h1>PIRIvoice</h1>',
  }))
  await page.goto('/e/sport69')
  await expect(page.getByTestId('focus-code')).toBeVisible()
  await page.getByRole('button', { name: 'กลับ PIRIvoice' }).click()
  await expect(page).toHaveURL('https://www.pirivoice.com/app/home')
})

test('viewer: ปุ่มกลับใน iframe ส่ง PIXEL_EXIT ไปที่ PIRIvoice', async ({ page }) => {
  const parent = '/e2e-pixel-exit'
  await page.route('**/e2e-pixel-exit', (route) => route.fulfill({
    contentType: 'text/html',
    body: `<!doctype html><iframe id="viewer" src="/e/sport69" style="width:100%;height:80vh;border:0"></iframe>
      <script>
        window.postMessage = (message, targetOrigin) => {
          if (message?.type === 'PIXEL_EXIT') document.body.dataset.exit = targetOrigin;
        };
      </script>`,
  }))

  await page.goto(parent)
  const frame = page.frameLocator('#viewer')
  await expect(frame.getByTestId('focus-code')).toBeVisible()
  await frame.getByRole('button', { name: 'กลับ PIRIvoice' }).click()
  await expect(page.locator('body')).toHaveAttribute('data-exit', 'https://www.pirivoice.com')
  await expect(page).toHaveURL(parent)
  await expect(frame.getByTestId('focus-code')).toBeVisible()
})

async function mockCueStream(page: Page): Promise<void> {
  await page.addInitScript(() => {
    const fetchOriginal = window.fetch.bind(window)
    window.fetch = async (input, init) => {
      if (typeof input !== 'string' || !new URL(input, location.href).pathname.endsWith('/sport69/live')) return fetchOriginal(input, init)
      const state = window as Window & { connections?: number }
      state.connections = (state.connections ?? 0) + 1
      const stream = new ReadableStream({ start(controller) {
        const send = (event: Event) => {
          const data = Reflect.get(event, 'detail')
          controller.enqueue(new TextEncoder().encode(`data: ${JSON.stringify(data)}\n\n`))
        }
        window.addEventListener('test-live-state', send)
        init?.signal?.addEventListener('abort', () => {
          window.removeEventListener('test-live-state', send)
          controller.close()
        }, { once: true })
      } })
      return new Response(stream, { headers: { 'Content-Type': 'text/event-stream' } })
    }
  })
}

function sendCue(page: Page, state: ReturnType<typeof liveState> & { viewer_locked?: boolean; live_seq?: number }) {
  return page.evaluate((detail) => window.dispatchEvent(new CustomEvent('test-live-state', { detail })), state)
}

const cueConnections = (page: Page) => page.evaluate(() => Reflect.get(window, 'connections'))

test('viewer follows fresh live cues and keeps SSE + manual scene when auto-switch is off', async ({ page }) => {
  await mockCueStream(page)
  await page.goto('/e/sport69')
  const sendState = (id: number | null) => sendCue(page, liveState(id))
  const connections = () => cueConnections(page)
  await expect.poll(connections).toBe(1)
  await sendState(102)
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน B')
  await expect(page.getByTitle('มีคิวสด')).toBeVisible()
  const follow = page.getByRole('button', { name: 'สลับฉากอัตโนมัติ', exact: true }).last()
  await follow.click()
  await page.getByRole('button', { name: 'ฉากก่อนหน้า' }).click()
  await sendState(102)
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน A')
  // ปิดสลับฉากอัตโนมัติแล้ว แต่ SSE ยังเปิดและยังเห็นว่ามีคิวสด
  await expect(page.getByTitle('มีคิวสด')).toBeVisible()
  await expect.poll(connections).toBe(1)
  await page.evaluate(() => window.dispatchEvent(new Event('online')))
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน A')
  await follow.click()
  // เปิดกลับมา = snap ไปฉากสดทันที โดยไม่สร้าง connection ใหม่
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน B')
  await expect.poll(connections).toBe(1)
  await sendState(null)
  await expect(page.getByTitle('มีคิวสด')).toHaveCount(0)
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน B')
  await expect(follow).toHaveAttribute('aria-pressed', 'true')
})

test('ผู้ชม: ไม่มีชื่อใน roster (403) → แสดงข้อความ ไม่จอขาว', async ({ page }) => {
  // route ที่ลงทะเบียนทีหลังจะชนะ mockPublicApi ของ beforeEach
  await page.route('**/my-seat', (route) =>
    route.fulfill({ status: 403, contentType: 'application/json', body: JSON.stringify({ detail: 'NOT_IN_ROSTER' }) }),
  )
  await page.goto('/e/sport69')

  await expect(page.getByRole('heading', { name: 'ยังเห็นโพยไม่ได้' })).toBeVisible()
  await expect(page.getByText(/ยังไม่มีชื่อในรายชื่อที่นั่ง/)).toBeVisible()
})

test('ผู้ชม: งานยังไม่เผยแพร่ (404) → บอกให้ผู้ดูแลเผยแพร่ก่อน', async ({ page }) => {
  await page.route('**/my-seat', (route) =>
    route.fulfill({ status: 404, contentType: 'application/json', body: JSON.stringify({ detail: 'event ยังไม่เผยแพร่' }) }),
  )
  await page.goto('/e/sport69')

  await expect(page.getByRole('heading', { name: 'ยังเห็นโพยไม่ได้' })).toBeVisible()
  await expect(page.getByText(/ยังไม่เปิดให้ผู้ชม/)).toBeVisible()
})

test('ผู้ชม: ออฟไลน์แล้วยังเปิดโพยจาก cache ได้', async ({ page }) => {
  await page.goto('/e/sport69')
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน A')
  await page.waitForFunction(() => !!localStorage.getItem('pixelstand:v2:event:sport69:meta'))

  // ตัด API ทั้งหมด (refresh + my-seat + meta) แล้ว reload — ต้องมาจาก localStorage cache
  await page.unroute('**/api/v1/**')
  await page.route('**/api/v1/**', (route) => route.abort())
  await page.reload()

  // โฟกัสอัตโนมัติพร้อมแบนเนอร์ใน FocusMode (banner หลักถูก overlay บัง)
  await expect(page.getByText('ออฟไลน์ — ใช้ข้อมูลที่บันทึกไว้')).toBeVisible()
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน A')

  await page.getByRole('button', { name: 'ปิดโหมดโฟกัส' }).click()
  await expect(page.getByText(/กำลังใช้ข้อมูลออฟไลน์/)).toBeVisible()
  await expect(page.getByRole('heading', { name: 'แถว A · ที่นั่ง 1' })).toBeVisible()
  await expect(page.getByText('เปิดตัว').first()).toBeVisible()
})

test('ผู้ชม: cache ออฟไลน์ไม่ครบ → เตือนชัดเจนแต่ยังแสดงเท่าที่มี', async ({ page }) => {
  await page.goto('/e/sport69')
  await page.waitForFunction(() => !!localStorage.getItem('pixelstand:v2:event:sport69:meta'))
  // ทำ manifest หาย = cache เก่า/ไม่ครบตามสัญญา
  await page.evaluate(() => localStorage.removeItem('pixelstand:v2:event:sport69:meta'))
  await page.unroute('**/api/v1/**')
  await page.route('**/api/v1/**', (route) => route.abort())
  await page.reload()

  await page.getByRole('button', { name: 'ปิดโหมดโฟกัส' }).click()
  await expect(page.getByText(/ข้อมูลออฟไลน์ไม่ครบ/)).toBeVisible()
  await expect(page.getByText('เปิดตัว').first()).toBeVisible()
})

test('a live lock brings a student from the event picker to the exact cue', async ({ page }) => {
  const student = { ...authUser, role: 'student', is_admin: false, permissions: [] }
  await page.route('**/api/v1/auth/refresh', (route) =>
    route.fulfill({ json: { access_token: 'e2e-token', user: student } }),
  )
  await page.route('**/api/v1/auth/me', (route) => route.fulfill({ json: student }))
  await mockCueStream(page)
  await page.goto('/e')
  await expect(page.getByText('งานที่คุณมีชื่ออยู่ (2)')).toBeVisible()
  await expect.poll(() => cueConnections(page)).toBe(1)
  await sendCue(page, { ...liveState(102), viewer_locked: true, live_seq: 1 })
  await expect(page).toHaveURL(/\/e\/sport69$/)
  await expect(page.getByText('ล็อกหน้าจออยู่')).toBeVisible()
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน B')
  await expect.poll(() => cueConnections(page)).toBe(2)

  await sendCue(page, { ...liveState(101), viewer_locked: true, live_seq: 2 })
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน A')
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('Escape')
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน A')
  await expect(page.getByRole('button', { name: 'กลับ PIRIvoice' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'ฉากถัดไป' })).toHaveCount(0)

  await sendCue(page, { ...liveState(101), viewer_locked: false, live_seq: 3 })
  await sendCue(page, { ...liveState(102), viewer_locked: true, live_seq: 2 })
  await expect(page.getByText('ล็อกหน้าจออยู่')).toHaveCount(0)
  await page.getByRole('button', { name: 'ฉากถัดไป' }).click()
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน B')
})

test('a live lock overrides manual browsing and restores the auto-switch setting on unlock', async ({ page }) => {
  await mockCueStream(page)
  await page.goto('/e/sport69')
  await expect.poll(() => cueConnections(page)).toBe(1)
  await page.getByRole('button', { name: 'สลับฉากอัตโนมัติ', exact: true }).click()
  await page.getByRole('button', { name: 'ปิดโหมดโฟกัส' }).click()
  await expect(page.getByRole('heading', { name: 'แถว A · ที่นั่ง 1' })).toBeVisible()

  await sendCue(page, { ...liveState(102), viewer_locked: true, live_seq: 1 })
  await expect(page.getByText('ล็อกหน้าจออยู่')).toBeVisible()
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน B')

  await sendCue(page, { ...liveState(102), viewer_locked: false, live_seq: 2 })
  await expect(page.getByRole('button', { name: 'สลับฉากอัตโนมัติ', exact: true })).toHaveAttribute('aria-pressed', 'false')
  await page.getByRole('button', { name: 'ปิดโหมดโฟกัส' }).click()
  await expect(page.getByRole('heading', { name: 'แถว A · ที่นั่ง 1' })).toBeVisible()
})
