#!/usr/bin/env node
/**
 * Standalone headless Playwright verification for PIRIvoice Clean Workspace prototype.
 * Usage:
 *   node design/pirivoice-clean-workspace/verify-prototype.mjs
 *   node design/pirivoice-clean-workspace/verify-prototype.mjs --screenshots-dir /tmp/piri-shots
 */
import fs from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, '../..');
const require = createRequire(path.join(repoRoot, 'frontend/package.json'));
const { chromium } = require('@playwright/test');

const shotFlagIdx = process.argv.indexOf('--screenshots-dir');
const shotDir = shotFlagIdx >= 0 && process.argv[shotFlagIdx + 1] ? path.resolve(process.argv[shotFlagIdx + 1]) : null;
if (shotDir) fs.mkdirSync(shotDir, { recursive: true });

async function maybeShot(page, name) {
  if (shotDir) await page.screenshot({ path: path.join(shotDir, name) });
}

function assert(cond, msg) {
  if (!cond) throw new Error(`ASSERTION FAILED: ${msg}`);
}

const protoUrl = pathToFileURL(path.join(__dirname, 'index.html')).href;
const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1 });
const page = await context.newPage();

const errors = [];
page.on('console', (msg) => {
  if (msg.type() === 'error') errors.push(`console.error: ${msg.text()}`);
});
page.on('pageerror', (err) => {
  errors.push(`pageerror: ${err.message}`);
});

await page.goto(protoUrl);

// 1. Default Studio at 1280x900: all 297 seats visible, zero horizontal overflow
const seatCount = await page.locator('.stand-monitor .seat-cell').count();
assert(seatCount === 297, `Expected 297 seats in Stand Studio monitor, got ${seatCount}`);
const overflowDefault900 = await page.locator('.stand-monitor').evaluate((el) => ({
  scrollWidth: el.scrollWidth,
  clientWidth: el.clientWidth,
}));
assert(overflowDefault900.scrollWidth <= overflowDefault900.clientWidth + 1, `Overflow at 1280x900 Default: ${JSON.stringify(overflowDefault900)}`);
await maybeShot(page, '01_default_studio_1280x900.png');

// 2. Complex-timing plain-Thai confirmation & Ripple shift in Default Mode
await page.locator('[data-studio="dur-inc"]').click();
await page.locator('[data-studio="confirm-complex-ripple"]').waitFor({ state: 'visible' });
await maybeShot(page, '02_default_complex_timing_guard.png');
await page.locator('[data-studio="confirm-complex-ripple"]').click();

const afterRipple = await page.evaluate(() => ({
  cue2Dur: window.PIRIProto.state.doc.mainClips[1].durationBeats,
  lyr2Start: window.PIRIProto.state.doc.lyricBlocks[1].startBeat,
}));
assert(afterRipple.cue2Dur === 10 && afterRipple.lyr2Start === 16, `Ripple mismatch: ${JSON.stringify(afterRipple)}`);

// 3. Switch to Advanced Mode -> Split & Create Wave -> Switch back to Default (lossless round-trip)
await page.locator('[data-studio="mode-advanced"]').first().click();
const overflowAdv900 = await page.locator('.stand-monitor').evaluate((el) => ({
  scrollWidth: el.scrollWidth,
  clientWidth: el.clientWidth,
}));
assert(overflowAdv900.scrollWidth <= overflowAdv900.clientWidth + 1, `Overflow in Advanced Mode: ${JSON.stringify(overflowAdv900)}`);
await maybeShot(page, '03_advanced_studio_charcoal.png');

await page.locator('[data-studio="split-at-playhead"]').click();
await page.locator('[data-studio="open-wave-modal"]').click();
await page.locator('[data-studio="create-wave-confirm"]').click();
await page.locator('[data-studio="mode-default"]').first().click();

const roundTrip = await page.evaluate(() => ({
  clipCount: window.PIRIProto.state.doc.mainClips.length,
  ovClipCount: window.PIRIProto.state.doc.overlayTracks[0].clips.length,
  undoLen: window.PIRIProto.state.undoStack.length,
}));
assert(roundTrip.clipCount === 5 && roundTrip.ovClipCount === 2 && roundTrip.undoLen >= 3, `Round-trip mismatch: ${JSON.stringify(roundTrip)}`);

