/* ==========================================================================
   PIRIvoice Clean Workspace — Root App Shell & Isolated Prototype Harness
   ========================================================================== */
(function () {
  'use strict';
  const P = window.PIRIProto;

  function renderHarnessBar() {
    const st = P.state;
    if (!st.harnessVisible) {
      return `<button type="button" class="proto-harness-collapsed sm" data-harness="show">⚙ แสดงแถบทดสอบต้นแบบ (Prototype Controls)</button>`;
    }

    return `
      <div class="proto-harness" role="region" aria-label="แถบควบคุมสำหรับทดสอบต้นแบบ (ไม่อยู่ในระบบจริง)">
        <span class="harness-badge">PROTOTYPE HARNESS</span>

        <button type="button" class="${st.productSurface === 'launcher' ? 'on' : ''}" data-harness="surface" data-val="launcher">App Launcher</button>
        <button type="button" class="${st.productSurface === 'stand-mgmt' ? 'on' : ''}" data-harness="surface" data-val="stand-mgmt">Stand · จัดการงาน</button>
        <button type="button" class="${st.productSurface === 'stand-studio' ? 'on' : ''}" data-harness="surface" data-val="stand-studio">Stand Studio (ทั่วไป ↔ ไทม์ไลน์)</button>
        <button type="button" class="${st.productSurface === 'stand-live-mobile' ? 'on' : ''}" data-harness="surface" data-val="stand-live-mobile">คุมสด & มือถือน้อง</button>
        <button type="button" class="${st.productSurface === 'pixel-stand' ? 'on' : ''}" data-harness="surface" data-val="pixel-stand">Pixel Stand (ป้าย 5×5)</button>

        <span class="spacer"></span>

        <label title="จำลองสถานะข้อมูลเพื่อทดสอบ UX">
          <span>สถานการณ์:</span>
          <select data-harness-input="scenario">
            <option value="normal" ${st.scenario === 'normal' ? 'selected' : ''}>1. ปกติ (หัวใจสีแดง 4 ท่า)</option>
            <option value="valid-pink" ${st.scenario === 'valid-pink' ? 'selected' : ''}>2. อุปกรณ์สีชมพูถูกต้อง + สองมือ</option>
            <option value="mismatch-73" ${st.scenario === 'mismatch-73' ? 'selected' : ''}>3. อุปกรณ์ไม่ตรง 73 ที่นั่ง (แก้ปัญหา)</option>
            <option value="complex-cue" ${st.scenario === 'complex-cue' ? 'selected' : ''}>4. คิวซับซ้อน (ทดสอบแก้เวลาในโหมดทั่วไป)</option>
            <option value="empty-song" ${st.scenario === 'empty-song' ? 'selected' : ''}>5. เพลงใหม่ว่างเปล่า</option>
            <option value="lockdown" ${st.scenario === 'lockdown' ? 'selected' : ''}>6. สถานะล็อก / อ่านอย่างเดียว</option>
          </select>
        </label>

        ${st.productSurface === 'stand-studio' && st.studioMode === 'default' ? `
          <label title="เปรียบเทียบการจัดวางโหมดทั่วไป (Section 17.3)">
            <span>เลย์เอาต์:</span>
            <select data-harness-input="layout-var">
              <option value="rail" ${st.defaultLayoutVariant === 'rail' ? 'selected' : ''}>Layout A: แถบคิวซ้าย (ต้นแบบหลัก)</option>
              <option value="filmstrip" ${st.defaultLayoutVariant === 'filmstrip' ? 'selected' : ''}>Layout B: แถบฟิล์มล่าง (จอเตี้ย)</option>
            </select>
          </label>
        ` : ''}

        <label title="จำลองขนาดหน้าจอแล็ปท็อปจริง">
          <span>ขนาดจอ:</span>
          <select data-harness-input="viewport">
            <option value="full" ${st.viewportPreset === 'full' ? 'selected' : ''}>เต็มหน้าต่าง</option>
            <option value="1280x900" ${st.viewportPreset === '1280x900' ? 'selected' : ''}>1280 × 900</option>
            <option value="1280x760" ${st.viewportPreset === '1280x760' ? 'selected' : ''}>1280 × 760 (แล็ปท็อป)</option>
            <option value="1366x650" ${st.viewportPreset === '1366x650' ? 'selected' : ''}>1366 × 650 (จอสั้น)</option>
          </select>
        </label>

        <label title="เปรียบเทียบสีแบรนด์หลักตามข้อตกลงที่ 1">
          <span>สีแบรนด์:</span>
          <select data-harness-input="brand">
            <option value="reference" ${st.brandVariant === 'reference' ? 'selected' : ''}>#A92132 (ต้นแบบหลัก)</option>
            <option value="cardinal" ${st.brandVariant === 'cardinal' ? 'selected' : ''}>#B91C1C (เดิมในโค้ด)</option>
          </select>
        </label>

        <button type="button" data-harness="hide" title="ซ่อนแถบทดสอบเพื่อดูหน้าจอใช้งานจริงเต็มตา">ซ่อนแถบทดสอบ</button>
      </div>
    `;
  }

  function renderApp() {
    const st = P.state;
    document.body.dataset.brand = st.brandVariant;

    let innerHtml = '';
    if (st.productSurface === 'launcher') innerHtml = P.renderLauncherSurface();
    else if (st.productSurface === 'stand-mgmt') innerHtml = P.renderStandManagementSurface();
    else if (st.productSurface === 'stand-studio') innerHtml = P.renderStudioSurface();
    else if (st.productSurface === 'stand-live-mobile') innerHtml = P.renderLiveAndMobileSurface();
    else innerHtml = P.renderPixelStandSurface();

    const isFramed = st.viewportPreset !== 'full';
    const root = document.getElementById('proto-root');
    root.innerHTML = `
      ${renderHarnessBar()}
      <div class="viewport-stage ${isFramed ? 'framed' : ''}">
        <div class="app-frame" data-vp="${st.viewportPreset}">
          ${innerHtml}
        </div>
      </div>
    `;
  }

  document.addEventListener('click', (ev) => {
    const hBtn = ev.target.closest('[data-harness]');
    if (hBtn) {
      const act = hBtn.dataset.harness;
      if (act === 'hide') P.state.harnessVisible = false;
      else if (act === 'show') P.state.harnessVisible = true;
      else if (act === 'surface') {
        P.stopPlayback();
        P.state.productSurface = hBtn.dataset.val;
        P.state.toastMsg = '';
      }
      P.notify();
      return;
    }
    if (P.handleStudioClick(ev)) return;
    if (P.handleMgmtClick(ev)) return;
    P.handlePixelClick(ev);
  });

  document.addEventListener('change', (ev) => {
    const hInput = ev.target.dataset ? ev.target.dataset.harnessInput : '';
    if (hInput) {
      if (hInput === 'scenario') {
        const val = ev.target.value;
        P.applyScenario(val === 'complex-cue' ? 'normal' : val);
        P.state.scenario = val;
        if (val === 'complex-cue') {
          P.state.productSurface = 'stand-studio';
          P.state.studioMode = 'default';
          P.state.selectedClipId = 'cue-2';
          P.showToast('ลองกดปุ่ม + หรือ − ที่ "ระยะเวลาของท่านี้" ทางขวา เพื่อทดสอบการแจ้งเตือนผลกระทบต่อคำร้องและท่าเวฟ');
        }
        P.notify();
      } else if (hInput === 'layout-var') {
        P.state.defaultLayoutVariant = ev.target.value;
        P.notify();
      } else if (hInput === 'viewport') {
        P.state.viewportPreset = ev.target.value;
        P.notify();
      } else if (hInput === 'brand') {
        P.state.brandVariant = ev.target.value;
        P.notify();
      }
      return;
    }
    if (P.handleStudioChange(ev)) return;
    if (P.handleMgmtChange(ev)) return;
    P.handlePixelChange(ev);
  });

  document.addEventListener('keydown', (ev) => {
    const tag = ev.target && ev.target.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'z') {
      ev.preventDefault();
      if (ev.shiftKey) P.redo();
      else P.undo();
    } else if (ev.key === ' ' && P.state.productSurface === 'stand-studio') {
      ev.preventDefault();
      P.togglePlayback();
    } else if (ev.key === '[' && P.state.productSurface === 'stand-studio') {
      P.state.leftPanelOpen = !P.state.leftPanelOpen;
      P.notify();
    } else if (ev.key === ']' && P.state.productSurface === 'stand-studio') {
      P.state.rightPanelOpen = !P.state.rightPanelOpen;
      P.notify();
    }
  });

  P.subscribe(renderApp);
  renderApp();
})();
