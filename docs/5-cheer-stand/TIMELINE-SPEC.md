# TIMELINE-SPEC — Canonical Beat Timeline & Cross-Language Compiler Contract

> **สถานะ:** Python Authoritative Compiler (`✅ Phase 1`) · TypeScript Preview Compiler + Metronome (`✅ Phase 2` — 18/18 Shared Golden Parity) · Stand Studio MVP (`✅ Phase 3`) · Advanced Studio Overlays/Waves/Bake Wave/Patterns/Sections/Ripple & Rolling Trim (`✅ Phase 4`).
> **บทบาท:** **Single Source of Truth** ของรูปแบบ `TimelineSourceDoc v1` (`stand.songs.timeline_meta`), กติกาการตัดต่อ NLE, อัลกอริทึมคอมไพล์ข้ามภาษา (Python ↔ TypeScript), ขอบเขตขนาดข้อมูล และชุดทดสอบ `stand_timeline_golden.json` (ADR-016, ADR-018)
> **การอ้างอิง:** ฉบับอื่น (`DATA-MODEL.md`, `API-SPEC.md`, `SPEC.md`, `ARCHITECTURE.md`, `UI-SPEC.md`, `IMPORT-AND-MIGRATION.md`) ให้อ้างอิงไฟล์นี้โดยไม่คัดลอกนิยามสคีมาซ้ำ

---

## 1. หน่วยเวลา สัดส่วนจังหวะ และ `Count-in`

### 1.1 หน่วยเวลามาตรฐาน: Integer Beat (`ticks_per_beat = 1`)
- ใช้จำนวนเต็มบีต (**Integer Beat**) เป็นหน่วยเวลาเดียวใน `schema_version = 1`:
  - `start_beat`: `int >= 0`
  - `duration_beats`: `int >= 1`
  - ส่วนหัวเอกสารระบุ `ticks_per_beat: Literal[1] = 1` เพื่อรองรับการขยายในอนาคตหากจำเป็น
- **เหตุผล (ADR-016):** เข้ากันได้ 100% กับ `stand.frames.beats` (`INT CHECK (beats BETWEEN 1 AND 128)`), ไม่มีปัญหา floating-point ข้ามภาษา Python/TypeScript, และตรงกับการนับจังหวะจริงของสตาฟ/พี่กลองบนแสตน (กรณีเพลงเร็วระดับครึ่งจังหวะสามารถตั้งค่า `bpm` เป็น 2 เท่าตามพัลส์ที่นับจริงได้)

### 1.2 สัดส่วนจังหวะ (`meter`) และสูตรมิลลิวินาทีแบบ Integer Boundary-Difference (ADR-018)
- สัดส่วนจังหวะที่รองรับหลักใน UI:
  | `meter` | `beats_per_bar` | รูปแบบการเน้นจังหวะเมโทรนอม |
  |---|---:|---|
  | `"4/4"` | 4 | เน้นบีต 1 (จังหวะตกหลัก) |
  | `"3/4"` | 3 | เน้นบีต 1 |
  | `"2/4"` | 2 | เน้นบีต 1 |
  | `"6/8"` | 6 | เน้นบีต 1 (จังหวะตกหลัก) และบีต 4 (จังหวะตกรอง) |
- Backend validation คง pattern `^[1-9][0-9]?/(2|4|8|16)$` เพื่อรองรับข้อมูลเก่า
- **นิยามของ `bpm` (`40..240`):** หมายถึง **จำนวนพัลส์ (บีตบนไทม์ไลน์) ต่อนาทีเสมอ**
  - ตัวอย่าง `6/8`: UI แสดงคำอธิบายชัดเจน เช่น `180 BPM (เคาะ 6 จังหวะต่อห้อง · เทียบเท่า 60 จังหวะใหญ่/นาที)`
