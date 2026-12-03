import { describe, expect, it } from 'vitest'
import type { PaletteOut, StandOut, StuntOut } from '@/types/domain'
import {
  BLANK_RGB,
  FALLBACK_RGB,
  angleForSide,
  architectureOf,
  boardToSeatLabel,
  buildAtlas,
  emptyAtlas,
  extractSeatPlate,
  gridSizeOf,
  paletteForSide,
  resolveInitialStunt,
  sideOfAngle,
  validateArchitecture,
  validateGridForArch,
  viewerUrl,
} from '@/lib/stadium'

function makeStand(overrides: Partial<StandOut> = {}): StandOut {
  return {
    id: 11,
    event_id: 1,
    name: 'โซนกลาง',
    rows: 9,
    cols: 33,
    sub_rows: 5,
    sub_cols: 5,
    seat_aspect_ratio: 1,
    row_direction: 'bottom_to_top',
    col_direction: 'left_to_right',
    row_label_style: 'alpha',
    col_label_style: 'numeric',
    row_label_prefix: '',
    col_label_prefix: '',
    blocked_seats: [],
    zones: [],
    grid_width: 165,
    grid_height: 45,
    created_at: '',
    updated_at: '',
    ...overrides,
  }
}

function makePalette(): PaletteOut {
  return {
    id: 1,
    event_id: 1,
    name: 'ชุดหลัก',
    description: null,
    is_default: true,
    colors: [
      { id: 1, code: 'R', name_th: 'แดง', hex: '#DC2626', text_color: '#FFFFFF', order_index: 0 },
      { id: 2, code: 'B', name_th: 'น้ำเงิน', hex: '#1E3A8A', text_color: '#FFFFFF', order_index: 1 },
    ],
    created_at: '',
    updated_at: '',
  }
}

function makeStunt(overrides: Partial<StuntOut> = {}): StuntOut {
  return {
    id: 101,
    event_id: 1,
    stand_id: 11,
    side: 'A',
    code: 'S01',
    title: 'ฉากแรก',
    section: null,
    notes: null,
    order_index: 1,
    status: 'draft',
    is_main: false,
    grid_width: 165,
    grid_height: 45,
    reference_image_path: null,
    reference_transform: null,
    thumbnail_path: null,
    created_at: '',
    updated_at: '',
    ...overrides,
  }
}

describe('stadium architecture', () => {
  it('derives 165×45 from the default 33×9 stand with 5×5 plates', () => {
    const arch = architectureOf(makeStand())
    expect(gridSizeOf(arch)).toEqual({ width: 165, height: 45, boards: 297 })
    expect(arch.rowDirection).toBe('bottom_to_top')
    expect(arch.colDirection).toBe('left_to_right')
    expect(arch.sidePadCols).toBe(4)
  })

  it('supports non-square plates and a different number of rows', () => {
    const arch = architectureOf(
      makeStand({ cols: 4, rows: 3, sub_rows: 4, sub_cols: 6 }),
    )
    expect(gridSizeOf(arch)).toEqual({ width: 24, height: 12, boards: 12 })
  })

  it('rejects dimensions beyond the 3D viewer limits', () => {
    const arch = architectureOf(makeStand())
    expect(validateArchitecture(arch)).toEqual([])

    expect(validateArchitecture({ ...arch, rows: 11 }).length).toBeGreaterThan(0)
    expect(validateArchitecture({ ...arch, subCols: 17 }).length).toBeGreaterThan(0)
    expect(
      validateArchitecture({
        ...arch,
        cols: 200,
        rows: 10,
        subCols: 16,
        subRows: 16,
      }).length,
    ).toBeGreaterThan(0)
  })
})

