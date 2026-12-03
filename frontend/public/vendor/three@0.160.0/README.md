# Three.js (vendored)

Pinned copy of Three.js `0.160.0`, used only by `public/stadium-viewer.html`
(loaded as a static ES module, not through Vite or npm).

| file | source |
|---|---|
| `three.module.js` | `https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js` |
| `OrbitControls.js` | `https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/controls/OrbitControls.js` |
| `BufferGeometryUtils.js` | `https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/utils/BufferGeometryUtils.js` |
| `LICENSE` | `https://cdn.jsdelivr.net/npm/three@0.160.0/LICENSE` (MIT) |

The viewer resolves the bare specifier `three` via its import map to
`./vendor/three@0.160.0/three.module.js`, so `OrbitControls.js` (which imports
from `'three'`) works without any bundler.

When upgrading, replace all three files together and update the import map in
`public/stadium-viewer.html`.
