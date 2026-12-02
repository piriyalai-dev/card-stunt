import { globalIgnores } from 'eslint/config'
import { defineConfigWithVueTs, vueTsConfigs } from '@vue/eslint-config-typescript'
import pluginVue from 'eslint-plugin-vue'
import pluginPlaywright from 'eslint-plugin-playwright'
import pluginVitest from '@vitest/eslint-plugin'
import pluginOxlint from 'eslint-plugin-oxlint'
import skipFormatting from 'eslint-config-prettier/flat'

// To allow more languages other than `ts` in `.vue` files, uncomment the following lines:
// import { configureVueProject } from '@vue/eslint-config-typescript'
// configureVueProject({ scriptLangs: ['ts', 'tsx'] })
// More info at https://github.com/vuejs/eslint-config-typescript/#advanced-setup

export default defineConfigWithVueTs(
  {
    name: 'app/files-to-lint',
    files: ['**/*.{vue,ts,mts,tsx}'],
  },

  // 📚 `public/docs` คือ **ผลลัพธ์ของ `npm run docs:build`** (VitePress) ไม่ใช่ซอร์สของเรา
  //    ⇒ ถูก `.gitignore` ไว้แล้ว และต้องไม่ถูก lint
  //    ⚠️ ลืมบรรทัดนี้แล้ว `npm run lint` จะ **แดงทันทีหลัง build คู่มือ** เพราะ bundle ของ
  //       VitePress มีคอมโพเนนต์ชื่อ `Content` / `Badge` ที่ผิดกติกา multi-word ของเรา
  //       (เจอจริง 28 ต.ค. 2026 หลัง deploy คู่มือขึ้น staging — อาการดูเหมือนโค้ดเราเสีย)
  globalIgnores(['**/dist/**', '**/dist-ssr/**', '**/coverage/**', '**/public/docs/**', '../docs/.vitepress/**']),

  ...pluginVue.configs['flat/essential'],
  vueTsConfigs.recommended,

  {
    ...pluginPlaywright.configs['flat/recommended'],
    files: ['e2e/**/*.{test,spec}.{js,ts,jsx,tsx}'],
  },

  {
    ...pluginVitest.configs.recommended,
    files: ['src/**/__tests__/*'],
  },

  // 🎭 Boundary: หน้า/คอมโพเนนต์ stand ต้องไม่ import UI ของ Pixel (SEP-5)
  //    ⚠️ `components/stand/SeatMapEditor.vue` เป็นของ Pixel (ชื่อ folder ชนกัน) — ยกเว้นไว้
  {
    name: 'stand/import-boundary',
    files: [
      'src/views/stand/**/*.{vue,ts}',
      'src/components/stand/**/*.{vue,ts}',
      'src/layouts/stand/**/*.{vue,ts}',
      'src/services/stand/**/*.ts',
      'src/router/stand.ts',
    ],
    ignores: ['src/components/stand/SeatMapEditor.vue'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            { group: ['@/views/admin/*', '@/views/admin/**'], message: 'stand ห้าม import หน้า admin ของ Pixel' },
            { group: ['@/components/ui/*', '@/components/ui/**'], message: 'stand ต้องใช้ components/stand ของตัวเอง' },
            { group: ['@/layouts/DashboardLayout.vue'], message: 'stand ต้องใช้ StandShell' },
            { group: ['@/layouts/EventWorkspaceLayout.vue'], message: 'stand ต้องใช้ StandShell' },
          ],
        },
      ],
    },
  },

  ...pluginOxlint.buildFromOxlintConfigFile('.oxlintrc.json'),

  skipFormatting,
)
