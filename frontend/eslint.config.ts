import path from 'node:path'
import { fileURLToPath } from 'node:url'
import type { ESLint, Rule } from 'eslint'
import { globalIgnores } from 'eslint/config'
import { defineConfigWithVueTs, vueTsConfigs } from '@vue/eslint-config-typescript'
import pluginVue from 'eslint-plugin-vue'
import pluginPlaywright from 'eslint-plugin-playwright'
import pluginVitest from '@vitest/eslint-plugin'
import pluginOxlint from 'eslint-plugin-oxlint'
import skipFormatting from 'eslint-config-prettier/flat'

const FRONTEND_SRC_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), 'src')

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function extractStaticString(node: unknown): string | null {
  if (!isRecord(node)) return null
  switch (node.type) {
    case 'Literal':
      return typeof node.value === 'string' ? node.value : null
    case 'TemplateLiteral': {
      const quasis = Array.isArray(node.quasis) ? node.quasis : null
      const expressions = Array.isArray(node.expressions) ? node.expressions : null
      if (!quasis || !expressions || quasis.length !== expressions.length + 1) return null
      let result = ''
      for (let i = 0; i < quasis.length; i += 1) {
        const quasi = quasis[i]
        if (!isRecord(quasi) || !isRecord(quasi.value)) return null
        const chunk =
          typeof quasi.value.cooked === 'string'
            ? quasi.value.cooked
            : typeof quasi.value.raw === 'string'
              ? quasi.value.raw
              : null
        if (chunk === null) return null
        result += chunk
        if (i < expressions.length) {
          const exprValue = extractStaticString(expressions[i])
          if (exprValue === null) return null
          result += exprValue
        }
      }
      return result
    }
    case 'BinaryExpression': {
      if (node.operator !== '+') return null
      const left = extractStaticString(node.left)
      const right = extractStaticString(node.right)
      return left !== null && right !== null ? left + right : null
    }
    case 'TSAsExpression':
    case 'TSSatisfiesExpression':
    case 'TSNonNullExpression':
    case 'ParenthesizedExpression':
      return extractStaticString(node.expression)
    default:
      return null
  }
}

