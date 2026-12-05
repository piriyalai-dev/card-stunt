// @vitest-environment node
import path from 'node:path'
import { ESLint } from 'eslint'
import { beforeAll, describe, expect, it } from 'vitest'

const FRONTEND_ROOT = path.resolve(import.meta.dirname, '../..')

const BOUNDARY_RULE_ID = 'stand/no-pixel-imports'

const MSG_ADMIN = 'stand ห้าม import หน้า admin ของ Pixel'
const MSG_UI = 'stand ต้องใช้ components/stand ของตัวเอง'
const MSG_LAYOUT = 'stand ต้องใช้ StandShell'
const MSG_SEAT_MAP_EDITOR = 'SeatMapEditor.vue เป็นคอมโพเนนต์ของ Pixel — ระบบ stand ห้าม import'

const eslint = new ESLint({
  cwd: FRONTEND_ROOT,
  cache: false,
})

beforeAll(async () => {
  // Warm up ESLint + jiti flat config loading once outside per-test 5s timeout
  await eslint.calculateConfigForFile(path.join(FRONTEND_ROOT, 'src/lib/stand/sample.ts'))
}, 30_000)

interface BoundaryDiagnostic {
  ruleId: string
  message: string
  line: number
}

function isRuleConfiguredAsError(config: unknown, ruleId: string): boolean {
  if (typeof config !== 'object' || config === null || !('rules' in config)) return false
  const rules = (config as { rules?: Record<string, unknown> }).rules
  if (!rules || !(ruleId in rules)) return false
  const entry = rules[ruleId]
  const severity = Array.isArray(entry) ? entry[0] : entry
  return severity === 2 || severity === 'error'
}

async function lintBoundaryDiagnostics(
  relFilePath: string,
  code: string,
  options: { expectRuleEnabled: boolean },
): Promise<BoundaryDiagnostic[]> {
  const absFilePath = path.join(FRONTEND_ROOT, relFilePath)
  const config: unknown = await eslint.calculateConfigForFile(absFilePath)
  if (!config) {
    throw new Error(`ESLint has no active configuration for fixture ${relFilePath}`)
  }

  const ruleEnabled = isRuleConfiguredAsError(config, BOUNDARY_RULE_ID)
  if (ruleEnabled !== options.expectRuleEnabled) {
    throw new Error(
      `Expected ${BOUNDARY_RULE_ID} enabled=${String(options.expectRuleEnabled)} for ${relFilePath}, got ${String(ruleEnabled)}`,
    )
  }

  const results = await eslint.lintText(code, { filePath: absFilePath })
  if (results.length !== 1) {
    throw new Error(`Expected 1 ESLint result for ${relFilePath}, got ${results.length}`)
  }

  const messages = results[0]!.messages
  const unlintable = messages.filter((msg) => msg.fatal === true || msg.ruleId === null)
  if (unlintable.length > 0) {
    const details = unlintable.map((msg) => `${msg.line}:${msg.column} ${msg.message}`).join('; ')
    throw new Error(`Fixture ${relFilePath} could not be linted cleanly: ${details}`)
  }

  return messages
    .filter((msg) => msg.severity === 2 && msg.ruleId === BOUNDARY_RULE_ID)
    .map((msg) => ({
      ruleId: msg.ruleId!,
      message: msg.message,
      line: msg.line,
    }))
}

