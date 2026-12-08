/* ==========================================================================
   PIRIvoice Clean Workspace — Shared State & Deterministic Choreography Engine
   NOTE: Prototype simulation of TimelineSourceDoc v1 + Two-Register Hand Reducer
         + Pixel Stand 5×5 Plate State for UX/UI Gate A evaluation.
   ========================================================================== */
(function () {
  'use strict';

  const ROWS = 9;
  const COLS = 33;

  function colAlpha(c) {
    let n = c + 1;
    let out = '';
    while (n > 0) {
      const rem = (n - 1) % 26;
      out = String.fromCharCode(65 + rem) + out;
      n = Math.floor((n - 1) / 26);
    }
    return out;
  }

  function seatLabel(key) {
    const parts = key.split(',').map(Number);
    return colAlpha(parts[1]) + String(parts[0] + 1);
  }

  function isHeartSeat(r, c) {
    const y = ROWS - 1 - r; // 0 at top row (row 9), 8 at bottom row (row 1)
    const dx = Math.abs(c - 16);
    return (
      (y === 1 && dx >= 4 && dx <= 8) ||
      (y === 2 && dx >= 1 && dx <= 10) ||
      (y >= 3 && y <= 7 && dx <= 10 - (y - 3) * 2)
    );
  }

  function isBorderSeat(r, c) {
    return r === 0 || r === ROWS - 1 || c === 0 || c === COLS - 1;
  }

  function createDefaultEquipment(mismatch73) {
    const items = {
      'แพลกขาว-แดง': {
        kind: 'สองหน้า',
        states: { 'ด้านสีขาว': '#FFFFFF', 'ด้านสีแดง': '#D71932' },
      },
      'สมุดชมพู-เขียว': {
        kind: 'สองหน้า',
        states: { 'ด้านสีเขียว': '#33BD65', 'ด้านสีชมพู': '#ED43AD' },
      },
    };
    const seats = {};
    let count73 = 0;
    for (let r = 0; r < ROWS; r++) {
      for (let c = 0; c < COLS; c++) {
        const key = `${r},${c}`;
        if (mismatch73 && count73 < 73 && c <= 10 && r <= 6) {
          // Only holds red-white in left hand, green-pink in right hand
          seats[key] = [
            { hand: 'ซ้าย', item: 'แพลกขาว-แดง' },
            { hand: 'ขวา', item: 'สมุดชมพู-เขียว' },
          ];
          count73++;
        } else {
          seats[key] = [
            { hand: 'ซ้าย', item: 'แพลกขาว-แดง' },
            { hand: 'ขวา', item: 'สมุดชมพู-เขียว' },
          ];
        }
      }
    }
    return { items, seats };
  }

  function createDefaultZones() {
    const topCells = [];
    const heartCells = [];
    const leftWing = [];
    const rightWing = [];
    for (let r = 0; r < ROWS; r++) {
      for (let c = 0; c < COLS; c++) {
        const key = `${r},${c}`;
        if (r >= 6) topCells.push(key);
        if (isHeartSeat(r, c)) heartCells.push(key);
        if (c < 11) leftWing.push(key);
        if (c >= 22) rightWing.push(key);
      }
    }
    return [
      { id: 1, name: 'รูปหัวใจกลางแสตน', color: '#D71932', seats: heartCells },
      { id: 2, name: 'แถวบน (แถว 7–9)', color: '#2563EB', seats: topCells },
      { id: 3, name: 'ปีกซ้าย (A–K)', color: '#237A50', seats: leftWing },
      { id: 4, name: 'ปีกขวา (W–AG)', color: '#A66313', seats: rightWing },
    ];
  }

  function createDefaultRoster() {
    const roster = {};
    const sampleFirst = ['กิตติพงศ์', 'ชนิกานต์', 'ธนดล', 'ปภาวรินทร์', 'ภูริณัฐ', 'ณัฐณิชา', 'ศุภกร', 'พิมพ์ชนก', 'อชิรวิทย์', 'กัญญาพัชร'];
    const sampleNick = ['กิต', 'จูน', 'ดล', 'ปิ่น', 'ภู', 'ณิชา', 'กร', 'พิมพ์', 'อชิ', 'กัญ'];
    let idx = 0;
    for (let r = 0; r < 3; r++) {
      for (let c = 0; c < 12; c++) {
        const key = `${r},${c}`;
        roster[key] = {
          code: String(48101 + idx),
          fullname: `น.ส./นาย ${sampleFirst[idx % sampleFirst.length]} พิริยาลัย`,
          nickname: sampleNick[idx % sampleNick.length],
          room: `ม.4/${(idx % 6) + 1}`,
        };
        idx++;
      }
    }
    return roster;
  }

  function buildHeartMoves(item, state, hand, action) {
    const moves = {};
    for (let r = 0; r < ROWS; r++) {
      for (let c = 0; c < COLS; c++) {
        const key = `${r},${c}`;
        if (isHeartSeat(r, c)) {
          moves[key] = [{ hand, action, item, state, visible: true, retrigger: false }];
        } else if (isBorderSeat(r, c)) {
          moves[key] = [{ hand: 'ซ้าย', action: 'ยกป้ายขึ้น', item: 'แพลกขาว-แดง', state: 'ด้านสีขาว', visible: true, retrigger: false }];
        }
      }
    }
    return moves;
  }

  function buildScenarioDoc(preset) {
    const lyrics = [
      'โรงเรียนพิริยาลัยนั้นใหญ่ยิ่ง',
      'เราอ้างอิงคุณธรรมนำศึกษา',
      'สามัคคีมีวินัยใฝ่วิชา',
      'เกียรติก้องฟ้าคู่เมืองแพร่ตลอดกาล',
    ];

    if (preset === 'empty-song') {
      return {
        title: 'เพลงเชียร์บทใหม่',
        showCode: 'S02',
        bpm: 120,
        meter: '4/4',
        countInBeats: 4,
        lyrics,
        mainClips: [
          {
            id: 'cue-1',
            title: 'เตรียมพร้อม',
            signalKind: 'นับ',
            signal: 'เตรียมพร้อม 1-2-3-4',
            line: null,
            durationBeats: 8,
            movementConfirmed: true,
            moves: {},
            targets: {},
          },
        ],
        sections: [],
        lyricBlocks: [],
        lyricSyncLocked: true,
        overlayTracks: [],
      };
    }

    const cue1Moves = {};
    const cue2Moves = buildHeartMoves('แพลกขาว-แดง', 'ด้านสีแดง', 'ซ้าย', 'ยกป้ายขึ้น');
    const cue2Targets = {};
    for (const [k, mList] of Object.entries(cue2Moves)) {
      cue2Targets[k] = mList[0].state === 'ด้านสีแดง' ? '#D71932' : '#FFFFFF';
    }

    const cue3Moves = {};
    for (let r = 0; r < ROWS; r++) {
      for (let c = 0; c < COLS; c++) {
        const key = `${r},${c}`;
        if (isHeartSeat(r, c)) {
          cue3Moves[key] = [{ hand: 'ขวา', action: 'ยกป้ายขึ้น', item: 'สมุดชมพู-เขียว', state: 'ด้านสีเขียว', visible: true, retrigger: false }];
        } else if (isBorderSeat(r, c)) {
          cue3Moves[key] = [{ hand: 'ซ้าย', action: 'พลิกป้าย', item: 'แพลกขาว-แดง', state: 'ด้านสีแดง', visible: true, retrigger: false }];
        }
      }
    }

    const cue4Moves = {};
    for (let r = 0; r < ROWS; r++) {
      for (let c = 0; c < COLS; c++) {
        cue4Moves[`${r},${c}`] = [
          { hand: 'ซ้าย', action: 'ลดป้ายลง', item: '', state: '', visible: false, retrigger: false },
          { hand: 'ขวา', action: 'ลดป้ายลง', item: '', state: '', visible: false, retrigger: false },
        ];
      }
    }

    if (preset === 'valid-pink') {
      // Valid pink in right hand + dual-hand border (white left + pink right)
      for (let r = 0; r < ROWS; r++) {
        for (let c = 0; c < COLS; c++) {
          const key = `${r},${c}`;
          if (isHeartSeat(r, c)) {
            cue2Moves[key] = [{ hand: 'ขวา', action: 'ยกป้ายขึ้น', item: 'สมุดชมพู-เขียว', state: 'ด้านสีชมพู', visible: true, retrigger: false }];
            cue2Targets[key] = '#ED43AD';
          } else if (r === 4 && c >= 2 && c <= 5) {
            cue2Moves[key] = [
              { hand: 'ซ้าย', action: 'ยกป้ายขึ้น', item: 'แพลกขาว-แดง', state: 'ด้านสีขาว', visible: true, retrigger: false },
              { hand: 'ขวา', action: 'ยกป้ายขึ้น', item: 'สมุดชมพู-เขียว', state: 'ด้านสีชมพู', visible: true, retrigger: false },
            ];
            cue2Targets[key] = '#ED43AD / #FFFFFF';
          }
        }
      }
    }

    if (preset === 'mismatch-73') {
      // Command 73 seats (c <= 10 && r <= 6) to raise pink-green in LEFT hand (which only holds red-white!)
      let n = 0;
      for (let r = 0; r <= 6; r++) {
        for (let c = 0; c <= 10; c++) {
          if (n >= 73) break;
          const key = `${r},${c}`;
          cue1Moves[key] = [{ hand: 'ซ้าย', action: 'ยกป้ายขึ้น', item: 'สมุดชมพู-เขียว', state: 'ด้านสีชมพู', visible: true, retrigger: false }];
          n++;
        }
      }
    }

    return {
      title: 'เพลงโรงเรียนพิริยาลัย',
      showCode: 'S01',
      bpm: 120,
      meter: '4/4',
      countInBeats: 4,
      lyrics,
      mainClips: [
        {
          id: 'cue-1',
          title: preset === 'mismatch-73' ? 'เปิดป้ายชมพูปีกซ้าย (มีปัญหา)' : 'เตรียมพร้อม',
          signalKind: 'นับ',
          signal: 'นับเข้า 1-2-3-4',
          line: null,
          durationBeats: 4,
          movementConfirmed: true,
          moves: cue1Moves,
          targets: {},
        },
        {
          id: 'cue-2',
          title: preset === 'valid-pink' ? 'ชูหัวใจสีชมพู + ขอบสองมือ' : 'ยกป้ายสีแดง (หัวใจ)',
          signalKind: 'คำร้อง',
          signal: 'โรงเรียนพิริยาลัยนั้นใหญ่ยิ่ง',
          line: 1,
          durationBeats: 8,
          movementConfirmed: true,
          moves: cue2Moves,
          targets: cue2Targets,
        },
        {
          id: 'cue-3',
          title: 'พลิกสลับสีเขียว',
          signalKind: 'คำร้อง',
          signal: 'เราอ้างอิงคุณธรรมนำศึกษา',
          line: 2,
          durationBeats: 8,
          movementConfirmed: true,
          moves: cue3Moves,
          targets: {},
        },
        {
          id: 'cue-4',
          title: 'ลดป้ายลงพร้อมกัน',
          signalKind: 'กลอง',
          signal: 'รัวกลองจบเพลง',
          line: null,
          durationBeats: 4,
          movementConfirmed: true,
          moves: cue4Moves,
          targets: {},
        },
      ],
      sections: [
        { id: 'sec-1', label: 'Intro', startBeat: 0, durationBeats: 4, colorKey: 'purple' },
        { id: 'sec-2', label: 'Verse 1', startBeat: 4, durationBeats: 20, colorKey: 'slate' },
      ],
      lyricBlocks: [
        { id: 'lyr-1', lineNo: 1, text: 'โรงเรียนพิริยาลัยนั้นใหญ่ยิ่ง', startBeat: 4, durationBeats: 10 },
        { id: 'lyr-2', lineNo: 2, text: 'เราอ้างอิงคุณธรรมนำศึกษา', startBeat: 14, durationBeats: 10 },
      ],
      lyricSyncLocked: true,
      overlayTracks: [
        {
          id: 'ov-track-1',
          name: 'แทรกท่าเสริม 1',
          muted: false,
          syncLocked: true,
          clips: [
            {
              id: 'ov-clip-1',
              label: 'ท่าเวฟขาว ซ้าย→ขวา',
              startBeat: 8,
              durationBeats: 6,
              targetType: 'zone',
              zoneId: 2,
              seats: [],
              move: { hand: 'ซ้าย', action: 'ชูเวฟ', item: 'แพลกขาว-แดง', state: 'ด้านสีขาว', visible: true, retrigger: false },
              wave: { direction: 'left_to_right', stepBeats: 1, holdMode: 'fixed_beats', holdBeats: 2 },
            },
          ],
        },
      ],
    };
  }

  function clone(obj) {
    return JSON.parse(JSON.stringify(obj));
  }

  /* ── Deterministic Beat Evaluator (Simulates Two-Register Compiler) ──── */
  function compileSong(doc, equipment, blockedSet, zones) {
    const clipRanges = [];
    let cursor = 0;
    for (let i = 0; i < doc.mainClips.length; i++) {
      const c = doc.mainClips[i];
      clipRanges.push({
        clip: c,
        index: i,
        startBeat: cursor,
        endBeat: cursor + c.durationBeats,
      });
      cursor += c.durationBeats;
    }
    const totalBeats = cursor;
    const issues = [];
    const baseHeldByClipEnd = [];
    const baseHeldAtBeat = [];
    const runningHeld = {}; // seat -> { ซ้าย: color, ขวา: color, สองมือ: color }

    for (let ci = 0; ci < clipRanges.length; ci++) {
      const range = clipRanges[ci];
      const clip = range.clip;

      for (const [seat, moveList] of Object.entries(clip.moves || {})) {
        if (blockedSet.has(seat)) continue;
        for (const m of moveList) {
          if (m.item) {
            const itemDef = equipment.items[m.item];
            const holdings = equipment.seats[seat] || [];
            const hasHolding = holdings.some((h) => h.item === m.item && (h.hand === m.hand || m.hand === 'สองมือ'));
            if (!itemDef || !itemDef.states[m.state] || !hasHolding) {
              issues.push({
                severity: 'error',
                code: 'EQUIPMENT_MISMATCH',
                clipId: clip.id,
                clipIndex: ci,
                beat: range.startBeat,
                seat,
                hand: m.hand,
                requestedItem: m.item,
                requestedState: m.state,
                actualHoldings: holdings,
                message: `ที่นั่ง ${seatLabel(seat)} ไม่มี "${m.item}" ที่มือ${m.hand}`,
              });
              continue;
            }
            const hex = itemDef.states[m.state];
            const hMap = (runningHeld[seat] = runningHeld[seat] || {});
            if (m.hand === 'สองมือ') {
              delete hMap['ซ้าย'];
              delete hMap['ขวา'];
            } else {
              delete hMap['สองมือ'];
            }
            hMap[m.hand] = m.visible === false ? '' : hex;
          } else {
            const hMap = (runningHeld[seat] = runningHeld[seat] || {});
            if (m.hand === 'สองมือ') {
              delete hMap['ซ้าย'];
              delete hMap['ขวา'];
              delete hMap['สองมือ'];
            } else {
              delete hMap[m.hand];
            }
          }
        }
      }

      if (!clip.movementConfirmed) {
        issues.push({
          severity: 'warning',
          code: 'UNCONFIRMED_MOVEMENT',
          clipId: clip.id,
          clipIndex: ci,
          beat: range.startBeat,
          seat: null,
          message: `ท่าที่ ${ci + 1} (${clip.title}) ยังไม่ได้ติ๊กยืนยันการตรวจทานท่า`,
        });
      }

      const snap = clone(runningHeld);
      baseHeldByClipEnd.push(snap);
      for (let b = range.startBeat; b < range.endBeat; b++) {
        baseHeldAtBeat[b] = snap;
      }
    }

    // Out-of-range check on lyricBlocks & overlayTracks
    for (const lb of doc.lyricBlocks || []) {
      if (lb.startBeat >= totalBeats && totalBeats > 0) {
        issues.push({
          severity: 'error',
          code: 'CLIP_OUT_OF_RANGE',
          clipId: lb.id,
          clipIndex: -1,
          beat: lb.startBeat,
          seat: null,
          message: `บล็อกคำร้อง "${lb.text}" เริ่มที่จังหวะ ${lb.startBeat} ซึ่งเกินความยาวเพลง (${totalBeats} จังหวะ)`,
        });
      }
    }

    const zoneMap = new Map((zones || []).map((z) => [z.id, z]));
    const framesByBeat = [];

    for (let b = 0; b < Math.max(totalBeats, 1); b++) {
      const base = clone(baseHeldAtBeat[b] || {});
      for (const track of doc.overlayTracks || []) {
        if (track.muted) continue;
        for (const ov of track.clips || []) {
          if (b < ov.startBeat || b >= ov.startBeat + ov.durationBeats) continue;
          let targetSeats = [];
          if (ov.targetType === 'global') {
            for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) targetSeats.push(`${r},${c}`);
          } else if (ov.targetType === 'zone') {
            const z = zoneMap.get(ov.zoneId);
            targetSeats = z ? z.seats : [];
          } else {
            targetSeats = ov.seats || [];
          }
          for (const seat of targetSeats) {
            if (blockedSet.has(seat)) continue;
            if (ov.wave) {
              const [sr, sc] = seat.split(',').map(Number);
              let groupIdx = 0;
              if (ov.wave.direction === 'left_to_right') groupIdx = Math.floor(sc / 6);
              else if (ov.wave.direction === 'right_to_left') groupIdx = Math.floor((COLS - 1 - sc) / 6);
              else if (ov.wave.direction === 'bottom_to_top') groupIdx = sr;
              else groupIdx = ROWS - 1 - sr;
              const subStart = ov.startBeat + groupIdx * (ov.wave.stepBeats || 1);
              const subEnd =
                ov.wave.holdMode === 'fixed_beats'
                  ? Math.min(ov.startBeat + ov.durationBeats, subStart + (ov.wave.holdBeats || 2))
                  : ov.startBeat + ov.durationBeats;
              if (b < subStart || b >= subEnd) continue;
            }
            const itemDef = equipment.items[ov.move.item];
            const holdings = equipment.seats[seat] || [];
            const ok = itemDef && itemDef.states[ov.move.state] && holdings.some((h) => h.item === ov.move.item && h.hand === ov.move.hand);
            if (!ok) continue;
            const hex = itemDef.states[ov.move.state];
            const hMap = (base[seat] = base[seat] || {});
            if (ov.move.hand === 'สองมือ') {
              delete hMap['ซ้าย'];
              delete hMap['ขวา'];
            } else {
              delete hMap['สองมือ'];
            }
            hMap[ov.move.hand] = ov.move.visible === false ? '' : hex;
          }
        }
      }

      const seatColors = {};
      for (const [seat, hMap] of Object.entries(base)) {
        // Audience sees student's RIGHT hand on the left half, LEFT hand on the right half
        const ordered = ['ขวา', 'สองมือ', 'ซ้าย'].map((h) => hMap[h]).filter(Boolean);
        const uniq = [...new Set(ordered)];
        if (uniq.length > 0) seatColors[seat] = uniq.join(' / ');
      }
      framesByBeat[b] = seatColors;
    }

    // Group issues by (code + clipId + requestedItem + hand) for plain-Thai UX
    const groupMap = new Map();
    for (const iss of issues) {
      const gKey = `${iss.code}|${iss.clipId}|${iss.requestedItem || ''}|${iss.hand || ''}`;
      if (!groupMap.has(gKey)) {
        groupMap.set(gKey, {
          key: gKey,
          severity: iss.severity,
          code: iss.code,
          clipId: iss.clipId,
          clipIndex: iss.clipIndex,
          beat: iss.beat,
          hand: iss.hand,
          requestedItem: iss.requestedItem,
          requestedState: iss.requestedState,
          seats: [],
          sampleActual: iss.actualHoldings || [],
          message: iss.message,
        });
      }
      if (iss.seat) groupMap.get(gKey).seats.push(iss.seat);
    }

    return {
      totalBeats,
      clipRanges,
      framesByBeat,
      issues,
      issueGroups: [...groupMap.values()],
      hasErrors: issues.some((i) => i.severity === 'error'),
    };
  }

  /* ── Pixel Stand 5×5 Sample Data ──────────────────────────────────────── */
  function createPixelState() {
    const paletteA = [
      { id: 1, code: 'R1', name: 'แดงพิริยาลัย', hex: '#A92132' },
      { id: 2, code: 'W1', name: 'ขาวสะอาด', hex: '#FFFFFF' },
      { id: 3, code: 'Y1', name: 'ทองคำ', hex: '#F59E0B' },
      { id: 4, code: 'B1', name: 'น้ำเงินเข้ม', hex: '#1D4ED8' },
      { id: 5, code: 'G1', name: 'เขียวมรกต', hex: '#16A34A' },
      { id: 6, code: 'K1', name: 'ดำเข้ม', hex: '#1F2937' },
    ];
    const paletteB = [
      { id: 7, code: 'P1', name: 'ชมพูบานเย็น', hex: '#EC4899' },
      { id: 8, code: 'C1', name: 'ฟ้าสดใส', hex: '#06B6D4' },
      { id: 2, code: 'W1', name: 'ขาวสะอาด', hex: '#FFFFFF' },
    ];
    // 5×5 plate grid for one sample focused seat (B12) across 4 scenes
    const scenes = [
      {
        id: 101,
        code: 'A-01',
        title: 'ตราโรงเรียนพิริยาลัย',
        section: 'พิธีเปิด',
        side: 'A',
        isMain: true,
        published: true,
        plate: [
          1, 1, 2, 1, 1,
          1, 2, 3, 2, 1,
          2, 3, 3, 3, 2,
          1, 2, 3, 2, 1,
          1, 1, 2, 1, 1,
        ],
      },
      {
        id: 102,
        code: 'A-02',
        title: 'อักษร PR 115 ปี',
        section: 'พิธีเปิด',
        side: 'A',
        isMain: true,
        published: true,
        plate: [
          2, 2, 2, 2, 1,
          2, 1, 1, 2, 1,
          2, 2, 2, 2, 1,
          2, 1, 1, 1, 1,
          2, 1, 1, 1, 1,
        ],
      },
      {
        id: 103,
        code: 'B-01',
        title: 'คลื่นดาวชมพู-ฟ้า',
        section: 'ครึ่งหลัง',
        side: 'B',
        isMain: true,
        published: false,
        plate: [
          7, 2, 8, 2, 7,
          2, 7, 7, 7, 2,
          8, 7, 2, 7, 8,
          2, 7, 7, 7, 2,
          7, 2, 8, 2, 7,
        ],
      },
    ];
    return {
      events: [
        { id: 1, name: 'แปรอักษรจตุรมิตร / กีฬาสี 2569', slug: 'piri-pixel-69', status: 'active', rows: 9, cols: 33, subRows: 5, subCols: 5, publishedCount: 2, totalScenes: 3 },
        { id: 2, name: 'ซ้อมใหญ่เปิดสนาม 2568', slug: 'piri-open-68', status: 'archived', rows: 8, cols: 25, subRows: 5, subCols: 5, publishedCount: 8, totalScenes: 8 },
      ],
      selectedEventId: 1,
      sideAPaletteName: 'ชุดสีมาตรฐาน 12 สี (ด้านหน้า Side A)',
      sideBPaletteName: 'ชุดสีพาสเทล-นีออน (ด้านหลัง Side B)',
      paletteA,
      paletteB,
      scenes,
      selectedSceneId: 101,
      activeBrushColorId: 1,
      activeTool: 'brush',
      liveIndex: 0,
      liveActive: true,
      studentFollowLive: true,
      studentFocusMode: false,
      converterDither: 'floyd',
      converterAllowIds: [1, 2, 3, 4],
      converterBgRemove: true,
      selectedSeatLabel: 'B12',
      exportJobs: [
        { id: 'job-91', kind: 'ใบป้ายประจำที่นั่ง A4 (PDF · 6 ฉากหลัก/หน้า)', status: 'สำเร็จ', time: '10:42 น.' },
        { id: 'job-92', kind: 'แผ่นรวมโค้ด 4×4 + QR (PDF · 16 ฉาก/หน้า)', status: 'สำเร็จ', time: '10:45 น.' },
      ],
    };
  }

  /* ── Global Reactive Prototype Store ──────────────────────────────────── */
  const state = {
    // Prototype testing harness controls (strictly separated from product UI)
    harnessVisible: true,
    productSurface: 'stand-studio', // 'launcher' | 'stand-mgmt' | 'stand-studio' | 'stand-live-mobile' | 'pixel-stand'
    scenario: 'normal',
    defaultLayoutVariant: 'rail', // 'rail' (Layout A) | 'filmstrip' (Layout B)
    themePolicy: 'contextual', // 'contextual' | 'light' | 'dark'
    brandVariant: 'reference', // 'reference' (#A92132) | 'cardinal' (#B91C1C)
    viewportPreset: 'full', // 'full' | '1280x900' | '1280x760' | '1366x650'

    // Stand Project & Management State
    standPage: 'dashboard', // 'projects' | 'dashboard' | 'layout' | 'roster' | 'equipment' | 'songs' | 'rehearsal' | 'print' | 'settings'
    project: {
      id: 69,
      name: 'แสตน 69',
      year: '2569',
      house: 'คณะสีแดงพิริยาลัย',
      slug: 'stand-69',
      lifecycle: 'rehearsal', // 'preparation' | 'rehearsal' | 'lockdown' | 'showcase'
      rows: ROWS,
      cols: COLS,
    },
    blockedSeats: ['0,16', '1,16'], // 2 aisle/speaker blocked seats for realistic demonstration (295 active or empty for 297)
    equipmentTab: 'types', // 'types' | 'assign' | 'packing'
    bufferPct: 10,
    rosterView: 'map', // 'map' | 'table' | 'badges'
    rosterSearch: '',
    swapFirstSeat: '',
    swapSecondSeat: '',
    csvPreviewRows: null,
    badgePrintScope: 'all', // 'all' | 'selected'
    printRecipient: 'student', // 'student' | 'staff' | 'conductor'
    printSource: 'published', // 'published' | 'draft'
    printRowFilter: 'all',
    liveSubView: 'conductor', // 'conductor' | 'student-phone'
    liveMode: 'manual', // 'manual' | 'auto'
    liveCueIdx: 1,
    studentFollowLive: true,
    studentPracticeSpeed: '1.0x',

    // Stand Studio Shared Document & Ephemeral View State
    studioMode: 'default', // 'default' | 'advanced'
    studioThemeOverride: null, // null uses contextual (Default=Light, Advanced=Charcoal)
    leftPanelOpen: true,
    rightPanelOpen: true,
    assetTab: 'equipment', // 'equipment' | 'patterns' | 'lyrics' | 'zones'
    timelineHeight: 238,
    timelineZoom: 26, // px per beat
    editTimingMode: 'normal', // 'normal' | 'ripple' | 'rolling'
    snapEnabled: true,
    showSectionsTrack: true,
    showLyricsTrack: true,
    colorLayer: 'resolved', // 'resolved' | 'target'
    reversePerspective: false, // false = Audience/Staff, true = Student
    standZoom: 100, // 100 | 150 | 200
    showSeatCodes: false,
    onionSkin: false,
    canvasTool: 'select', // 'select' | 'paint'
    selectedSeats: ['5,14', '5,15', '5,16', '5,17', '4,14', '4,15', '4,16', '4,17', '3,14', '3,15', '3,16', '3,17'],
    selectedClipId: 'cue-2',
    selectedSecondary: null, // { kind: 'lyric'|'overlay'|'section', id, trackId? }
    playheadBeat: 4,
    isPlaying: false,
    metronomeOn: false,
    draftHand: 'ซ้าย',
    draftAction: 'ยกป้ายขึ้น',
    draftItem: 'แพลกขาว-แดง',
    draftState: 'ด้านสีแดง',
    draftTargetHex: '#D71932',
    draftRetrigger: false,
    showMoreDetails: false,
    issueDrawerOpen: false,
    activeModal: null, // null | { type: 'complex-edit' | 'wave' | 'publish' | 'song-settings' | 'csv-import' | 'new-project', payload?: any }
    savedState: 'saved', // 'saved' | 'dirty' | 'published'
    toastMsg: '',

    equipment: createDefaultEquipment(false),
    zones: createDefaultZones(),
    roster: createDefaultRoster(),
    swapHistory: [
      { id: 1, time: 'วันนี้ 14:20 น.', summary: 'สลับ A1 (กิต) ↔ B1 (จูน) · เหตุผล: ปรับความสูงแถวหน้า', actor: 'ครูสมชาย' },
    ],
    savedPatterns: [
      { id: 'pat-1', name: 'หัวใจสีแดงกลางแสตน', category: 'สัญลักษณ์', seatCount: 121, color: '#D71932' },
      { id: 'pat-2', name: 'กรอบขาวรอบแสตน', category: 'กรอบพื้นหลัง', seatCount: 80, color: '#FFFFFF' },
    ],
    doc: buildScenarioDoc('normal'),
    undoStack: [],
    redoStack: [],

    // Pixel Stand State
    pixelPage: 'event-overview', // 'events' | 'positions' | 'users' | 'audit' | 'event-overview' | 'stands' | 'palettes' | 'stunts' | 'converter' | 'pixel-studio' | 'stadium-3d' | 'roster' | 'live' | 'exports' | 'settings' | 'student-viewer'
    pixel: createPixelState(),
  };

  // Start with 0 blocked seats in 'normal' so full 297 seats match the reference cleanly
  state.blockedSeats = [];

  const listeners = [];
  let playTimer = null;

  function notify() {
    for (const fn of listeners) fn(state);
  }

  function showToast(msg) {
    state.toastMsg = msg;
    notify();
  }

  function pushUndo(labelText) {
    state.undoStack.push({
      label: labelText || 'แก้ไขล่าสุด',
      doc: clone(state.doc),
    });
    if (state.undoStack.length > 50) state.undoStack.shift();
    state.redoStack = [];
    state.savedState = 'dirty';
  }

  function undo() {
    if (state.undoStack.length === 0 || isReadOnly()) return;
    const prev = state.undoStack.pop();
    state.redoStack.push({ label: prev.label, doc: clone(state.doc) });
    state.doc = prev.doc;
    reconcileSelection();
    showToast(`ย้อนกลับแล้ว: ${prev.label}`);
  }

  function redo() {
    if (state.redoStack.length === 0 || isReadOnly()) return;
    const next = state.redoStack.pop();
    state.undoStack.push({ label: next.label, doc: clone(state.doc) });
    state.doc = next.doc;
    reconcileSelection();
    showToast(`ทำซ้ำแล้ว: ${next.label}`);
  }

  function reconcileSelection() {
    if (!state.doc.mainClips.some((c) => c.id === state.selectedClipId)) {
      state.selectedClipId = state.doc.mainClips[0] ? state.doc.mainClips[0].id : '';
    }
    const compiled = getCompiled();
    if (state.playheadBeat >= compiled.totalBeats) {
      state.playheadBeat = Math.max(0, compiled.totalBeats - 1);
    }
  }

  function isReadOnly() {
    return state.scenario === 'lockdown';
  }

  function applyScenario(preset) {
    stopPlayback();
    state.scenario = preset;
    state.undoStack = [];
    state.redoStack = [];
    state.activeModal = null;
    state.issueDrawerOpen = false;
    state.selectedSecondary = null;
    state.savedState = 'saved';
    state.project.lifecycle = preset === 'lockdown' ? 'lockdown' : 'rehearsal';
    state.equipment = createDefaultEquipment(preset === 'mismatch-73');
    state.doc = buildScenarioDoc(preset);

    if (preset === 'mismatch-73') {
      state.selectedClipId = 'cue-1';
      state.playheadBeat = 0;
      state.selectedSeats = [];
      state.issueDrawerOpen = true;
    } else if (preset === 'empty-song') {
      state.selectedClipId = 'cue-1';
      state.playheadBeat = 0;
      state.selectedSeats = [];
    } else if (preset === 'valid-pink') {
      state.selectedClipId = 'cue-2';
      state.playheadBeat = 4;
      state.draftHand = 'ขวา';
      state.draftItem = 'สมุดชมพู-เขียว';
      state.draftState = 'ด้านสีชมพู';
      state.selectedSeats = ['5,15', '5,16', '5,17'];
    } else {
      state.selectedClipId = 'cue-2';
      state.playheadBeat = 4;
      state.draftHand = 'ซ้าย';
      state.draftItem = 'แพลกขาว-แดง';
      state.draftState = 'ด้านสีแดง';
    }
    notify();
  }

  function getCompiled() {
    return compileSong(state.doc, state.equipment, new Set(state.blockedSeats), state.zones);
  }

  function hasComplexTimingAffecting(pivotBeat) {
    const hasLyrics = (state.doc.lyricBlocks || []).some((b) => b.startBeat + b.durationBeats > pivotBeat);
    const hasOverlays = (state.doc.overlayTracks || []).some((t) =>
      (t.clips || []).some((c) => c.startBeat + c.durationBeats > pivotBeat)
    );
    return hasLyrics || hasOverlays;
  }

  function applyRippleShift(doc, pivotBeat, delta) {
    if (doc.lyricSyncLocked) {
      doc.lyricBlocks = doc.lyricBlocks
        .map((lb) => {
          if (lb.startBeat >= pivotBeat) {
            return Object.assign({}, lb, { startBeat: Math.max(0, lb.startBeat + delta) });
          }
          if (lb.startBeat + lb.durationBeats > pivotBeat) {
            return Object.assign({}, lb, { durationBeats: Math.max(1, lb.durationBeats + delta) });
          }
          return lb;
        });
    }
    doc.overlayTracks = doc.overlayTracks.map((tr) => {
      if (!tr.syncLocked) return tr;
      return Object.assign({}, tr, {
        clips: tr.clips.map((ov) => {
          if (ov.startBeat >= pivotBeat) {
            return Object.assign({}, ov, { startBeat: Math.max(0, ov.startBeat + delta) });
          }
          if (ov.startBeat + ov.durationBeats > pivotBeat) {
            return Object.assign({}, ov, { durationBeats: Math.max(1, ov.durationBeats + delta) });
          }
          return ov;
        }),
      });
    });
    doc.sections = doc.sections.map((sec) => {
      if (sec.startBeat >= pivotBeat) {
        return Object.assign({}, sec, { startBeat: Math.max(0, sec.startBeat + delta) });
      }
      if (sec.startBeat + sec.durationBeats > pivotBeat) {
        return Object.assign({}, sec, { durationBeats: Math.max(1, sec.durationBeats + delta) });
      }
      return sec;
    });
  }

  function playMetronomeClick(accent) {
    if (!state.metronomeOn || typeof window.AudioContext === 'undefined') return;
    try {
      const ctx = window.__piriAudioCtx || (window.__piriAudioCtx = new window.AudioContext());
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.frequency.value = accent ? 980 : 660;
      gain.gain.setValueAtTime(0.08, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.06);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.065);
    } catch (_e) {
      // Ignore audio autoplay restriction in headless environments
    }
  }

  function togglePlayback() {
    if (state.isPlaying) {
      stopPlayback();
      notify();
      return;
    }
    const compiled = getCompiled();
    if (compiled.totalBeats <= 0) return;
    state.isPlaying = true;
    const msPerBeat = Math.max(180, Math.round(60000 / (state.doc.bpm || 120)));
    playTimer = setInterval(() => {
      const c = getCompiled();
      let next = state.playheadBeat + 1;
      if (next >= c.totalBeats) next = 0;
      state.playheadBeat = next;
      const activeRange = c.clipRanges.find((r) => next >= r.startBeat && next < r.endBeat);
      if (activeRange && state.studioMode === 'default') {
        state.selectedClipId = activeRange.clip.id;
      }
      playMetronomeClick(next % 4 === 0);
      notify();
    }, msPerBeat);
    notify();
  }

  function stopPlayback() {
    state.isPlaying = false;
    if (playTimer) {
      clearInterval(playTimer);
      playTimer = null;
    }
  }

  function swatchStyle(colorVal, reverse) {
    if (!colorVal) return '';
    const parts = colorVal.split(' / ').map((s) => s.trim()).filter(Boolean);
    if (parts.length === 2) {
      const a = reverse ? parts[1] : parts[0];
      const b = reverse ? parts[0] : parts[1];
      return `background-image:linear-gradient(to right, ${a} 50%, ${b} 50%);`;
    }
    return `background-color:${parts[0]};`;
  }

  function renderMiniGridHtml(colorsMap) {
    let html = '<div class="mini-grid" aria-hidden="true">';
    for (let r = ROWS - 1; r >= 0; r--) {
      for (let c = 0; c < COLS; c++) {
        const key = `${r},${c}`;
        const val = colorsMap ? colorsMap[key] : '';
        const isWhite = val === '#FFFFFF';
        html += `<span class="mini-px${isWhite ? ' is-white' : ''}" style="${swatchStyle(val, false)}"></span>`;
      }
    }
    html += '</div>';
    return html;
  }

  function renderInteractiveStandHtml(opts) {
    const colorsMap = opts.colors || {};
    const selectedSet = new Set(opts.selectedSeats || []);
    const issueSet = new Set(opts.issueSeats || []);
    const blockedSet = new Set(state.blockedSeats || []);
    const reverse = Boolean(opts.reverse);
    const zoom = opts.zoom || 100;
    const showCodes = Boolean(opts.showCodes) || zoom >= 150;
    const allowBlockedClick = Boolean(opts.allowBlockedClick);

    const rowOrder = [];
    for (let r = ROWS - 1; r >= 0; r--) rowOrder.push(r);
    const colOrder = [];
    for (let i = 0; i < COLS; i++) colOrder.push(reverse ? COLS - 1 - i : i);

    const zoomClass = zoom === 200 ? ' zoom-200' : zoom === 150 ? ' zoom-150' : '';
    let html = `<div class="stand-monitor">`;
    html += `<div class="stand-matrix-wrap${zoomClass}" style="grid-template-columns: 22px repeat(${COLS}, minmax(0, 1fr));">`;
    html += `<span></span>`;
    for (const c of colOrder) {
      html += `<button type="button" class="axis-btn" data-action="select-col" data-col="${c}" title="เลือกคอลัมน์ ${colAlpha(c)}">${colAlpha(c)}</button>`;
    }
    for (const r of rowOrder) {
      html += `<button type="button" class="axis-btn" data-action="select-row" data-row="${r}" title="เลือกแถว ${r + 1}">${r + 1}</button>`;
      for (const c of colOrder) {
        const key = `${r},${c}`;
        const sLabel = seatLabel(key);
        const isBlocked = blockedSet.has(key);
        const isSel = selectedSet.has(key);
        const hasIssue = issueSet.has(key);
        const val = isBlocked ? '' : colorsMap[key] || '';
        const isWhite = val.includes('#FFFFFF');
        const classes = [
          'seat-cell',
          isBlocked ? 'is-blocked' : '',
          isSel ? 'is-selected' : '',
          hasIssue ? 'is-issue' : '',
          isWhite ? 'is-white' : '',
        ].filter(Boolean).join(' ');
        const style = isBlocked ? '' : swatchStyle(val, reverse);
        const student = state.roster[key];
        const titleParts = [`ที่นั่ง ${sLabel}`];
        if (student) titleParts.push(`${student.nickname} (${student.fullname})`);
        if (isBlocked) titleParts.push('ที่นั่งปิดกั้น');
        if (hasIssue) titleParts.push('พบปัญหาอุปกรณ์ไม่ตรง');
        html += `<button type="button" class="${classes}" data-seat="${key}" style="${style}" title="${titleParts.join(' · ')}" ${isBlocked && !allowBlockedClick ? 'disabled' : ''}>`;
        if (showCodes) html += `<span class="cell-code">${sLabel}</span>`;
        html += `</button>`;
      }
    }
    html += `</div>`;
    html += `<div class="stand-front-bar">`;
    html += reverse
      ? `<span>▲ ด้านหน้าสนาม (มองจากบนแสตนฝั่งนักเรียน · ซ้ายมือจอ = มือซ้ายนักเรียน)</span>`
      : `<span>▼ ด้านหน้าแสตน · มุมมองผู้ชมและพี่สตาฟ (ซ้ายมือจอ = มือขวานักเรียน)</span>`;
    html += `</div></div>`;
    return html;
  }

  window.PIRIProto = {
    ROWS,
    COLS,
    state,
    colAlpha,
    seatLabel,
    isHeartSeat,
    clone,
    subscribe(fn) { listeners.push(fn); },
    notify,
    showToast,
    pushUndo,
    undo,
    redo,
    isReadOnly,
    applyScenario,
    getCompiled,
    hasComplexTimingAffecting,
    applyRippleShift,
    togglePlayback,
    stopPlayback,
    swatchStyle,
    renderMiniGridHtml,
    renderInteractiveStandHtml,
  };
})();