// 4. Short laptop viewports (1280x760 Layout B Filmstrip & 1366x650)
await page.setViewportSize({ width: 1280, height: 760 });
await page.locator('[data-harness-input="layout-var"]').selectOption('filmstrip');
const overflow760 = await page.locator('.stand-monitor').evaluate((el) => ({
  scrollWidth: el.scrollWidth,
  clientWidth: el.clientWidth,
  scrollHeight: el.scrollHeight,
  clientHeight: el.clientHeight,
}));
assert(
  overflow760.scrollWidth <= overflow760.clientWidth + 1 &&
  overflow760.scrollHeight <= overflow760.clientHeight + 2,
  `Overflow at 1280x760: ${JSON.stringify(overflow760)}`
);
await maybeShot(page, '04_default_filmstrip_1280x760.png');

await page.setViewportSize({ width: 1366, height: 650 });
const overflow650 = await page.locator('.stand-monitor').evaluate((el) => ({
  scrollWidth: el.scrollWidth,
  clientWidth: el.clientWidth,
}));
assert(overflow650.scrollWidth <= overflow650.clientWidth + 1, `Overflow at 1366x650: ${JSON.stringify(overflow650)}`);

await page.setViewportSize({ width: 1280, height: 900 });
await page.locator('[data-harness-input="layout-var"]').selectOption('rail');

// 5. Valid pink prop + dual-hand vs 73-seat mismatch recovery
await page.locator('[data-harness-input="scenario"]').selectOption('valid-pink');
assert((await page.locator('.seat-cell.is-issue').count()) === 0, 'Expected 0 issues on valid-pink');
await maybeShot(page, '05_valid_pink_and_dual_hand.png');

await page.locator('[data-harness-input="scenario"]').selectOption('mismatch-73');
await maybeShot(page, '06_mismatch_73_grouped_recovery.png');
await page.locator('[data-studio="fix-assign-prop"]').click();
assert((await page.locator('.seat-cell.is-issue').count()) === 0, 'Expected 0 issues after 1-click fix');

// 6. Stand management pages, Print Center & Live Conductor lockdown alert
await page.locator('[data-harness-input="scenario"]').selectOption('normal');
await page.locator('[data-harness="surface"][data-val="stand-mgmt"]').click();
await maybeShot(page, '07_stand_dashboard.png');
for (const pg of ['projects', 'layout', 'roster', 'equipment', 'songs', 'rehearsal', 'print', 'settings']) {
  await page.locator(`[data-mgmt="nav"][data-page="${pg}"]`).first().click();
}
await page.locator('[data-harness-input="scenario"]').selectOption('lockdown');
await page.locator('[data-harness="surface"][data-val="stand-live-mobile"]').click();
await maybeShot(page, '09_live_conductor_lockdown_alert.png');

// 7. Pixel Stand workflows + interactive 5x5 plate paint
await page.locator('[data-harness-input="scenario"]').selectOption('normal');
await page.locator('[data-harness="surface"][data-val="pixel-stand"]').click();
for (const pxPg of ['stands', 'palettes', 'stunts', 'converter', 'roster', 'live', 'exports', 'student-viewer']) {
  await page.locator(`[data-px="nav"][data-page="${pxPg}"]`).first().click();
}
await page.locator('[data-px="nav"][data-page="event-overview"]').first().click();
await page.locator('[data-px="nav"][data-page="pixel-studio"]').first().click();
await page.locator('[data-px="pick-color"][data-cid="3"]').click();
await page.locator('[data-px="paint-subcell"][data-idx="0"]').click();
await maybeShot(page, '12_pixel_studio_5x5.png');

assert(errors.length === 0, `Browser errors encountered: ${errors.join('; ')}`);
await browser.close();

console.log(JSON.stringify({
  ok: true,
  seatCount,
  overflowDefault900,
  overflowAdv900,
  overflow760,
  overflow650,
  roundTrip,
  consoleAndPageErrors: errors.length,
}, null, 2));