describe('stand/import-boundary ESLint rules (SEP-5 / Finding #15)', () => {
  it.each([
    {
      name: 'lib/stand relative import to Pixel components/ui',
      file: 'src/lib/stand/sample.ts',
      code: "import BaseButton from '../../components/ui/BaseButton.vue'\nexport const x = BaseButton\n",
      expectedMessages: [MSG_UI],
    },
    {
      name: 'lib/stand normalized ./.. relative import with query suffix to Pixel components/ui',
      file: 'src/lib/stand/sample.ts',
      code: "import AppButtonRaw from './../../components/ui/AppButton.vue?raw'\nexport const x = AppButtonRaw\n",
      expectedMessages: [MSG_UI],
    },
    {
      name: 'lib/stand alias import to Pixel views/admin',
      file: 'src/lib/stand/sample.ts',
      code: "import Dashboard from '@/views/admin/Dashboard.vue'\nexport const x = Dashboard\n",
      expectedMessages: [MSG_ADMIN],
    },
    {
      name: 'composables/stand relative import to Pixel DashboardLayout',
      file: 'src/composables/stand/sample.ts',
      code: "import DashboardLayout from '../../layouts/DashboardLayout.vue'\nexport const x = DashboardLayout\n",
      expectedMessages: [MSG_LAYOUT],
    },
    {
      name: 'composables/stand alias import to Pixel EventWorkspaceLayout',
      file: 'src/composables/stand/sample.ts',
      code: "import EventWorkspaceLayout from '@/layouts/EventWorkspaceLayout.vue'\nexport const x = EventWorkspaceLayout\n",
      expectedMessages: [MSG_LAYOUT],
    },
    {
      name: 'views/stand equivalent relative spellings ../admin and ./../admin',
      file: 'src/views/stand/SampleView.vue',
      code: [
        '<script setup lang="ts">',
        "import AdminHomeA from '../admin/AdminHome.vue'",
        "import AdminHomeB from './../admin/AdminHome.vue'",
        'void AdminHomeA',
        'void AdminHomeB',
        '</script>',
        '<template><div /></template>',
      ].join('\n'),
      expectedMessages: [MSG_ADMIN, MSG_ADMIN],
    },
    {
      name: 'views/stand relative and alias imports to SeatMapEditor.vue',
      file: 'src/views/stand/SampleView.vue',
      code: [
        '<script setup lang="ts">',
        "import SeatMapA from '../../components/stand/SeatMapEditor.vue'",
        "import SeatMapB from '@/components/stand/SeatMapEditor.vue'",
        'void SeatMapA',
        'void SeatMapB',
        '</script>',
        '<template><div /></template>',
      ].join('\n'),
      expectedMessages: [MSG_SEAT_MAP_EDITOR, MSG_SEAT_MAP_EDITOR],
    },
    {
      name: 'components/stand equivalent relative spellings ../ui and ./../ui',
      file: 'src/components/stand/SampleStandComp.vue',
      code: [
        '<script setup lang="ts">',
        "import AppButtonA from '../ui/AppButton.vue'",
        "import AppButtonB from './../ui/AppButton.vue'",
        'void AppButtonA',
        'void AppButtonB',
        '</script>',
        '<template><div /></template>',
      ].join('\n'),
      expectedMessages: [MSG_UI, MSG_UI],
    },
    {
      name: 'components/stand normalized alias traversal and redundant sibling ././SeatMapEditor.vue',
      file: 'src/components/stand/SampleStandComp.vue',
      code: [
        '<script setup lang="ts">',
        "import AppButton from '@/components/stand/../ui/AppButton.vue'",
        "import SeatMapEditor from '././SeatMapEditor.vue'",
        'void AppButton',
        'void SeatMapEditor',
        '</script>',
        '<template><div /></template>',
      ].join('\n'),
      expectedMessages: [MSG_UI, MSG_SEAT_MAP_EDITOR],
    },
    {
      name: 'components/stand/studio nested multi-import to Pixel ../ui and ../SeatMapEditor reports both',
      file: 'src/components/stand/studio/StudioSample.vue',
      code: [
        '<script setup lang="ts">',
        "import AppModal from '../../ui/AppModal.vue'",
        "import SeatMapEditor from '../SeatMapEditor.vue'",
        'void AppModal',
        'void SeatMapEditor',
        '</script>',
        '<template><div /></template>',
      ].join('\n'),
      expectedMessages: [MSG_UI, MSG_SEAT_MAP_EDITOR],
    },
    {
      name: 'services/stand relative import to Pixel views/admin',
      file: 'src/services/stand/sample.ts',
      code: "import AdminHome from '../../views/admin/AdminHome.vue'\nexport const x = AdminHome\n",
      expectedMessages: [MSG_ADMIN],
    },
    {
      name: 'router/stand dynamic import with quoted literal and constant template literal to Pixel views/admin',
      file: 'src/router/stand.ts',
      code: [
        "export const badQuoted = () => import('@/views/admin/AdminHome.vue')",
        'export const badTemplate = () => import(`@/views/admin/AdminHome.vue`)',
      ].join('\n'),
      expectedMessages: [MSG_ADMIN, MSG_ADMIN],
    },
    {
      name: 'router/stand dynamic import with constant template literals to SeatMapEditor.vue',
      file: 'src/router/stand.ts',
      code: [
        'export const badAliasTemplate = () => import(`@/components/stand/SeatMapEditor.vue`)',
        'export const badRelativeTemplate = () => import(`./../components/stand/SeatMapEditor.vue`)',
      ].join('\n'),
      expectedMessages: [MSG_SEAT_MAP_EDITOR, MSG_SEAT_MAP_EDITOR],
    },
    {
      name: 'router/stand dynamic import with constant concatenation and constant template interpolation',
      file: 'src/router/stand.ts',
      code: [
        "export const badConcat = () => import('@/views/' + 'admin/AdminHome.vue')",
        "export const badInterp = () => import(`${'@/layouts'}/DashboardLayout.vue`)",
      ].join('\n'),
      expectedMessages: [MSG_ADMIN, MSG_LAYOUT],
    },
    {
      name: 'components/stand re-exports from Pixel UI and views/admin',
      file: 'src/components/stand/barrel.ts',
      code: [
        "export { default as Btn } from './../ui/AppButton.vue'",
        "export * from '@/views/admin/AdminHome.vue'",
      ].join('\n'),
      expectedMessages: [MSG_UI, MSG_ADMIN],
    },
    {
      name: 'lib/stand TypeScript import type and TSImportType targeting Pixel UI',
      file: 'src/lib/stand/types.ts',
      code: [
        "import type { ModalProps } from '../../components/ui/types'",
        "export type A = ModalProps",
        "export type B = import('@/components/ui/types').ModalProps",
      ].join('\n'),
      expectedMessages: [MSG_UI, MSG_UI],
    },
    {
      name: 'lib/stand .tsx source extension enforces boundary rule',
      file: 'src/lib/stand/sample.tsx',
      code: "import AppButton from '@/components/ui/AppButton.vue'\nexport const x = AppButton\n",
      expectedMessages: [MSG_UI],
    },
    {
      name: 'lib/stand .mts source extension enforces boundary rule',
      file: 'src/lib/stand/sample.mts',
      code: "import AdminHome from './../../views/admin/AdminHome.vue'\nexport const x = AdminHome\n",
      expectedMessages: [MSG_ADMIN],
    },
  ])('blocks forbidden import: $name', async ({ file, code, expectedMessages }) => {
    const diagnostics = await lintBoundaryDiagnostics(file, code, { expectRuleEnabled: true })
    expect(diagnostics.map((d) => d.message)).toEqual(expectedMessages)
    expect(diagnostics).toHaveLength(expectedMessages.length)
  })

  it.each([
    {
      name: 'lib/stand importing shared geometry and stand rehearsal service',
      file: 'src/lib/stand/sample.ts',
      code: "import { seatLabels } from '@/lib/geometry'\nimport type { Sheet } from '@/services/stand/rehearsal'\nexport type S = Sheet\nexport const fn = seatLabels\n",
      expectRuleEnabled: true,
    },
    {
      name: 'composables/stand importing auth store, wakeLock, and stand types',
      file: 'src/composables/stand/sample.ts',
      code: "import { useAuthStore } from '@/stores/auth'\nimport { requestWakeLock } from '@/lib/wakeLock'\nimport type { StandProject } from '@/types/stand'\nexport type P = StandProject\nexport const refs = [useAuthStore, requestWakeLock]\n",
      expectRuleEnabled: true,
    },
    {
      name: 'views/stand importing stand primitives, StandShell, and bare package',
      file: 'src/views/stand/SampleView.vue',
      code: [
        '<script setup lang="ts">',
        "import { ref } from 'vue'",
        "import StageButton from '@/components/stand/StageButton.vue'",
        "import StandShell from '@/layouts/stand/StandShell.vue'",
        'const count = ref(0)',
        'void StageButton',
        'void StandShell',
        'void count',
        '</script>',
        '<template><div /></template>',
      ].join('\n'),
      expectRuleEnabled: true,
    },
    {
      name: 'router/stand dynamic imports to valid Stand views and runtime-variable expression',
      file: 'src/router/stand.ts',
      code: [
        "export const okQuoted = () => import('@/views/stand/StandView.vue')",
        'export const okTemplate = () => import(`../views/stand/SongbookView.vue`)',
        'export const okRuntime = (name: string) => import(`../views/stand/${name}.vue`)',
      ].join('\n'),
      expectRuleEnabled: true,
    },
    {
      name: 'Pixel-only exception SeatMapEditor.vue itself remains exempted',
      file: 'src/components/stand/SeatMapEditor.vue',
      code: "<script setup lang=\"ts\">\nimport AppModal from '@/components/ui/AppModal.vue'\nvoid AppModal\n</script>\n<template><div /></template>\n",
      expectRuleEnabled: false,
    },
    {
      name: 'Pixel StandConfigurator.vue may still import SeatMapEditor.vue',
      file: 'src/views/admin/StandConfigurator.vue',
      code: "<script setup lang=\"ts\">\nimport SeatMapEditor from '@/components/stand/SeatMapEditor.vue'\nvoid SeatMapEditor\n</script>\n<template><div /></template>\n",
      expectRuleEnabled: false,
    },
  ])('allows valid import: $name', async ({ file, code, expectRuleEnabled }) => {
    const diagnostics = await lintBoundaryDiagnostics(file, code, { expectRuleEnabled })
    expect(diagnostics).toEqual([])
  })

  it('fails loudly when a fixture has a parser error instead of returning an empty pass', async () => {
    await expect(
      lintBoundaryDiagnostics('src/lib/stand/broken.ts', 'import { from\n', {
        expectRuleEnabled: true,
      }),
    ).rejects.toThrow(/could not be linted cleanly/i)
  })
})
