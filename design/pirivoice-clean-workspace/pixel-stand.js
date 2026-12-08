/* ==========================================================================
   Pixel Stand (ระบบแปรอักษรแผ่นป้าย 5×5) — Clean Workspace Interactive Prototype
   Same visual identity & components as PIRIvoice Stand, distinct 5×5 plate workflow.
   ========================================================================== */
(function () {
  'use strict';
  const P = window.PIRIProto;

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function allColors(px) {
    const map = new Map();
    for (const c of px.paletteA.concat(px.paletteB)) map.set(c.id, c);
    return map;
  }

  function renderPlate5x5(plateArr, colorMap, interactive, sizePx) {
    const style = sizePx ? `width:${sizePx}px;height:${sizePx}px;` : '';
    let html = `<div class="plate-5x5" style="${style}">`;
    for (let i = 0; i < 25; i++) {
      const cid = plateArr[i];
      const cObj = colorMap.get(cid);
      const hex = cObj ? cObj.hex : '';
      const isWhite = hex.toUpperCase() === '#FFFFFF';
      if (interactive) {
        html += `<button type="button" class="plate-subcell ${isWhite ? 'is-white' : ''}" data-px="paint-subcell" data-idx="${i}" style="min-height:0;padding:0;border:0;${hex ? `background:${hex};` : ''}" title="ช่องย่อยที่ ${i + 1} (${cObj ? cObj.code : 'ว่าง'})"></button>`;
      } else {
        html += `<span class="plate-subcell ${isWhite ? 'is-white' : ''}" style="${hex ? `background:${hex};` : ''}"></span>`;
      }
    }
    html += `</div>`;
    return html;
  }

  function renderPixelSidebar() {
    const st = P.state;
    const px = st.pixel;
    const ev = px.events.find((e) => e.id === px.selectedEventId) || px.events[0];
    const isGlobal = ['events', 'positions', 'users', 'audit'].includes(st.pixelPage);
    const nav = (id, icon, label) =>
      `<button type="button" class="nav-item ${st.pixelPage === id ? 'active' : ''}" data-px="nav" data-page="${id}"><span class="nav-icon">${icon}</span><span>${label}</span></button>`;

    if (isGlobal) {
      return `
        <aside class="sidebar" aria-label="เมนูผู้ดูแลระบบ Pixel Stand">
          <div class="brand-row">
            <span class="logo pixel">▦</span>
            <div>
              <div class="brand-title">Pixel Stand</div>
              <small>ระบบแปรอักษรแผ่นป้าย 5×5</small>
            </div>
          </div>
          <div class="nav-group-title">กิจกรรมและการจัดการกลาง</div>
          ${nav('events', '⌂', 'รายการกิจกรรม')}
          ${nav('positions', '▤', 'ฝ่ายและห้องเรียน')}
          ${nav('users', '♙', 'ผู้ใช้งานและสิทธิ์')}
          ${nav('audit', '☰', 'บันทึกการใช้งาน')}
          <div class="sidebar-footer">
            <button type="button" class="nav-item" data-px="nav" data-page="event-overview"><span class="nav-icon">→</span><span>กลับเข้ากิจกรรมล่าสุด</span></button>
            <button type="button" class="nav-item" data-mgmt="enter-stand"><span class="nav-icon">⇄</span><span>สลับไประบบแสตนเชียร์</span></button>
            <button type="button" class="nav-item" data-mgmt="host-exit"><span class="nav-icon">↩</span><span>กลับสู่ PIRIvoice</span></button>
          </div>
        </aside>
      `;
    }

    return `
      <aside class="sidebar" aria-label="เมนูพื้นที่ทำงานกิจกรรม Pixel Stand">
        <div class="brand-row">
          <span class="logo pixel">▦</span>
          <div>
            <div class="brand-title">Pixel Stand</div>
            <small>ระบบแปรอักษรแผ่นป้าย 5×5</small>
          </div>
        </div>
        <div class="project-box stack-sm">
          <div class="row between">
            <strong>${esc(ev.name)}</strong>
          </div>
          <small>${ev.rows} แถว (A–I) × ${ev.cols} หลัก · ป้าย 5×5</small>
        </div>

        ${nav('events', '←', 'รายการกิจกรรมทั้งหมด')}
        ${nav('event-overview', '▦', 'ภาพรวมกิจกรรม')}

        <div class="nav-group-title">เตรียมผังและสี</div>
        ${nav('stands', '▤', 'ผังแสตนและเพลท 5×5')}
        ${nav('palettes', '◈', 'ชุดสีแผ่นป้าย Side A / B')}
        ${nav('roster', '♙', 'จัดที่นั่งและห้องเรียน')}

        <div class="nav-group-title">ออกแบบและควบคุมโชว์</div>
        ${nav('stunts', '★', 'ฉากแปรอักษร')}
        ${nav('converter', '🖼', 'แปลงรูปภาพเป็นพิกเซล')}
        ${nav('live', '◉', 'ควบคุมคิวสด')}
        ${nav('seat-viewer', '⌕', 'ตรวจป้ายรายที่นั่ง')}

        <div class="nav-group-title">เอกสารและมุมมองนักเรียน</div>
        ${nav('exports', '🖨', 'ส่งออกเอกสาร')}
        ${nav('student-viewer', '□', 'จอมือถือนักเรียน (/e)')}

        <div class="sidebar-footer">
          ${nav('settings', '⚙', 'ตั้งค่ากิจกรรม')}
          <button type="button" class="nav-item" data-mgmt="enter-stand"><span class="nav-icon">⇄</span><span>สลับไประบบแสตนเชียร์</span></button>
          <button type="button" class="nav-item" data-mgmt="host-exit"><span class="nav-icon">↩</span><span>กลับสู่ PIRIvoice</span></button>
        </div>
      </aside>
    `;
  }

  function renderPixelStudioFullscreen() {
    const st = P.state;
    const px = st.pixel;
    const cMap = allColors(px);
    const scene = px.scenes.find((s) => s.id === px.selectedSceneId) || px.scenes[0];
    const activePalette = scene.side === 'B' ? px.paletteB : px.paletteA;
    const darkCls = st.themePolicy === 'dark' ? ' theme-dark' : '';

    return `
      <div class="studio-shell${darkCls}">
        <header class="studio-topbar">
          <span class="logo pixel">▦</span>
          <button type="button" class="ghost sm" data-px="nav" data-page="stunts">← ฉากแปรอักษร</button>
          <div>
            <div class="row-nowrap">
              <strong>${esc(scene.code)} · ${esc(scene.title)}</strong>
              <span class="tag info">ด้านป้าย: Side ${esc(scene.side)}</span>
            </div>
            <small>Pixel Studio · ที่นั่งกำลังซูมแก้ไข: ${esc(px.selectedSeatLabel)} (5×5 = 25 ช่องย่อย)</small>
          </div>
          <span class="spacer"></span>
          <span class="tag ok">✓ บันทึกอัตโนมัติ (RLE)</span>
          <button type="button" class="sm" data-px="nav" data-page="converter">แปลงรูปภาพเข้าฉากนี้</button>
          <button type="button" class="sm" data-px="nav" data-page="stadium-3d">มุมมองสนาม 3D</button>
          <button type="button" class="primary sm" data-px="publish-scene">เผยแพร่ฉากนี้</button>
        </header>

        <div class="studio-work-grid">
          <aside class="studio-pane">
            <h2>เครื่องมือวาดพิกเซล</h2>
            <div class="stack-sm">
              ${[
                ['brush', 'พู่กันวาดพิกเซล'],
                ['fill', 'เทสีทั้งพื้นที่'],
                ['line', '╱ ลากเส้นตรง'],
                ['rect', '▭ สี่เหลี่ยม'],
                ['eraser', 'ยางลบ (ช่องว่าง)'],
              ].map(([id, label]) => `<button type="button" class="sm full ${px.activeTool === id ? 'sel-active' : ''}" style="justify-content:flex-start;" data-px="pick-tool" data-tool="${id}">${label}</button>`).join('')}
            </div>
            <hr class="rule" />
            <h3>ชุดสี Side ${esc(scene.side)}</h3>
            <div class="stack-sm">
              ${activePalette.map((c) => `
                <button type="button" class="sm full between ${px.activeBrushColorId === c.id ? 'active' : ''}" data-px="pick-color" data-cid="${c.id}">
                  <span><span class="swatch" style="background:${c.hex};"></span> ${esc(c.name)}</span>
                  <span class="mono">${esc(c.code)}</span>
                </button>
              `).join('')}
            </div>
          </aside>

          <section class="studio-pane">
            <div class="row between">
              <div>
                <h2>ผังรวมทั้งแสตน (9 × 33 ที่นั่ง = 45 × 165 พิกเซลย่อย) + ซูมแผ่นป้าย 5×5</h2>
                <small>คลิกช่องย่อยบนป้าย 5×5 ด้านล่างเพื่อระบายสีจริง (สีขาวมีเส้นขอบในตัว ไม่จมหายกับพื้นขาว)</small>
              </div>
              <span class="tag mono">กำลังแก้ป้ายของที่นั่ง ${esc(px.selectedSeatLabel)}</span>
            </div>

            <div class="cols-2" style="align-items:center;">
              <div class="stack-sm">
                <small class="muted">ภาพรวมทั้งแสตน (ตัวอย่างย่อ)</small>
                ${P.renderMiniGridHtml(
                  Object.fromEntries(
                    Array.from({ length: P.ROWS * P.COLS }, (_, idx) => {
                      const r = Math.floor(idx / P.COLS);
                      const c = idx % P.COLS;
                      return [`${r},${c}`, P.isHeartSeat(r, c) ? (scene.side === 'B' ? '#EC4899' : '#A92132') : '#FFFFFF'];
                    })
                  )
                )}
              </div>
              <div class="stack-sm" style="justify-items:center;">
                <strong>แผ่นป้าย 5×5 ของที่นั่ง ${esc(px.selectedSeatLabel)} (คลิกระบายสีได้)</strong>
                ${renderPlate5x5(scene.plate, cMap, true, 215)}
                <small class="muted">นักเรียน 1 คนถือแผ่นป้ายที่มีตาราง 5×5 ช่องย่อยตามรหัสสีด้านบน</small>
              </div>
            </div>
          </section>

          <aside class="studio-pane">
            <h2>สลับฉากอย่างรวดเร็ว</h2>
            <div class="stack-sm">
              ${px.scenes.map((s) => `
                <button type="button" class="cue-card ${s.id === scene.id ? 'current' : ''}" data-px="select-scene" data-sid="${s.id}">
                  <div class="row between">
                    <strong class="mono">${esc(s.code)}</strong>
                    <span class="tag ${s.published ? 'ok' : 'warn'}">${s.published ? 'เผยแพร่แล้ว' : 'ฉบับร่าง'}</span>
                  </div>
                  <span>${esc(s.title)}</span>
                  <small>ชุดสี Side ${esc(s.side)} · ${s.isMain ? 'ฉากหลัก (พิมพ์ลงป้าย)' : 'ฉากเสริม'}</small>
                </button>
              `).join('')}
            </div>
          </aside>
        </div>
      </div>
    `;
  }

  function renderStadium3dFullscreen() {
    const px = P.state.pixel;
    const scene = px.scenes.find((s) => s.id === px.selectedSceneId) || px.scenes[0];
    return `
      <div class="studio-shell theme-dark">
        <header class="studio-topbar">
          <span class="logo pixel">▦</span>
          <button type="button" class="ghost sm" data-px="nav" data-page="stunts">← กลับหน้าฉากแปรอักษร</button>
          <strong>มุมมองจำลองสนามจริง 3D · ${esc(scene.code)} ${esc(scene.title)}</strong>
          <span class="spacer"></span>
          <button type="button" class="sm" data-px="flip-side-toast">พลิกป้าย Side A ↔ Side B (180°)</button>
          <button type="button" class="primary sm" data-px="nav" data-page="pixel-studio">แก้พิกเซลใน Studio</button>
        </header>
        <div class="main-area stack-lg" style="max-width:1040px;">
          <div class="panel stack" style="padding:28px;text-align:center;">
            <small class="muted">จำลองอัฒจันทร์ 3 มิติ (มุมกล้องผู้ชมกลางสนาม)</small>
            <div style="transform:perspective(680px) rotateX(16deg);max-width:760px;margin:12px auto;width:100%;">
              ${P.renderMiniGridHtml(
                Object.fromEntries(
                  Array.from({ length: P.ROWS * P.COLS }, (_, idx) => {
                    const r = Math.floor(idx / P.COLS);
                    const c = idx % P.COLS;
                    return [`${r},${c}`, P.isHeartSeat(r, c) ? '#A92132' : '#FFFFFF'];
                  })
                )
              )}
            </div>
            <small class="muted">คลิกที่นั่งในมุมมอง 3D เพื่อตรวจสอบแผ่นป้าย 5×5 ของที่นั่งนั้นได้ทันที</small>
          </div>
        </div>
      </div>
    `;
  }

  function renderPixelMainContent() {
    const st = P.state;
    const px = st.pixel;
    const cMap = allColors(px);
    const ev = px.events[0];
    const scene = px.scenes.find((s) => s.id === px.selectedSceneId) || px.scenes[0];

    switch (st.pixelPage) {
      case 'events':
        return `
          <div class="page-head">
            <div>
              <h1>รายการกิจกรรมแปรอักษร</h1>
              <p class="muted">เลือกกิจกรรมที่ต้องการจัดการผังแผ่นป้าย 5×5 ชุดสี และฉากแปรอักษร</p>
            </div>
            <button type="button" class="primary" data-px="toast" data-msg="สร้างกิจกรรมแปรอักษรใหม่">+ สร้างกิจกรรมใหม่</button>
          </div>
          <div class="cols-2">
            ${px.events.map((e) => `
              <article class="panel stack">
                <div class="row between">
                  <h2>${esc(e.name)}</h2>
                  <span class="tag ${e.status === 'active' ? 'ok' : ''}">${e.status === 'active' ? 'กำลังใช้งาน' : 'เก็บถาวร'}</span>
                </div>
                <p class="muted">ผัง ${e.rows} × ${e.cols} ที่นั่ง · แผ่นป้าย ${e.subRows}×${e.subCols} ช่องย่อยต่อที่นั่ง</p>
                <p>เผยแพร่แล้ว ${e.publishedCount} / ${e.totalScenes} ฉากแปรอักษร</p>
                <div class="row between">
                  <button type="button" class="primary sm" data-px="nav" data-page="event-overview">เปิดจัดการกิจกรรม</button>
                  <small class="mono muted">/e/${esc(e.slug)}</small>
                </div>
              </article>
            `).join('')}
          </div>
        `;

      case 'positions':
      case 'users':
      case 'audit':
        return `
          <div class="page-head">
            <div>
              <h1>${st.pixelPage === 'positions' ? 'ฝ่ายและห้องเรียน (Global Directory)' : st.pixelPage === 'users' ? 'ผู้ใช้งานและสิทธิ์ระบบ' : 'บันทึกการใช้งานระบบ (Audit Log)'}</h1>
              <p class="muted">ใช้รูปแบบตาราง ปุ่ม และช่องค้นหามาตรฐานเดียวกับ PIRIvoice Clean Workspace (พร้อมหน่วงเวลาค้นหาอัตโนมัติ)</p>
            </div>
          </div>
          <div class="panel stack">
            <input type="search" placeholder="ค้นหารายการ..." style="max-width:340px;" />
            <table class="data-table">
              <thead><tr><th>รายการ</th><th>รายละเอียด</th><th>สถานะ</th></tr></thead>
              <tbody>
                <tr><td><strong>ฝ่ายนั่งแสตน (seated)</strong></td><td>นักเรียนประจำที่นั่งถือป้าย 5×5</td><td><span class="tag ok">ระบบหลัก</span></td></tr>
                <tr><td><strong>ฝ่ายสำรอง (reserve)</strong></td><td>นักเรียนสำรองพร้อมสลับเข้าแถว</td><td><span class="tag info">พร้อมใช้งาน</span></td></tr>
              </tbody>
            </table>
          </div>
        `;

      case 'event-overview':
        return `
          <div class="page-head">
            <div>
              <div class="breadcrumb">รายการกิจกรรม / ${esc(ev.name)}</div>
              <h1>ภาพรวมกิจกรรมแปรอักษร</h1>
              <p class="muted">ตรวจสอบความพร้อมของผังเพลท 5×5 ชุดสีด้านหน้า-หลัง และฉากที่เผยแพร่ให้นักเรียนแล้ว</p>
            </div>
            <div class="row">
              <button type="button" data-px="nav" data-page="stadium-3d">ดูตัวอย่างสนาม 3D</button>
              <button type="button" class="primary" data-px="nav" data-page="pixel-studio">เข้า Pixel Studio →</button>
            </div>
          </div>

          <div class="stack-lg">
            <div class="metrics-4">
              <div class="panel metric-card"><small>ผังที่นั่งทั้งหมด</small><strong>297</strong><small>แถว A–I × หลัก 1–33 (ป้าย 5×5)</small></div>
              <div class="panel metric-card"><small>ชุดสีแผ่นป้าย Side A / B</small><strong>ครบ 2 ด้าน</strong><small class="ok-text">✓ ผูกชุดสีพร้อมวาดแล้ว</small></div>
              <div class="panel metric-card"><small>ฉากแปรอักษรพร้อมแสดง</small><strong>${px.scenes.filter((s) => s.published).length} / ${px.scenes.length}</strong><small>ฉากหลักพิมพ์ลงป้าย ${px.scenes.filter((s) => s.isMain).length} ฉาก</small></div>
              <div class="panel metric-card"><small>ลิงก์มือถือนักเรียน</small><strong class="mono" style="font-size:16px;">/e/${esc(ev.slug)}</strong><small><button type="button" class="xs ghost" data-px="nav" data-page="student-viewer">ดูตัวอย่างมือถือ →</button></small></div>
            </div>

            <div class="cols-2">
              <section class="panel stack-sm">
                <h2>ขั้นตอนเตรียมความพร้อม</h2>
                <div class="task-row"><span class="check-circle done">✓</span><div><strong>1. กำหนดขนาดแสตนและเพลท 5×5</strong><br /><small>9 × 33 ที่นั่ง (45 × 165 พิกเซลรวม)</small></div><span class="spacer"></span><button type="button" class="xs ghost" data-px="nav" data-page="stands">ตั้งค่า ›</button></div>
                <div class="task-row"><span class="check-circle done">✓</span><div><strong>2. ผูกชุดสีแผ่นป้าย Side A และ Side B</strong><br /><small>แสดงสถานะชัดเจน ไม่ติดปัญหาสิทธิ์ผู้ออกแบบเข้าหน้าตั้งค่าไม่ได้</small></div><span class="spacer"></span><button type="button" class="xs ghost" data-px="nav" data-page="palettes">ดูชุดสี ›</button></div>
                <div class="task-row"><span class="check-circle done">✓</span><div><strong>3. ออกแบบฉากแปรอักษรหรือแปลงจากรูปภาพ</strong><br /><small>มี ${px.scenes.length} ฉากในรายการ</small></div><span class="spacer"></span><button type="button" class="xs ghost" data-px="nav" data-page="stunts">จัดการฉาก ›</button></div>
              </section>

              <section class="panel stack">
                <div class="row between">
                  <h2>ตัวอย่างป้าย 5×5 ของที่นั่ง ${esc(px.selectedSeatLabel)}</h2>
                  <span class="tag info">${esc(scene.code)} · ${esc(scene.title)}</span>
                </div>
                <div class="row" style="gap:16px;">
                  ${renderPlate5x5(scene.plate, cMap, false, 112)}
                  <div class="stack-sm">
                    <strong>แต่ละที่นั่งถือป้ายตาราง 5×5 ช่องย่อย</strong>
                    <small class="muted">แตกต่างจากระบบแสตนเชียร์ที่เป็นการยกอุปกรณ์มือซ้าย-ขวาตามจังหวะเพลง</small>
                    <button type="button" class="sm" data-px="nav" data-page="pixel-studio">แก้ไขพิกเซลใน Studio →</button>
                  </div>
                </div>
              </section>
            </div>
          </div>
        `;

      case 'stands':
        return `
          <div class="page-head">
            <div>
              <div class="breadcrumb">${esc(ev.name)} / เตรียมผังและสี</div>
              <h1>ผังแสตนและขนาดแผ่นป้าย 5×5</h1>
              <p class="muted">ใช้คำศัพท์ "แถว (A–I)" และ "หลัก (1–33)" ตรงกันทุกหน้า พร้อมระบุขนาดช่องย่อยต่อแผ่นป้ายอย่างชัดเจน</p>
            </div>
          </div>
          <div class="cols-2">
            <section class="panel stack">
              <h2>ขนาดผังและแผ่นป้ายพิกเซล</h2>
              <div class="cols-2">
                <div><small>จำนวนแถว (A–I)</small><div class="panel-subtle mono">9 แถว (ล่างขึ้นบน)</div></div>
                <div><small>จำนวนหลัก (1–33)</small><div class="panel-subtle mono">33 หลัก (ซ้ายไปขวา)</div></div>
                <div><small>ช่องย่อยแนวตั้งต่อป้าย</small><div class="panel-subtle mono">5 ช่องย่อย</div></div>
                <div><small>ช่องย่อยแนวนอนต่อป้าย</small><div class="panel-subtle mono">5 ช่องย่อย</div></div>
              </div>
              <small class="ok-text">✓ ความละเอียดภาพพิกเซลรวมทั้งแสตน: 45 × 165 พิกเซล (7,425 ช่องย่อย)</small>
            </section>
            <section class="panel stack">
              <h2>การกั้นที่นั่งว่าง / ทางเดิน</h2>
              <p class="muted">คลิกกั้นตำแหน่งเสาหรือบันไดบนผังได้โดยไม่หลุดออกจากเมนูของกิจกรรม</p>
              ${P.renderMiniGridHtml({})}
            </section>
          </div>
        `;

      case 'palettes':
        return `
          <div class="page-head">
            <div>
              <div class="breadcrumb">${esc(ev.name)} / เตรียมผังและสี</div>
              <h1>ชุดสีแผ่นป้าย Side A และ Side B</h1>
              <p class="muted">แสดงการผูกชุดสีด้านหน้า (Side A) และด้านหลัง (Side B) ไว้บนหน้านี้โดยตรง เพื่อไม่ให้ผู้ออกแบบติดค้างเมื่อเริ่มสร้างฉาก</p>
            </div>
          </div>
          <div class="cols-2">
            <section class="panel stack">
              <div class="row between">
                <h2>ชุดสีด้านหน้า (Side A)</h2>
                <span class="tag ok">ผูกใช้งานอยู่</span>
              </div>
              <p><small>${esc(px.sideAPaletteName)}</small></p>
              <div class="row">
                ${px.paletteA.map((c) => `
                  <span class="panel-subtle row" style="padding:6px 10px;">
                    <span class="swatch" style="background:${c.hex};"></span>
                    <span><strong>${esc(c.code)}</strong> · ${esc(c.name)}</span>
                  </span>
                `).join('')}
              </div>
            </section>
            <section class="panel stack">
              <div class="row between">
                <h2>ชุดสีด้านหลัง (Side B)</h2>
                <span class="tag ok">ผูกใช้งานอยู่</span>
              </div>
              <p><small>${esc(px.sideBPaletteName)}</small></p>
              <div class="row">
                ${px.paletteB.map((c) => `
                  <span class="panel-subtle row" style="padding:6px 10px;">
                    <span class="swatch" style="background:${c.hex};"></span>
                    <span><strong>${esc(c.code)}</strong> · ${esc(c.name)}</span>
                  </span>
                `).join('')}
              </div>
            </section>
          </div>
        `;

      case 'stunts':
        return `
          <div class="page-head">
            <div>
              <div class="breadcrumb">${esc(ev.name)} / ออกแบบและควบคุมโชว์</div>
              <h1>ฉากแปรอักษร (${px.scenes.length} ฉาก)</h1>
              <p class="muted">จัดลำดับฉาก เลือกฉากหลักสำหรับพิมพ์ลงใบป้ายประจำที่นั่ง (แนะนำ ≤ 6 ฉาก/หน้า A4 หรือ 16 ฉากสำหรับแผ่นรวม 4×4)</p>
            </div>
            <div class="row">
              <button type="button" data-px="nav" data-page="converter">แปลงรูปภาพเป็นฉากใหม่</button>
              <button type="button" class="primary" data-px="add-scene">+ สร้างฉากแปรอักษร</button>
            </div>
          </div>
          <div class="cols-3">
            ${px.scenes.map((s) => `
              <article class="panel stack">
                <div class="row between">
                  <span class="tag mono">${esc(s.code)} · Side ${esc(s.side)}</span>
                  <span class="tag ${s.published ? 'ok' : 'warn'}">${s.published ? 'เผยแพร่แล้ว' : 'ฉบับร่าง'}</span>
                </div>
                <div class="row" style="gap:12px;">
                  ${renderPlate5x5(s.plate, cMap, false, 78)}
                  <div>
                    <h2>${esc(s.title)}</h2>
                    <small class="muted">หมวด: ${esc(s.section)}</small><br />
                    <small>${s.isMain ? '★ ฉากหลัก (พิมพ์ลงป้าย)' : 'ฉากเสริม'}</small>
                  </div>
                </div>
                <div class="row between">
                  <button type="button" class="primary sm" data-px="open-scene-studio" data-sid="${s.id}">เปิดใน Pixel Studio</button>
                  <button type="button" class="sm" data-px="toggle-main" data-sid="${s.id}">${s.isMain ? 'ถอดจากฉากหลัก' : 'ตั้งเป็นฉากหลัก'}</button>
                </div>
              </article>
            `).join('')}
          </div>
        `;

      case 'converter':
        return `
          <div class="page-head">
            <div>
              <div class="breadcrumb">${esc(ev.name)} / ออกแบบและควบคุมโชว์</div>
              <h1>แปลงรูปภาพเป็นพิกเซล (รวมศูนย์ในพื้นที่กิจกรรม)</h1>
              <p class="muted">รวมหน้าอัปโหลดรูปใหม่และหน้าแปลงรูปเข้าด้วยกันโดยไม่กระโดดออกจากแถบเมนูของกิจกรรม</p>
            </div>
            <button type="button" class="primary" data-px="apply-converter-to-studio">ส่งผลลัพธ์เข้า Pixel Studio →</button>
          </div>
          <div class="cols-2" style="grid-template-columns: minmax(0, 1fr) 330px;">
            <section class="panel stack">
              <div class="row between">
                <strong>ตัวอย่างผลลัพธ์การแปลงสี CIELAB ΔE2000 (45 × 165 พิกเซล)</strong>
                <span class="tag ok">ลากไฟล์รูปวางได้จริง</span>
              </div>
              ${P.renderMiniGridHtml(
                Object.fromEntries(
                  Array.from({ length: P.ROWS * P.COLS }, (_, idx) => {
                    const r = Math.floor(idx / P.COLS);
                    const c = idx % P.COLS;
                    if (P.isHeartSeat(r, c)) return [`${r},${c}`, px.converterDither === 'none' ? '#A92132' : '#A92132 / #F59E0B'];
                    return [`${r},${c}`, px.converterBgRemove ? '' : '#FFFFFF'];
                  })
                )
              )}
            </section>
            <aside class="panel stack">
              <h2>ตั้งค่าการจับคู่สี</h2>
              <label><small>รูปแบบการเกลี่ยเม็ดสี (Dithering)</small>
                <select data-px-input="dither">
                  <option value="floyd" ${px.converterDither === 'floyd' ? 'selected' : ''}>Floyd–Steinberg (ไล่เฉดนุ่มนวล)</option>
                  <option value="bayer" ${px.converterDither === 'bayer' ? 'selected' : ''}>Bayer (ลวดลายเรขาคณิต)</option>
                  <option value="none" ${px.converterDither === 'none' ? 'selected' : ''}>ไม่เกลี่ยสี (ขอบคมชัด)</option>
                </select>
              </label>
              <label class="row" style="font-size:13px;cursor:pointer;">
                <input type="checkbox" ${px.converterBgRemove ? 'checked' : ''} data-px-input="bg-remove" />
                <span>ตัดพื้นหลังเป็นช่องว่างอัตโนมัติ</span>
              </label>
              <div>
                <small>อนุญาตให้ใช้สีจากชุดสี Side A:</small>
                <div class="row" style="margin-top:6px;">
                  ${px.paletteA.map((c) => `<span class="tag"><span class="swatch" style="background:${c.hex};width:12px;height:12px;"></span> ${esc(c.code)}</span>`).join('')}
                </div>
              </div>
            </aside>
          </div>
        `;

      case 'roster':
        return `
          <div class="page-head">
            <div>
              <div class="breadcrumb">${esc(ev.name)} / เตรียมผังและสี</div>
              <h1>จัดที่นั่งและห้องเรียน</h1>
              <p class="muted">คลิกที่นั่งเพื่อเปิดลิ้นชักค้นหานักเรียนในหน้าเดิม (ไม่กระโดดออกไปเมนูผู้ดูแลกลางอีกต่อไป)</p>
            </div>
          </div>
          <div class="cols-2" style="grid-template-columns: minmax(0, 1fr) 320px;">
            <section class="panel stack">
              <strong>ผังที่นั่งแปรอักษร (แถว A–I × หลัก 1–33)</strong>
              <table class="data-table">
                <thead><tr><th>ที่นั่ง</th><th>นักเรียน</th><th>ห้องเรียน</th><th>จัดการ</th></tr></thead>
                <tbody>
                  <tr><td class="mono"><strong>A01</strong></td><td>นายกิตติพงศ์ พิริยาลัย</td><td>ม.4/1</td><td><button type="button" class="xs" data-px="pick-seat" data-seat="A01">เปลี่ยนคน</button></td></tr>
                  <tr><td class="mono"><strong>B12</strong></td><td>น.ส. ชนิกานต์ พิริยาลัย</td><td>ม.4/2</td><td><button type="button" class="xs" data-px="pick-seat" data-seat="B12">เปลี่ยนคน</button></td></tr>
                </tbody>
              </table>
            </section>
            <aside class="panel stack">
              <h2>ลงชื่อประจำที่นั่ง ${esc(px.selectedSeatLabel)}</h2>
              <input type="search" placeholder="ค้นหาชื่อหรือรหัสนักเรียน PIRIvoice..." value="ชนิกานต์" />
              <small class="muted">หากนักเรียนมีที่นั่งเดิมอยู่แล้ว ระบบจะให้เลือกได้ว่าจะ "ย้ายที่นั่ง" หรือ "สลับที่นั่งกัน"</small>
              <button type="button" class="primary sm" data-px="toast" data-msg="บันทึกผู้ถือป้ายประจำที่นั่งแล้ว">บันทึกที่นั่ง ${esc(px.selectedSeatLabel)}</button>
            </aside>
          </div>
        `;

      case 'live':
      case 'seat-viewer':
        return `
          <div class="page-head">
            <div>
              <div class="breadcrumb">${esc(ev.name)} / ออกแบบและควบคุมโชว์</div>
              <h1>${st.pixelPage === 'live' ? 'ควบคุมคิวแปรอักษรสด' : 'ตรวจป้ายรายที่นั่ง (สำหรับสตาฟ)'}</h1>
              <p class="muted">สั่งเปลี่ยนฉากด้วยปุ่ม "แสดงฉากนี้" อย่างชัดเจน ป้องกันการกดพลาดระหว่างแสดงจริง</p>
            </div>
          </div>
          <div class="cols-2">
            ${px.scenes.map((s, idx) => `
              <section class="panel row between" style="${px.liveIndex === idx ? 'border:2px solid var(--brand);' : ''}">
                <div class="row" style="gap:12px;">
                  ${renderPlate5x5(s.plate, cMap, false, 68)}
                  <div>
                    <span class="tag ${px.liveIndex === idx ? 'brand' : ''}">${px.liveIndex === idx ? 'กำลังแสดงบนจอเด็ก' : `ลำดับ ${idx + 1}`}</span>
                    <h2>${esc(s.code)} · ${esc(s.title)}</h2>
                    <small>ใช้ชุดสีด้าน Side ${esc(s.side)}</small>
                  </div>
                </div>
                <button type="button" class="${px.liveIndex === idx ? 'active' : 'primary'} sm" data-px="go-live" data-idx="${idx}">
                  ${px.liveIndex === idx ? 'กำลังแสดงอยู่' : 'แสดงฉากนี้'}
                </button>
              </section>
            `).join('')}
          </div>
        `;

      case 'exports':
        return `
          <div class="page-head">
            <div>
              <div class="breadcrumb">${esc(ev.name)} / เอกสาร</div>
              <h1>ส่งออกเอกสารและแผ่นโค้ด</h1>
              <p class="muted">อธิบายความแตกต่างของเอกสารแต่ละชุดและจำนวนฉากต่อหน้าอย่างชัดเจน</p>
            </div>
          </div>
          <div class="cols-2" style="margin-bottom:16px;">
            <article class="panel stack-sm">
              <h2>1. ใบป้ายประจำที่นั่ง A4 (PDF รายคน)</h2>
              <p class="muted">พิมพ์ตาราง 5×5 ของฉากหลักประจำเก้าอี้แต่ละตัว (แนะนำไม่เกิน 6 ฉากหลักต่อหน้าเพื่อให้อ่านง่าย)</p>
              <button type="button" class="primary sm" data-px="queue-export" data-kind="ใบป้ายประจำที่นั่ง A4 (PDF)">สร้างไฟล์ PDF รายที่นั่ง</button>
            </article>
            <article class="panel stack-sm">
              <h2>2. แผ่นรวมโค้ด 4×4 + QR (PDF ภาพรวม)</h2>
              <p class="muted">รวมผังย่อสูงสุด 16 ฉากหลักในหน้าเดียว พร้อม QR ให้นักเรียนสแกนเปิดดูบนมือถือ</p>
              <button type="button" class="sm" data-px="queue-export" data-kind="แผ่นรวมโค้ด 4×4 + QR (PDF)">สร้างแผ่นรวม 4×4</button>
            </article>
          </div>
          <div class="panel stack-sm">
            <h2>ประวัติงานส่งออกล่าสุด</h2>
            <table class="data-table">
              <thead><tr><th>ประเภทไฟล์</th><th>เวลา</th><th>สถานะ</th></tr></thead>
              <tbody>
                ${px.exportJobs.map((j) => `<tr><td>${esc(j.kind)}</td><td class="mono">${esc(j.time)}</td><td><span class="tag ok">${esc(j.status)}</span></td></tr>`).join('')}
              </tbody>
            </table>
          </div>
        `;

      case 'student-viewer': {
        const liveScene = px.scenes[px.liveIndex] || px.scenes[0];
        return `
          <div class="page-head">
            <div>
              <div class="breadcrumb">${esc(ev.name)} / ตัวอย่างหน้าจอมือถือนักเรียน</div>
              <h1>หน้าจอมือถือนักเรียน (/e/${esc(ev.slug)})</h1>
              <p class="muted">แก้ปัญหาช่องสีขาวกลืนหายไปกับพื้นการ์ด และแก้สวิตช์ "ติดตามคิวสด" ให้ตัดการซิงก์ทันทีเมื่อปิด</p>
            </div>
          </div>
          <div class="phone-frame stack" style="padding:16px;">
            <div class="row between">
              <div><strong>${esc(ev.name)}</strong><br /><small>น.ส. ชนิกานต์ · ม.4/2</small></div>
              <span class="tag info mono">ที่นั่ง B12</span>
            </div>
            <div class="row between panel-subtle">
              <label class="row" style="font-size:13px;cursor:pointer;">
                <input type="checkbox" ${px.studentFollowLive ? 'checked' : ''} data-px-input="stu-follow" />
                <span><strong>ติดตามคิวสดอัตโนมัติ</strong></span>
              </label>
              <span class="tag ${px.studentFollowLive ? 'ok' : ''}">${px.studentFollowLive ? 'คิวสดเปิดอยู่' : 'โหมดดูเองอิสระ'}</span>
            </div>
            <div class="panel stack" style="align-items:center;text-align:center;">
              <span class="tag brand mono">${esc(liveScene.code)} · ใช้ป้ายด้าน Side ${esc(liveScene.side)}</span>
              <h2>${esc(liveScene.title)}</h2>
              ${renderPlate5x5(liveScene.plate, cMap, false, 185)}
              <small class="muted">ช่องสีขาวมีเส้นขอบเทาอ่อนชัดเจนทุกช่อง ไม่กลืนหายไปกับพื้นขาว</small>
            </div>
          </div>
        `;
      }

      default:
        return `
          <div class="page-head">
            <div>
              <div class="breadcrumb">${esc(ev.name)}</div>
              <h1>ตั้งค่ากิจกรรมและลายน้ำป้องกันภาพหลุด</h1>
              <p class="muted">ตัดข้อความเก่าของระบบแสตนเชียร์ที่เคยตกค้างออก คงเฉพาะการตั้งค่าของ Pixel Stand แท้จริง</p>
            </div>
          </div>
          <div class="panel stack" style="max-width:640px;">
            <label><small>ชื่อกิจกรรม</small><input type="text" value="${esc(ev.name)}" /></label>
            <label class="row"><input type="checkbox" checked /> <span>แสดงลายน้ำรหัสนักเรียนบนหน้าจอมือถือ (Watermark)</span></label>
            <button type="button" class="primary sm" style="width:fit-content;" data-px="toast" data-msg="บันทึกการตั้งค่ากิจกรรมแล้ว">บันทึกการตั้งค่า</button>
          </div>
        `;
    }
  }

  function renderPixelStandSurface() {
    const st = P.state;
    if (st.pixelPage === 'pixel-studio') return renderPixelStudioFullscreen();
    if (st.pixelPage === 'stadium-3d') return renderStadium3dFullscreen();

    const themeCls = st.themePolicy === 'dark' ? ' theme-dark' : '';
    return `
      <div class="shell${themeCls}">
        ${renderPixelSidebar()}
        <main class="main-area">
          ${st.toastMsg ? `<div class="banner info" style="margin-bottom:14px;"><span>${esc(st.toastMsg)}</span><button type="button" class="xs ghost" data-mgmt="dismiss-toast">✕</button></div>` : ''}
          ${renderPixelMainContent()}
        </main>
      </div>
    `;
  }

  function handlePixelClick(ev) {
    const st = P.state;
    const px = st.pixel;
    const el = ev.target.closest('[data-px]');
    if (!el) return false;
    const act = el.dataset.px;

    switch (act) {
      case 'nav':
        st.pixelPage = el.dataset.page;
        st.toastMsg = '';
        P.notify();
        return true;
      case 'open-scene-studio':
        px.selectedSceneId = Number(el.dataset.sid);
        st.pixelPage = 'pixel-studio';
        P.notify();
        return true;
      case 'select-scene':
        px.selectedSceneId = Number(el.dataset.sid);
        P.notify();
        return true;
      case 'pick-tool':
        px.activeTool = el.dataset.tool;
        P.notify();
        return true;
      case 'pick-color':
        px.activeBrushColorId = Number(el.dataset.cid);
        if (px.activeTool === 'eraser') px.activeTool = 'brush';
        P.notify();
        return true;
      case 'paint-subcell': {
        const scene = px.scenes.find((s) => s.id === px.selectedSceneId) || px.scenes[0];
        const i = Number(el.dataset.idx);
        if (px.activeTool === 'eraser') scene.plate[i] = 0;
        else if (px.activeTool === 'fill') scene.plate = scene.plate.map(() => px.activeBrushColorId);
        else scene.plate[i] = px.activeBrushColorId;
        P.notify();
        return true;
      }
      case 'publish-scene': {
        const scene = px.scenes.find((s) => s.id === px.selectedSceneId) || px.scenes[0];
        scene.published = true;
        P.showToast(`เผยแพร่ฉาก "${scene.title}" เรียบร้อยแล้ว`);
        st.pixelPage = 'stunts';
        return true;
      }
      case 'add-scene': {
        const nextNum = px.scenes.length + 1;
        const newS = {
          id: Date.now(),
          code: `A-0${nextNum}`,
          title: `ฉากใหม่ที่ ${nextNum}`,
          section: 'แปรอักษรหลัก',
          side: 'A',
          isMain: true,
          published: false,
          plate: Array(25).fill(2),
        };
        px.scenes.push(newS);
        px.selectedSceneId = newS.id;
        st.pixelPage = 'pixel-studio';
        P.notify();
        return true;
      }
      case 'toggle-main': {
        const s = px.scenes.find((x) => x.id === Number(el.dataset.sid));
        if (s) { s.isMain = !s.isMain; P.notify(); }
        return true;
      }
      case 'apply-converter-to-studio':
        st.pixelPage = 'pixel-studio';
        P.showToast('ส่งตารางพิกเซลที่แปลงจากรูปภาพเข้าสู่ Pixel Studio เป็น 1 ขั้นย้อนกลับ (Undo) แล้ว');
        return true;
      case 'pick-seat':
        px.selectedSeatLabel = el.dataset.seat;
        P.notify();
        return true;
      case 'go-live':
        px.liveIndex = Number(el.dataset.idx);
        P.showToast(`สั่งแสดงฉากลำดับที่ ${px.liveIndex + 1} ไปยังหน้าจอมือถือนักเรียนแล้ว`);
        return true;
      case 'queue-export':
        px.exportJobs.unshift({ id: `job-${Date.now()}`, kind: el.dataset.kind, status: 'สำเร็จพร้อมดาวน์โหลด', time: 'เมื่อสักครู่' });
        P.showToast(`สร้างไฟล์ "${el.dataset.kind}" เสร็จสมบูรณ์`);
        return true;
      case 'flip-side-toast':
        P.showToast('จำลองการพลิกแผ่นป้าย 180° ระหว่าง Side A และ Side B บนอัฒจันทร์ 3D');
        return true;
      case 'toast':
        P.showToast(el.dataset.msg || 'ดำเนินการเรียบร้อยแล้ว');
        return true;
    }
    return false;
  }

  function handlePixelChange(ev) {
    const px = P.state.pixel;
    const act = ev.target.dataset ? ev.target.dataset.pxInput : '';
    if (!act) return false;
    if (act === 'dither') {
      px.converterDither = ev.target.value;
      P.notify();
      return true;
    }
    if (act === 'bg-remove') {
      px.converterBgRemove = ev.target.checked;
      P.notify();
      return true;
    }
    if (act === 'stu-follow') {
      px.studentFollowLive = ev.target.checked;
      if (!px.studentFollowLive) px.liveActive = false; // Fixes BUG-PX-04 sticky liveActive!
      P.notify();
      return true;
    }
    return false;
  }

  P.renderPixelStandSurface = renderPixelStandSurface;
  P.handlePixelClick = handlePixelClick;
  P.handlePixelChange = handlePixelChange;
})();