describe('atlas building', () => {
  it('maps palette ids to RGBA row-major, null to blank and unknown ids to gray', () => {
    const { atlas, warnings } = buildAtlas(
      [1, null, 2, 99],
      2,
      2,
      makePalette(),
    )

    expect(atlas.width).toBe(2)
    expect(atlas.height).toBe(2)
    expect(Array.from(atlas.rgba.slice(0, 4))).toEqual([220, 38, 38, 255])
    expect(Array.from(atlas.rgba.slice(4, 8))).toEqual([...BLANK_RGB, 255])
    expect(Array.from(atlas.rgba.slice(8, 12))).toEqual([30, 58, 138, 255])
    expect(Array.from(atlas.rgba.slice(12, 16))).toEqual([...FALLBACK_RGB, 255])
    expect(warnings).toHaveLength(1)
  })

  it('pads a short grid with blank cells', () => {
    const { atlas } = buildAtlas([1], 3, 1, makePalette())
    expect(Array.from(atlas.rgba.slice(4, 8))).toEqual([...BLANK_RGB, 255])
    expect(Array.from(atlas.rgba.slice(8, 12))).toEqual([...BLANK_RGB, 255])
  })

  it('warns when the palette is missing and paints non-empty cells gray', () => {
    const { atlas, warnings } = buildAtlas([1], 1, 1, null)
    expect(Array.from(atlas.rgba)).toEqual([...FALLBACK_RGB, 255])
    expect(warnings.some((w) => w.includes('ชุดสี'))).toBe(true)
  })

  it('creates an opaque blank atlas', () => {
    const atlas = emptyAtlas(2, 1)
    expect(Array.from(atlas.rgba)).toEqual([...BLANK_RGB, 255, ...BLANK_RGB, 255])
  })

  it('extracts a 5×5 plate and respects row/column directions', () => {
    const arch = architectureOf(makeStand({ cols: 2, rows: 2 }))
    const width = 10
    const height = 10
    // แต่ละ block เก็บ id = blockRow*2 + blockCol + 1
    const grid: Array<number | null> = Array.from({ length: width * height }, () => null)
    for (let br = 0; br < 2; br++) {
      for (let bc = 0; bc < 2; bc++) {
        for (let sy = 0; sy < 5; sy++) {
          for (let sx = 0; sx < 5; sx++) {
            grid[(br * 5 + sy) * width + bc * 5 + sx] = br * 2 + bc + 1
          }
        }
      }
    }

    // bottom_to_top + left_to_right: ที่นั่งล่างซ้าย (0,0) → block ล่างซ้าย (id 3)
    const bottomLeft = extractSeatPlate(grid, width, height, arch, 0, 0, makePalette())
    expect(bottomLeft).toHaveLength(5)
    expect(bottomLeft[0]).toHaveLength(5)
    expect(bottomLeft[0]![0]!.id).toBe(3)

    // ที่นั่งบนขวา (1,1) → block บนขวา (id 2)
    expect(extractSeatPlate(grid, width, height, arch, 1, 1, makePalette())[0]![0]!.id).toBe(2)

    // right_to_left: ที่นั่งหลัก 0 ไปใช้ block ขวา (id 4)
    const rtl = { ...arch, colDirection: 'right_to_left' as const }
    expect(extractSeatPlate(grid, width, height, rtl, 0, 0, makePalette())[0]![0]!.id).toBe(4)

    // top_to_bottom: ที่นั่งแถว 0 ไปใช้ block บน (id 1)
    const ttb = { ...arch, rowDirection: 'top_to_bottom' as const }
    expect(extractSeatPlate(grid, width, height, ttb, 0, 0, makePalette())[0]![0]!.id).toBe(1)
  })

  it('validates that the grid matches the stand dimensions', () => {
    const arch = architectureOf(makeStand())
    expect(validateGridForArch({ grid_width: 165, grid_height: 45 }, arch)).toBeNull()
    expect(validateGridForArch({ grid_width: 160, grid_height: 45 }, arch)).toContain('ไม่ตรง')
  })
})

describe('palette / initial selection', () => {
  it('uses the palette of the requested side', () => {
    const paletteA = makePalette()
    const paletteB = { ...makePalette(), id: 2, is_default: false }
    const event = { palette_a_id: 1, palette_b_id: 2 }
    expect(paletteForSide(event, [paletteA, paletteB], 'A')?.id).toBe(1)
    expect(paletteForSide(event, [paletteA, paletteB], 'B')?.id).toBe(2)
  })

  it('falls back to the default palette when the side palette is missing', () => {
    const palette = makePalette()
    expect(paletteForSide({ palette_a_id: null, palette_b_id: null }, [palette], 'A')?.id).toBe(1)
  })

  it('prefers the live stunt, then the main stunt, then the first ordered stunt', () => {
    const live = makeStunt({ id: 202 })
    const main = makeStunt({ id: 303, is_main: true })
    const first = makeStunt({ id: 101, order_index: 0 })
    const stunts = [main, live, first]

    expect(resolveInitialStunt({ live_stunt_id: 202 }, stunts)?.id).toBe(202)
    expect(resolveInitialStunt({ live_stunt_id: null }, stunts)?.id).toBe(303)
    expect(
      resolveInitialStunt({ live_stunt_id: 999 }, [first, makeStunt({ id: 102 })])?.id,
    ).toBe(101)
    expect(resolveInitialStunt({ live_stunt_id: null }, [])).toBeNull()
  })
})

describe('view helpers', () => {
  it('maps sides to flip angles', () => {
    expect(angleForSide('A')).toBe(0)
    expect(angleForSide('B')).toBe(180)
    expect(sideOfAngle(0)).toBe('A')
    expect(sideOfAngle(89)).toBe('A')
    expect(sideOfAngle(90)).toBe('B')
    expect(sideOfAngle(180)).toBe('B')
  })

  it('maps a clicked board to seat labels', () => {
    const stand = makeStand()
    expect(boardToSeatLabel(0, 0, stand)).toEqual({ row: 'A', col: '1' })
    expect(boardToSeatLabel(8, 32, stand)).toEqual({ row: 'I', col: '33' })
  })

  it('builds a versioned viewer URL', () => {
    const url = viewerUrl('abc123')
    expect(url).toContain('stadium-viewer.html')
    expect(url).toContain('v=abc123')
  })
})
