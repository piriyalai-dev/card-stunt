/* ==========================================================================
   PIRIvoice Stand Studio — Dual-Mode Interactive Prototype (Default & Advanced)
   Operates on shared window.PIRIProto.state.doc (lossless mode switching).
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

  function formatSec(beats, bpm) {
    const totalSec = Math.floor((Math.max(0, beats) * 60) / (bpm || 120));
    const m = Math.floor(totalSec / 60);
    const s = totalSec % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  }

  function checkCompatibility(seats, hand, item, face) {
    const st = P.state;
    if (!item) return { okSeats: seats.slice(), badSeats: [] };
    const okSeats = [];
    const badSeats = [];
    for (const sk of seats) {
      const holdings = st.equipment.seats[sk] || [];
      const has = holdings.some((h) => h.item === item && (h.hand === hand || hand === 'สองมือ'));
      if (has) okSeats.push(sk);
      else badSeats.push(sk);
    }
    return { okSeats, badSeats };
  }

  function getClipComplexSummary(range, doc) {
    const parts = [];
    const ovCount = (doc.overlayTracks || []).reduce(
      (acc, tr) => acc + (tr.clips || []).filter((c) => c.startBeat < range.endBeat && c.startBeat + c.durationBeats > range.startBeat).length,
      0
    );
    const lyrCount = (doc.lyricBlocks || []).filter(
      (b) => b.startBeat < range.endBeat && b.startBeat + b.durationBeats > range.startBeat
    ).length;
    if (ovCount > 0) parts.push(`ท่าเสริม ${ovCount} รายการ`);
    if (lyrCount > 0) parts.push(`คำร้องตามจังหวะ ${lyrCount} ช่วง`);
    return parts;
  }

  function resolveStudioThemeClass() {
    const st = P.state;
    if (st.themePolicy === 'light') return '';
    if (st.themePolicy === 'dark') return ' theme-dark';
    if (st.studioThemeOverride === 'light') return '';
    if (st.studioThemeOverride === 'dark') return ' theme-dark';
    return st.studioMode === 'advanced' ? ' theme-dark' : '';
  }

  function renderStudioTopbar(compiled) {
    const st = P.state;
    const ro = P.isReadOnly();
    const errCount = compiled.issues.filter((i) => i.severity === 'error').length;
    const warnCount = compiled.issues.filter((i) => i.severity === 'warning').length;
    const isDark = resolveStudioThemeClass().includes('theme-dark');

    let statusTag = `<span class="tag ok">✓ บันทึกแล้ว</span>`;
    if (ro) statusTag = `<span class="tag warn">[ล็อก] อ่านอย่างเดียว (งานอยู่ในสถานะล็อก)</span>`;
    else if (st.savedState === 'dirty') statusTag = `<span class="tag warn">● ยังไม่ได้บันทึก</span>`;
    else if (st.savedState === 'published') statusTag = `<span class="tag ok">✓ เผยแพร่ล่าสุดแล้ว</span>`;

    return `
      <header class="studio-topbar">
        <span class="logo">P</span>
        <button type="button" class="ghost sm" data-studio="back-songs">← เพลงและท่าเชียร์</button>
        <div>
          <div class="row-nowrap">
            <strong>${esc(st.doc.title)}</strong>
            <span class="tag mono">${esc(st.doc.showCode)}</span>
          </div>
          <small>${esc(st.project.name)} · แสตนหลัก (${P.ROWS} × ${P.COLS})</small>
        </div>
        <span class="spacer"></span>
        ${statusTag}
        <div class="segmented" role="tablist" aria-label="สลับโหมดการออกแบบ">
          <button type="button" role="tab" class="${st.studioMode === 'default' ? 'on' : ''}" aria-selected="${st.studioMode === 'default'}" data-studio="mode-default" title="โหมดทั่วไป: จัดลำดับท่าเชียร์แบบเข้าใจง่าย">ทั่วไป</button>
          <button type="button" role="tab" class="${st.studioMode === 'advanced' ? 'on' : ''}" aria-selected="${st.studioMode === 'advanced'}" data-studio="mode-advanced" title="โหมดไทม์ไลน์: ปรับจังหวะ คำร้อง และแทรกท่าเสริมแบบละเอียด">ไทม์ไลน์</button>
        </div>
        <button type="button" class="sm" data-studio="undo" ${st.undoStack.length === 0 || ro ? 'disabled' : ''} title="ย้อนกลับ (Ctrl+Z)">↶${st.undoStack.length ? ` (${st.undoStack.length})` : ''}</button>
        <button type="button" class="sm" data-studio="redo" ${st.redoStack.length === 0 || ro ? 'disabled' : ''} title="ทำซ้ำ">↷</button>
        <button type="button" class="sm" data-studio="toggle-studio-theme" title="สลับโทนสีสว่าง/มืดของหน้าออกแบบ">${isDark ? '☀ โทนสว่าง' : '☾ โทนมืด'}</button>
        <button type="button" class="sm" data-studio="open-song-settings">ตั้งค่าเพลง</button>
        <button type="button" class="sm ${errCount > 0 ? 'danger-outline' : ''}" data-studio="toggle-issues">
          ${errCount > 0 ? `⚠ ปัญหา (${errCount})` : warnCount > 0 ? `คำเตือน (${warnCount})` : '✓ ตรวจผ่าน'}
        </button>
        <button type="button" class="sm" data-studio="save-draft" ${ro ? 'disabled' : ''}>บันทึก</button>
        <button type="button" class="primary sm" data-studio="open-publish" ${ro ? 'disabled' : ''}>ตรวจและเผยแพร่</button>
      </header>
    `;
  }

  function renderPaletteSwatches(ro) {
    const st = P.state;
    const buttons = [];
    for (const [itemName, def] of Object.entries(st.equipment.items)) {
      for (const [faceName, hex] of Object.entries(def.states)) {
        const isActive = st.draftAction !== 'ลดป้ายลง' && st.draftItem === itemName && st.draftState === faceName;
        buttons.push(`
          <button type="button" class="sm ${isActive ? 'active' : ''}" data-studio="pick-swatch" data-item="${esc(itemName)}" data-state="${esc(faceName)}" ${ro ? 'disabled' : ''}>
            <span class="swatch" style="background:${hex};"></span>
            <span>${esc(itemName.replace('แพลก', 'ป้าย'))} · ${esc(faceName.replace('ด้านสี', ''))}</span>
          </button>
        `);
      }
    }
    const isLower = st.draftAction === 'ลดป้ายลง';
    buttons.push(`
      <button type="button" class="sm ${isLower ? 'active' : ''}" data-studio="pick-lower" ${ro ? 'disabled' : ''}>
        <span class="swatch" style="background:var(--cell-empty);"></span>
        <span>ลดป้าย / เก็บท่า</span>
      </button>
    `);
    return buttons.join('');
  }

  function renderDefaultMode(compiled) {
    const st = P.state;
    const ro = P.isReadOnly();
    const activeRange =
      compiled.clipRanges.find((r) => r.clip.id === st.selectedClipId) || compiled.clipRanges[0];
    const activeClip = activeRange ? activeRange.clip : null;
    const previewBeat = activeRange ? Math.max(activeRange.startBeat, Math.min(st.playheadBeat, activeRange.endBeat - 1)) : 0;
    const frameColors =
      st.colorLayer === 'target'
        ? (activeClip ? activeClip.targets : {})
        : (compiled.framesByBeat[previewBeat] || {});
    const clipIssues = compiled.issues.filter((i) => activeClip && i.clipId === activeClip.id);
    const issueSeatKeys = clipIssues.map((i) => i.seat).filter(Boolean);
    const complexTags = activeRange ? getClipComplexSummary(activeRange, st.doc) : [];
    const compat = checkCompatibility(
      st.selectedSeats,
      st.draftHand,
      st.draftAction === 'ลดป้ายลง' ? '' : st.draftItem,
      st.draftState
    );

    const isFilmstrip = st.defaultLayoutVariant === 'filmstrip';
    const gridClasses = ['studio-work-grid'];
    if (isFilmstrip || !st.leftPanelOpen) gridClasses.push('left-closed');
    if (!st.rightPanelOpen) gridClasses.push('right-closed');

    const cueCardsHtml = compiled.clipRanges
      .map((r) => {
        const cColors = compiled.framesByBeat[r.startBeat] || {};
        const cErrs = compiled.issues.filter((i) => i.clipId === r.clip.id && i.severity === 'error').length;
        const cComplex = getClipComplexSummary(r, st.doc);
        return `
          <div class="cue-card ${r.clip.id === st.selectedClipId ? 'current' : ''} ${isFilmstrip ? 'filmstrip-card' : ''}" data-studio="select-cue" data-clip-id="${r.clip.id}">
            ${P.renderMiniGridHtml(cColors)}
            <div class="row between">
              <strong>${String(r.index + 1).padStart(2, '0')} ${esc(r.clip.title)}</strong>
              ${cErrs > 0 ? `<span class="tag danger">! ${cErrs}</span>` : ''}
            </div>
            <div class="row between">
              <small>${r.clip.durationBeats} จังหวะ (บีต ${r.startBeat}–${r.endBeat})</small>
              ${cComplex.length > 0 ? `<span class="tag info" title="มีข้อมูลไทม์ไลน์เชื่อมอยู่">ไทม์ไลน์</span>` : ''}
            </div>
          </div>
        `;
      })
      .join('');

    return `
      <div class="${gridClasses.join(' ')}">
        ${!isFilmstrip && st.leftPanelOpen ? `
          <aside class="studio-pane" aria-label="ลำดับท่าเชียร์">
            <div class="row between">
              <h2>ลำดับท่าเชียร์</h2>
              <small>${compiled.clipRanges.length} ท่า</small>
            </div>
            <div class="stack-sm">
              ${cueCardsHtml}
            </div>
            <button type="button" class="primary full" data-studio="add-cue" ${ro ? 'disabled' : ''}>+ เพิ่มท่าเชียร์</button>
            ${activeClip ? `
              <div class="row between">
                <button type="button" class="xs" data-studio="dup-cue" ${ro ? 'disabled' : ''}>ทำซ้ำท่านี้</button>
                <button type="button" class="xs" data-studio="move-cue-up" ${ro || activeRange.index === 0 ? 'disabled' : ''}>↑ ขึ้น</button>
                <button type="button" class="xs" data-studio="move-cue-down" ${ro || activeRange.index >= compiled.clipRanges.length - 1 ? 'disabled' : ''}>↓ ลง</button>
                <button type="button" class="xs danger-outline" data-studio="del-cue" ${ro || compiled.clipRanges.length <= 1 ? 'disabled' : ''}>ลบ</button>
              </div>
            ` : ''}
          </aside>
        ` : ''}

        <section class="studio-pane" aria-label="ผังแสตนกลาง">
          <div class="row between">
            <div>
              <h2>${activeRange ? `ท่าที่ ${activeRange.index + 1} · ${esc(activeClip.title)}` : 'ยังไม่มีท่าเชียร์'}</h2>
              <small>${P.ROWS * P.COLS - st.blockedSeats.length} ที่นั่งใช้งาน (${P.ROWS} แถว × ${P.COLS} หลัก) · สัญญาณ: ${activeClip ? esc(activeClip.signal) : '-'}</small>
            </div>
            <div class="row">
              <div class="segmented">
                <button type="button" class="${!st.reversePerspective ? 'on' : ''}" data-studio="persp-audience">มุมมองผู้ชม</button>
                <button type="button" class="${st.reversePerspective ? 'on' : ''}" data-studio="persp-student">มุมมองนักเรียน</button>
              </div>
            </div>
          </div>

          <div class="row between">
            <div class="row">
              <div class="segmented">
                <button type="button" class="${st.colorLayer === 'resolved' ? 'on' : ''}" data-studio="layer-resolved">ภาพที่แสดงได้จริง</button>
                <button type="button" class="${st.colorLayer === 'target' ? 'on' : ''}" data-studio="layer-target">ภาพที่ต้องการ</button>
              </div>
              ${complexTags.length > 0 ? `
                <span class="tag info">มี${esc(complexTags.join(' + '))} · <button type="button" class="ghost xs" data-studio="mode-advanced">ดูในไทม์ไลน์ →</button></span>
              ` : ''}
            </div>
            <div class="row">
              <button type="button" class="xs ${st.standZoom === 100 ? 'sel-active' : ''}" data-studio="zoom-100">พอดีแสตน (100%)</button>
              <button type="button" class="xs ${st.standZoom === 150 ? 'sel-active' : ''}" data-studio="zoom-150">150%</button>
              <button type="button" class="xs ${st.standZoom === 200 ? 'sel-active' : ''}" data-studio="zoom-200">200%</button>
            </div>
          </div>

          ${P.renderInteractiveStandHtml({
            colors: frameColors,
            selectedSeats: st.selectedSeats,
            issueSeats: issueSeatKeys,
            reverse: st.reversePerspective,
            zoom: st.standZoom,
            showCodes: st.showSeatCodes,
          })}

          <div class="row between">
            <div class="row">
              <button type="button" class="sm ${st.canvasTool === 'select' ? 'sel-active' : ''}" data-studio="tool-select">↖ เลือกที่นั่ง</button>
              <button type="button" class="sm ${st.canvasTool === 'paint' ? 'sel-active' : ''}" data-studio="tool-paint" ${ro ? 'disabled' : ''}>คลิก/ลากระบายท่า</button>
              <button type="button" class="sm" data-studio="select-all">เลือกทั้งหมด</button>
              <select class="sm" style="width:auto;min-height:30px;padding:3px 8px;" data-studio="select-zone">
                <option value="">เลือกตามโซน…</option>
                ${st.zones.map((z) => `<option value="${z.id}">${esc(z.name)} (${z.seats.length})</option>`).join('')}
              </select>
              ${st.selectedSeats.length > 0 ? `
                <span class="tag info">เลือก ${st.selectedSeats.length} ที่นั่ง</span>
                <button type="button" class="ghost xs" data-studio="clear-seats">ล้างที่เลือก</button>
              ` : `<small>คลิกที่นั่ง หัวแถว/หลัก หรือเลือกโซน</small>`}
            </div>
            <label class="row" style="font-size:12px;cursor:pointer;">
              <input type="checkbox" ${st.showSeatCodes ? 'checked' : ''} data-studio="toggle-codes" />
              <span>แสดงรหัสที่นั่ง</span>
            </label>
          </div>

          <hr class="rule" style="margin:2px 0;" />

          ${st.colorLayer === 'resolved' ? `
            <div class="stack-sm">
              <div class="row between">
                <h3>อุปกรณ์และสีที่ใช้แสดงจริง (มือ${esc(st.draftHand)})</h3>
                <div class="row">
                  <small>ท่าที่ใช้ซ้ำ:</small>
                  ${st.savedPatterns.map((p) => `<button type="button" class="xs" data-studio="apply-pattern" data-pat="${p.id}" ${ro ? 'disabled' : ''}>วาง "${esc(p.name)}"</button>`).join('')}
                </div>
              </div>
              <div class="row">${renderPaletteSwatches(ro)}</div>
            </div>
          ` : `
            <div class="row between panel-subtle">
              <div class="row">
                <strong>โหมดออกแบบภาพที่ต้องการ (สีเป้าหมาย):</strong>
                <input type="color" value="${esc(st.draftTargetHex)}" data-studio="target-hex-input" style="width:36px;height:30px;padding:2px;border-radius:6px;" ${ro ? 'disabled' : ''} />
                <button type="button" class="sm" data-studio="paint-target-selected" ${ro || st.selectedSeats.length === 0 ? 'disabled' : ''}>ระบายสีที่ต้องการ (${st.selectedSeats.length} ที่นั่ง)</button>
              </div>
              <button type="button" class="primary sm" data-studio="match-targets" ${ro ? 'disabled' : ''}>จับคู่สีกับอุปกรณ์จริงอัตโนมัติ</button>
            </div>
          `}

          <div class="row between">
            ${clipIssues.length > 0 ? `
              <span class="danger-text">⚠ พบปัญหาในท่านี้ ${clipIssues.length} ที่นั่ง (อุปกรณ์ประจำที่นั่งไม่ตรงกับท่าที่สั่ง)</span>
              <button type="button" class="sm danger-outline" data-studio="toggle-issues">ดูสาเหตุและแก้ไขทันที →</button>
            ` : `
              <small class="ok-text">✓ ไม่พบปัญหาอุปกรณ์ในท่าเชียร์นี้</small>
              ${st.toastMsg ? `<small class="tag info">${esc(st.toastMsg)}</small>` : ''}
            `}
          </div>
        </section>

        ${st.rightPanelOpen && activeClip ? `
          <aside class="studio-pane" aria-label="ตั้งค่าท่าเชียร์">
            <h2>ตั้งค่าท่าเชียร์</h2>
            <div class="stack-sm">
              <label><small>ชื่อท่าเชียร์</small>
                <input type="text" value="${esc(activeClip.title)}" data-studio="clip-title" ${ro ? 'disabled' : ''} />
              </label>
              <label><small>เริ่มเมื่อ (สัญญาณให้เด็กทำท่า)</small>
                <select data-studio="clip-kind" ${ro ? 'disabled' : ''}>
                  ${['คำร้อง', 'นับ', 'กลอง', 'กลองเปลี่ยนเพลง'].map((k) => `<option value="${k}" ${activeClip.signalKind === k ? 'selected' : ''}>${k === 'คำร้อง' ? 'ถึงคำร้องในเพลง' : k === 'นับ' ? 'นับจังหวะ' : k}</option>`).join('')}
                </select>
              </label>
              ${activeClip.signalKind === 'คำร้อง' ? `
                <label><small>เลือกท่อนคำร้องที่ใช้เป็นสัญญาณ</small>
                  <select data-studio="clip-lyric-line" ${ro ? 'disabled' : ''}>
                    <option value="">-- เลือกบรรทัดเนื้อร้อง --</option>
                    ${st.doc.lyrics.map((line, idx) => `<option value="${idx + 1}" ${activeClip.line === idx + 1 ? 'selected' : ''}>${idx + 1}. ${esc(line)}</option>`).join('')}
                  </select>
                </label>
              ` : `
                <label><small>ข้อความสัญญาณ</small>
                  <input type="text" value="${esc(activeClip.signal)}" data-studio="clip-signal" ${ro ? 'disabled' : ''} />
                </label>
              `}
              <div>
                <small>ระยะเวลาของท่านี้</small>
                <div class="row" style="margin-top:4px;">
                  <button type="button" class="sm" data-studio="dur-dec" ${ro || activeClip.durationBeats <= 1 ? 'disabled' : ''}>−</button>
                  <strong class="mono" style="min-width:86px;text-align:center;">${activeClip.durationBeats} จังหวะ</strong>
                  <button type="button" class="sm" data-studio="dur-inc" ${ro ? 'disabled' : ''}>+</button>
                  <small>≈ ${((activeClip.durationBeats * 60) / (st.doc.bpm || 120)).toFixed(1)} วินาที</small>
                </div>
              </div>
            </div>

            <hr class="rule" />

            <h3>คำสั่งสำหรับที่นั่งที่เลือก (${st.selectedSeats.length})</h3>
            ${st.selectedSeats.length === 0 ? `
              <div class="panel-subtle">
                <small>เลือกที่นั่งบนผังแสตนทางซ้ายก่อน แล้วเลือกมือและอุปกรณ์ที่ต้องการให้นักเรียนยก</small>
              </div>
            ` : `
              <div class="stack-sm">
                <div>
                  <small>มือของนักเรียน (อ้างอิงตัวนักเรียนจริง)</small>
                  <div class="row" style="margin-top:4px;">
                    ${['ซ้าย', 'ขวา', 'สองมือ'].map((h) => `<button type="button" class="sm ${st.draftHand === h ? 'active' : ''}" data-studio="set-hand" data-hand="${h}" ${ro ? 'disabled' : ''}>${h}</button>`).join('')}
                  </div>
                </div>
                <label><small>การเคลื่อนไหว</small>
                  <select data-studio="set-action" ${ro ? 'disabled' : ''}>
                    ${['ยกป้ายขึ้น', 'พลิกป้าย', 'ชูค้าง', 'ลดป้ายลง'].map((a) => `<option value="${a}" ${st.draftAction === a ? 'selected' : ''}>${a}</option>`).join('')}
                  </select>
                </label>
                ${st.draftAction !== 'ลดป้ายลง' ? `
                  <label><small>อุปกรณ์และด้านสี</small>
                    <select data-studio="set-item-state" ${ro ? 'disabled' : ''}>
                      ${Object.entries(st.equipment.items)
                        .flatMap(([iName, def]) =>
                          Object.keys(def.states).map(
                            (fName) => `<option value="${esc(iName)}||${esc(fName)}" ${st.draftItem === iName && st.draftState === fName ? 'selected' : ''}>${esc(iName)} · ${esc(fName)}</option>`
                          )
                        )
                        .join('')}
                    </select>
                  </label>
                ` : ''}

                <div class="panel-subtle">
                  ${compat.badSeats.length === 0 ? `
                    <small class="ok-text">✓ ทั้ง ${compat.okSeats.length} ที่นั่งมีอุปกรณ์ตรงตามที่เลือก</small>
                  ` : `
                    <small class="warn-text">ทำได้ ${compat.okSeats.length} ที่นั่ง · อีก ${compat.badSeats.length} ที่นั่งไม่มี ${esc(st.draftItem)} ที่มือ${esc(st.draftHand)}</small>
                    ${compat.okSeats.length > 0 ? `<div style="margin-top:6px;"><button type="button" class="xs" data-studio="filter-compatible-seats">เลือกเฉพาะ ${compat.okSeats.length} ที่นั่งที่ทำได้</button></div>` : ''}
                  `}
                </div>

                <button type="button" class="primary full" data-studio="apply-move-btn" ${ro ? 'disabled' : ''}>
                  ใช้ท่านี้กับ ${st.selectedSeats.length} ที่นั่ง
                </button>
              </div>
            `}

            <button type="button" class="ghost sm full" data-studio="toggle-more-details">
              รายละเอียดเพิ่มเติม ${st.showMoreDetails ? '▴' : '▾'}
            </button>
            ${st.showMoreDetails ? `
              <div class="panel-subtle stack-sm">
                <label class="row" style="font-size:12px;">
                  <input type="checkbox" ${st.draftRetrigger ? 'checked' : ''} data-studio="toggle-retrigger" ${ro ? 'disabled' : ''} />
                  <span>สั่งทำท่าซ้ำอีกครั้งแม้ถือสีเดิมค้างอยู่</span>
                </label>
                <label class="row" style="font-size:12px;">
                  <input type="checkbox" ${activeClip.movementConfirmed ? 'checked' : ''} data-studio="toggle-confirmed" ${ro ? 'disabled' : ''} />
                  <span>ตรวจทานความถูกต้องของท่านี้แล้ว</span>
                </label>
                <button type="button" class="xs full" data-studio="save-as-pattern" ${ro ? 'disabled' : ''}>+ บันทึกท่าทั้งผังนี้ไว้ใช้ซ้ำ</button>
              </div>
            ` : ''}
          </aside>
        ` : ''}
      </div>

      <footer class="studio-bottom-bar">
        <div class="row between">
          <div class="row">
            <button type="button" class="sm" data-studio="prev-cue">|◀ ท่าก่อนหน้า</button>
            <button type="button" class="primary sm" data-studio="play-toggle">${st.isPlaying ? '|| หยุดเล่น' : '▶ เล่นซ้อม'}</button>
            <button type="button" class="sm" data-studio="next-cue">ท่าถัดไป ▶|</button>
            <strong class="mono">${formatSec(st.playheadBeat, st.doc.bpm)} / ${formatSec(compiled.totalBeats, st.doc.bpm)}</strong>
            <span class="tag mono">จังหวะที่ ${st.playheadBeat} / ${compiled.totalBeats}</span>
          </div>
          <div class="row">
            <small class="mono">${st.doc.bpm} BPM · จังหวะ ${esc(st.doc.meter)} · นับเข้า ${st.doc.countInBeats}</small>
            <button type="button" class="sm ${st.metronomeOn ? 'active' : ''}" data-studio="toggle-metronome">เสียงเคาะจังหวะ</button>
          </div>
        </div>
        ${isFilmstrip ? `
          <div class="filmstrip-row" aria-label="แถบฟิล์มลำดับท่าเชียร์ (Layout B)">
            ${cueCardsHtml}
            <button type="button" class="primary sm" style="align-self:center;" data-studio="add-cue" ${ro ? 'disabled' : ''}>+ เพิ่มท่า</button>
          </div>
        ` : ''}
      </footer>
    `;
  }

  function renderAdvancedInspector(compiled, activeRange, ro) {
    const st = P.state;
    const sec = st.selectedSecondary;
    if (sec && sec.kind === 'overlay') {
      const tr = st.doc.overlayTracks.find((t) => t.id === sec.trackId);
      const ov = tr ? tr.clips.find((c) => c.id === sec.id) : null;
      if (ov) {
        return `
          <div class="row between">
            <h2>รายละเอียดท่าเสริม</h2>
            <button type="button" class="xs ghost" data-studio="clear-secondary">กลับคิวหลัก</button>
          </div>
          <small>${esc(tr.name)} · แสดงทับท่าหลักชั่วคราวแล้วคืนค่าอัตโนมัติ</small>
          <label><small>ชื่อคลิปท่าเสริม</small>
            <input type="text" value="${esc(ov.label)}" data-studio="ov-label" ${ro ? 'disabled' : ''} />
          </label>
          <div class="cols-2">
            <label><small>เริ่มที่ (จังหวะ)</small>
              <input type="number" min="0" class="mono" value="${ov.startBeat}" data-studio="ov-start" ${ro ? 'disabled' : ''} />
            </label>
            <label><small>ความยาว (จังหวะ)</small>
              <input type="number" min="1" class="mono" value="${ov.durationBeats}" data-studio="ov-dur" ${ro ? 'disabled' : ''} />
            </label>
          </div>
          ${ov.wave ? `
            <div class="panel-subtle stack-sm">
              <strong>★ ตั้งค่าท่าเวฟ (${esc(ov.wave.direction)})</strong>
              <small>ไล่ทีละ ${ov.wave.stepBeats} จังหวะ · ค้าง ${ov.wave.holdBeats || 2} จังหวะ</small>
              <button type="button" class="xs" data-studio="bake-wave" ${ro ? 'disabled' : ''}>แตกเวฟเป็นคลิปแยก (Bake Wave)</button>
            </div>
          ` : ''}
          <button type="button" class="sm danger-outline" data-studio="delete-ov-clip" ${ro ? 'disabled' : ''}>ลบคลิปท่าเสริมนี้</button>
        `;
      }
    }

    if (sec && sec.kind === 'lyric') {
      const lb = st.doc.lyricBlocks.find((b) => b.id === sec.id);
      if (lb) {
        return `
          <div class="row between">
            <h2>คำร้องตามจังหวะ</h2>
            <button type="button" class="xs ghost" data-studio="clear-secondary">กลับคิวหลัก</button>
          </div>
          <label><small>ข้อความคำร้องบนไทม์ไลน์</small>
            <input type="text" value="${esc(lb.text)}" data-studio="lb-text" ${ro ? 'disabled' : ''} />
          </label>
          <div class="cols-2">
            <label><small>เริ่มที่ (จังหวะ)</small>
              <input type="number" min="0" class="mono" value="${lb.startBeat}" data-studio="lb-start" ${ro ? 'disabled' : ''} />
            </label>
            <label><small>ความยาว (จังหวะ)</small>
              <input type="number" min="1" class="mono" value="${lb.durationBeats}" data-studio="lb-dur" ${ro ? 'disabled' : ''} />
            </label>
          </div>
          <button type="button" class="sm danger-outline" data-studio="delete-lb" ${ro ? 'disabled' : ''}>ลบบล็อกคำร้องนี้</button>
        `;
      }
    }

    const clip = activeRange ? activeRange.clip : null;
    if (!clip) return `<p class="muted">เลือกคิวบนไทม์ไลน์เพื่อแก้ไขรายละเอียด</p>`;

    return `
      <div class="row between">
        <h2>รายละเอียดคิว ${String(activeRange.index + 1).padStart(2, '0')}</h2>
        <span class="tag mono">${activeRange.startBeat}–${activeRange.endBeat}♩</span>
      </div>
      <small>ท่าเชียร์หลัก · ${esc(clip.title)}</small>
      <label><small>ชื่อคิว</small>
        <input type="text" value="${esc(clip.title)}" data-studio="clip-title" ${ro ? 'disabled' : ''} />
      </label>
      <div class="cols-2">
        <div><small>เริ่มที่</small><div class="panel-subtle mono" style="padding:6px 10px;">${activeRange.startBeat} จังหวะ</div></div>
        <label><small>ความยาว (จังหวะ)</small>
          <input type="number" min="1" max="512" class="mono" value="${clip.durationBeats}" data-studio="adv-clip-dur" ${ro ? 'disabled' : ''} />
        </label>
      </div>
      <label><small>สัญญาณเริ่มท่า</small>
        <select data-studio="clip-kind" ${ro ? 'disabled' : ''}>
          ${['คำร้อง', 'นับ', 'กลอง', 'กลองเปลี่ยนเพลง'].map((k) => `<option value="${k}" ${clip.signalKind === k ? 'selected' : ''}>${k}</option>`).join('')}
        </select>
      </label>
      <label><small>คำร้อง/สัญญาณที่เชื่อมไว้</small>
        <input type="text" value="${esc(clip.signal)}" data-studio="clip-signal" ${ro ? 'disabled' : ''} />
      </label>
      <hr class="rule" />
      <div class="stack-sm">
        <strong>ใส่ท่าให้ที่นั่งที่เลือก (${st.selectedSeats.length})</strong>
        <div class="row">
          ${['ซ้าย', 'ขวา', 'สองมือ'].map((h) => `<button type="button" class="xs ${st.draftHand === h ? 'active' : ''}" data-studio="set-hand" data-hand="${h}" ${ro ? 'disabled' : ''}>มือ${h}</button>`).join('')}
        </div>
        <button type="button" class="primary sm full" data-studio="apply-move-btn" ${ro || st.selectedSeats.length === 0 ? 'disabled' : ''}>
          ใช้ "${esc(st.draftAction)}" กับ ${st.selectedSeats.length} ที่นั่ง
        </button>
      </div>
    `;
  }

  function renderAdvancedMode(compiled) {
    const st = P.state;
    const ro = P.isReadOnly();
    const activeRange =
      compiled.clipRanges.find((r) => r.clip.id === st.selectedClipId) || compiled.clipRanges[0];
    const beatIdx = Math.max(0, Math.min(st.playheadBeat, Math.max(0, compiled.totalBeats - 1)));
    const frameColors =
      st.colorLayer === 'target'
        ? (activeRange ? activeRange.clip.targets : {})
        : (compiled.framesByBeat[beatIdx] || {});
    const issueSeatKeys = compiled.issues
      .filter((i) => i.beat === beatIdx || (activeRange && i.clipId === activeRange.clip.id))
      .map((i) => i.seat)
      .filter(Boolean);

    const gridClasses = ['studio-work-grid'];
    if (!st.leftPanelOpen) gridClasses.push('left-closed');
    if (!st.rightPanelOpen) gridClasses.push('right-closed');

    const pxPerBeat = st.timelineZoom;
    const rulerBeats = Math.max(compiled.totalBeats + 4, 24);
    const laneWidth = rulerBeats * pxPerBeat;

    let ticksHtml = '';
    for (let b = 0; b <= rulerBeats; b += 4) {
      ticksHtml += `<span class="tl-tick" style="left:${b * pxPerBeat}px;">${b}</span>`;
    }

    return `
      <div class="${gridClasses.join(' ')}" style="min-height:260px;">
        ${st.leftPanelOpen ? `
          <aside class="studio-pane" aria-label="คลังเครื่องมือไทม์ไลน์">
            <div class="row between">
              <h2>เครื่องมือ</h2>
              <button type="button" class="xs ghost" data-studio="toggle-left" title="พับแผงเครื่องมือ ([)">⟨</button>
            </div>
            <div class="stack-sm">
              <div class="row">
                <button type="button" class="xs ${st.assetTab === 'equipment' ? 'active' : ''}" data-studio="asset-tab" data-tab="equipment">อุปกรณ์/สี</button>
                <button type="button" class="xs ${st.assetTab === 'patterns' ? 'active' : ''}" data-studio="asset-tab" data-tab="patterns">ท่าบันทึกไว้</button>
                <button type="button" class="xs ${st.assetTab === 'lyrics' ? 'active' : ''}" data-studio="asset-tab" data-tab="lyrics">เนื้อร้อง</button>
                <button type="button" class="xs ${st.assetTab === 'zones' ? 'active' : ''}" data-studio="asset-tab" data-tab="zones">โซน</button>
              </div>
              ${st.assetTab === 'equipment' ? `
                <small>มือของนักเรียน</small>
                <div class="row">
                  ${['ซ้าย', 'ขวา', 'สองมือ'].map((h) => `<button type="button" class="xs ${st.draftHand === h ? 'active' : ''}" data-studio="set-hand" data-hand="${h}">${h}</button>`).join('')}
                </div>
                <div class="stack-sm">${renderPaletteSwatches(ro)}</div>
              ` : st.assetTab === 'patterns' ? `
                <div class="stack-sm">
                  ${st.savedPatterns.map((p) => `
                    <div class="panel-subtle stack-sm">
                      <div class="row between">
                        <strong>${esc(p.name)}</strong>
                        <span class="swatch" style="background:${p.color};"></span>
                      </div>
                      <small>${esc(p.category)} · ${p.seatCount} ที่นั่ง</small>
                      <button type="button" class="xs" data-studio="apply-pattern" data-pat="${p.id}" ${ro ? 'disabled' : ''}>วางลงคิวที่เลือก</button>
                    </div>
                  `).join('')}
                  <button type="button" class="xs full" data-studio="save-as-pattern" ${ro ? 'disabled' : ''}>+ บันทึกคิวนี้เป็นท่าใช้ซ้ำ</button>
                </div>
              ` : st.assetTab === 'lyrics' ? `
                <small>เลือกวิธีใช้บรรทัดเนื้อร้องอย่างชัดเจน:</small>
                <div class="stack-sm">
                  ${st.doc.lyrics.map((line, i) => `
                    <div class="panel-subtle stack-sm" style="padding:8px;">
                      <small><strong>${i + 1}.</strong> ${esc(line)}</small>
                      <div class="row">
                        <button type="button" class="xs" data-studio="bind-lyric-signal" data-line="${i + 1}" ${ro ? 'disabled' : ''}>ใช้เป็นสัญญาณคิว</button>
                        <button type="button" class="xs" data-studio="place-lyric-at-playhead" data-line="${i + 1}" ${ro ? 'disabled' : ''}>+ วางที่บีต ${st.playheadBeat}</button>
                      </div>
                    </div>
                  `).join('')}
                </div>
              ` : `
                <div class="stack-sm">
                  ${st.zones.map((z) => `
                    <button type="button" class="sm full between" data-studio="pick-zone-btn" data-zone="${z.id}">
                      <span><span class="swatch" style="background:${z.color};width:12px;height:12px;"></span> ${esc(z.name)}</span>
                      <span class="mono">${z.seats.length}</span>
                    </button>
                  `).join('')}
                </div>
              `}
            </div>
          </aside>
        ` : ''}

        <section class="studio-pane" aria-label="จอแสดงผลแสตน">
          <div class="row between">
            <div class="row">
              ${!st.leftPanelOpen ? `<button type="button" class="xs" data-studio="toggle-left">[ เครื่องมือ</button>` : ''}
              <h2>จอแสดงผลแสตน</h2>
              <small>${activeRange ? `คิว ${activeRange.index + 1} · ` : ''}บีตที่ ${st.playheadBeat}</small>
            </div>
            <div class="row">
              <div class="segmented">
                <button type="button" class="xs ${st.colorLayer === 'resolved' ? 'on' : ''}" data-studio="layer-resolved">แสดงจริง</button>
                <button type="button" class="xs ${st.colorLayer === 'target' ? 'on' : ''}" data-studio="layer-target">ภาพที่ต้องการ</button>
              </div>
              <button type="button" class="xs" data-studio="toggle-persp">${st.reversePerspective ? 'มุมนักเรียน ▾' : 'มุมผู้ชม ▾'}</button>
              <button type="button" class="xs ${st.standZoom === 100 ? 'sel-active' : ''}" data-studio="zoom-100">พอดี</button>
              <button type="button" class="xs ${st.standZoom === 150 ? 'sel-active' : ''}" data-studio="zoom-150">150%</button>
              ${!st.rightPanelOpen ? `<button type="button" class="xs" data-studio="toggle-right">รายละเอียด ]</button>` : ''}
            </div>
          </div>

          ${P.renderInteractiveStandHtml({
            colors: frameColors,
            selectedSeats: st.selectedSeats,
            issueSeats: issueSeatKeys,
            reverse: st.reversePerspective,
            zoom: st.standZoom,
            showCodes: st.showSeatCodes,
          })}

          <div class="row between">
            <div class="row">
              <button type="button" class="xs" data-studio="prev-cue">|◀</button>
              <button type="button" class="primary xs" data-studio="play-toggle">${st.isPlaying ? '|| หยุด' : '▶ เล่น'}</button>
              <button type="button" class="xs" data-studio="next-cue">▶|</button>
              <strong class="mono">${formatSec(st.playheadBeat, st.doc.bpm)}</strong>
              <small class="mono">จังหวะ ${st.playheadBeat} / ${compiled.totalBeats}</small>
            </div>
            <div class="row">
              <button type="button" class="xs ${st.canvasTool === 'select' ? 'sel-active' : ''}" data-studio="tool-select">เลือก (${st.selectedSeats.length})</button>
              <button type="button" class="xs ${st.canvasTool === 'paint' ? 'sel-active' : ''}" data-studio="tool-paint" ${ro ? 'disabled' : ''}>ระบายสี</button>
              <small class="mono">${st.doc.bpm} BPM · ${esc(st.doc.meter)}</small>
              <button type="button" class="xs ${st.metronomeOn ? 'active' : ''}" data-studio="toggle-metronome">เมโทรนอม</button>
            </div>
          </div>
        </section>

        ${st.rightPanelOpen ? `
          <aside class="studio-pane" aria-label="รายละเอียดสิ่งที่เลือก">
            <div class="row between">
              <small class="muted">แผงคุณสมบัติ</small>
              <button type="button" class="xs ghost" data-studio="toggle-right" title="พับแผงขวา (])">⟩</button>
            </div>
            ${renderAdvancedInspector(compiled, activeRange, ro)}
          </aside>
        ` : ''}
      </div>

      <section class="timeline-dock" style="height:${st.timelineHeight}px;--beat-px:${pxPerBeat}px;" aria-label="ไทม์ไลน์หลายแทรก">
        <div class="timeline-splitter" title="คลิกเพื่อสลับความสูงไทม์ไลน์" data-studio="toggle-tl-height"></div>
        <div class="timeline-toolbar">
          <button type="button" class="xs active">↖ เลือก</button>
          <button type="button" class="xs" data-studio="split-at-playhead" ${ro ? 'disabled' : ''} title="หั่นคิวที่ตำแหน่งหัวอ่านโดยไม่สั่งท่าซ้ำ">✂ แบ่งคิวที่บีต ${st.playheadBeat}</button>
          <button type="button" class="xs" data-studio="dup-cue" ${ro ? 'disabled' : ''}>ทำซ้ำ</button>
          <button type="button" class="xs" data-studio="del-cue" ${ro || compiled.clipRanges.length <= 1 ? 'disabled' : ''}>ลบ</button>
          <button type="button" class="xs" data-studio="add-cue" ${ro ? 'disabled' : ''}>+ เพิ่มคิว</button>
          <button type="button" class="xs" data-studio="open-wave-modal" ${ro ? 'disabled' : ''}>★ สร้างท่าเวฟ</button>
          <button type="button" class="xs" data-studio="add-overlay-track" ${ro ? 'disabled' : ''}>+ แทรกท่าเสริม</button>
          <span class="spacer"></span>
          <label class="row" style="font-size:12px;">
            <span class="muted">รูปแบบแก้เวลา:</span>
            <select class="xs" style="width:auto;min-height:26px;padding:2px 6px;" data-studio="timing-mode-select" ${ro ? 'disabled' : ''}>
              <option value="normal" ${st.editTimingMode === 'normal' ? 'selected' : ''}>ปกติ (เลื่อนเฉพาะท่าหลัก)</option>
              <option value="ripple" ${st.editTimingMode === 'ripple' ? 'selected' : ''}>ซิงก์คำร้องและท่าเสริมตาม (Ripple)</option>
              <option value="rolling" ${st.editTimingMode === 'rolling' ? 'selected' : ''}>ขยับรอยต่อสองท่า (Rolling)</option>
            </select>
          </label>
          <button type="button" class="xs ${st.snapEnabled ? 'sel-active' : ''}" data-studio="toggle-snap">แม่เหล็ก: ${st.snapEnabled ? 'เปิด' : 'ปิด'}</button>
          <button type="button" class="xs" data-studio="tl-zoom-out">−</button>
          <button type="button" class="xs" data-studio="tl-zoom-in">+</button>
        </div>

        <div class="timeline-scroll">
          <div class="timeline-grid">
            <div class="tl-head"><strong>จังหวะ (บีต)</strong><small class="mono">${esc(st.doc.meter)}</small></div>
            <div class="tl-lane tl-ruler" style="width:${laneWidth}px;" data-studio="ruler-scrub">
              ${ticksHtml}
              <div class="tl-playhead" style="left:${st.playheadBeat * pxPerBeat}px;"></div>
            </div>

            <div class="tl-head">
              <span>ท่อนเพลง</span>
              <button type="button" class="xs ghost" data-studio="add-section" ${ro ? 'disabled' : ''} title="เพิ่มท่อนเพลง">+</button>
            </div>
            <div class="tl-lane" style="width:${laneWidth}px;">
              ${st.doc.sections.map((sec) => `
                <div class="tl-clip section" style="left:${sec.startBeat * pxPerBeat}px;width:${Math.max(28, sec.durationBeats * pxPerBeat - 2)}px;">
                  <span>${esc(sec.label)}</span>
                  <small class="mono">${sec.durationBeats}♩</small>
                </div>
              `).join('')}
              <div class="tl-playhead" style="left:${st.playheadBeat * pxPerBeat}px;"></div>
            </div>

            <div class="tl-head">
              <span>คำร้องตามจังหวะ</span>
              <button type="button" class="xs ghost" data-studio="toggle-lyric-lock" title="ล็อกซิงก์เมื่อเลื่อนเวลา">${st.doc.lyricSyncLocked ? '[ล็อก]' : '[ปลด]'}</button>
            </div>
            <div class="tl-lane" style="width:${laneWidth}px;">
              ${st.doc.lyricBlocks.map((lb) => `
                <div class="tl-clip lyric ${st.selectedSecondary && st.selectedSecondary.id === lb.id ? 'selected' : ''}" style="left:${lb.startBeat * pxPerBeat}px;width:${Math.max(36, lb.durationBeats * pxPerBeat - 2)}px;" data-studio="select-lb" data-id="${lb.id}">
                  <span>${esc(lb.text)}</span>
                  <small class="mono">${lb.durationBeats}♩</small>
                </div>
              `).join('')}
              <div class="tl-playhead" style="left:${st.playheadBeat * pxPerBeat}px;"></div>
            </div>

            <div class="tl-head">
              <strong>ท่าเชียร์หลัก</strong>
              <small class="mono">${compiled.clipRanges.length} คิว</small>
            </div>
            <div class="tl-lane" style="width:${laneWidth}px;min-height:42px;">
              ${compiled.clipRanges.map((r) => {
                const hasErr = compiled.issues.some((i) => i.clipId === r.clip.id && i.severity === 'error');
                const isSel = !st.selectedSecondary && r.clip.id === st.selectedClipId;
                return `
                  <div class="tl-clip main ${isSel ? 'selected' : ''} ${hasErr ? 'has-issue' : ''}" style="left:${r.startBeat * pxPerBeat}px;width:${Math.max(40, r.clip.durationBeats * pxPerBeat - 2)}px;" data-studio="select-cue" data-clip-id="${r.clip.id}">
                    <span>${String(r.index + 1).padStart(2, '0')} ${esc(r.clip.title)}</span>
                    <small class="mono">${r.clip.durationBeats}♩</small>
                    ${!ro ? `<span class="tl-handle" title="คลิกเพื่อเพิ่ม +2 จังหวะตามรูปแบบแก้เวลาที่เลือก" data-studio="quick-extend-clip" data-clip-id="${r.clip.id}"></span>` : ''}
                  </div>
                `;
              }).join('')}
              <div class="tl-playhead" style="left:${st.playheadBeat * pxPerBeat}px;"></div>
            </div>

            ${st.doc.overlayTracks.map((tr) => `
              <div class="tl-head">
                <span>${esc(tr.name)}</span>
                <div class="row-nowrap">
                  <button type="button" class="xs ghost" data-studio="toggle-ov-mute" data-track="${tr.id}" title="เปิด/ปิดการแสดงแทรกนี้">${tr.muted ? 'ปิด' : 'เปิด'}</button>
                  <button type="button" class="xs ghost" data-studio="toggle-ov-lock" data-track="${tr.id}" title="ล็อกซิงก์ตามท่าหลัก">${tr.syncLocked ? '[ล็อก]' : '[ปลด]'}</button>
                </div>
              </div>
              <div class="tl-lane" style="width:${laneWidth}px;opacity:${tr.muted ? '0.45' : '1'};">
                ${tr.clips.map((ov) => `
                  <div class="tl-clip overlay ${st.selectedSecondary && st.selectedSecondary.id === ov.id ? 'selected' : ''}" style="left:${ov.startBeat * pxPerBeat}px;width:${Math.max(36, ov.durationBeats * pxPerBeat - 2)}px;" data-studio="select-ov" data-track="${tr.id}" data-id="${ov.id}">
                    <span>${ov.wave ? '★ ' : ''}${esc(ov.label)}</span>
                    <small class="mono">${ov.durationBeats}♩</small>
                  </div>
                `).join('')}
                <div class="tl-playhead" style="left:${st.playheadBeat * pxPerBeat}px;"></div>
              </div>
            `).join('')}
          </div>
        </div>
      </section>
    `;
  }

  function renderStudioModalsAndDrawers(compiled) {
    const st = P.state;
    let html = '';

    if (st.issueDrawerOpen) {
      html += `
        <div class="modal-backdrop" data-studio="close-issues-backdrop">
          <div class="modal-card wide">
            <div class="row between">
              <div>
                <h2>ตรวจสอบความพร้อมและแก้ไขปัญหา (${compiled.issueGroups.length} กลุ่มสาเหตุ)</h2>
                <small>รวมปัญหาที่สาเหตุเดียวกันเข้าด้วยกัน เพื่อให้แก้ไขได้ทันทีโดยไม่ต้องไล่ทีละที่นั่ง</small>
              </div>
              <button type="button" class="sm" data-studio="toggle-issues">ปิดหน้าต่าง</button>
            </div>
            ${compiled.issueGroups.length === 0 ? `
              <div class="banner ok">
                <strong>✓ ไม่พบปัญหาอุปกรณ์หรือเวลาคลาดเคลื่อนในเพลงนี้</strong>
                <span>พร้อมสำหรับการซ้อมหรือเผยแพร่ให้นักเรียนดู</span>
              </div>
            ` : compiled.issueGroups.map((g, idx) => `
              <div class="panel stack-sm" style="border-color:${g.severity === 'error' ? 'var(--danger)' : 'var(--warn)'};">
                <div class="row between">
                  <strong>${g.code === 'EQUIPMENT_MISMATCH' ? `บางที่นั่งไม่มีอุปกรณ์ "${esc(g.requestedItem)}" ที่มือ${esc(g.hand)}` : esc(g.message)}</strong>
                  <span class="tag ${g.severity === 'error' ? 'danger' : 'warn'}">${g.severity === 'error' ? 'ต้องแก้ก่อนเผยแพร่' : 'คำเตือน'}</span>
                </div>
                ${g.seats.length > 0 ? `
                  <p><small>พบใน <strong>ท่าที่ ${g.clipIndex + 1}</strong> (จังหวะที่ ${g.beat}) · ได้รับผลกระทบ <strong>${g.seats.length} ที่นั่ง</strong> (ตัวอย่าง: ${g.seats.slice(0, 6).map(P.seatLabel).join(', ')}${g.seats.length > 6 ? ' …' : ''})</small></p>
                  <p><small class="muted">อุปกรณ์ที่มีอยู่จริงของ ${P.seatLabel(g.seats[0])}: ${(g.sampleActual || []).map((h) => `มือ${h.hand}ถือ ${h.item}`).join(' · ') || 'ยังไม่ได้แจกอุปกรณ์'}</small></p>
                  <div class="row">
                    <button type="button" class="primary sm" data-studio="fix-select-affected" data-group="${idx}">เลือกทั้ง ${g.seats.length} ที่นั่งเพื่อเปลี่ยนท่าในคิวนี้</button>
                    <button type="button" class="sm" data-studio="fix-assign-prop" data-group="${idx}">แจก "${esc(g.requestedItem)}" มือ${esc(g.hand)} ให้ ${g.seats.length} ที่นั่งนี้</button>
                  </div>
                ` : ''}
                <details><summary style="font-size:12px;color:var(--muted);cursor:pointer;">รายละเอียดสำหรับผู้ดูแลระบบ</summary>
                  <small class="mono">${esc(g.code)} · beat=${g.beat} · affected_seats=${g.seats.length}</small>
                </details>
              </div>
            `).join('')}
          </div>
        </div>
      `;
    }

    if (st.activeModal && st.activeModal.type === 'complex-edit') {
      const p = st.activeModal.payload;
      html += `
        <div class="modal-backdrop">
          <div class="modal-card">
            <h2>ท่าเชียร์นี้เชื่อมกับคำร้องหรือท่าเสริมบนไทม์ไลน์</h2>
            <p>การปรับระยะเวลาของ <strong>${esc(p.clipTitle)}</strong> (${p.delta > 0 ? `+${p.delta}` : p.delta} จังหวะ) จะเปลี่ยนจุดเริ่มของท่าถัดไป คุณต้องการให้จัดการเวลาของคำร้องและท่าเวฟที่อยู่ถัดไปอย่างไร?</p>
            <div class="stack-sm">
              <button type="button" class="primary full" data-studio="confirm-complex-ripple">เลื่อนคำร้องและท่าเสริมตามไปด้วย (แนะนำ)</button>
              <button type="button" class="full" data-studio="confirm-complex-normal">ขยับเฉพาะท่าเชียร์หลัก (ตรึงคำร้อง/ท่าเสริมไว้ที่จังหวะเดิม)</button>
              <button type="button" class="full" data-studio="confirm-complex-open-tl">ยกเลิก และเปิดดูในโหมดไทม์ไลน์</button>
            </div>
          </div>
        </div>
      `;
    }

    if (st.activeModal && st.activeModal.type === 'wave') {
      html += `
        <div class="modal-backdrop">
          <div class="modal-card">
            <h2>★ สร้างท่าเวฟ (แทรกท่าเสริม)</h2>
            <p class="muted">สร้างคลื่นการยกหรือพลิกป้ายไล่ตามลำดับแถวหรือหลัก โดยคืนค่ากลับสู่ท่าเชียร์หลักอัตโนมัติเมื่อจบช่วงเวฟ</p>
            <div class="cols-2">
              <label><small>ทิศทางเวฟ (มุมมองผู้ชม)</small>
                <select id="wave-dir-input">
                  <option value="left_to_right">ซ้าย → ขวา</option>
                  <option value="right_to_left">ขวา → ซ้าย</option>
                  <option value="bottom_to_top">แถวล่าง → แถวบน</option>
                  <option value="top_to_bottom">แถวบน → แถวล่าง</option>
                </select>
              </label>
              <label><small>เป้าหมายที่นั่ง</small>
                <select id="wave-zone-input">
                  <option value="global">ทั้งแสตน (297 ที่นั่ง)</option>
                  ${st.zones.map((z) => `<option value="zone:${z.id}">โซน: ${esc(z.name)}</option>`).join('')}
                </select>
              </label>
            </div>
            <div class="cols-2">
              <label><small>เริ่มที่จังหวะ</small>
                <input id="wave-start-input" type="number" min="0" class="mono" value="${st.playheadBeat}" />
              </label>
              <label><small>ความยาวเวฟรวม (จังหวะ)</small>
                <input id="wave-dur-input" type="number" min="2" class="mono" value="8" />
              </label>
            </div>
            <div class="row between">
              <button type="button" data-studio="close-modal">ยกเลิก</button>
              <button type="button" class="primary" data-studio="create-wave-confirm">สร้างท่าเวฟลงไทม์ไลน์</button>
            </div>
          </div>
        </div>
      `;
    }

    if (st.activeModal && st.activeModal.type === 'publish') {
      const errCount = compiled.issues.filter((i) => i.severity === 'error').length;
      html += `
        <div class="modal-backdrop">
          <div class="modal-card">
            <h2>ตรวจสอบและเผยแพร่เพลง "${esc(st.doc.title)}"</h2>
            <p class="muted">เมื่อเผยแพร่แล้ว หน้าจอมือถือนักเรียน ใบพิมพ์ฉบับจริง และหน้าควบคุมการแสดงสดจะใช้ข้อมูลชุดนี้</p>
            <div class="panel-subtle stack-sm">
              <div class="row between"><span>จำนวนท่าเชียร์หลัก</span><strong class="mono">${compiled.clipRanges.length} ท่า (${compiled.totalBeats} จังหวะ)</strong></div>
              <div class="row between"><span>แทรกท่าเสริม / คำร้องตามจังหวะ</span><strong class="mono">${st.doc.overlayTracks.length} แทรก / ${st.doc.lyricBlocks.length} ช่วง</strong></div>
              <div class="row between"><span>ผลการตรวจสอบอุปกรณ์</span><strong class="${errCount > 0 ? 'danger-text' : 'ok-text'}">${errCount > 0 ? `พบข้อผิดพลาด ${errCount} รายการ (ยังเผยแพร่ไม่ได้)` : '✓ ผ่านครบทุกที่นั่ง'}</strong></div>
            </div>
            <div class="row between">
              <button type="button" data-studio="close-modal">ปิด</button>
              ${errCount > 0
                ? `<button type="button" class="primary" data-studio="open-issues-from-publish">ไปดูและแก้ไขปัญหา (${errCount})</button>`
                : `<button type="button" class="primary" data-studio="confirm-publish">ยืนยันการเผยแพร่เพลงนี้</button>`}
            </div>
          </div>
        </div>
      `;
    }

    if (st.activeModal && st.activeModal.type === 'song-settings') {
      html += `
        <div class="modal-backdrop">
          <div class="modal-card">
            <h2>ตั้งค่าเพลงและเนื้อร้อง</h2>
            <div class="cols-2">
              <label><small>ชื่อเพลง</small>
                <input id="ss-title" type="text" value="${esc(st.doc.title)}" />
              </label>
              <label><small>รหัสลำดับโชว์</small>
                <input id="ss-code" type="text" class="mono" value="${esc(st.doc.showCode)}" />
              </label>
            </div>
            <div class="cols-3">
              <label><small>ความเร็ว (BPM)</small>
                <input id="ss-bpm" type="number" min="40" max="240" class="mono" value="${st.doc.bpm}" />
              </label>
              <label><small>จังหวะห้องเพลง</small>
                <select id="ss-meter">
                  ${['4/4', '3/4', '2/4', '6/8'].map((m) => `<option value="${m}" ${st.doc.meter === m ? 'selected' : ''}>${m}</option>`).join('')}
                </select>
              </label>
              <label><small>จังหวะนับเข้าก่อนเริ่ม</small>
                <input id="ss-countin" type="number" min="0" max="64" class="mono" value="${st.doc.countInBeats}" />
              </label>
            </div>
            <label><small>เนื้อร้องของเพลง (บรรทัดละ 1 วรรค — ใช้ร่วมกันทั้งโหมดทั่วไปและไทม์ไลน์)</small>
              <textarea id="ss-lyrics">${esc(st.doc.lyrics.join('\n'))}</textarea>
            </label>
            <div class="row between">
              <button type="button" data-studio="close-modal">ยกเลิก</button>
              <button type="button" class="primary" data-studio="save-song-settings">บันทึกตั้งค่าเพลง</button>
            </div>
          </div>
        </div>
      `;
    }

    return html;
  }

  function renderStudioSurface() {
    const compiled = P.getCompiled();
    const themeCls = resolveStudioThemeClass();
    return `
      <div class="studio-shell${themeCls}">
        ${renderStudioTopbar(compiled)}
        ${P.state.studioMode === 'default' ? renderDefaultMode(compiled) : renderAdvancedMode(compiled)}
        ${renderStudioModalsAndDrawers(compiled)}
      </div>
    `;
  }

  function applyDraftMoveToSeats(seatKeys) {
    const st = P.state;
    if (P.isReadOnly() || seatKeys.length === 0) return;
    const clip = st.doc.mainClips.find((c) => c.id === st.selectedClipId);
    if (!clip) return;
    P.pushUndo(`สั่งท่า ${seatKeys.length} ที่นั่ง`);
    for (const sk of seatKeys) {
      if (st.draftAction === 'ลดป้ายลง') {
        clip.moves[sk] = [{ hand: st.draftHand, action: 'ลดป้ายลง', item: '', state: '', visible: false, retrigger: st.draftRetrigger }];
      } else {
        clip.moves[sk] = [
          {
            hand: st.draftHand,
            action: st.draftAction,
            item: st.draftItem,
            state: st.draftState,
            visible: true,
            retrigger: st.draftRetrigger,
          },
        ];
      }
    }
    P.showToast(`ใช้ท่า "${st.draftAction}" กับ ${seatKeys.length} ที่นั่งแล้ว`);
  }

  function requestClipDurationChange(clipId, nextDuration) {
    const st = P.state;
    const compiled = P.getCompiled();
    const range = compiled.clipRanges.find((r) => r.clip.id === clipId);
    if (!range) return;
    const clamped = Math.max(1, Math.min(512, nextDuration));
    const delta = clamped - range.clip.durationBeats;
    if (delta === 0) return;

    if (st.studioMode === 'default' && P.hasComplexTimingAffecting(range.endBeat)) {
      st.activeModal = {
        type: 'complex-edit',
        payload: { clipId, clipTitle: range.clip.title, pivotBeat: range.endBeat, nextDuration: clamped, delta },
      };
      P.notify();
      return;
    }

    P.pushUndo(`ปรับระยะเวลา ${range.clip.title}`);
    if (st.studioMode === 'advanced' && st.editTimingMode === 'rolling' && range.index + 1 < st.doc.mainClips.length) {
      const right = st.doc.mainClips[range.index + 1];
      const safeDelta = Math.min(delta, right.durationBeats - 1);
      range.clip.durationBeats += safeDelta;
      right.durationBeats -= safeDelta;
    } else {
      range.clip.durationBeats = clamped;
      if (st.studioMode === 'advanced' && st.editTimingMode === 'ripple') {
        P.applyRippleShift(st.doc, range.endBeat, delta);
      }
    }
    P.notify();
  }

  function handleStudioClick(ev) {
    const st = P.state;
    const seatBtn = ev.target.closest('[data-seat]');
    if (seatBtn && st.productSurface === 'stand-studio') {
      const sk = seatBtn.dataset.seat;
      if (st.canvasTool === 'paint' && !P.isReadOnly()) {
        if (st.colorLayer === 'target') {
          const clip = st.doc.mainClips.find((c) => c.id === st.selectedClipId);
          if (clip) {
            P.pushUndo('ระบายสีที่ต้องการ');
            clip.targets[sk] = st.draftTargetHex;
            P.notify();
          }
        } else {
          applyDraftMoveToSeats([sk]);
        }
      } else {
        const set = new Set(st.selectedSeats);
        if (set.has(sk)) set.delete(sk);
        else set.add(sk);
        st.selectedSeats = [...set];
        P.notify();
      }
      return true;
    }

    const rowBtn = ev.target.closest('[data-action="select-row"]');
    if (rowBtn && st.productSurface === 'stand-studio') {
      const r = Number(rowBtn.dataset.row);
      const rowSeats = [];
      for (let c = 0; c < P.COLS; c++) {
        const k = `${r},${c}`;
        if (!st.blockedSeats.includes(k)) rowSeats.push(k);
      }
      st.selectedSeats = rowSeats;
      P.notify();
      return true;
    }

    const colBtn = ev.target.closest('[data-action="select-col"]');
    if (colBtn && st.productSurface === 'stand-studio') {
      const c = Number(colBtn.dataset.col);
      const colSeats = [];
      for (let r = 0; r < P.ROWS; r++) {
        const k = `${r},${c}`;
        if (!st.blockedSeats.includes(k)) colSeats.push(k);
      }
      st.selectedSeats = colSeats;
      P.notify();
      return true;
    }

    const actEl = ev.target.closest('[data-studio]');
    if (!actEl) return false;
    const act = actEl.dataset.studio;
    const compiled = P.getCompiled();

    switch (act) {
      case 'back-songs':
        P.stopPlayback();
        st.productSurface = 'stand-mgmt';
        st.standPage = 'songs';
        P.notify();
        return true;
      case 'mode-default':
        st.studioMode = 'default';
        st.selectedSecondary = null;
        P.notify();
        return true;
      case 'mode-advanced':
        st.studioMode = 'advanced';
        P.notify();
        return true;
      case 'toggle-studio-theme': {
        const currentlyDark = resolveStudioThemeClass().includes('theme-dark');
        st.themePolicy = 'contextual';
        st.studioThemeOverride = currentlyDark ? 'light' : 'dark';
        P.notify();
        return true;
      }
      case 'undo':
        P.undo();
        return true;
      case 'redo':
        P.redo();
        return true;
      case 'save-draft':
        st.savedState = 'saved';
        P.showToast('บันทึกฉบับร่างเรียบร้อยแล้ว');
        return true;
      case 'open-publish':
        st.activeModal = { type: 'publish' };
        P.notify();
        return true;
      case 'confirm-publish':
        st.activeModal = null;
        st.savedState = 'published';
        P.showToast('เผยแพร่เพลงสำเร็จแล้ว นักเรียนและใบพิมพ์จะเห็นข้อมูลล่าสุด');
        return true;
      case 'open-issues-from-publish':
        st.activeModal = null;
        st.issueDrawerOpen = true;
        P.notify();
        return true;
      case 'open-song-settings':
        st.activeModal = { type: 'song-settings' };
        P.notify();
        return true;
      case 'save-song-settings': {
        P.pushUndo('แก้ไขตั้งค่าเพลง');
        st.doc.title = document.getElementById('ss-title').value.trim() || st.doc.title;
        st.doc.showCode = document.getElementById('ss-code').value.trim() || 'S01';
        st.doc.bpm = Math.max(40, Math.min(240, Number(document.getElementById('ss-bpm').value) || 120));
        st.doc.meter = document.getElementById('ss-meter').value;
        st.doc.countInBeats = Math.max(0, Math.min(64, Number(document.getElementById('ss-countin').value) || 0));
        st.doc.lyrics = document
          .getElementById('ss-lyrics')
          .value.split(/\r?\n/)
          .map((s) => s.trim())
          .filter(Boolean);
        st.activeModal = null;
        P.showToast('บันทึกตั้งค่าเพลงและเนื้อร้องแล้ว');
        return true;
      }
      case 'close-modal':
        st.activeModal = null;
        P.notify();
        return true;
      case 'close-issues-backdrop':
        if (ev.target !== actEl) return false;
        st.issueDrawerOpen = false;
        P.notify();
        return true;
      case 'toggle-issues':
        st.issueDrawerOpen = !st.issueDrawerOpen;
        P.notify();
        return true;
      case 'fix-select-affected': {
        const g = compiled.issueGroups[Number(actEl.dataset.group)];
        if (g) {
          st.selectedClipId = g.clipId;
          st.playheadBeat = g.beat;
          st.selectedSeats = g.seats.slice();
          st.issueDrawerOpen = false;
          P.showToast(`เลือก ${g.seats.length} ที่นั่งที่มีปัญหาแล้ว เลือกอุปกรณ์ที่ถูกต้องแล้วกดใช้ท่าได้เลย`);
        }
        return true;
      }
      case 'fix-assign-prop': {
        const g = compiled.issueGroups[Number(actEl.dataset.group)];
        if (g && !P.isReadOnly()) {
          for (const sk of g.seats) {
            const list = (st.equipment.seats[sk] = st.equipment.seats[sk] || []);
            const filtered = list.filter((h) => h.hand !== g.hand);
            filtered.push({ hand: g.hand, item: g.requestedItem });
            st.equipment.seats[sk] = filtered;
          }
          st.issueDrawerOpen = false;
          P.showToast(`แจก "${g.requestedItem}" มือ${g.hand} ให้ครบ ${g.seats.length} ที่นั่งแล้ว`);
        }
        return true;
      }
      case 'select-cue': {
        const cid = actEl.dataset.clipId;
        st.selectedClipId = cid;
        st.selectedSecondary = null;
        const r = compiled.clipRanges.find((x) => x.clip.id === cid);
        if (r) st.playheadBeat = r.startBeat;
        P.notify();
        return true;
      }
      case 'add-cue': {
        if (P.isReadOnly()) return true;
        P.pushUndo('เพิ่มท่าเชียร์ใหม่');
        const newId = `cue-${Date.now()}`;
        const n = st.doc.mainClips.length + 1;
        st.doc.mainClips.push({
          id: newId,
          title: `ท่าเชียร์ที่ ${n}`,
          signalKind: 'นับ',
          signal: `นับจังหวะท่าที่ ${n}`,
          line: null,
          durationBeats: 8,
          movementConfirmed: true,
          moves: {},
          targets: {},
        });
        st.selectedClipId = newId;
        const nextComp = P.getCompiled();
        const nr = nextComp.clipRanges.find((x) => x.clip.id === newId);
        if (nr) st.playheadBeat = nr.startBeat;
        P.showToast(`เพิ่ม "ท่าเชียร์ที่ ${n}" (8 จังหวะ) แล้ว`);
        return true;
      }
      case 'dup-cue': {
        if (P.isReadOnly()) return true;
        const idx = st.doc.mainClips.findIndex((c) => c.id === st.selectedClipId);
        if (idx < 0) return true;
        P.pushUndo('ทำซ้ำท่าเชียร์');
        const copy = P.clone(st.doc.mainClips[idx]);
        copy.id = `cue-${Date.now()}`;
        copy.title = `${copy.title} (สำเนา)`;
        st.doc.mainClips.splice(idx + 1, 0, copy);
        st.selectedClipId = copy.id;
        P.showToast('ทำซ้ำท่าเชียร์เรียบร้อยแล้ว');
        return true;
      }
      case 'del-cue': {
        if (P.isReadOnly() || st.doc.mainClips.length <= 1) return true;
        P.pushUndo('ลบท่าเชียร์');
        st.doc.mainClips = st.doc.mainClips.filter((c) => c.id !== st.selectedClipId);
        st.selectedClipId = st.doc.mainClips[0].id;
        st.playheadBeat = 0;
        P.showToast('ลบท่าเชียร์แล้ว (กด ↶ เพื่อย้อนกลับได้)');
        return true;
      }
      case 'move-cue-up':
      case 'move-cue-down': {
        const idx = st.doc.mainClips.findIndex((c) => c.id === st.selectedClipId);
        const swapIdx = act === 'move-cue-up' ? idx - 1 : idx + 1;
        if (idx < 0 || swapIdx < 0 || swapIdx >= st.doc.mainClips.length) return true;
        P.pushUndo('สลับลำดับท่าเชียร์');
        const tmp = st.doc.mainClips[idx];
        st.doc.mainClips[idx] = st.doc.mainClips[swapIdx];
        st.doc.mainClips[swapIdx] = tmp;
        P.notify();
        return true;
      }
      case 'persp-audience':
        st.reversePerspective = false;
        P.notify();
        return true;
      case 'persp-student':
        st.reversePerspective = true;
        P.notify();
        return true;
      case 'toggle-persp':
        st.reversePerspective = !st.reversePerspective;
        P.notify();
        return true;
      case 'layer-resolved':
        st.colorLayer = 'resolved';
        P.notify();
        return true;
      case 'layer-target':
        st.colorLayer = 'target';
        P.notify();
        return true;
      case 'zoom-100':
        st.standZoom = 100;
        P.notify();
        return true;
      case 'zoom-150':
        st.standZoom = 150;
        P.notify();
        return true;
      case 'zoom-200':
        st.standZoom = 200;
        P.notify();
        return true;
      case 'tool-select':
        st.canvasTool = 'select';
        P.notify();
        return true;
      case 'tool-paint':
        st.canvasTool = 'paint';
        P.notify();
        return true;
      case 'select-all': {
        const all = [];
        for (let r = 0; r < P.ROWS; r++) {
          for (let c = 0; c < P.COLS; c++) {
            const k = `${r},${c}`;
            if (!st.blockedSeats.includes(k)) all.push(k);
          }
        }
        st.selectedSeats = all;
        P.notify();
        return true;
      }
      case 'clear-seats':
        st.selectedSeats = [];
        P.notify();
        return true;
      case 'pick-swatch':
        st.draftItem = actEl.dataset.item;
        st.draftState = actEl.dataset.state;
        if (st.draftAction === 'ลดป้ายลง') st.draftAction = 'ยกป้ายขึ้น';
        P.notify();
        return true;
      case 'pick-lower':
        st.draftAction = 'ลดป้ายลง';
        P.notify();
        return true;
      case 'set-hand':
        st.draftHand = actEl.dataset.hand;
        P.notify();
        return true;
      case 'filter-compatible-seats': {
        const compat = checkCompatibility(st.selectedSeats, st.draftHand, st.draftItem, st.draftState);
        st.selectedSeats = compat.okSeats;
        P.notify();
        return true;
      }
      case 'apply-move-btn':
        applyDraftMoveToSeats(st.selectedSeats);
        return true;
      case 'paint-target-selected': {
        const clip = st.doc.mainClips.find((c) => c.id === st.selectedClipId);
        if (clip && st.selectedSeats.length > 0) {
          P.pushUndo('ระบายสีที่ต้องการ');
          for (const sk of st.selectedSeats) clip.targets[sk] = st.draftTargetHex;
          P.showToast(`ระบายสีที่ต้องการให้ ${st.selectedSeats.length} ที่นั่งแล้ว`);
        }
        return true;
      }
      case 'match-targets': {
        const clip = st.doc.mainClips.find((c) => c.id === st.selectedClipId);
        if (!clip) return true;
        P.pushUndo('จับคู่สีกับอุปกรณ์จริง');
        let matched = 0;
        for (const [sk, hex] of Object.entries(clip.targets || {})) {
          const holdings = st.equipment.seats[sk] || [];
          for (const h of holdings) {
            const def = st.equipment.items[h.item];
            if (!def) continue;
            const foundFace = Object.entries(def.states).find(([, cHex]) => cHex.toUpperCase() === hex.toUpperCase());
            if (foundFace) {
              clip.moves[sk] = [{ hand: h.hand, action: 'ยกป้ายขึ้น', item: h.item, state: foundFace[0], visible: true, retrigger: false }];
              matched++;
              break;
            }
          }
        }
        st.colorLayer = 'resolved';
        P.showToast(`จับคู่สีกับอุปกรณ์สำเร็จ ${matched} ที่นั่ง และสลับกลับไปดูภาพที่แสดงได้จริงแล้ว`);
        return true;
      }
      case 'dur-dec':
      case 'dur-inc': {
        const clip = st.doc.mainClips.find((c) => c.id === st.selectedClipId);
        if (clip) requestClipDurationChange(clip.id, clip.durationBeats + (act === 'dur-inc' ? 2 : -2));
        return true;
      }
      case 'confirm-complex-ripple': {
        const p = st.activeModal.payload;
        P.pushUndo(`ปรับเวลาพร้อมซิงก์แทรก (${p.clipTitle})`);
        const clip = st.doc.mainClips.find((c) => c.id === p.clipId);
        if (clip) clip.durationBeats = p.nextDuration;
        P.applyRippleShift(st.doc, p.pivotBeat, p.delta);
        st.activeModal = null;
        P.showToast('ปรับระยะเวลาและเลื่อนคำร้อง/ท่าเสริมตามให้เรียบร้อยแล้ว');
        return true;
      }
      case 'confirm-complex-normal': {
        const p = st.activeModal.payload;
        P.pushUndo(`ปรับเวลาเฉพาะท่าหลัก (${p.clipTitle})`);
        const clip = st.doc.mainClips.find((c) => c.id === p.clipId);
        if (clip) clip.durationBeats = p.nextDuration;
        st.activeModal = null;
        P.showToast('ปรับเฉพาะท่าเชียร์หลักแล้ว (คำร้อง/ท่าเสริมคงอยู่ที่จังหวะเดิม)');
        return true;
      }
      case 'confirm-complex-open-tl':
        st.activeModal = null;
        st.studioMode = 'advanced';
        P.notify();
        return true;
      case 'toggle-more-details':
        st.showMoreDetails = !st.showMoreDetails;
        P.notify();
        return true;
      case 'apply-pattern': {
        const patId = actEl.dataset.pat;
        const clip = st.doc.mainClips.find((c) => c.id === st.selectedClipId);
        if (!clip || P.isReadOnly()) return true;
        P.pushUndo('วางท่าที่บันทึกไว้');
        for (let r = 0; r < P.ROWS; r++) {
          for (let c = 0; c < P.COLS; c++) {
            const k = `${r},${c}`;
            if (patId === 'pat-1' && P.isHeartSeat(r, c)) {
              clip.moves[k] = [{ hand: 'ซ้าย', action: 'ยกป้ายขึ้น', item: 'แพลกขาว-แดง', state: 'ด้านสีแดง', visible: true, retrigger: false }];
            } else if (patId === 'pat-2' && (r === 0 || r === P.ROWS - 1 || c === 0 || c === P.COLS - 1)) {
              clip.moves[k] = [{ hand: 'ซ้าย', action: 'ยกป้ายขึ้น', item: 'แพลกขาว-แดง', state: 'ด้านสีขาว', visible: true, retrigger: false }];
            }
          }
        }
        P.showToast('วางท่าที่บันทึกไว้ลงในคิวปัจจุบันแล้ว');
        return true;
      }
      case 'save-as-pattern': {
        const clip = st.doc.mainClips.find((c) => c.id === st.selectedClipId);
        if (!clip) return true;
        st.savedPatterns.push({
          id: `pat-${Date.now()}`,
          name: `ท่าจาก "${clip.title}"`,
          category: 'บันทึกเอง',
          seatCount: Object.keys(clip.moves).length || 297,
          color: '#A92132',
        });
        P.showToast(`บันทึก "${clip.title}" ไว้ใช้ซ้ำเรียบร้อยแล้ว`);
        return true;
      }
      case 'play-toggle':
        P.togglePlayback();
        return true;
      case 'prev-cue':
      case 'next-cue': {
        const curIdx = compiled.clipRanges.findIndex((r) => r.clip.id === st.selectedClipId);
        const nextIdx = Math.max(0, Math.min(compiled.clipRanges.length - 1, curIdx + (act === 'next-cue' ? 1 : -1)));
        const target = compiled.clipRanges[nextIdx];
        if (target) {
          st.selectedClipId = target.clip.id;
          st.playheadBeat = target.startBeat;
          P.notify();
        }
        return true;
      }
      case 'toggle-metronome':
        st.metronomeOn = !st.metronomeOn;
        P.notify();
        return true;
      case 'toggle-left':
        st.leftPanelOpen = !st.leftPanelOpen;
        P.notify();
        return true;
      case 'toggle-right':
        st.rightPanelOpen = !st.rightPanelOpen;
        P.notify();
        return true;
      case 'asset-tab':
        st.assetTab = actEl.dataset.tab;
        P.notify();
        return true;
      case 'pick-zone-btn': {
        const z = st.zones.find((x) => x.id === Number(actEl.dataset.zone));
        if (z) {
          st.selectedSeats = z.seats.slice();
          P.showToast(`เลือกโซน "${z.name}" (${z.seats.length} ที่นั่ง)`);
        }
        return true;
      }
      case 'bind-lyric-signal': {
        const lineNo = Number(actEl.dataset.line);
        const clip = st.doc.mainClips.find((c) => c.id === st.selectedClipId);
        if (clip && st.doc.lyrics[lineNo - 1]) {
          P.pushUndo('เชื่อมคำร้องเป็นสัญญาณคิว');
          clip.signalKind = 'คำร้อง';
          clip.line = lineNo;
          clip.signal = st.doc.lyrics[lineNo - 1];
          P.showToast('ตั้งคำร้องเป็นสัญญาณเริ่มคิวแล้ว (ไม่กระทบเวลาไทม์ไลน์)');
        }
        return true;
      }
      case 'place-lyric-at-playhead': {
        const lineNo = Number(actEl.dataset.line);
        const txt = st.doc.lyrics[lineNo - 1];
        if (txt) {
          P.pushUndo('วางคำร้องบนไทม์ไลน์');
          st.doc.lyricBlocks.push({
            id: `lyr-${Date.now()}`,
            lineNo,
            text: txt,
            startBeat: st.playheadBeat,
            durationBeats: 6,
          });
          P.showToast(`วางบล็อกคำร้องที่จังหวะ ${st.playheadBeat} แล้ว`);
        }
        return true;
      }
      case 'ruler-scrub': {
        const rect = actEl.getBoundingClientRect();
        const x = Math.max(0, ev.clientX - rect.left);
        const rawBeat = Math.floor(x / st.timelineZoom);
        st.playheadBeat = Math.max(0, Math.min(compiled.totalBeats, rawBeat));
        const r = compiled.clipRanges.find((item) => st.playheadBeat >= item.startBeat && st.playheadBeat < item.endBeat);
        if (r) st.selectedClipId = r.clip.id;
        P.notify();
        return true;
      }
      case 'split-at-playhead': {
        const r = compiled.clipRanges.find((item) => item.clip.id === st.selectedClipId);
        if (!r) return true;
        const splitBeat =
          st.playheadBeat > r.startBeat && st.playheadBeat < r.endBeat
            ? st.playheadBeat
            : r.startBeat + Math.floor(r.clip.durationBeats / 2);
        if (r.clip.durationBeats < 2 || splitBeat <= r.startBeat || splitBeat >= r.endBeat) {
          P.showToast('ต้องแบ่งคิวที่มีความยาวอย่างน้อย 2 จังหวะ');
          return true;
        }
        P.pushUndo('แบ่งครึ่งคิว');
        const k = splitBeat - r.startBeat;
        const origDur = r.clip.durationBeats;
        r.clip.durationBeats = k;
        const second = {
          id: `cue-${Date.now()}`,
          title: `${r.clip.title} (ช่วงต่อ)`,
          signalKind: r.clip.signalKind,
          signal: r.clip.signal,
          line: r.clip.line,
          durationBeats: origDur - k,
          movementConfirmed: r.clip.movementConfirmed,
          moves: {}, // Critical invariant: holds previous state without retriggering edge move!
          targets: P.clone(r.clip.targets),
        };
        st.doc.mainClips.splice(r.index + 1, 0, second);
        st.selectedClipId = second.id;
        st.playheadBeat = splitBeat;
        P.showToast(`แบ่งคิวที่จังหวะ ${splitBeat} แล้ว (ครึ่งหลังค้างท่าต่อเนื่องโดยไม่สั่งยกซ้ำ)`);
        return true;
      }
      case 'quick-extend-clip':
        ev.stopPropagation();
        requestClipDurationChange(actEl.dataset.clipId, (st.doc.mainClips.find((c) => c.id === actEl.dataset.clipId)?.durationBeats || 4) + 2);
        return true;
      case 'open-wave-modal':
        st.activeModal = { type: 'wave' };
        P.notify();
        return true;
      case 'create-wave-confirm': {
        const dir = document.getElementById('wave-dir-input').value;
        const zVal = document.getElementById('wave-zone-input').value;
        const startB = Math.max(0, Number(document.getElementById('wave-start-input').value) || 0);
        const durB = Math.max(2, Number(document.getElementById('wave-dur-input').value) || 8);
        P.pushUndo('สร้างท่าเวฟ');
        if (st.doc.overlayTracks.length === 0) {
          st.doc.overlayTracks.push({ id: 'ov-track-1', name: 'แทรกท่าเสริม 1', muted: false, syncLocked: true, clips: [] });
        }
        const newOv = {
          id: `ov-${Date.now()}`,
          label: `เวฟ (${dir.replace(/_/g, '→')})`,
          startBeat: startB,
          durationBeats: durB,
          targetType: zVal.startsWith('zone:') ? 'zone' : 'global',
          zoneId: zVal.startsWith('zone:') ? Number(zVal.split(':')[1]) : null,
          seats: [],
          move: { hand: 'ซ้าย', action: 'ชูเวฟ', item: 'แพลกขาว-แดง', state: 'ด้านสีขาว', visible: true, retrigger: false },
          wave: { direction: dir, stepBeats: 1, holdMode: 'fixed_beats', holdBeats: 2 },
        };
        st.doc.overlayTracks[0].clips.push(newOv);
        st.activeModal = null;
        st.selectedSecondary = { kind: 'overlay', trackId: st.doc.overlayTracks[0].id, id: newOv.id };
        P.showToast('สร้างท่าเวฟลงบนแทรกท่าเสริมแล้ว');
        return true;
      }
      case 'add-overlay-track':
        P.pushUndo('เพิ่มแทรกท่าเสริม');
        st.doc.overlayTracks.push({
          id: `ov-tr-${Date.now()}`,
          name: `แทรกท่าเสริม ${st.doc.overlayTracks.length + 1}`,
          muted: false,
          syncLocked: true,
          clips: [],
        });
        P.notify();
        return true;
      case 'add-section':
        P.pushUndo('เพิ่มท่อนเพลง');
        st.doc.sections.push({
          id: `sec-${Date.now()}`,
          label: `ท่อน ${st.doc.sections.length + 1}`,
          startBeat: st.playheadBeat,
          durationBeats: 8,
          colorKey: 'purple',
        });
        P.notify();
        return true;
      case 'select-ov':
        st.selectedSecondary = { kind: 'overlay', trackId: actEl.dataset.track, id: actEl.dataset.id };
        P.notify();
        return true;
      case 'select-lb':
        st.selectedSecondary = { kind: 'lyric', id: actEl.dataset.id };
        P.notify();
        return true;
      case 'clear-secondary':
        st.selectedSecondary = null;
        P.notify();
        return true;
      case 'bake-wave': {
        const sec = st.selectedSecondary;
        const tr = st.doc.overlayTracks.find((t) => t.id === sec.trackId);
        const ov = tr ? tr.clips.find((c) => c.id === sec.id) : null;
        if (ov && ov.wave) {
          P.pushUndo('แตกเวฟเป็นคลิปแยก');
          ov.wave = null;
          ov.label = `${ov.label} (แตกคลิปแล้ว)`;
          P.showToast('แตกเวฟออกเป็นคลิปย่อยเรียบร้อยแล้ว');
        }
        return true;
      }
      case 'delete-ov-clip': {
        const sec = st.selectedSecondary;
        const tr = st.doc.overlayTracks.find((t) => t.id === sec.trackId);
        if (tr) {
          P.pushUndo('ลบคลิปท่าเสริม');
          tr.clips = tr.clips.filter((c) => c.id !== sec.id);
          st.selectedSecondary = null;
          P.notify();
        }
        return true;
      }
      case 'delete-lb':
        P.pushUndo('ลบบล็อกคำร้อง');
        st.doc.lyricBlocks = st.doc.lyricBlocks.filter((b) => b.id !== st.selectedSecondary.id);
        st.selectedSecondary = null;
        P.notify();
        return true;
      case 'toggle-ov-mute': {
        const tr = st.doc.overlayTracks.find((t) => t.id === actEl.dataset.track);
        if (tr) { tr.muted = !tr.muted; P.notify(); }
        return true;
      }
      case 'toggle-ov-lock': {
        const tr = st.doc.overlayTracks.find((t) => t.id === actEl.dataset.track);
        if (tr) { tr.syncLocked = !tr.syncLocked; P.notify(); }
        return true;
      }
      case 'toggle-lyric-lock':
        st.doc.lyricSyncLocked = !st.doc.lyricSyncLocked;
        P.notify();
        return true;
      case 'toggle-snap':
        st.snapEnabled = !st.snapEnabled;
        P.notify();
        return true;
      case 'tl-zoom-in':
        st.timelineZoom = Math.min(52, st.timelineZoom + 6);
        P.notify();
        return true;
      case 'tl-zoom-out':
        st.timelineZoom = Math.max(16, st.timelineZoom - 6);
        P.notify();
        return true;
      case 'toggle-tl-height':
        st.timelineHeight = st.timelineHeight > 260 ? 225 : 310;
        P.notify();
        return true;
    }
    return false;
  }

  function handleStudioChange(ev) {
    const st = P.state;
    const el = ev.target;
    const act = el.dataset ? el.dataset.studio : '';
    if (!act) return false;
    const clip = st.doc.mainClips.find((c) => c.id === st.selectedClipId);

    switch (act) {
      case 'select-zone': {
        const z = st.zones.find((x) => x.id === Number(el.value));
        if (z) st.selectedSeats = z.seats.slice();
        el.value = '';
        P.notify();
        return true;
      }
      case 'toggle-codes':
        st.showSeatCodes = el.checked;
        P.notify();
        return true;
      case 'clip-title':
        if (clip) { P.pushUndo('เปลี่ยนชื่อท่าเชียร์'); clip.title = el.value; P.notify(); }
        return true;
      case 'clip-kind':
        if (clip) { P.pushUndo('เปลี่ยนประเภทสัญญาณ'); clip.signalKind = el.value; P.notify(); }
        return true;
      case 'clip-lyric-line':
        if (clip) {
          const ln = Number(el.value) || null;
          P.pushUndo('เลือกคำร้องเป็นสัญญาณ');
          clip.line = ln;
          if (ln && st.doc.lyrics[ln - 1]) clip.signal = st.doc.lyrics[ln - 1];
          P.notify();
        }
        return true;
      case 'clip-signal':
        if (clip) { P.pushUndo('แก้ข้อความสัญญาณ'); clip.signal = el.value; P.notify(); }
        return true;
      case 'adv-clip-dur':
        if (clip) requestClipDurationChange(clip.id, Number(el.value) || 4);
        return true;
      case 'set-action':
        st.draftAction = el.value;
        P.notify();
        return true;
      case 'set-item-state': {
        const [iName, fName] = el.value.split('||');
        st.draftItem = iName;
        st.draftState = fName;
        P.notify();
        return true;
      }
      case 'target-hex-input':
        st.draftTargetHex = el.value;
        P.notify();
        return true;
      case 'toggle-retrigger':
        st.draftRetrigger = el.checked;
        P.notify();
        return true;
      case 'toggle-confirmed':
        if (clip) { clip.movementConfirmed = el.checked; P.notify(); }
        return true;
      case 'timing-mode-select':
        st.editTimingMode = el.value;
        P.notify();
        return true;
      case 'ov-label':
      case 'ov-start':
      case 'ov-dur': {
        const sec = st.selectedSecondary;
        const tr = st.doc.overlayTracks.find((t) => t.id === sec?.trackId);
        const ov = tr ? tr.clips.find((c) => c.id === sec.id) : null;
        if (ov) {
          P.pushUndo('แก้คลิปท่าเสริม');
          if (act === 'ov-label') ov.label = el.value;
          if (act === 'ov-start') ov.startBeat = Math.max(0, Number(el.value) || 0);
          if (act === 'ov-dur') ov.durationBeats = Math.max(1, Number(el.value) || 1);
          P.notify();
        }
        return true;
      }
      case 'lb-text':
      case 'lb-start':
      case 'lb-dur': {
        const lb = st.doc.lyricBlocks.find((b) => b.id === st.selectedSecondary?.id);
        if (lb) {
          P.pushUndo('แก้บล็อกคำร้อง');
          if (act === 'lb-text') lb.text = el.value;
          if (act === 'lb-start') lb.startBeat = Math.max(0, Number(el.value) || 0);
          if (act === 'lb-dur') lb.durationBeats = Math.max(1, Number(el.value) || 1);
          P.notify();
        }
        return true;
      }
    }
    return false;
  }

  P.renderStudioSurface = renderStudioSurface;
  P.handleStudioClick = handleStudioClick;
  P.handleStudioChange = handleStudioChange;
})();