function resolveToSrcRelativePath(
  rawSpecifier: string,
  importerFilename: string,
  cwd: string,
): string | null {
  const cleanSpec = (rawSpecifier.split(/[?#]/, 1)[0] ?? '').replaceAll('\\', '/')
  if (!cleanSpec) return null

  let resolvedAbs: string | null = null
  if (cleanSpec === '@') {
    resolvedAbs = FRONTEND_SRC_DIR
  } else if (cleanSpec.startsWith('@/')) {
    resolvedAbs = path.resolve(FRONTEND_SRC_DIR, cleanSpec.slice(2))
  } else if (cleanSpec === '/src') {
    resolvedAbs = FRONTEND_SRC_DIR
  } else if (cleanSpec.startsWith('/src/')) {
    resolvedAbs = path.resolve(FRONTEND_SRC_DIR, cleanSpec.slice(5))
  } else if (
    cleanSpec === '.' ||
    cleanSpec === '..' ||
    cleanSpec.startsWith('./') ||
    cleanSpec.startsWith('../')
  ) {
    if (!importerFilename || importerFilename === '<input>' || importerFilename === '<text>') {
      return null
    }
    const absImporter = path.isAbsolute(importerFilename)
      ? importerFilename
      : path.resolve(cwd, importerFilename)
    resolvedAbs = path.resolve(path.dirname(absImporter), cleanSpec)
  } else {
    return null
  }

  const rel = path.relative(FRONTEND_SRC_DIR, resolvedAbs).split(path.sep).join('/')
  if (!rel || rel === '..' || rel.startsWith('../') || path.isAbsolute(rel)) return null
  return rel
}

function matchForbiddenPixelTarget(relToSrc: string): string | null {
  if (relToSrc === 'views/admin' || relToSrc.startsWith('views/admin/')) {
    return 'stand ห้าม import หน้า admin ของ Pixel'
  }
  if (relToSrc === 'components/ui' || relToSrc.startsWith('components/ui/')) {
    return 'stand ต้องใช้ components/stand ของตัวเอง'
  }
  if (/^layouts\/(?:DashboardLayout|EventWorkspaceLayout)(?:\.[^/]+)?$/.test(relToSrc)) {
    return 'stand ต้องใช้ StandShell'
  }
  if (/^components\/stand\/SeatMapEditor(?:\.[^/]+)?$/.test(relToSrc)) {
    return 'SeatMapEditor.vue เป็นคอมโพเนนต์ของ Pixel — ระบบ stand ห้าม import'
  }
  return null
}

const standNoPixelImportsRule: Rule.RuleModule = {
  meta: {
    type: 'problem',
    schema: [],
    docs: {
      description:
        'Disallow Stand modules from importing Pixel admin views, Pixel UI components, Pixel layouts, or SeatMapEditor.vue',
    },
  },
  create(context) {
    function checkNode(reportNode: Rule.Node, sourceNode: unknown): void {
      const specifier = extractStaticString(sourceNode)
      if (specifier === null) return
      const relToSrc = resolveToSrcRelativePath(specifier, context.filename, context.cwd)
      if (relToSrc === null) return
      const message = matchForbiddenPixelTarget(relToSrc)
      if (message !== null) {
        context.report({ node: reportNode, message })
      }
    }

    return {
      ImportDeclaration(node) {
        checkNode(node, node.source)
      },
      ExportNamedDeclaration(node) {
        if (node.source) checkNode(node, node.source)
      },
      ExportAllDeclaration(node) {
        checkNode(node, node.source)
      },
      ImportExpression(node) {
        checkNode(node, node.source)
      },
      TSImportType(node: Rule.Node) {
        if (!isRecord(node)) return
        const target = isRecord(node.source)
          ? node.source
          : isRecord(node.argument)
            ? node.argument
            : node.parameter
        if (isRecord(target) && target.type === 'TSLiteralType') {
          checkNode(node, target.literal)
        } else {
          checkNode(node, target)
        }
      },
      TSExternalModuleReference(node: Rule.Node) {
        if (isRecord(node)) {
          checkNode(node, node.expression)
        }
      },
    }
  },
}

const standBoundaryPlugin: ESLint.Plugin = {
  rules: {
    'no-pixel-imports': standNoPixelImportsRule,
  },
}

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

  // 🎭 Boundary: หน้า/คอมโพเนนต์/lib/composables ของ stand ต้องไม่ import UI ของ Pixel (SEP-5)
  //    ⚠️ `components/stand/SeatMapEditor.vue` เป็นของ Pixel (ชื่อ folder ชนกัน) — ยกเว้นเฉพาะตัวไฟล์เอง
  //       และห้ามไฟล์ของระบบ stand import ไฟล์นี้ (ARCHITECTURE.md §7.2)
  {
    name: 'stand/import-boundary',
    files: [
      'src/views/stand/**/*.{vue,ts,mts,tsx}',
      'src/components/stand/**/*.{vue,ts,mts,tsx}',
      'src/layouts/stand/**/*.{vue,ts,mts,tsx}',
      'src/services/stand/**/*.{ts,mts,tsx}',
      'src/lib/stand/**/*.{ts,mts,tsx}',
      'src/composables/stand/**/*.{ts,mts,tsx}',
      'src/router/stand.{ts,mts,tsx}',
    ],
    ignores: ['src/components/stand/SeatMapEditor.vue'],
    plugins: {
      stand: standBoundaryPlugin,
    },
    rules: {
      'stand/no-pixel-imports': 'error',
    },
  },

  ...pluginOxlint.buildFromOxlintConfigFile('.oxlintrc.json'),

  skipFormatting,
)