- **สูตรแปลงบีตเป็นมิลลิวินาทีมาตรฐานเดียวทั้ง Python และ TypeScript (Integer Half-Up จากจุดตั้งต้น `beat = 0`):**
  - Python: `beat_to_ms(b, bpm) = (b * 60_000 + bpm // 2) // bpm`
  - TypeScript: `beatToMs(b, bpm) = Math.floor((b * 60_000 + Math.floor(bpm / 2)) / bpm)`
  - สำหรับทุกช่วงที่คอมไพล์ `[start_beat, end_beat)`:
    - `start_ms = beat_to_ms(start_beat, bpm)`
    - `end_ms = beat_to_ms(end_beat, bpm)`
    - `duration_ms = end_ms - start_ms`
  - **คุณสมบัติรับประกัน (ปิด Finding #3):**
    1. **ไม่มีความต่างระหว่าง Python `round()` (banker's rounding) กับ JS `Math.round()` / raw float** — เช่น `1 beat @ 192 BPM` ได้ `313 ms` ตรงกันทั้งสองภาษา
    2. **Split / Overlay / Auto-Chunk Invariance** — เพราะเวลาคำนวณจากผลต่างของขอบบีตสัมบูรณ์ การหั่นคลิป `3 beats @ 180 BPM` (`1,000 ms`) ออกเป็น `1 + 1 + 1` บีตจะได้ `[0..333), [333..667), [667..1000)` รวม `1,000 ms` เท่าเดิมเป๊ะ ไม่เกิด drift
- **ขอบเขตความเข้ากันได้กับของเดิม (Legacy Conversion Boundary):**
  - `backend/core/stand/timing.py` (`frame_ms` / `compute_frame_timings`) คงไว้ไม่แก้สำหรับรายงาน timing legacy (`024`/import)
  - เพลงที่คอมไพล์ผ่าน `TimelineSourceDoc v1` ใช้สูตร `beat_to_ms` ทั้งใน Studio และ playback/print ของ release แบบ v1 ส่วน release แบบ `legacy` คงพฤติกรรม timing ของแต่ละ consumer เดิมตาม [DATA-MODEL.md §6.1](DATA-MODEL.md#61-standsongs-ใบเพลงโค้ด)

### 1.3 ความหมายของ `count_in_beats` (`0..64`)
- เก็บที่คอลัมน์ `stand.songs.count_in_beats` (`INT NOT NULL DEFAULT 0 CHECK (count_in_beats BETWEEN 0 AND 64)`)
- อยู่บนช่วง **Pre-roll `[-count_in_beats, 0)`** โดย `pre_roll_ms = beat_to_ms(count_in_beats, bpm)` (และ `beat = 0` อยู่ที่ `0 ms` เสมอ)
- เนื้อหาไทม์ไลน์ของเพลงทุกแทร็กเริ่มที่ **`beat = 0`** เสมอ การปรับค่า `count_in_beats` ในหน้าใบเพลง **ต้องไม่เลื่อน `start_beat`** ของคลิปใดๆ บนไทม์ไลน์

---

## 2. พิกัดที่นั่งและนิยามมือ (Coordinate & Hand Semantics)

- ใช้ระบบพิกัดเดียวกับ `DATA-MODEL.md` §1.1:
  - คีย์ที่นั่งเป็นสตริง `"row,col"` (`0 <= row < rows`, `0 <= col < cols`)
  - `row = 0` คือแถวล่างสุด (หน้าแสตน) · `col = 0` คือหลักซ้ายสุดเมื่อมองจากมุมสตาฟที่หันหน้าเข้าหาแสตน
- คำว่า `"ซ้าย"` / `"ขวา"` / `"สองมือ"` ใน `Move.hand` และ `Holding.hand` หมายถึง **มือซ้าย/มือขวาของตัวนักเรียนเองเสมอ** ไม่เปลี่ยนตามมุมกล้อง (การกลับด้านมุมสตาฟ/มุมเด็กทำเฉพาะตอนเรนเดอร์ UI)

---

## 3. Canonical Source Schema (`TimelineSourceDoc v1`)

เก็บในคอลัมน์ `stand.songs.timeline_meta` (`JSONB NOT NULL DEFAULT '{}'::jsonb`) โดยมี 3 Primitives ชัดเจน:

```python
# Canonical Source Document (stand.songs.timeline_meta)
# Move สืบทอดจาก models/stand/rehearsal_schemas.py และเพิ่มฟิลด์ทางเลือก:
#   retrigger: bool = False  (False = ปกติ; True = สั่งท่าจังหวะซ้ำแม้สถานะอุปกรณ์เดิม เช่น ตบมือ/ชูซ้ำ)

class TargetSelector(BaseModel):
    """Mutually exclusive selector (ตรวจใน Pydantic validator):
    - type == 'global'  -> zone_id is None and seats == []
    - type == 'zone'    -> zone_id is not None and seats == []
    - type == 'seats'   -> zone_id is None and len(seats) >= 1 (ไม่ซ้ำ)
    """
    type: Literal["global", "zone", "seats"]
    zone_id: int | None = None
    seats: list[str] = Field(default_factory=list)   # ["row,col"]

class BaseStateClip(BaseModel):
    """Primitive 1: Persistent State บนแทร็กโค้ดภาพหลัก (เรียงต่อกันไม่มีช่องว่างเริ่มจาก beat 0)"""
    id: str                                          # ID ถาวรต่อคลิป (UUID หรือ deterministic legacy ID)
    duration_beats: int = Field(ge=1, le=512)
    signal: str = Field(min_length=1, max_length=500)
    kind: SignalKind = "นับ"
    line: int | None = Field(default=None, ge=1)
    highlight: str = ""
    movement_confirmed: bool = True
    # เฉพาะที่นั่งที่ออกคำสั่ง ณ ต้นคลิปนี้ (ที่นั่งที่ไม่ระบุ = ค้างสถานะจากคลิปก่อนหน้า)
    moves: dict[str, list[Move]] = Field(default_factory=dict)
    targets: dict[str, str] = Field(default_factory=dict)

class WaveSpec(BaseModel):
    direction: Literal[
        "left_to_right", "right_to_left",
        "bottom_to_top", "top_to_bottom",
        "center_out", "edges_in",
    ]
    step_beats: int = Field(default=1, ge=1, le=16)
    hold_mode: Literal["until_clip_end", "fixed_beats"] = "until_clip_end"
    hold_beats: int | None = Field(default=None, ge=1, le=64)  # บังคับไม่ None เมื่อ fixed_beats; None เมื่อ until_clip_end

class OverlayClip(BaseModel):
    """Primitive 2: Temporary Overlay บนแทร็กท่าเสริม (มีผลเฉพาะช่วงคลิป จบแล้วคืนค่า Base อัตโนมัติ)"""
    id: str                                          # UUID ถาวรต่อคลิป
    start_beat: int = Field(ge=0)
    duration_beats: int = Field(ge=1, le=512)
    label: str = ""
    target: TargetSelector                           # Compiler อ่านจาก clip.target เสมอ
    move: Move                                       # ท่าหรือหน้าสีชั่วคราวในช่วงคลิปนี้
    wave: WaveSpec | None = None                     # ถ้ามี จะกระจายเวลาเริ่มตามลำดับแถว/หลัก
    is_continuation: bool = False                    # ครึ่งหลังของ non-wave Split ตาม §4.2

class OverlayTrack(BaseModel):
    id: str                                          # UUID ถาวรต่อแทร็ก
    name: str = Field(min_length=1, max_length=120)
    order_index: int = 0                             # ลำดับความสำคัญ (ค่าน้อยอยู่ล่าง ค่ามากอยู่บน; tie-break ด้วย id)
    default_target: TargetSelector = Field(default_factory=lambda: TargetSelector(type="global"))
    # ⚠️ default_target เป็น UI authoring template ตอนสร้างคลิปใหม่เท่านั้น — Compiler ไม่ใช้เป็น fallback
    muted: bool = False
    sync_locked: bool = True                         # ล็อกซิงก์เวลากับ Ripple Edit หรือไม่
    clips: list[OverlayClip] = Field(default_factory=list)

class LyricTimelineBlock(BaseModel):
    """Primitive 3: Discrete Signal / Lyric Event (เวลาคำร้องหรือคิวกลอง ไม่แก้สถานะมือ)"""
    id: str
    start_beat: int = Field(ge=0)
    duration_beats: int = Field(ge=1, le=512)
    kind: SignalKind = "คำร้อง"
    line_no: int | None = Field(default=None, ge=1)
    text: str = ""
    highlight: str = ""

class SongSectionMarker(BaseModel):
    """Visual/structural label บนไทม์ไลน์เท่านั้น — ไม่สร้างจุดตัดเฟรมและไม่แก้สถานะมือ"""
    id: str
    label: str = Field(min_length=1, max_length=80)
    start_beat: int = Field(ge=0)
    duration_beats: int = Field(ge=1, le=1024)
    color_key: Literal["red", "amber", "blue", "purple", "slate"] = "slate"

class TimelineSourceDoc(BaseModel):
    schema_version: Literal[1] = 1
    ticks_per_beat: Literal[1] = 1
    main_clips: list[BaseStateClip] = Field(default_factory=list)
    lyric_blocks: list[LyricTimelineBlock] = Field(default_factory=list)
    lyric_sync_locked: bool = True
    overlay_tracks: list[OverlayTrack] = Field(default_factory=list)
    sections: list[SongSectionMarker] = Field(default_factory=list)

class SavedPattern(BaseModel):
    """คลังแพทเทิร์นของผังใน stand.layouts.saved_patterns (Copy-on-Apply Snapshot ไม่ใช่ live reference)"""
    id: str
    name: str = Field(min_length=1, max_length=120)
    category: str = ""
    moves: dict[str, list[Move]] = Field(default_factory=dict)
    targets: dict[str, str] = Field(default_factory=dict)
    created_at: str
```

---

## 4. Two-Register Reducer และกฎป้องกันคำสั่งซ้ำ / คืนค่าที่ถูกต้อง (ADR-018)

จาก `backend/core/stand/rehearsal.py`, `Move` (`{action, hand, item, state, appearance, visible, retrigger}`) มีธรรมชาติเป็น **Hybrid (Edge-Triggered Instruction + Absolute Persistent Hand State)**:
- `(hand, item, state, appearance, visible)` กำหนด **Absolute Resulting State** ที่ค้างใน `held[hand]` จนกว่าจะมีคำสั่งใหม่มาทับมือข้างนั้น (หรือ `"สองมือ"` ล้างมือเดี่ยวทั้งสองข้าง และมือเดี่ยวล้าง `"สองมือ"` ตรงกับ `rehearsal.py:128-131`)
- `action` เป็น **Edge-Triggered Instruction** ที่แสดงให้นักเรียนปฏิบัติทุกครั้งที่ `cue.moves[seat]` ไม่ว่าง (เมื่อว่าง `seat_sheet()` จะแสดง `"ค้างท่าเดิม"`)

### 4.1 Two-Register Reducer ต่อที่นั่ง

1. เริ่มที่ beat 0 ด้วย `base_held = {}` และ `effective_held = {}`. อัปเดต `base_held` เฉพาะต้น `BaseStateClip` แม้มี overlay ปิดบัง. การลงมือเดี่ยวล้างช่อง `"สองมือ"` และการลง `"สองมือ"` ล้างสองช่องมือเดี่ยว ตาม `rehearsal.py`.
2. ทุกช่วง `[start, end)` ตั้ง `desired_held` จากฐานและ overlay ที่ชนะตาม §5.4. ถ้า overlay ที่ชนะใช้มือเดี่ยวจะล้างช่องฐาน `"สองมือ"` แต่เก็บมือเดี่ยวฝั่งตรงข้ามที่ยังมีผล. คำนวณจาก overlay ที่ยังทำงานทั้งหมดพร้อมกันที่ขอบนั้นโดยตรง.
3. สร้าง `emitted_moves` ให้ replay ด้วยกฎข้อ 1 จาก `effective_held` แล้วได้ `desired_held`. สถานะว่างและคำสั่งซ่อนสังเคราะห์ถือว่าเท่ากันในการเปรียบเทียบนี้. **ค่าที่ค้างเปลี่ยนได้โดยไม่มี authored edge** เช่น overlay ชั้นล่างกลับมามีผล จึงต้องส่งคำสั่งสังเคราะห์เมื่อจำเป็น.
   - เก็บ authored edge ของฐานที่เห็นผลหรือ overlay ที่ชนะ ณ ต้นคลิป/กลุ่มเวฟ เว้นแต่เป็น continuation หรือเป็นคำสั่งที่ `item != ""`, `retrigger == False` และทั้ง action กับ (item, state, appearance, visible) ตรงกับสถานะก่อนหน้า. Action-only, action ที่เปลี่ยน และ `retrigger=True` ต้องออกคำสั่งแม้สีเท่าเดิม. การ hydrate ตั้ง `retrigger=True` สำหรับทุก legacy move ตาม §6.
   - ถ้า `desired_held` เป็นสองมือ ให้ส่งเฉพาะคำสั่งสองมือเมื่อค่าเปลี่ยนหรือมี edge ที่ต้องรักษา. ถ้าเป็นมือเดี่ยว ให้ส่ง edge ที่ต้องรักษาหรือคำสั่งตั้งค่าสำหรับมือที่เปลี่ยน และคำสั่งซ่อนสำหรับมือเดี่ยวที่หาย. การส่งมือเดี่ยวล้างสถานะสองมือเดิมอยู่แล้ว. หากจากสองมือกลายเป็นว่างทั้งคู่ ให้ส่งคำสั่งซ่อนสองมือครั้งเดียว.
   - คำสั่งตั้งค่าสังเคราะห์ใช้ `action="กลับท่าหลัก"` สำหรับค่าจากฐาน หรือ `action="กลับท่าเสริม"` สำหรับค่าจาก overlay ที่ยังมีผล. คำสั่งซ่อนสังเคราะห์ใช้ `action="เก็บท่า", item="", state="", appearance="", visible=False`. ส่งได้ไม่เกินหนึ่งคำสั่งต่อมือและห้ามมี `"สองมือ"` พร้อมมือเดี่ยว.
4. เก็บสถานะที่ได้เป็น `effective_held` สำหรับช่วงถัดไป. จบที่ `total_beats` โดยไม่สร้าง cue ปิดท้ายเพิ่ม.

**ตัวอย่างที่ต้องได้ตรงกัน:** ฐานถือป้ายสองมือ และมี overlay ซ้าย `[0,2)` กับ overlay ขวา `[0,4)` ในเพลง 6 บีต. Beat 0 ส่งซ้ายและขวา. Beat 2 ส่งซ่อนซ้ายเท่านั้นและคงขวา. Beat 4 ส่งคืนป้ายสองมือหนึ่งครั้ง. ถ้ามี clip ใหม่เริ่มที่ beat 2 ให้คำนวณผลของช่วงใหม่ทั้งช่วงก่อน emit โดยไม่มีคำสั่งคืนฐานแทรก.

### 4.2 กฎการตัดต่อ NLE 6 ข้อ (Editor + Compiler)
1. **`Split (✂)` บน `BaseStateClip`:** หั่นคลิป $A$ ยาว $d$ ที่บีตย่อย $k$ ($1 \le k < d$) ออกเป็น $A_1$ (ยาว $k$) และ $A_2$ (ยาว $d - k$):
   - $A_1$ คง `moves` และ `targets` เดิมทั้งหมด
   - $A_2$ ตั้ง **`moves = {}`** (ค้างท่าต่อเนื่องจาก $A_1$) และคง `targets` ภาพสีเป้าหมายไว้
2. **`Duplicate` บน `BaseStateClip`:** คลิปสำเนา $A_{\text{copy}}$ snapshot สถานะ `base_held` ล่าสุดของทุกที่นั่ง ณ ท้ายคลิป $A$ เพื่อให้ได้ภาพเต็มเหมือนต้นฉบับ และให้ Delta Normalization ตัดคำสั่งซ้ำเฉพาะเมื่อวางติดกับสถานะเดียวกัน
3. **`Merge` คลิปฐานติดกัน:** รวมได้เมื่อคลิปหลังไม่มี `moves`, cue metadata (`signal/kind/line/highlight/movement_confirmed`) และ `targets` ตรงกัน และความยาวรวมไม่เกิน `512`. เก็บ ID คลิปแรก. หากคลิปหลังมี authored move แม้เป็นที่นั่งที่คลิปแรกไม่สั่ง ให้ปฏิเสธ Merge และคงเอกสารเดิมเพื่อไม่เลื่อนคำสั่งหรือทำสัญญาณหาย.

4. **`Trim` บน `BaseStateClip` / `OverlayClip`:** ปรับเฉพาะ `duration_beats` (และ `start_beat` เมื่อลากขอบซ้าย) โดยไม่แตะต้อง `moves`
5. **`Auto-Chunking (> 128 บีต)` ใน Compiler:** ก้อนแรกเก็บ `beats = 128` พร้อม `emitted_moves` จริง ส่วนก้อนต่อเนื่องทุกก้อนตั้ง **`moves = {}`** (คง `signal/kind/line/highlight/targets`) เพื่อให้นักเรียนเห็น `"ค้างท่าเดิม"` เสมอ
6. **`Split (✂)` บน `OverlayClip` & `Bake Wave`:**
   - **`OverlayClip` ปกติ (`wave == None`):** หั่นเป็น `[start, split)` และ `[split, end)` โดยให้ครึ่งหลัง `is_continuation=True` และคง `target` และ `move` เดิมทั้งชุด. Continuation ใช้ได้เมื่อคลิปก่อนหน้าบนแทร็กเดียวกันอยู่ติดกันและมี target/move เดียวกันโดยไม่มี wave ทั้งคู่. เมื่อแก้ให้หลุดเงื่อนไขต้องยกเลิก continuation อย่างชัดเจนก่อน (payload ที่ผิดปฏิเสธ `422`). Continuation สร้างสถานะตามปกติและไม่สร้าง authored edge ที่รอยต่อ.
   - **`OverlayClip` แบบเวฟ (`wave != None`):** **ไม่อนุญาตให้หั่นครึ่งโดยตรง** ผู้ใช้ต้องปรับขอบคลิป หรือกด **"แตกเวฟเป็นคลิปแยก (Bake Wave)"** — เนื่องจาก 1 `OverlayTrack` ห้ามคลิปซ้อนทับกัน การ `Bake Wave` จะจัดคลิปย่อยที่ทำงานพร้อมกันลง **แทร็ก `OverlayTrack` ใหม่จำนวนน้อยที่สุดที่ไม่ซ้อนทับกัน** (เลือกแทร็กว่างแรกตามลำดับ start beat/group, แทนที่คลิปเดิมและรักษาลำดับความสำคัญเทียบแทร็กอื่น. ถ้าเกิน `16` ให้ปฏิเสธก่อนแก้เอกสาร)

---

## 5. อัลกอริทึมคอมไพล์แบบกำหนดแน่นอน (Deterministic Compiler Contract)

โมดูลที่ต้องให้ผลลัพธ์ตรงกันตาม §5.7
- **Authoritative (Python):** `backend/core/stand/timeline_compiler.py` (`hydrate_legacy_sheet_to_timeline`, `compile_timeline`, `analyze_show_transitions`)
- **Preview (TypeScript):** `frontend/src/lib/stand/timelineCompiler.ts`

### 5.1 Exact Boundary Cut Sources & Beat Slicing (ปิด Finding #4)
1. `total_beats = sum(c.duration_beats for c in doc.main_clips)` (ถ้า `main_clips` ว่าง คืน `cues = [], frames = []` พร้อม error `EMPTY_TIMELINE`)
2. รวบรวม **จุดตัดบีตทั้งหมด (Cut Points)** ในช่วงปิด `[0, total_beats]` จากแหล่งข้อมูลต่อไปนี้เท่านั้น (เฉพาะที่ clamp อยู่ใน `[0, total_beats]`):
   - ขอบเพลง: `0` และ `total_beats`
   - ขอบของทุก `BaseStateClip`: `0, d_0, d_0 + d_1, ...`
   - ขอบ `[sub_start, sub_end)` ของทุก `OverlayClip` ที่ขยายเวฟแล้วบน `OverlayTrack` ที่ `muted == False` (ไม่รวมคลิปที่ `start_beat >= total_beats`)
   - ขอบ `[start_beat, start_beat + duration_beats)` ของทุก `LyricTimelineBlock` (ไม่รวมบล็อกที่ `start_beat >= total_beats`)
   - *หมายเหตุ:* `SongSectionMarker` **ไม่สร้างจุดตัดบีต**
3. เรียงจุดตัดที่ไม่ซ้ำจากน้อยไปมากได้ช่วงย่อย $[b_m, b_{m+1})$ หากช่วงใดยาว `> 128` บีตให้แบ่งย่อยทีละ `128` บีต (`Auto-Chunking`)
4. คำนวณเวลาทุกช่วงด้วย `start_ms = beat_to_ms(b_m, bpm)`, `end_ms = beat_to_ms(b_{m+1}, bpm)`, `duration_ms = end_ms - start_ms`

### 5.2 Wave Expansion (รวม Reversed Directions & Sparse Targets)
1. หาชุดที่นั่งเป้าหมายจริงจาก `clip.target` (ตัดที่นั่งที่ถูกบล็อกหรือนอกผังออก); overlay ที่ไม่มี wave ใช้กลุ่มเดียวช่วง `[start, end)` แล้ว clamp/ตรวจช่วงว่างเหมือนกัน:
   - หากชุดที่นั่งเป้าหมายว่าง → ออก warning `EMPTY_TARGET` (`severity = "warning"`) และข้ามการขยายเวฟ
2. แปลงพิกัดแต่ละที่นั่งเป็นพิกัดสายตาสตาฟ (เคารพทิศทางของ layout):
   - `vx = col` ถ้า `layout.col_direction == "left_to_right"` มิฉะนั้น `cols - 1 - col`
   - `vy = row` ถ้า `layout.row_direction == "bottom_to_top"` มิฉะนั้น `rows - 1 - row`
3. คำนวณคีย์การจัดอันดับแบบจำนวนเต็ม (ไม่ใช้ float):
   - `left_to_right`: `rank = vx` (น้อย→มาก)
   - `right_to_left`: `rank = -vx` (น้อย→มาก)
   - `bottom_to_top`: `rank = vy` (น้อย→มาก)
   - `top_to_bottom`: `rank = -vy` (น้อย→มาก)
   - `center_out` (แกนนอนอ้างอิง bounding box ของชุดที่นั่งเป้าหมาย): `mid2 = min(vx) + max(vx)`, `rank = abs(2 * vx - mid2)` (น้อย→มาก)
   - `edges_in` (แกนนอนอ้างอิง bounding box ของชุดที่นั่งเป้าหมาย): `mid2 = min(vx) + max(vx)`, `rank = -abs(2 * vx - mid2)` (น้อย→มาก)
4. **Dense Grouping สำหรับ Sparse Targets:** นำค่า `rank` ที่ไม่ซ้ำและมีอยู่จริงในชุดที่นั่งเป้าหมายมาเรียงจากน้อยไปมากแล้วแมปเป็นดัชนีติดกัน $g = 0, 1, \dots, G-1$ (ไม่มีช่องว่างบีตเปล่าในโซนที่กระจายตัว):
   - `sub_start = clip.start_beat + g * step_beats`
   - `sub_end = clip_end` เมื่อ `hold_mode == "until_clip_end"` หรือ `min(clip_end, sub_start + hold_beats)` เมื่อ `hold_mode == "fixed_beats"`
   - ถ้า `clip.duration_beats <= (G - 1) * step_beats` ออก `WAVE_TOO_SHORT` หนึ่งรายการต่อคลิป. Clamp แต่ละขอบกับความยาวเพลงและ **ทิ้งกลุ่มที่ `sub_start >= sub_end` หลัง clamp ก่อนสะสม cut points หรือ evaluate**. เช่น เพลง 8 บีต, wave `[0,2)`, 2 กลุ่ม, step 3 → ได้กลุ่มแรก `[0,2)`, warning หนึ่งรายการ และไม่มี cut ที่ beat 3.

### 5.3 Lyric / Signal Precedence & Tails
- `LyricTimelineBlock` ภายในเพลงเดียวกันห้ามซ้อนทับกัน (`start_a < end_b and start_b < end_a`) → หากพบออก `LYRIC_OVERLAP` และใช้ผล preview ว่างตาม §5.4
- สำหรับแต่ละช่วง $[b_m, b_{m+1})$ ที่อยู่ภายใต้ `BaseStateClip` $B$:
  - หากมี `LyricTimelineBlock` $L$ ครอบช่วง $[b_m, b_{m+1})$: ใช้ `signal = L.text or B.signal`, `kind = L.kind`, `line = L.line_no`, `highlight = L.highlight`
  - มิฉะนั้น: สืบทอด `B.signal`, `B.kind`, `B.line`, `B.highlight`
  - สำหรับช่วงต่อเนื่อง (auto-chunk หรือจุดตัดกลางคลิปจาก overlay): คงค่า `signal/kind/line/highlight` ที่ครอบช่วงนั้นไว้ครบถ้วนเพื่อไม่ให้ใบเพลงและคิวกลองว่าง

### 5.4 Track Precedence, Conflicts, Muted & Out-of-Range Policy
- **ภายใน `OverlayTrack` เดียวกัน (`muted == False`):** ห้ามคลิปซ้อนทับเวลา (`start_a < end_b and start_b < end_a`) → error `TRACK_OVERLAP` (`severity = "error"`)
- **ผลของช่วงซ้อนทับภายในแทร็กเดียวหรือ lyric overlap:** รวบรวม error ของคู่ที่ซ้อนทับ (แต่ละคู่ครั้งเดียว เรียงตาม §5.7) แล้วคืน `cues=[]` และ `frames=[]` สำหรับเพลงนี้โดยไม่ evaluate ช่วง. เก็บ source draft ได้, Studio แสดง issues และปิด playback/publish จนแก้. เช่น lyric `[0,4)` กับ `[2,5)` → `LYRIC_OVERLAP` และ preview ว่าง. ข้าม muted tracks ในการตรวจนี้.
- **ข้ามแทร็ก (`muted == False`):** เลือก overlay ที่ชนะต่อที่นั่งตาม `(order_index,id)` จากมากไปน้อย. รับมือเดี่ยวเมื่อช่องนั้นยังว่าง, รับสองมือเมื่อทั้งสองช่องยังว่าง. ตัดคำสั่งแพ้ทั้งรายการและรายงานคู่ที่ชนกับผู้ชนะ. ใช้เฉพาะผู้ชนะคำนวณ `desired_held`
  - มือคนละข้างและไม่มี `"สองมือ"`: ผสานได้ถูกต้อง
  - `OverlayClip` ทับ `BaseStateClip`: `OverlayClip` ชนะชั่วคราวและคืนค่าตาม §4.1 (ไม่ใช่ error)
  - `OverlayClip` สองตัวจากคนละแทร็กชนกันบนที่นั่งเดียวกัน + มือข้างเดียวกัน (หรือมี `"สองมือ"`): **แทร็กที่มาทีหลังในการเรียง `(order_index, id)` (ค่า `order_index` สูงสุด, หากเท่ากันใช้ `id` มากสุดตามตัวอักษร) ชนะในภาพพรีวิว** พร้อมออก error `HAND_CONFLICT` (`severity = "error"`, บล็อก publish)
- **Muted Track (`muted == True`):** ไม่ร่วมในการแบ่งช่วงบีตหรือออกคำสั่ง; หากมีคลิปอยู่ในแทร็กที่ปิดเสียงออก warning `TRACK_MUTED` (`severity = "warning"`, ไม่บล็อก publish)
- **Out-of-Range Clips (เมื่อแทร็ก `sync_locked == False` หรือเพลงสั้นลง):**
  - ยื่นเกินบางส่วน (`start_beat < total_beats < end_beat`): ตัดช่วงประมวลผลเหลือ `[start_beat, total_beats)` + warning `CLIP_TRUNCATED` (`severity = "warning"`)
  - อยู่นอกเพลงทั้งก้อน (`start_beat >= total_beats`): ไม่ร่วมประมวลผล + **error `CLIP_OUT_OF_RANGE` (`severity = "error"`, บล็อก publish)** ต้องเลื่อน/ลบหรือปิดเสียงแทร็กก่อนเผยแพร่. ใช้กฎ truncate/out-of-range เดียวกันกับ lyric blocks โดยไม่มีตัวเลือก mute

### 5.5 การตรวจอุปกรณ์ สีเป้าหมาย (`targets`) และ Bar Alignment
- **อุปกรณ์/มือ:** ใช้กฎเดียวกับ `rehearsal.py::resolve()`. ถ้าคำสั่งฐานของที่นั่งเดียวกันซ้ำมือหรือมีมือเดี่ยวพร้อมสองมือ ให้รายงาน `HAND_DUPLICATE` และข้ามคำสั่งฐานของที่นั่งนั้นที่ขอบนี้. รายงาน `EQUIPMENT_MISMATCH` และข้าม move ที่ item/state/holding ไม่ถูกต้องก่อนใช้ reducer. ทั้งสองเป็น error ที่บล็อก publish. คิวฐานที่ `movement_confirmed=False` สร้าง error แม้มี overlay.
- **สีเป้าหมาย (`BaseStateClip.targets`):**
  - สำหรับที่นั่งที่ **ไม่ถูก `OverlayClip` ทับอยู่** ในช่วงนั้น: สีที่แสดงจริงต้องตรงกับ `targets[seat]` มิฉะนั้นออก error `TARGET_MISMATCH` (`severity = "error"`)
  - สำหรับที่นั่งที่ **กำลังถูก `OverlayClip` ทับอยู่** ในช่วงนั้น: **ระงับ error `TARGET_MISMATCH` ชั่วคราว** ตลอดช่วง overlay (เพราะ overlay จงใจเปลี่ยนสีชั่วคราว) และกลับมาตรวจตามปกติทันทีเมื่อ overlay จบ
- **Bar Alignment:** หาก `total_beats % beats_per_bar != 0` ออก **`BAR_ALIGNMENT_WARNING` (`severity = "warning"`, ไม่บล็อก publish)**

### 5.6 กฎ Ripple Edit & Rolling Trim
- **Ripple Edit** เมื่อแก้ความยาวหรือแทรก/ลบคลิปบน `main_clips` ช่วง $[s^*, e^*)$ ด้วยค่าเปลี่ยน $\Delta \in \mathbb{Z}$ บีต ณ จุดอ้างอิง $P = e^*$ กระทำกับทุกบล็อก $[s, e)$ บนแทร็กที่ `sync_locked == True` (รวม `lyric_blocks` เมื่อ `lyric_sync_locked == True`):
  - **ก่อนช่วงแก้** ($e \le s^*$ หรือ $e \le P$ เมื่อ $\Delta > 0$): คงเดิม $[s, e)$
  - **หลังจุดอ้างอิง** ($s \ge P$): เลื่อนเป็น $[s + \Delta, e + \Delta)$ (รับประกัน $s + \Delta \ge s^* \ge 0$)
  - **คร่อมช่วงที่แก้** ($s < P$ และ $e > \min(P, P + \Delta)$): หาก $\Delta > 0$ ขยายเป็น $[s, e + \Delta)$; หาก $\Delta < 0$ หดส่วนทับซ้อน $r = \max(0, \min(e, P) - \max(s, P + \Delta))$ เหลือความยาว $d' = (e - s) - r$ เริ่มที่ $s' = \min(s, P + \Delta) \ge 0$ (หาก $d' \le 0$ ลบคลิปย่อยนั้นใน Undo snapshot เดียวกัน)
- **Rolling Trim** ระหว่างขอบติดกันของ `main_clips[i]` และ `main_clips[i+1]`: ปรับซ้าย $+\Delta$, ขวา $-\Delta$ (บังคับทั้งสองฝั่ง $\ge 1$ บีต) ความยาวรวมคงเดิม แทร็กอื่นไม่ขยับ

### 5.7 Structured Output, Issue Schema & Canonical Comparison
```python
class CompiledIssue(BaseModel):
    severity: Literal["error", "warning"]            # เฉพาะ "error" ที่บล็อก publish
    code: str                                        # เช่น HAND_CONFLICT, CLIP_OUT_OF_RANGE, BAR_ALIGNMENT_WARNING
    slice_index: int | None = None
    beat: int | None = None
    seat: str | None = None                          # "row,col" หรือ None
    track_ids: list[str] = Field(default_factory=list)
    message: str

class CompiledCue(BaseModel):
    start_beat: int
    duration_beats: int                              # 1..128 เสมอ
    start_ms: int
    duration_ms: int
    signal: str
    kind: SignalKind
    line: int | None
    highlight: str
    movement_confirmed: bool
    moves: dict[str, list[Move]]
    targets: dict[str, str]

class CompiledTimeline(BaseModel):
    total_beats: int
    total_ms: int
    pre_roll_ms: int
    cues: list[CompiledCue]
    frames: list[dict[str, str]]                     # สีที่แสดงจริงต่อที่นั่งในแต่ละช่วง
    issues: list[CompiledIssue]                      # cap ที่ 200 รายการ
    truncated_issues_count: int = 0
    has_errors: bool                                 # ประเมินจาก issues ทั้งหมดก่อนตัดรายการ
```
- **Deterministic Ordering:** พิกัดเรียงตาม `(row, col)` ตัวเลข, มือเรียง `("ซ้าย", "ขวา", "สองมือ")`, แทร็กเรียง `(order_index, id)`, `issues` เรียง `(0 if severity=="error" else 1, slice_index ?? -1, beat ?? -1, row ?? -1, col ?? -1, code, tuple(track_ids))`
- **Canonical Comparison (Python ↔ TS):** เปรียบเทียบค่า JSON หลัง parse โดยไม่สนลำดับ object keys/การ escape อักขระ แต่ array order, Unicode string, null และค่าจำนวนเต็มต้องตรงกัน. เรียง ID และข้อความแบบ Unicode code points โดยไม่ใช้ locale. ถ้าคีย์เรียง issues เท่ากันใช้ `message` เป็นตัวตัดสินและใช้ข้อความเดียวกันทั้งสองภาษา.

---

## 6. Source vs Derived Output, Hydration & Legacy Compatibility

1. **One-way compilation:** เพลง v1 ใช้ `TimelineSourceDoc` และ metadata เพลงเป็น authored input. `stand.frames` เป็น projection ณ การเขียน source ล่าสุดและเปลี่ยนพร้อม source ใน transaction เดียว. Draft GET/preview/print และ publish คอมไพล์จาก source กับ dependency ปัจจุบันตาม [DATA-MODEL.md §6.1](DATA-MODEL.md#61-standsongs-ใบเพลงโค้ด). ปิด direct per-frame writes สำหรับ v1. การ recompile draft ไม่เปลี่ยน release.
2. **Read-only hydration:** เพลง legacy (`timeline_meta == {}`) project หนึ่ง `Cue` เป็นหนึ่ง `BaseStateClip` (`id="legacy-clip-{song_id}-{i}"`, `i` เป็นลำดับคิวเริ่มจาก 0). คง effective beats (รวม default beats เดิม), `movement_confirmed`, `targets` และ cue metadata เดิม. ไม่สร้าง lyric block ซ้ำเมื่อข้อมูลอยู่ที่คลิปฐาน. ตั้ง `retrigger=True` สำหรับทุก authored move ของ 030 เพื่อรักษาขอบแม้ item, action และ state ซ้ำกัน. เช่นคิว 0 และ 1 ต่างสั่ง `พลิก` มือขวาด้วยอุปกรณ์และหน้าเดียวกัน → ทั้งสองคิวต้องมี move หลัง hydrate และ compile. GET คง legacy `sheet/frames/issues` ตาม [API-SPEC.md §4.14](API-SPEC.md#414-rehearsal-studio--student-review-rehearsal_routerpy--active-api-surface) และไม่เขียน DB.
3. **Conversion boundary:** การแปลงถาวรเกิดในการ NLE PUT ครั้งแรกที่ผ่าน OCC, validation และเพดาน §7.2. หาก project โดยไม่เสียข้อมูลไม่ได้หรือเกินเพดาน ให้ระบุเหตุผลผ่าน `timeline_upgrade_blocker` และคืน legacy response ได้ตามปกติ. หากตรวจพบใน save ให้ปฏิเสธ `422` (ขนาด request ใช้ `413`) โดยคง `timeline_meta == {}`, version และ release ไว้. ห้ามตัดข้อมูลเพื่อให้ผ่านเพดาน. เมื่อ source v1 ถูกบันทึกแล้ว Legacy PUT (`timeline=null` หรือไม่ส่ง) ต้องได้ `409 ERR-STAND-TIMELINE-UPGRADED` ทุกกรณี. ไม่มี downgrade flag.
4. **Legacy editing:** เพลงที่ยังไม่แปลงใช้ 030-read/preview/save/publish ต่อได้ รวมเพลงที่เกินเพดาน NLE. ใช้เพดาน ingress เดิมตาม [API-SPEC.md §1](API-SPEC.md#1-conventions) และคง Legacy Drawer ให้เข้าถึงจาก Songbook. เพดานเอกสาร, compiler และ release v1 ไม่ใช้กับเส้นทาง legacy. ถ้าสร้าง legacy release ใหม่หลัง activation ให้ใช้ release identity ตาม DATA-MODEL โดยคง legacy timing.
5. **Metadata & lyrics:** PATCH ตรวจและ bump `version` ภายใน transaction เดียว. เมื่อ array `lyrics` เปลี่ยนและมีตัวอ้างอิง ให้ส่ง `lyric_line_map` จากเลข 1-based เก่าไปเลขใหม่ **ครบทุกบรรทัดที่อ้าง** แม้จำนวนบรรทัดเท่าเดิม. ใช้ identity map เมื่อแก้แค่ข้อความ, ใช้ `null` เฉพาะรายการที่ตั้งใจล้างพร้อม `clear_orphan_line_refs=true`. ตรวจปลายทางในช่วงและห้ามสองบรรทัดเก่าที่อ้าง map ไปเลขใหม่เดียวกัน. ถ้าขาดหรือผิดให้คืน `422 ERR-STAND-LYRIC-LINE-IN-USE`. Apply กับ `line/line_no` ใน v1 หรือ `Cue.line` ใน legacy โดยคง authored `signal/text/highlight`; legacy PATCH ไม่แปลงเพลง. เช่น `["A","B"] → ["B","A"]` พร้อม `{"1":2,"2":1}` ทำให้ cue อ้าง B ต่อไป.

---

## 7. Referential Integrity, Lock Order & Bounded Expansion Limits (ปิด Finding #8 & #12)

### 7.1 Referential Integrity & Unified Lock Order
- ทุก ID ภายในเอกสาร (`clip.id`, `track.id`, `lyric_block.id`, `section.id`) ต้องไม่ซ้ำกัน
- `zone_id` ต้องมีอยู่จริงใน `stand.zones` ของ `layout_id` เดียวกัน; พิกัดที่นั่งอยู่ใน `seat_keys(layout)`; `line`/`line_no` อยู่ใน `1..len(lyrics)`
- **Unified Lock Order:** ใช้ project → layout → child ตาม [API-SPEC.md §2.3](API-SPEC.md#23-การตรวจ). ใช้กับ dependency edits, save, restore, publish และ live เพื่อ serialize การตรวจอ้างอิงและการเขียน.
- **Hard Validation (`422`) vs Recoverable Editing Issues:**
  - ปฏิเสธการบันทึก (`422`): JSON ผิดสคีมา, เกินเพดาน §7.2, ID ซ้ำ, ที่นั่งนอกผัง/ถูกบล็อก, `zone_id` ไม่มีอยู่จริง, `line` เกินจำนวนบรรทัดคำร้อง
  - อนุญาตบันทึกเป็น Draft แต่บล็อก `publish` (`422 ERR-STAND-PUBLISH-BLOCKED`): `CompiledIssue` ที่ `severity == "error"` (อุปกรณ์ไม่ตรงมือ, สีไม่ตรง `targets`, `movement_confirmed == False`, มือชนกันข้ามแทร็ก, คลิปอยู่นอกความยาวเพลง)

### 7.2 Document Size, Byte & Compiler Expansion Limits (ตรวจก่อน Materialization)

| รายการ | เพดานสูงสุด | ผลเมื่อเกิน |
|---|---:|---|
| ขนาด Request Body จริงของ NLE (รวม chunked encoding) | `<= 2 MiB` ตาม API-SPEC §1 | `413 PayloadTooLargeError` |
| `lyrics` | `<= 200` บรรทัด (`<= 500` ตัวอักษร/บรรทัด) | `422 ERR-STAND-TIMELINE-LIMIT-EXCEEDED` |
| `main_clips` | `<= 256` คลิป | `422 ERR-STAND-TIMELINE-LIMIT-EXCEEDED` |
| ความยาวรวมเพลง (`total_beats`) | `<= 4,096` บีต | `422 ERR-STAND-TIMELINE-LIMIT-EXCEEDED` |
| `overlay_tracks` | `<= 16` แทร็ก (`<= 128` คลิป/แทร็ก, รวม `<= 512` คลิป) | `422 ERR-STAND-TIMELINE-LIMIT-EXCEEDED` |
| `lyric_blocks` / `sections` | `<= 256` บล็อก / `<= 32` มาร์กเกอร์ | `422 ERR-STAND-TIMELINE-LIMIT-EXCEEDED` |
| `saved_patterns` / `equipment.items` ที่ใช้ compile v1 (ต่อผัง) | `<= 64` แพทเทิร์น / `<= 64` ชนิด | `422` |
| จำนวนช่วงหลังคอมไพล์ (`max_compiled_slices`) | `<= 1,024` ช่วง (หลัง slicing + auto-chunk) | `422 ERR-STAND-TIMELINE-LIMIT-EXCEEDED` |
| ปริมาณงานคอมไพล์รวม | `<= 250,000` seat operations ตามกฎด้านล่าง | `422 ERR-STAND-TIMELINE-LIMIT-EXCEEDED` |
| จำนวน `issues` ที่คืน | `<= 200` รายการ + `truncated_issues_count` + `has_errors` | ตัดตามลำดับ §5.7 โดยคงผลบล็อก publish |
| ขนาด release JSON จาก v1 | `<= 4 MiB` (UTF-8 JSON compact และตรวจก่อนเขียน DB) | `422 ERR-STAND-TIMELINE-LIMIT-EXCEEDED` |

- ใช้งบรวมเดียวทั้ง Python และ TypeScript โดยคิด (1) หนึ่ง op ต่อ candidate seat ของ overlay ที่จะ resolve ก่อนกรองหรือขยาย wave, (2) `active_seats × compiled_slices`, และ (3) หนึ่ง op ต่อ seat ของ overlay interval สำหรับทุก slice ที่ interval นั้นมีผล **ก่อนตัดผู้แพ้**. รวม candidate sets แบบ global/zone/seats โดยใช้จำนวนจาก geometry/zone/selector ก่อนสร้างชุด. กันงบ (1) ก่อน resolve แต่ละ clip, กันงบ (2) และ (3) จากขอบช่วงก่อนสร้าง frames หรือ evaluate overlays. เมื่อจะเกินให้หยุดด้วย limit error และไม่มีผลบางส่วน. หากเกินตอน recompile draft ที่บันทึกแล้วหลัง dependency เปลี่ยน ให้ GET คืน source กับผล preview ว่างและ structured limit error เพื่อให้ยังแก้ไขได้; save/publish ที่เกินเพดานคืน `422`. การตัดรายการ issues ใช้ `has_errors` ที่สะสมจากผลทั้งหมด จึงไม่มีการ publish ผ่านเพราะ error ถูกตัด.

---

## 8. Shared Golden JSON Fixtures (`stand_timeline_golden.json`)

ไฟล์ทดสอบกลาง: `backend/tests/fixtures/stand_timeline_golden.json` (โหลดร่วมกันโดย `pytest` ใน Phase 1 และเพิ่ม `vitest` ฝั่ง TypeScript ตั้งแต่ Phase 2 เป็นต้นไป) ต้องตรวจ Canonical JSON ของ `CompiledTimeline` ตรงกัน 100% อย่างน้อยตามเคสหลักและกรณีขอบด้านล่าง:

1. **Legacy Hydration & Round-Trip** — แปลงเพลง `030` (`timeline_meta == {}`) พร้อม `movement_confirmed=False`, `targets` ซ้ำกันแต่ `signal` ต่างกัน, null/default beats, และ authored action-only/อุปกรณ์มี item ที่สั่งท่าเดิมซ้ำแต่ยัง emit ทุกขอบ
2. **Exact Half-ms Timing Ties** — `1 beat @ 192 BPM → 313 ms` ตรงกันทั้ง Python และ TypeScript
3. **Split & Auto-Chunk Timing Invariance** — `3 beats @ 180 BPM = 1,000 ms` เท่ากันทั้งแบบ 1 คลิป และแบบหั่น 3 คลิป `[0..333, 333..667, 667..1000]`
4. **Split Persistent Clip** — หั่น `BaseStateClip` แล้วครึ่งหลัง `moves = {}` ไม่สร้างคำสั่งซ้ำ
5. **Split `retrigger=True` Overlay Clip** — ครึ่งหลัง `is_continuation = True` ไม่ยิงคำสั่งซ้ำที่รอยต่อ
6. **Temporary Zone Overlay + State Restoration** — `OverlayClip` ทับ `BaseStateClip` ชั่วคราวและคืนค่าเดิมอัตโนมัติ ณ บีต `end`
7. **Two-Hand (`"สองมือ"`) Interruption & Restoration** — single-hand overlay ทับ `"สองมือ"` และคืนค่า `"สองมือ"` ครบเมื่อ overlay จบ
8. **Overlay-to-Overlay Boundary & Target Suppression** — `O1` ต่อ `O2` ทันทีไม่คืนค่า Base คั่นกลาง และไม่แจ้ง `TARGET_MISMATCH` บนที่นั่งที่ overlay ทับอยู่
9. **Multi-Zone Dual-Hand Merge** — แทร็กซ้าย + แทร็กขวาบนที่นั่งเดียวกันผสานได้ถูกต้อง
10. **Multi-Zone Same-Hand & Equal-`order_index` Tie-Break Conflict** — แทร็กชนะตาม `(order_index, id)` สูงสุด พร้อม `HAND_CONFLICT` error
11. **Wave Domino, Pulse, Reversed Layout & Sparse Zone** — ขยายเวฟ `until_clip_end`, `fixed_beats`, `center_out`/`edges_in` บนโซนกระจายตัวและ layout กลับทิศ + `WAVE_TOO_SHORT`
12. **Lyric Block Precedence, Overlap & Tails** — `LyricTimelineBlock` แทนที่ signal ฐาน, คงค่าบนช่วงต่อเนื่อง, และแจ้ง `LYRIC_OVERLAP` เมื่อซ้อนกัน
13. **Muted Track, Truncated Clip & Out-of-Range Clip** — `TRACK_MUTED` (warning), `CLIP_TRUNCATED` (warning), `CLIP_OUT_OF_RANGE` (error บล็อก publish)
14. **`6/8` Meter + `count_in_beats` + Auto-Chunking (`> 128` บีต)** — `pre_roll_ms`, `BAR_ALIGNMENT_WARNING`, และ auto-chunk ก้อนต่อเนื่อง `moves = {}`

**กรณีขอบบังคับเพิ่มเติมตาม ADR-019:** wave สั้นทิ้งช่วงกลับด้านก่อนตัด beat, overlap ภายใน lyric/track คืน preview ว่าง, overlay ซ้ายและขวาที่จบต่างเวลากัน replay ได้ตรงกับ §4.1, Merge ที่เลื่อน authored move ถูกปฏิเสธ, budget รวมเกินก่อน materialization และ error หลังเพดานรายการยังบล็อก publish. กรณี editor-only (เช่น Merge) ใช้ unit test ของ editor ในเฟสที่เปิดใช้เครื่องมือนั้น.
