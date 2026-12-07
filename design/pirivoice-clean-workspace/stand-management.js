/* ==========================================================================
   PIRIvoice Stand — App Launcher, Management Pages, Live Conductor & SeatReview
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

  function lifecycleLabel(lc) {
    if (lc === 'preparation') return { text: 'กำลังเตรียมงาน', cls: '' };
    if (lc === 'rehearsal') return { text: 'เปิดซ้อม (นักเรียนดูได้)', cls: 'ok' };
    if (lc === 'lockdown') return { text: 'ล็อกก่อนแสดง (ปิดจอนักเรียน)', cls: 'danger' };
    return { text: 'หลังจบงาน (Showcase)', cls: 'info' };
  }

  /* ── 1. Shared PIRIvoice App Launcher (/launcher) ─────────────────────── */
  function renderLauncherSurface() {
    const themeCls = P.state.themePolicy === 'dark' ? ' theme-dark' : '';
    return `
      <div class="app-frame${themeCls}" style="justify-content:center;align-items:center;padding:24px;">
        <div class="stack-lg" style="max-width:820px;width:100%;">
          <div class="row between">
            <div class="brand-row">
              <span class="logo">P</span>
              <div>
                <div class="brand-title">PIRIvoice Stand Suite</div>
                <small>ระบบจัดการแสตนเชียร์และแปรอักษร โรงเรียนพิริยาลัยจังหวัดแพร่</small>
              </div>
            </div>
            <button type="button" class="sm" data-mgmt="host-exit">↩ กลับสู่ PIRIvoice หลัก</button>
          </div>

          <div class="panel stack-sm">
            <h1>เลือกงานที่ต้องการใช้งาน</h1>
            <p class="muted">ทั้งสองระบบใช้บัญชีผู้ใช้งานเดียวกันและเก็บรักษาข้อมูลแยกตามลักษณะการแสดงอย่างปลอดภัย</p>
            <div class="cols-2" style="margin-top:8px;">
              <article class="panel stack" style="border-width:2px;border-color:var(--brand);">
                <div class="row between">
                  <span class="logo">ส</span>
                  <span class="tag brand">ระบบแสตนเชียร์</span>
                </div>
                <div>
                  <h2>PIRIvoice Stand (แสตนเชียร์และท่าประกอบเพลง)</h2>
                  <p class="muted">จัดผังที่นั่ง แจกอุปกรณ์ซ้าย-ขวา ออกแบบท่าเชียร์ตามจังหวะเพลง ซ้อมดูภาพจริง และพิมพ์ใบคิวรายแถว/รายที่นั่ง</p>
                </div>
                <div class="row">
                  <button type="button" class="primary" data-mgmt="enter-stand">เปิดระบบแสตนเชียร์ →</button>
                  <button type="button" class="sm" data-mgmt="enter-studio-direct">เข้า Studio ตัวอย่าง</button>
                </div>
              </article>

              <article class="panel stack">
                <div class="row between">
                  <span class="logo pixel">▦</span>
                  <span class="tag info">แปรอักษรแผ่นป้าย 5×5</span>
                </div>
                <div>
                  <h2>Pixel Stand (แปรอักษรแผ่นป้ายพิกเซล)</h2>
                  <p class="muted">ตั้งค่าชุดสีด้านหน้า-ด้านหลัง (Side A / B) แปลงรูปภาพเป็นตารางพิกเซล 5×5 ต่อที่นั่ง แก้ไขใน Pixel Studio และส่งออกสมุดโค้ด</p>
                </div>
                <div class="row">
                  <button type="button" class="primary" data-mgmt="enter-pixel">เปิดระบบ Pixel Stand →</button>
                </div>
              </article>
            </div>
          </div>
        </div>
      </div>
    `;
  }

  /* ── 2. Stand Management Sidebar Shell ────────────────────────────────── */
  function renderStandSidebar() {
    const st = P.state;
    const lc = lifecycleLabel(st.project.lifecycle);
    const nav = (id, icon, label) =>
      `<button type="button" class="nav-item ${st.standPage === id ? 'active' : ''}" data-mgmt="nav" data-page="${id}"><span class="nav-icon">${icon}</span><span>${label}</span></button>`;

    return `
      <aside class="sidebar" aria-label="เมนูหลักระบบแสตนเชียร์">
        <div class="brand-row">
          <span class="logo">P</span>
          <div>
            <div class="brand-title">PIRIvoice</div>
            <small>ระบบแสตนเชียร์</small>
          </div>
        </div>

        <div class="project-box stack-sm">
          <div class="row between">
            <strong>${esc(st.project.name)}</strong>
            <span class="tag ${lc.cls}">${esc(lc.text.split(' ')[0])}</span>
          </div>
          <small>ปีการศึกษา ${esc(st.project.year)} · ${P.ROWS} × ${P.COLS} (${P.ROWS * P.COLS} ที่นั่ง)</small>
        </div>

        ${nav('projects', '⌂', 'งานของฉัน')}
        ${nav('dashboard', '▦', 'ภาพรวมงาน')}

        <div class="nav-group-title">เตรียมงาน</div>
        ${nav('layout', '▤', 'ผังแสตน')}
        ${nav('roster', '♙', 'รายชื่อนักเรียน')}
        ${nav('equipment', '□', 'จัดการอุปกรณ์')}

        <div class="nav-group-title">การแสดง</div>
        ${nav('songs', '♫', 'เพลงและท่าเชียร์')}
        ${nav('rehearsal', '▷', 'ตรวจสอบและซ้อม')}
        <button type="button" class="nav-item" data-mgmt="open-live-deck"><span class="nav-icon">◉</span><span>ควบคุมการแสดงสด</span></button>

        <div class="nav-group-title">เอกสาร</div>
        ${nav('print', '▤', 'พิมพ์เอกสาร')}

        <div class="sidebar-footer">
          ${nav('settings', '⚙', 'ตั้งค่างาน')}
          <button type="button" class="nav-item" data-mgmt="enter-pixel"><span class="nav-icon">⇄</span><span>สลับไป Pixel Stand</span></button>
          <button type="button" class="nav-item" data-mgmt="host-exit"><span class="nav-icon">↩</span><span>กลับสู่ PIRIvoice</span></button>
        </div>
      </aside>
    `;
  }

  function renderProjectsPage(compiled) {
    const st = P.state;
    const lc = lifecycleLabel(st.project.lifecycle);
    const heartPreview = compiled.framesByBeat[4] || compiled.framesByBeat[0] || {};
    return `
      <div class="page-head">
        <div>
          <h1>งานของฉัน</h1>
          <p class="muted">เลือกงานแสตนที่ต้องการเตรียมการแสดง หรือสร้างงานใหม่สำหรับปีการศึกษานี้</p>
        </div>
        <button type="button" class="primary" data-mgmt="new-project-toast">+ สร้างงานใหม่</button>
      </div>

      <div class="cols-2" style="max-width:820px;">
        <article class="panel stack">
          ${P.renderMiniGridHtml(heartPreview)}
          <div class="row between">
            <h2>${esc(st.project.name)}</h2>
            <span class="tag ${lc.cls}">${esc(lc.text)}</span>
          </div>
          <p class="muted">${esc(st.project.house)} · ปีการศึกษา ${esc(st.project.year)} · ${P.ROWS * P.COLS} ที่นั่ง</p>
          <p>1 เพลง · ${st.savedState === 'published' ? '1 เพลงพร้อมแสดง' : 'ฉบับร่างกำลังออกแบบ'}</p>
          <hr class="rule" style="margin:4px 0;" />
          <div class="row between">
            <button type="button" class="primary" data-mgmt="nav" data-page="dashboard">เปิดงาน</button>
            <button type="button" class="sm" data-mgmt="open-studio">ออกแบบท่าเชียร์ →</button>
          </div>
        </article>
      </div>
    `;
  }

  function renderDashboardPage(compiled) {
    const st = P.state;
    const activeSeats = P.ROWS * P.COLS - st.blockedSeats.length;
    const rosterCount = Object.keys(st.roster).length;
    const equipCount = Object.keys(st.equipment.seats).filter((k) => !st.blockedSeats.includes(k) && (st.equipment.seats[k] || []).length > 0).length;
    const errCount = compiled.issues.filter((i) => i.severity === 'error').length;
    const songReady = st.savedState === 'published' && errCount === 0 ? 1 : 0;
    const doneTasks = 1 + (equipCount >= activeSeats ? 1 : 0) + (rosterCount >= activeSeats ? 1 : 0) + songReady;

    return `
      <div class="page-head">
        <div>
          <div class="breadcrumb">งานของฉัน / ${esc(st.project.name)}</div>
          <h1>ภาพรวมงาน</h1>
          <p class="muted">สรุปความพร้อมและขั้นตอนถัดไปสำหรับการเตรียมแสตนเชียร์</p>
        </div>
        <div class="row">
          <span class="tag">ผัง: แสตนหลัก (${P.ROWS} × ${P.COLS})</span>
          <button type="button" data-mgmt="nav" data-page="settings">ตั้งค่างาน</button>
        </div>
      </div>

      <div class="stack-lg">
        ${errCount > 0 ? `
          <div class="banner danger">
            <div>
              <small>ต้องแก้ไขก่อนเผยแพร่</small>
              <h2>พบปัญหาอุปกรณ์ไม่ตรงกับท่าเชียร์ ${errCount} ที่นั่ง ในเพลง "${esc(st.doc.title)}"</h2>
              <p class="muted">คลิกเข้าไปตรวจสอบสาเหตุแบบรวมกลุ่มและแก้ไขได้ทันทีใน Studio</p>
            </div>
            <button type="button" class="primary" data-mgmt="open-studio-issues">ไปแก้ไขปัญหา →</button>
          </div>
        ` : `
          <div class="banner">
            <div>
              <small>ขั้นตอนถัดไปที่แนะนำ</small>
              <h2>${rosterCount < activeSeats ? 'จัดรายชื่อนักเรียนลงที่นั่ง' : 'ตรวจสอบและเผยแพร่เพลงสำหรับซ้อม'}</h2>
              <p class="muted">${rosterCount < activeSeats ? `จัดที่นั่งแล้ว ${rosterCount} จาก ${activeSeats} ที่นั่งที่ใช้งาน` : 'ผังและอุปกรณ์ครบแล้ว สามารถเปิดซ้อมหรือพิมพ์ใบคิวได้ทันที'}</p>
            </div>
            <button type="button" class="primary" data-mgmt="nav" data-page="${rosterCount < activeSeats ? 'roster' : 'rehearsal'}">
              ${rosterCount < activeSeats ? 'ไปจัดรายชื่อ →' : 'ไปหน้าตรวจสอบและซ้อม →'}
            </button>
          </div>
        `}

        <div class="metrics-4">
          <div class="panel metric-card">
            <small>ผังแสตนที่ใช้งาน</small>
            <strong>${activeSeats}</strong>
            <small>${P.ROWS} แถว × ${P.COLS} หลัก${st.blockedSeats.length ? ` (ปิดกั้น ${st.blockedSeats.length})` : ''}</small>
          </div>
          <div class="panel metric-card">
            <small>นักเรียนที่จัดที่นั่งแล้ว</small>
            <strong>${rosterCount} / ${activeSeats}</strong>
            <small>${rosterCount === 0 ? 'ยังไม่ได้จัดรายชื่อ' : `ว่างอีก ${activeSeats - rosterCount} ที่นั่ง`}</small>
          </div>
          <div class="panel metric-card">
            <small>จัดอุปกรณ์ประจำที่นั่ง</small>
            <strong>${equipCount} / ${activeSeats}</strong>
            <small class="ok-text">✓ แจกครบทุกที่นั่ง</small>
          </div>
          <div class="panel metric-card">
            <small>เพลงพร้อมแสดง</small>
            <strong>${songReady} / 1</strong>
            <small>${songReady ? 'เผยแพร่แล้ว' : 'มี 1 เพลงฉบับร่าง'}</small>
          </div>
        </div>

        <div class="cols-2">
          <section class="panel stack-sm">
            <div class="row between">
              <h2>รายการเตรียมความพร้อม</h2>
              <small>เสร็จแล้ว ${doneTasks} จาก 4 รายการ</small>
            </div>
            <div class="task-row">
              <span class="check-circle done">✓</span>
              <div><strong>กำหนดผังแสตนและโซน</strong><br /><small>แสตนหลัก ${P.ROWS} × ${P.COLS} · ${st.zones.length} โซน</small></div>
              <span class="spacer"></span>
              <button type="button" class="xs ghost" data-mgmt="nav" data-page="layout">ดูผัง ›</button>
            </div>
            <div class="task-row">
              <span class="check-circle ${equipCount >= activeSeats ? 'done' : ''}">${equipCount >= activeSeats ? '✓' : ''}</span>
              <div><strong>จัดอุปกรณ์ประจำที่นั่ง</strong><br /><small>${Object.keys(st.equipment.items).length} ชนิดอุปกรณ์ · แจกครบแล้ว</small></div>
              <span class="spacer"></span>
              <button type="button" class="xs ghost" data-mgmt="nav" data-page="equipment">จัดการ ›</button>
            </div>
            <div class="task-row">
              <span class="check-circle ${rosterCount >= activeSeats ? 'done' : ''}">${rosterCount >= activeSeats ? '✓' : ''}</span>
              <div><strong>จัดรายชื่อนักเรียนและป้าย QR</strong><br /><small>จัดแล้ว ${rosterCount} คน จาก ${activeSeats} ที่นั่ง</small></div>
              <span class="spacer"></span>
              <button type="button" class="xs ghost" data-mgmt="nav" data-page="roster">จัดที่นั่ง ›</button>
            </div>
            <div class="task-row">
              <span class="check-circle ${songReady ? 'done' : ''}">${songReady ? '✓' : ''}</span>
              <div><strong>ออกแบบและเผยแพร่เพลงเชียร์</strong><br /><small>${esc(st.doc.title)} · ${st.doc.mainClips.length} ท่าเชียร์</small></div>
              <span class="spacer"></span>
              <button type="button" class="xs ghost" data-mgmt="open-studio">ออกแบบ ›</button>
            </div>
          </section>

          <section class="panel stack">
            <div class="row between">
              <h2>เพลงและการแสดงล่าสุด</h2>
              <button type="button" class="xs ghost" data-mgmt="nav" data-page="songs">ดูเพลงทั้งหมด</button>
            </div>
            ${P.renderMiniGridHtml(compiled.framesByBeat[4] || compiled.framesByBeat[0] || {})}
            <div class="row between">
              <div>
                <strong>${esc(st.doc.title)}</strong><br />
                <small>${st.doc.mainClips.length} ท่าเชียร์ · ${compiled.totalBeats} จังหวะ · ${st.doc.bpm} BPM</small>
              </div>
              <button type="button" class="primary sm" data-mgmt="open-studio">ออกแบบต่อ →</button>
            </div>
          </section>
        </div>
      </div>
    `;
  }

  function renderLayoutPage() {
    const st = P.state;
    const zoneColors = {};
    for (const z of st.zones) {
      for (const sk of z.seats) zoneColors[sk] = z.color;
    }
    return `
      <div class="page-head">
        <div>
          <div class="breadcrumb">${esc(st.project.name)} / เตรียมงาน</div>
          <h1>ผังแสตนและโซนที่นั่ง</h1>
          <p class="muted">กำหนดขนาดผัง ที่นั่งปิดกั้น (เสา/ทางเดิน) และกลุ่มโซนสำหรับสั่งท่าเชียร์อย่างรวดเร็ว</p>
        </div>
        <span class="tag mono">แถว 1–${P.ROWS} (ล่าง→บน) · หลัก A–${P.colAlpha(P.COLS - 1)} (ซ้าย→ขวา)</span>
      </div>

      <div class="cols-2" style="grid-template-columns: minmax(0, 1fr) 310px;">
        <div class="panel stack">
          <div class="row between">
            <strong>ผังแสตนหลัก (${P.ROWS * P.COLS - st.blockedSeats.length} ที่นั่งใช้งาน · ปิดกั้น ${st.blockedSeats.length} ที่นั่ง)</strong>
            <small>คลิกที่นั่งบนผังเพื่อเปิด/ปิดกั้นที่นั่ง (เช่น ทางเดินกลาง)</small>
          </div>
          ${P.renderInteractiveStandHtml({
            colors: zoneColors,
            selectedSeats: [],
            reverse: false,
            zoom: 100,
            showCodes: false,
            allowBlockedClick: true,
          })}
          <small class="muted">หมายเหตุ: สีบนหน้านี้แสดงขอบเขต "โซนที่นั่ง" สำหรับช่วยเลือกกลุ่ม ไม่ใช่สีอุปกรณ์ในเพลง</small>
        </div>

        <aside class="panel stack">
          <h2>โซนที่ตั้งไว้ (${st.zones.length})</h2>
          <div class="stack-sm">
            ${st.zones.map((z) => `
              <div class="panel-subtle row between">
                <span><span class="swatch" style="background:${z.color};"></span> <strong>${esc(z.name)}</strong></span>
                <span class="mono">${z.seats.length} ที่นั่ง</span>
              </div>
            `).join('')}
          </div>
          <hr class="rule" />
          <h3>ที่นั่งปิดกั้น (${st.blockedSeats.length})</h3>
          <p><small class="muted">${st.blockedSeats.length ? st.blockedSeats.map(P.seatLabel).join(', ') : 'ยังไม่มีที่นั่งปิดกั้น คลิกช่องใดก็ได้บนผังเพื่อจำลองการกั้นเสาหรือทางเดิน'}</small></p>
          ${st.blockedSeats.length ? `<button type="button" class="sm" data-mgmt="clear-blocked">ยกเลิกที่นั่งปิดกั้นทั้งหมด</button>` : ''}
        </aside>
      </div>
    `;
  }

  function renderRosterPage() {
    const st = P.state;
    const activeSeats = P.ROWS * P.COLS - st.blockedSeats.length;
    const occupiedKeys = Object.keys(st.roster);
    const mapColors = {};
    for (const k of occupiedKeys) mapColors[k] = '#237A50';

    const picked = [];
    if (st.swapFirstSeat) picked.push(st.swapFirstSeat);
    if (st.swapSecondSeat) picked.push(st.swapSecondSeat);

    const filteredEntries = Object.entries(st.roster).filter(([k, r]) => {
      const q = st.rosterSearch.trim().toLowerCase();
      if (!q) return true;
      return (
        P.seatLabel(k).toLowerCase().includes(q) ||
        r.fullname.toLowerCase().includes(q) ||
        r.nickname.toLowerCase().includes(q) ||
        r.code.includes(q)
      );
    });

    const badgeTotalCount = st.badgePrintScope === 'selected' && picked.length > 0 ? picked.length : occupiedKeys.length;

    return `
      <div class="page-head">
        <div>
          <div class="breadcrumb">${esc(st.project.name)} / เตรียมงาน</div>
          <h1>รายชื่อนักเรียนและป้ายประจำที่นั่ง</h1>
          <p class="muted">จัดแล้ว ${occupiedKeys.length} / ${activeSeats} ที่นั่ง · เมื่อสลับที่นั่ง อุปกรณ์และท่าเชียร์จะยังคงอยู่ประจำตำแหน่งเก้าอี้เดิม</p>
        </div>
        <div class="row">
          <button type="button" data-mgmt="simulate-csv">นำเข้าไฟล์ CSV (ดูตัวอย่างก่อนบันทึก)</button>
        </div>
      </div>

      <div class="tabs-bar" style="margin-bottom:14px;">
        <button type="button" class="sm ${st.rosterView === 'map' ? 'active' : ''}" data-mgmt="roster-tab" data-tab="map">ผังที่นั่งและสลับคน</button>
        <button type="button" class="sm ${st.rosterView === 'table' ? 'active' : ''}" data-mgmt="roster-tab" data-tab="table">ตารางรายชื่อ (${occupiedKeys.length})</button>
        <button type="button" class="sm ${st.rosterView === 'badges' ? 'active' : ''}" data-mgmt="roster-tab" data-tab="badges">พิมพ์ป้ายชื่อและ QR ทบทวนคิว</button>
      </div>

      ${st.csvPreviewRows ? `
        <div class="banner info" style="margin-bottom:14px;">
          <div>
            <strong>ตัวอย่างก่อนนำเข้า CSV (3 รายชื่อใหม่ · ไม่มีรหัสซ้ำ · ไม่ทับข้อมูลเดิมโดยไม่แจ้ง)</strong>
            <p><small>A4: เด็กชายธนกฤต (กฤต) · B4: เด็กหญิงมนัสนันท์ (เนย) · C4: เด็กชายปวริศ (ภูมิ)</small></p>
          </div>
          <div class="row">
            <button type="button" class="sm" data-mgmt="cancel-csv">ยกเลิก</button>
            <button type="button" class="primary sm" data-mgmt="commit-csv">ยืนยันนำเข้า 3 คน</button>
          </div>
        </div>
      ` : ''}

      ${st.rosterView === 'map' ? `
        <div class="cols-2" style="grid-template-columns: minmax(0, 1fr) 330px;">
          <div class="panel stack">
            <div class="row between">
              <strong>คลิกเลือก 1 ที่นั่งเพื่อลงชื่อ หรือคลิก 2 ที่นั่งเพื่อสลับตำแหน่ง</strong>
              <span class="tag ok">สีเขียว = มีนักเรียนนั่งแล้ว</span>
            </div>
            ${P.renderInteractiveStandHtml({
              colors: mapColors,
              selectedSeats: picked,
              reverse: false,
              zoom: 100,
              showCodes: true,
            })}
          </div>

          <aside class="panel stack">
            <h2>จัดการที่นั่งที่เลือก</h2>
            ${!st.swapFirstSeat ? `
              <p class="muted">คลิกที่นั่งบนผัง (เช่น A1 และ B1) เพื่อดูข้อมูลนักเรียนหรือสลับที่นั่ง</p>
            ` : !st.swapSecondSeat ? `
              <div class="panel-subtle stack-sm">
                <strong>ที่นั่ง ${P.seatLabel(st.swapFirstSeat)}</strong>
                ${st.roster[st.swapFirstSeat] ? `
                  <p>${esc(st.roster[st.swapFirstSeat].fullname)} (${esc(st.roster[st.swapFirstSeat].nickname)}) · ${esc(st.roster[st.swapFirstSeat].room)}</p>
                  <small class="muted">คลิกที่นั่งที่ 2 บนผังหากต้องการสลับที่นั่งกับคนอื่น</small>
                ` : `
                  <small>ยังว่างอยู่ — เพิ่มนักเรียนลงที่นั่งนี้:</small>
                  <input id="assign-fullname" type="text" placeholder="ชื่อ-นามสกุล..." value="นายศิริพงศ์ ใจดี" />
                  <input id="assign-nickname" type="text" placeholder="ชื่อเล่น (ไม่พิมพ์ซ้ำชื่อจริง)..." value="พงศ์" />
                  <button type="button" class="primary sm" data-mgmt="assign-one-seat">จัดลงที่นั่ง ${P.seatLabel(st.swapFirstSeat)}</button>
                `}
                <button type="button" class="xs ghost" data-mgmt="clear-swap-pick">ล้างที่เลือก</button>
              </div>
            ` : `
              <div class="panel-subtle stack-sm">
                <strong>ยืนยันการสลับที่นั่ง 2 ตำแหน่ง</strong>
                <div><small>${P.seatLabel(st.swapFirstSeat)}:</small> <strong>${esc(st.roster[st.swapFirstSeat]?.nickname || 'ที่นั่งว่าง')}</strong></div>
                <div><small>${P.seatLabel(st.swapSecondSeat)}:</small> <strong>${esc(st.roster[st.swapSecondSeat]?.nickname || 'ที่นั่งว่าง')}</strong></div>
                <small class="ok-text">✓ อุปกรณ์และท่าเชียร์จะอยู่ประจำเก้าอี้ ${P.seatLabel(st.swapFirstSeat)} และ ${P.seatLabel(st.swapSecondSeat)} ตามเดิม</small>
                <div class="row">
                  <button type="button" class="primary sm" data-mgmt="confirm-swap">สลับที่นั่งทันที</button>
                  <button type="button" class="sm" data-mgmt="clear-swap-pick">ยกเลิก</button>
                </div>
              </div>
            `}
            <hr class="rule" />
            <h3>ประวัติการสลับที่นั่งล่าสุด</h3>
            ${st.swapHistory.map((h) => `<small><strong>${esc(h.time)}</strong> — ${esc(h.summary)}</small>`).join('')}
          </aside>
        </div>
      ` : st.rosterView === 'table' ? `
        <div class="panel stack">
          <div class="row between">
            <input type="search" placeholder="ค้นหาที่นั่ง ชื่อจริง ชื่อเล่น หรือรหัสนักเรียน..." value="${esc(st.rosterSearch)}" data-mgmt-input="roster-search" style="max-width:360px;" />
            <small>แสดง ${filteredEntries.length} รายการ</small>
          </div>
          <table class="data-table">
            <thead><tr><th>ที่นั่ง</th><th>รหัส</th><th>ชื่อเล่น</th><th>ชื่อ-สกุล</th><th>ชั้นเรียน</th></tr></thead>
            <tbody>
              ${filteredEntries.slice(0, 16).map(([k, r]) => `
                <tr>
                  <td class="mono"><strong>${P.seatLabel(k)}</strong></td>
                  <td class="mono">${esc(r.code)}</td>
                  <td>${esc(r.nickname)}</td>
                  <td>${esc(r.fullname)}</td>
                  <td>${esc(r.room)}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      ` : `
        <div class="panel stack">
          <div class="row between">
            <div>
              <h2>ป้ายประจำที่นั่งพร้อม QR ทบทวนคิว (ปลอดข้อมูลส่วนบุคคลในลิงก์)</h2>
              <small>แก้ปัญหาเดิมที่เคยตัดพิมพ์เงียบแค่ 12 ใบ: เลือกขอบเขตการพิมพ์ได้อย่างชัดเจนครบทุกคน</small>
            </div>
            <div class="row">
              <div class="segmented">
                <button type="button" class="sm ${st.badgePrintScope === 'all' ? 'on' : ''}" data-mgmt="badge-scope" data-scope="all">พิมพ์ทุกคนที่จัดแล้ว (${occupiedKeys.length} ใบ)</button>
                <button type="button" class="sm ${st.badgePrintScope === 'selected' ? 'on' : ''}" data-mgmt="badge-scope" data-scope="selected">เฉพาะที่เลือก (${picked.length} ใบ)</button>
              </div>
              <button type="button" class="primary sm" data-mgmt="print-toast">พิมพ์ป้าย A4 (${badgeTotalCount} ใบ)</button>
            </div>
          </div>
          <div class="cols-3">
            ${occupiedKeys.slice(0, 6).map((k) => {
              const r = st.roster[k];
              return `
                <div class="panel-subtle stack-sm">
                  <div class="row between">
                    <strong class="mono" style="font-size:18px;">${P.seatLabel(k)}</strong>
                    <span class="tag">${esc(st.project.name)}</span>
                  </div>
                  <div>
                    <strong>น้อง${esc(r.nickname)}</strong>
                    ${r.nickname !== r.fullname ? `<br /><small class="muted">${esc(r.fullname)}</small>` : ''}
                  </div>
                  <small class="mono muted">QR → /stand/e/${esc(st.project.slug)}</small>
                </div>
              `;
            }).join('')}
          </div>
        </div>
      `}
    `;
  }

  function renderEquipmentPage() {
    const st = P.state;
    // Exact integer ceiling math (fixes BUG-ST-05 floating-point overshoot: Math.ceil((total * (100 + pct)) / 100))
    const totals = {};
    for (const [sk, list] of Object.entries(st.equipment.seats)) {
      if (st.blockedSeats.includes(sk)) continue;
      for (const h of list) totals[h.item] = (totals[h.item] || 0) + 1;
    }

    return `
      <div class="page-head">
        <div>
          <div class="breadcrumb">${esc(st.project.name)} / เตรียมงาน</div>
          <h1>จัดการอุปกรณ์เชียร์</h1>
          <p class="muted">รวมศูนย์การตั้งค่าชนิดอุปกรณ์ การแจกอุปกรณ์ประจำมือซ้าย-ขวา และยอดสั่งเตรียมของสำรองไว้ในที่เดียว</p>
        </div>
      </div>

      <div class="tabs-bar" style="margin-bottom:14px;">
        <button type="button" class="sm ${st.equipmentTab === 'types' ? 'active' : ''}" data-mgmt="eq-tab" data-tab="types">1. ชนิดอุปกรณ์ (${Object.keys(st.equipment.items).length})</button>
        <button type="button" class="sm ${st.equipmentTab === 'assign' ? 'active' : ''}" data-mgmt="eq-tab" data-tab="assign">2. จัดอุปกรณ์ประจำที่นั่ง</button>
        <button type="button" class="sm ${st.equipmentTab === 'packing' ? 'active' : ''}" data-mgmt="eq-tab" data-tab="packing">3. สรุปจำนวนและใบจัดของ</button>
      </div>

      ${st.equipmentTab === 'types' ? `
        <div class="cols-2">
          ${Object.entries(st.equipment.items).map(([name, def]) => `
            <article class="panel stack-sm">
              <div class="row between">
                <h2>${esc(name)}</h2>
                <span class="tag">${esc(def.kind)}</span>
              </div>
              <div class="row">
                ${Object.entries(def.states).map(([face, hex]) => `
                  <span class="panel-subtle row" style="padding:6px 10px;">
                    <span class="swatch" style="background:${hex};"></span>
                    <span>${esc(face)}</span>
                  </span>
                `).join('')}
              </div>
              <small class="muted">ใช้งานอยู่ใน ${totals[name] || 0} ตำแหน่งที่นั่ง · หากเปลี่ยนสีจะแสดงผลกระทบก่อนบันทึกเสมอ</small>
            </article>
          `).join('')}
        </div>
      ` : st.equipmentTab === 'assign' ? `
        <div class="panel stack">
          <div class="row between">
            <div>
              <h2>ผังการถืออุปกรณ์ประจำที่นั่ง (ซ้าย | ขวา)</h2>
              <small>ทุกที่นั่งถือ "แพลกขาว-แดง" มือซ้าย และ "สมุดชมพู-เขียว" มือขวา (${Object.keys(st.equipment.seats).length} / ${P.ROWS * P.COLS} ที่นั่ง)</small>
            </div>
            <span class="tag ok">✓ จัดครบทุกที่นั่ง</span>
          </div>
          ${P.renderInteractiveStandHtml({
            colors: Object.fromEntries(
              Object.keys(st.equipment.seats).map((k) => [k, '#33BD65 / #D71932'])
            ),
            selectedSeats: [],
            reverse: false,
            zoom: 100,
          })}
          <small class="muted">ครึ่งซ้ายของช่อง = อุปกรณ์มือขวานักเรียน · ครึ่งขวาของช่อง = อุปกรณ์มือซ้ายนักเรียน (ตามมุมมองจากหน้าแสตน)</small>
        </div>
      ` : `
        <div class="panel stack">
          <div class="row between">
            <div>
              <h2>สรุปจำนวนอุปกรณ์ที่ต้องจัดเตรียม (คำนวณแบบจำนวนเต็มแม่นยำ)</h2>
              <small>ใช้สูตรปัดเศษขึ้นแบบจำนวนเต็ม <code>Math.ceil((จำนวนใช้งานจริง × (100 + เปอร์เซ็นต์สำรอง)) / 100)</code></small>
            </div>
            <label class="row">
              <span>เผื่ออุปกรณ์สำรอง (%):</span>
              <input type="number" min="0" max="50" class="mono" style="width:74px;" value="${st.bufferPct}" data-mgmt-input="buffer-pct" />
              <button type="button" class="primary sm" data-mgmt="print-toast">พิมพ์ใบจัดของรายแถว</button>
            </label>
          </div>
          <table class="data-table">
            <thead><tr><th>ชนิดอุปกรณ์</th><th>ต้องใช้งานจริง (ชิ้น)</th><th>สำรองเผื่อเสีย (+${st.bufferPct}%)</th><th>รวมต้องเตรียมทั้งหมด</th></tr></thead>
            <tbody>
              ${Object.keys(st.equipment.items).map((name) => {
                const req = totals[name] || 0;
                const orderTotal = Math.ceil((req * (100 + st.bufferPct)) / 100);
                const extra = orderTotal - req;
                return `
                  <tr>
                    <td><strong>${esc(name)}</strong></td>
                    <td class="mono">${req} ชิ้น</td>
                    <td class="mono">+${extra} ชิ้น</td>
                    <td class="mono"><strong>${orderTotal} ชิ้น</strong></td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>
      `}
    `;
  }

  function renderSongsPage(compiled) {
    const st = P.state;
    const errCount = compiled.issues.filter((i) => i.severity === 'error').length;
    return `
      <div class="page-head">
        <div>
          <div class="breadcrumb">${esc(st.project.name)} / การแสดง</div>
          <h1>เพลงและท่าเชียร์</h1>
          <p class="muted">จัดลำดับเพลงในการแสดง ตั้งค่าจังหวะ/เนื้อร้อง และเปิดออกแบบท่าเชียร์ (ไม่ต้องเลือกโหมด Legacy หรือ Studio เองอีกต่อไป)</p>
        </div>
        <button type="button" class="primary" data-mgmt="create-new-song">+ เพิ่มเพลง</button>
      </div>

      <div class="panel stack">
        <div class="row between">
          <h2>ลำดับการแสดง</h2>
          <small>1 เพลงหลัก · 1 เพลงรูปแบบเดิม (ตัวอย่างความเข้ากันได้)</small>
        </div>
        <table class="data-table">
          <thead><tr><th>ลำดับ</th><th>เพลง</th><th>จังหวะ</th><th>สถานะ</th><th>การทำงาน</th></tr></thead>
          <tbody>
            <tr>
              <td class="mono">01</td>
              <td>
                <strong>${esc(st.doc.title)}</strong><br />
                <small>${compiled.clipRanges.length} ท่าเชียร์ · ${compiled.totalBeats} จังหวะ · มีเนื้อร้อง ${st.doc.lyrics.length} วรรค</small>
              </td>
              <td class="mono">${st.doc.bpm} BPM · ${esc(st.doc.meter)}</td>
              <td>
                ${errCount > 0
                  ? `<span class="tag danger">พบปัญหา ${errCount} จุด</span>`
                  : st.savedState === 'published'
                    ? `<span class="tag ok">เผยแพร่แล้ว</span>`
                    : `<span class="tag warn">ฉบับร่าง</span>`}
              </td>
              <td>
                <div class="row">
                  <button type="button" class="primary sm" data-mgmt="open-studio">ออกแบบท่าเชียร์</button>
                  <button type="button" class="sm" data-mgmt="open-song-modal">ตั้งค่าเพลง / เนื้อร้อง</button>
                </div>
              </td>
            </tr>
            <tr>
              <td class="mono">02</td>
              <td>
                <strong>เพลงมาร์ชชมพู-ขาว (ข้อมูลนำเข้าปี 68)</strong><br />
                <small>18 ท่าเชียร์ · เพลงรูปแบบเดิม (เปิดอ่าน/แก้ต่อได้ปลอดภัยโดยไม่บังคับแปลง)</small>
              </td>
              <td class="mono">136 BPM · 4/4</td>
              <td><span class="tag">เพลงรูปแบบเดิม · เผยแพร่แล้ว</span></td>
              <td>
                <div class="row">
                  <button type="button" class="sm" data-mgmt="open-studio">เปิดใน Studio</button>
                  <button type="button" class="ghost sm" data-mgmt="legacy-info-toast">เปิดตารางคิวเดิม</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    `;
  }

  function renderRehearsalPage(compiled) {
    const st = P.state;
    const beatIdx = Math.max(0, Math.min(st.playheadBeat, Math.max(0, compiled.totalBeats - 1)));
    const curRange = compiled.clipRanges.find((r) => beatIdx >= r.startBeat && beatIdx < r.endBeat) || compiled.clipRanges[0];
    const nextRange = curRange ? compiled.clipRanges[curRange.index + 1] : null;
    const errCount = compiled.issues.filter((i) => i.severity === 'error').length;

    return `
      <div class="page-head">
        <div>
          <div class="breadcrumb">${esc(st.project.name)} / การแสดง</div>
          <h1>ตรวจสอบและซ้อม</h1>
          <p class="muted">ซ้อมดูภาพแสตนและคำสั่งท่าเชียร์โดยไม่เสี่ยงเผลอแก้ไขข้อมูล พร้อมสรุปประเด็นที่ต้องแก้ก่อนเผยแพร่</p>
        </div>
        <div class="row">
          <span class="tag warn">ข้อมูลที่กำลังดู: ฉบับร่างล่าสุด</span>
          <button type="button" class="sm" data-mgmt="open-studio">กลับไปแก้ไขใน Studio</button>
        </div>
      </div>

      <div class="stack-lg">
        ${errCount > 0 ? `
          <div class="banner danger">
            <span>⚠ เพลงนี้ยังมีที่นั่งที่อุปกรณ์ไม่ตรงกับท่าเชียร์ ${errCount} ที่นั่ง (แสดงเครื่องหมาย ! บนผัง)</span>
            <button type="button" class="primary sm" data-mgmt="open-studio-issues">เปิดแก้ไขปัญหาใน Studio →</button>
          </div>
        ` : ''}

        <div class="panel stack">
          ${P.renderInteractiveStandHtml({
            colors: compiled.framesByBeat[beatIdx] || {},
            selectedSeats: [],
            issueSeats: compiled.issues.filter((i) => i.clipId === curRange?.clip.id).map((i) => i.seat).filter(Boolean),
            reverse: st.reversePerspective,
            zoom: 100,
          })}
          <div class="cols-2">
            <div class="panel-subtle">
              <small class="muted">ตอนนี้ (ท่าที่ ${curRange ? curRange.index + 1 : 1})</small>
              <h2>${curRange ? esc(curRange.clip.title) : '-'}</h2>
              <small>สัญญาณ: ${curRange ? esc(curRange.clip.signal) : '-'}</small>
            </div>
            <div class="panel-subtle">
              <small class="muted">ท่าถัดไป</small>
              <h2>${nextRange ? esc(nextRange.clip.title) : 'จบเพลง'}</h2>
              <small>${nextRange ? `เริ่มที่จังหวะ ${nextRange.startBeat} · ${esc(nextRange.clip.signal)}` : '-'}</small>
            </div>
          </div>
          <div class="row between">
            <div class="row">
              <button type="button" class="primary sm" data-studio="play-toggle">${st.isPlaying ? '|| หยุดเล่น' : '▶ เล่นซ้อมพร้อมจังหวะ'}</button>
              <button type="button" class="sm" data-studio="prev-cue">|◀ ท่าก่อนหน้า</button>
              <button type="button" class="sm" data-studio="next-cue">ท่าถัดไป ▶|</button>
              <span class="mono">จังหวะ ${st.playheadBeat} / ${compiled.totalBeats}</span>
            </div>
            <button type="button" class="sm ${st.metronomeOn ? 'active' : ''}" data-studio="toggle-metronome">เสียงเคาะจังหวะ</button>
          </div>
        </div>
      </div>
    `;
  }

  function renderPrintPage(compiled) {
    const st = P.state;
    return `
      <div class="page-head">
        <div>
          <div class="breadcrumb">${esc(st.project.name)} / เอกสาร</div>
          <h1>พิมพ์เอกสาร</h1>
          <p class="muted">เลือกใบงานตามผู้ใช้งานจริง พร้อมระบุทั้งชื่อสีและคำสั่งท่าเพื่อให้อ่านชัดเจนแม้พิมพ์ขาว-ดำ</p>
        </div>
        <div class="row">
          <div class="segmented">
            <button type="button" class="sm ${st.printSource === 'published' ? 'on' : ''}" data-mgmt="print-src" data-src="published">ฉบับเผยแพร่ (ทางการ)</button>
            <button type="button" class="sm ${st.printSource === 'draft' ? 'on' : ''}" data-mgmt="print-src" data-src="draft">ฉบับร่าง (ตรวจสอบ)</button>
          </div>
          <button type="button" class="primary sm" data-mgmt="print-toast">พิมพ์ / บันทึก PDF (A4)</button>
        </div>
      </div>

      <div class="cols-3" style="margin-bottom:16px;">
        <button type="button" class="panel stack-sm ${st.printRecipient === 'student' ? 'active' : ''}" style="text-align:left;height:auto;" data-mgmt="print-rec" data-rec="student">
          <strong>1. สำหรับนักเรียน (รายที่นั่ง)</strong>
          <small>ใบคิวประจำที่นั่ง ระบุมือซ้าย-ขวา ชื่อสี และคำร้องที่ใช้เป็นสัญญาณ</small>
        </button>
        <button type="button" class="panel stack-sm ${st.printRecipient === 'staff' ? 'active' : ''}" style="text-align:left;height:auto;" data-mgmt="print-rec" data-rec="staff">
          <strong>2. สำหรับพี่สตาฟคุมแถว</strong>
          <small>ใบเช็กชื่อ + อุปกรณ์ประจำแถว พร้อมสรุปสีของแต่ละคิวในแถวนั้น</small>
        </button>
        <button type="button" class="panel stack-sm ${st.printRecipient === 'conductor' ? 'active' : ''}" style="text-align:left;height:auto;" data-mgmt="print-rec" data-rec="conductor">
          <strong>3. สำหรับผู้คุมจังหวะ / พี่กลอง</strong>
          <small>ตารางลำดับเพลง ความเร็ว BPM จังหวะนับเข้า และสัญญาณเริ่มทุกท่า</small>
        </button>
      </div>

      <section class="panel stack">
        ${st.printSource === 'draft' ? `<div class="banner warn"><strong>ฉบับร่าง — สำหรับตรวจสอบภายในเท่านั้น</strong><small>ยังไม่ควรแจกจริงจนกว่าจะกดเผยแพร่</small></div>` : ''}
        <div class="row between">
          <h2>ตัวอย่างก่อนพิมพ์ A4 · ${st.printRecipient === 'student' ? 'ใบคิวประจำที่นั่ง A1 (น้องกิต)' : st.printRecipient === 'staff' ? 'ใบเช็กแถวที่ 1 (A1–AG1)' : 'ใบคิวผู้คุมจังหวะและต้นเสียง'}</h2>
          <small class="mono">เพลง: ${esc(st.doc.title)} (${st.doc.bpm} BPM · ${esc(st.doc.meter)})</small>
        </div>
        <table class="data-table">
          <thead>
            <tr>
              <th>ท่าที่</th>
              <th>จังหวะ</th>
              <th>สัญญาณเริ่มท่า</th>
              <th>${st.printRecipient === 'conductor' ? 'จำนวนที่นั่งเปลี่ยนท่า' : 'คำสั่งปฏิบัติ (ระบุชื่อสีสำหรับพิมพ์ขาว-ดำ)'}</th>
            </tr>
          </thead>
          <tbody>
            ${compiled.clipRanges.map((r) => `
              <tr>
                <td class="mono">0${r.index + 1}</td>
                <td class="mono">${r.startBeat}–${r.endBeat} (${r.clip.durationBeats}♩)</td>
                <td><strong>${esc(r.clip.title)}</strong> — <small>${esc(r.clip.signal)}</small></td>
                <td>${r.index === 1 ? 'มือซ้าย: ยกป้ายขาว-แดง (หันด้านสีขาว)' : r.index === 3 ? 'ลดป้ายลงทั้งสองมือ' : 'ค้างท่าเดิม'}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </section>
    `;
  }

  function renderSettingsPage() {
    const st = P.state;
    const lc = lifecycleLabel(st.project.lifecycle);
    return `
      <div class="page-head">
        <div>
          <div class="breadcrumb">${esc(st.project.name)}</div>
          <h1>ตั้งค่างานและสิทธิ์การเข้าถึง</h1>
          <p class="muted">ควบคุมสถานะการเปิดให้นักเรียนดูคิว และจัดการทีมงานด้วยช่องค้นหาชื่อผู้ใช้ (ไม่ต้องกรอกตัวเลข User ID เอง)</p>
        </div>
      </div>

      <div class="cols-2">
        <section class="panel stack">
          <h2>สถานะการเปิดให้นักเรียนเข้าดูคิวบนมือถือ</h2>
          <div class="row between panel-subtle">
            <span>สถานะปัจจุบัน:</span>
            <span class="tag ${lc.cls}">${esc(lc.text)}</span>
          </div>
          <small class="muted">
            • <strong>เปิดซ้อม:</strong> นักเรียนสแกน QR ดูคิวที่นั่งตัวเองและกดตามคิวสดได้<br />
            • <strong>ล็อกก่อนแสดง:</strong> ปิดไม่ให้นักเรียนเปิดดูโค้ดชั่วคราว (ป้องกันภาพหลุดก่อนแข่ง) แต่ครูและฝ่ายออกแบบยังแก้ไขงานได้
          </small>
          <div class="row">
            <button type="button" class="sm ${st.project.lifecycle === 'rehearsal' ? 'active' : ''}" data-mgmt="set-lc" data-lc="rehearsal">เปิดโหมดซ้อม (นักเรียนดูได้)</button>
            <button type="button" class="sm ${st.project.lifecycle === 'lockdown' ? 'active' : ''}" data-mgmt="set-lc" data-lc="lockdown">ล็อกก่อนแสดง (ปิดจอนักเรียน)</button>
            <button type="button" class="sm ${st.project.lifecycle === 'showcase' ? 'active' : ''}" data-mgmt="set-lc" data-lc="showcase">หลังจบงาน (Showcase)</button>
          </div>
        </section>

        <section class="panel stack">
          <h2>สมาชิกทีมงานแสตน</h2>
          <div class="row-nowrap">
            <input type="search" placeholder="ค้นหาชื่อครูหรือสตาฟจากบัญชี PIRIvoice..." value="ครูกานดา พิริยาลัย" />
            <select style="width:150px;"><option>ผู้ช่วยสตาฟ</option><option>ผู้ออกแบบท่า</option><option>หัวหน้างาน</option></select>
            <button type="button" class="primary sm" data-mgmt="member-toast">เชิญเข้าทีม</button>
          </div>
          <small class="muted">หัวหน้างาน: ครูสมชาย · ผู้ออกแบบท่า: น้องภูริณัฐ · สตาฟคุมแถว: 4 คน</small>
        </section>
      </div>
    `;
  }

  /* ── 3. Live Conductor & Student Mobile SeatReview Surface ────────────── */
  function renderLiveAndMobileSurface() {
    const st = P.state;
    const compiled = P.getCompiled();
    const curIdx = Math.max(0, Math.min(compiled.clipRanges.length - 1, st.liveCueIdx));
    const cur = compiled.clipRanges[curIdx];
    const next = compiled.clipRanges[curIdx + 1];

    return `
      <div class="app-frame ${st.liveSubView === 'conductor' ? 'theme-dark' : ''}">
        <header class="studio-topbar">
          <span class="logo">P</span>
          <button type="button" class="ghost sm" data-mgmt="back-to-stand-dashboard">← ภาพรวมงานแสตน</button>
          <strong>${st.liveSubView === 'conductor' ? 'ควบคุมการแสดงสด (Live Conductor)' : 'ตัวอย่างหน้าจอมือถือนักเรียน (SeatReview)'}</strong>
          <span class="spacer"></span>
          <div class="segmented">
            <button type="button" class="sm ${st.liveSubView === 'conductor' ? 'on' : ''}" data-mgmt="live-sub" data-sub="conductor">จอผู้กำกับคิวสด (โทนมืดสนาม)</button>
            <button type="button" class="sm ${st.liveSubView === 'student-phone' ? 'on' : ''}" data-mgmt="live-sub" data-sub="student-phone">จอมือถือนักเรียน (/stand/e/stand-69)</button>
          </div>
        </header>

        ${st.liveSubView === 'conductor' ? `
          <div class="main-area stack-lg" style="max-width:1280px;">
            ${st.project.lifecycle === 'lockdown' ? `
              <div class="banner danger">
                <div>
                  <strong>⚠ งานอยู่ในสถานะ "ล็อกก่อนแสดง" — หน้าจอมือถือของนักเรียนทุกคนถูกปิดกั้นชั่วคราว (403)</strong>
                  <p><small>หากต้องการซ้อมสดให้นักเรียนดูคิวตามบนมือถือ กรุณาเปลี่ยนสถานะกลับเป็น "เปิดซ้อม" ก่อนเริ่มรันคิว</small></p>
                </div>
                <button type="button" class="primary sm" data-mgmt="unlock-for-rehearsal">สลับเป็น "เปิดซ้อม" ทันที</button>
              </div>
            ` : ''}

            <div class="cols-2">
              <section class="panel stack">
                <div class="row between">
                  <span class="tag ok">กำลังแสดงตอนนี้ (NOW)</span>
                  <span class="mono">ท่าที่ ${curIdx + 1} / ${compiled.clipRanges.length}</span>
                </div>
                <h1>${cur ? esc(cur.clip.title) : '-'}</h1>
                <p>สัญญาณ: <strong>${cur ? esc(cur.clip.signal) : '-'}</strong> (${cur ? cur.clip.durationBeats : 0} จังหวะ)</p>
                ${P.renderMiniGridHtml(compiled.framesByBeat[cur ? cur.startBeat : 0] || {})}
              </section>

              <section class="panel stack" style="opacity:0.88;">
                <div class="row between">
                  <span class="tag">ท่าถัดไป (NEXT)</span>
                  <span class="mono">${next ? `เริ่มบีต ${next.startBeat}` : 'จบเพลง'}</span>
                </div>
                <h2>${next ? esc(next.clip.title) : 'จบรายการเพลงนี้'}</h2>
                <p class="muted">${next ? `สัญญาณ: ${esc(next.clip.signal)}` : 'เตรียมเข้าสู่เพลงถัดไป'}</p>
                ${P.renderMiniGridHtml(next ? (compiled.framesByBeat[next.startBeat] || {}) : {})}
              </section>
            </div>

            <div class="panel row between">
              <div class="row">
                <button type="button" data-mgmt="live-prev" ${curIdx <= 0 ? 'disabled' : ''}>|◀ ท่าก่อนหน้า</button>
                <button type="button" class="primary" data-mgmt="live-next" ${curIdx >= compiled.clipRanges.length - 1 ? 'disabled' : ''}>ส่งสัญญาณไปท่าถัดไป ▶|</button>
                <button type="button" data-mgmt="countin-toast">เคาะนับเข้า 1-2-3-4</button>
              </div>
              <div class="segmented">
                <button type="button" class="sm ${st.liveMode === 'manual' ? 'on' : ''}" data-mgmt="live-mode" data-mode="manual">กดเลื่อนคิวเอง</button>
                <button type="button" class="sm ${st.liveMode === 'auto' ? 'on' : ''}" data-mgmt="live-mode" data-mode="auto">เดินคิวอัตโนมัติตาม ${st.doc.bpm} BPM</button>
              </div>
            </div>
          </div>
        ` : `
          <div class="main-area">
            <div class="phone-frame stack" style="padding:16px;">
              <div class="row between">
                <div>
                  <strong>${esc(st.project.name)} · แสตนหลัก</strong><br />
                  <small>น้องกิต · ม.4/1</small>
                </div>
                <span class="tag brand mono" style="font-size:15px;">ที่นั่ง E5</span>
              </div>

              ${st.project.lifecycle === 'lockdown' ? `
                <div class="banner warn stack-sm">
                  <strong>ยังไม่เปิดให้เข้าดูคิวในขณะนี้</strong>
                  <small>ผู้ดูแลกำลังล็อกข้อมูลก่อนการแสดงจริง กรุณารอสัญญาณเปิดซ้อมจากครูหรือพี่สตาฟ</small>
                </div>
              ` : `
                <div class="panel-subtle stack-sm">
                  <small><strong>อุปกรณ์ประจำที่นั่งของคุณ</strong></small>
                  <div class="row">
                    <span class="tag"><span class="swatch" style="background:#D71932;width:12px;height:12px;"></span> มือซ้าย: แพลกขาว-แดง</span>
                    <span class="tag"><span class="swatch" style="background:#33BD65;width:12px;height:12px;"></span> มือขวา: สมุดชมพู-เขียว</span>
                  </div>
                </div>

                <div class="row between">
                  <label class="row" style="font-size:13px;cursor:pointer;">
                    <input type="checkbox" ${st.studentFollowLive ? 'checked' : ''} data-mgmt-input="student-live-follow" />
                    <span><strong>ตามคิวซ้อมสดจากผู้กำกับ</strong></span>
                  </label>
                  <span class="tag ${st.studentFollowLive ? 'ok' : ''}">${st.studentFollowLive ? 'ซิงก์สดอยู่' : 'ซ้อมเอง'}</span>
                </div>

                <div class="panel stack-sm" style="border:2px solid var(--brand);">
                  <small class="muted">ท่าที่ ${curIdx + 1} · ${cur ? esc(cur.clip.signal) : ''}</small>
                  <h2>มือซ้าย: ยกป้ายด้านสีแดงขึ้น (${cur ? cur.clip.durationBeats : 8} จังหวะ)</h2>
                  <div class="row">
                    <span class="swatch" style="background:#D71932;width:28px;height:28px;"></span>
                    <span>หันด้านสีแดงออกหาผู้ชม · มือขวาเก็บไว้ข้างลำตัว</span>
                  </div>
                </div>

                <div class="panel-subtle">
                  <small class="muted">ถัดไป: ${next ? `${esc(next.clip.title)} (พลิกเป็นสีเขียว มือขวา)` : 'จบเพลง'}</small>
                </div>

                ${!st.studentFollowLive ? `
                  <div class="row between">
                    <small>ความเร็วซ้อมเอง:</small>
                    <div class="row">
                      ${['0.5x', '0.75x', '1.0x'].map((sp) => `<button type="button" class="xs ${st.studentPracticeSpeed === sp ? 'active' : ''}" data-mgmt="stu-speed" data-sp="${sp}">${sp}</button>`).join('')}
                    </div>
                  </div>
                ` : ''}
              `}
            </div>
          </div>
        `}
      </div>
    `;
  }

  function renderStandManagementSurface() {
    const st = P.state;
    const compiled = P.getCompiled();
    const themeCls = st.themePolicy === 'dark' ? ' theme-dark' : '';
    let pageHtml = '';
    if (st.standPage === 'projects') pageHtml = renderProjectsPage(compiled);
    else if (st.standPage === 'dashboard') pageHtml = renderDashboardPage(compiled);
    else if (st.standPage === 'layout') pageHtml = renderLayoutPage();
    else if (st.standPage === 'roster') pageHtml = renderRosterPage();
    else if (st.standPage === 'equipment') pageHtml = renderEquipmentPage();
    else if (st.standPage === 'songs') pageHtml = renderSongsPage(compiled);
    else if (st.standPage === 'rehearsal') pageHtml = renderRehearsalPage(compiled);
    else if (st.standPage === 'print') pageHtml = renderPrintPage(compiled);
    else pageHtml = renderSettingsPage();

    return `
      <div class="shell${themeCls}">
        ${renderStandSidebar()}
        <main class="main-area">
          ${st.toastMsg ? `<div class="banner info" style="margin-bottom:14px;"><span>${esc(st.toastMsg)}</span><button type="button" class="xs ghost" data-mgmt="dismiss-toast">✕</button></div>` : ''}
          ${pageHtml}
          ${st.activeModal && st.activeModal.type === 'song-settings' ? `
            <div class="modal-backdrop">
              <div class="modal-card">
                <h2>ตั้งค่าเพลงและเนื้อร้อง</h2>
                <label><small>ชื่อเพลง</small><input id="ss-title" type="text" value="${esc(st.doc.title)}" /></label>
                <div class="cols-3">
                  <label><small>BPM</small><input id="ss-bpm" type="number" class="mono" value="${st.doc.bpm}" /></label>
                  <label><small>จังหวะ</small><select id="ss-meter"><option value="4/4">4/4</option><option value="6/8">6/8</option></select></label>
                  <label><small>นับเข้า</small><input id="ss-countin" type="number" class="mono" value="${st.doc.countInBeats}" /></label>
                </div>
                <input id="ss-code" type="hidden" value="${esc(st.doc.showCode)}" />
                <label><small>เนื้อร้องของเพลง (บรรทัดละ 1 วรรค)</small><textarea id="ss-lyrics">${esc(st.doc.lyrics.join('\n'))}</textarea></label>
                <div class="row between">
                  <button type="button" data-studio="close-modal">ปิด</button>
                  <button type="button" class="primary" data-studio="save-song-settings">บันทึก</button>
                </div>
              </div>
            </div>
          ` : ''}
        </main>
      </div>
    `;
  }

  function handleMgmtClick(ev) {
    const st = P.state;

    // Seat clicks inside Stand Management pages (Layout blocked toggle or Roster 2-seat swap)
    const seatBtn = ev.target.closest('[data-seat]');
    if (seatBtn && st.productSurface === 'stand-mgmt') {
      const sk = seatBtn.dataset.seat;
      if (st.standPage === 'layout') {
        const idx = st.blockedSeats.indexOf(sk);
        if (idx >= 0) st.blockedSeats.splice(idx, 1);
        else st.blockedSeats.push(sk);
        P.notify();
        return true;
      }
      if (st.standPage === 'roster') {
        if (!st.swapFirstSeat || st.swapFirstSeat === sk) {
          st.swapFirstSeat = st.swapFirstSeat === sk ? '' : sk;
          st.swapSecondSeat = '';
        } else {
          st.swapSecondSeat = sk;
        }
        P.notify();
        return true;
      }
    }

    const el = ev.target.closest('[data-mgmt]');
    if (!el) return false;
    const act = el.dataset.mgmt;

    switch (act) {
      case 'enter-stand':
        st.productSurface = 'stand-mgmt';
        st.standPage = 'dashboard';
        P.notify();
        return true;
      case 'enter-studio-direct':
      case 'open-studio':
        st.productSurface = 'stand-studio';
        P.notify();
        return true;
      case 'open-studio-issues':
        st.productSurface = 'stand-studio';
        st.issueDrawerOpen = true;
        P.notify();
        return true;
      case 'enter-pixel':
        P.stopPlayback();
        st.productSurface = 'pixel-stand';
        P.notify();
        return true;
      case 'host-exit':
        P.showToast('ส่งสัญญาณ PIXEL_EXIT กลับสู่หน้าหลัก PIRIvoice เรียบร้อยแล้ว (จำลอง iframe bridge)');
        return true;
      case 'nav':
        P.stopPlayback();
        st.standPage = el.dataset.page;
        st.toastMsg = '';
        P.notify();
        return true;
      case 'open-live-deck':
        P.stopPlayback();
        st.productSurface = 'stand-live-mobile';
        st.liveSubView = 'conductor';
        P.notify();
        return true;
      case 'back-to-stand-dashboard':
        st.productSurface = 'stand-mgmt';
        st.standPage = 'dashboard';
        P.notify();
        return true;
      case 'live-sub':
        st.liveSubView = el.dataset.sub;
        P.notify();
        return true;
      case 'live-prev':
        st.liveCueIdx = Math.max(0, st.liveCueIdx - 1);
        P.notify();
        return true;
      case 'live-next':
        st.liveCueIdx = Math.min(st.doc.mainClips.length - 1, st.liveCueIdx + 1);
        P.notify();
        return true;
      case 'live-mode':
        st.liveMode = el.dataset.mode;
        P.notify();
        return true;
      case 'unlock-for-rehearsal':
        st.project.lifecycle = 'rehearsal';
        if (st.scenario === 'lockdown') st.scenario = 'normal';
        P.showToast('เปลี่ยนสถานะเป็น "เปิดซ้อม" แล้ว นักเรียนสามารถดูคิวสดบนมือถือได้ทันที');
        return true;
      case 'stu-speed':
        st.studentPracticeSpeed = el.dataset.sp;
        P.notify();
        return true;
      case 'dismiss-toast':
        st.toastMsg = '';
        P.notify();
        return true;
      case 'new-project-toast':
        P.showToast('ในระบบจริงจะเปิดหน้าต่างสร้างงานใหม่ (ระบุชื่องาน ปีการศึกษา และสีประจำคณะ)');
        return true;
      case 'clear-blocked':
        st.blockedSeats = [];
        P.notify();
        return true;
      case 'roster-tab':
        st.rosterView = el.dataset.tab;
        P.notify();
        return true;
      case 'clear-swap-pick':
        st.swapFirstSeat = '';
        st.swapSecondSeat = '';
        P.notify();
        return true;
      case 'assign-one-seat': {
        const fn = document.getElementById('assign-fullname')?.value.trim() || 'นักเรียนใหม่';
        const nn = document.getElementById('assign-nickname')?.value.trim() || fn;
        st.roster[st.swapFirstSeat] = { code: '48999', fullname: fn, nickname: nn, room: 'ม.4/2' };
        P.showToast(`จัด "${nn}" ลงที่นั่ง ${P.seatLabel(st.swapFirstSeat)} แล้ว`);
        st.swapFirstSeat = '';
        return true;
      }
      case 'confirm-swap': {
        const a = st.swapFirstSeat;
        const b = st.swapSecondSeat;
        const ra = st.roster[a];
        const rb = st.roster[b];
        if (rb) st.roster[a] = rb; else delete st.roster[a];
        if (ra) st.roster[b] = ra; else delete st.roster[b];
        st.swapHistory.unshift({
          id: Date.now(),
          time: 'เมื่อสักครู่',
          summary: `สลับ ${P.seatLabel(a)} ↔ ${P.seatLabel(b)} (อุปกรณ์และท่าเชียร์คงเดิม)`,
          actor: 'ครูผู้ดูแล',
        });
        st.swapFirstSeat = '';
        st.swapSecondSeat = '';
        P.showToast(`สลับที่นั่ง ${P.seatLabel(a)} ↔ ${P.seatLabel(b)} เรียบร้อยแล้ว`);
        return true;
      }
      case 'simulate-csv':
        st.csvPreviewRows = true;
        P.notify();
        return true;
      case 'cancel-csv':
        st.csvPreviewRows = null;
        P.notify();
        return true;
      case 'commit-csv':
        st.roster['3,0'] = { code: '48201', fullname: 'ด.ช. ธนกฤต พิริยาลัย', nickname: 'กฤต', room: 'ม.2/1' };
        st.roster['3,1'] = { code: '48202', fullname: 'ด.ญ. มนัสนันท์ พิริยาลัย', nickname: 'เนย', room: 'ม.2/1' };
        st.roster['3,2'] = { code: '48203', fullname: 'ด.ช. ปวริศ พิริยาลัย', nickname: 'ภูมิ', room: 'ม.2/1' };
        st.csvPreviewRows = null;
        P.showToast('นำเข้ารายชื่อนักเรียน 3 คนสำเร็จแล้ว');
        return true;
      case 'badge-scope':
        st.badgePrintScope = el.dataset.scope;
        P.notify();
        return true;
      case 'eq-tab':
        st.equipmentTab = el.dataset.tab;
        P.notify();
        return true;
      case 'create-new-song':
        P.applyScenario('empty-song');
        st.productSurface = 'stand-studio';
        st.studioMode = 'default';
        P.showToast('สร้างเพลงใหม่และเปิดในโหมดทั่วไปพร้อมเริ่มออกแบบ');
        return true;
      case 'open-song-modal':
        st.activeModal = { type: 'song-settings' };
        P.notify();
        return true;
      case 'legacy-info-toast':
        P.showToast('รองรับการเปิดลิ้นชักแก้ไขเพลงรูปแบบเดิม (030 Legacy) โดยไม่บังคับแปลงโครงสร้าง');
        return true;
      case 'print-src':
        st.printSource = el.dataset.src;
        P.notify();
        return true;
      case 'print-rec':
        st.printRecipient = el.dataset.rec;
        P.notify();
        return true;
      case 'print-toast':
        P.showToast('ส่งคำสั่งจัดหน้า A4 พร้อมฟอนต์ภาษาไทยสำหรับพิมพ์/บันทึก PDF');
        return true;
      case 'set-lc':
        st.project.lifecycle = el.dataset.lc;
        P.showToast(`อัปเดตสถานะงานเป็น "${lifecycleLabel(el.dataset.lc).text}" แล้ว`);
        return true;
      case 'member-toast':
        P.showToast('เพิ่มครูกานดาเข้าสู่ทีมงานแสตนเรียบร้อยแล้ว');
        return true;
      case 'countin-toast':
        P.showToast('ส่งสัญญาณเคาะนับเข้า 1-2-3-4 ให้สตาฟเตรียมพร้อมหน้าแสตน');
        return true;
    }
    return false;
  }

  function handleMgmtChange(ev) {
    const st = P.state;
    const act = ev.target.dataset ? ev.target.dataset.mgmtInput : '';
    if (!act) return false;
    if (act === 'roster-search') {
      st.rosterSearch = ev.target.value;
      P.notify();
      return true;
    }
    if (act === 'buffer-pct') {
      st.bufferPct = Math.max(0, Math.min(50, Math.round(Number(ev.target.value) || 0)));
      P.notify();
      return true;
    }
    if (act === 'student-live-follow') {
      st.studentFollowLive = ev.target.checked;
      P.notify();
      return true;
    }
    return false;
  }

  P.renderLauncherSurface = renderLauncherSurface;
  P.renderStandManagementSurface = renderStandManagementSurface;
  P.renderLiveAndMobileSurface = renderLiveAndMobileSurface;
  P.handleMgmtClick = handleMgmtClick;
  P.handleMgmtChange = handleMgmtChange;
})();
