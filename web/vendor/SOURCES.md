# Vendored JS

Copias de ficheros de npm, sin pasar por CDN (repo privado; el navegador no
sale a la red). Se actualizan a mano con `npm pack <paquete>@<versión>`.

| Paquete | Versión | Ficheros | Licencia |
| --- | --- | --- | --- |
| `three` | 0.186.1 | `three.module.js`, `three.core.js`, `jsm/controls/OrbitControls.js`, `jsm/loaders/GLTFLoader.js`, `jsm/utils/BufferGeometryUtils.js`, `jsm/utils/SkeletonUtils.js` | MIT (`LICENSE-three.txt`) |
| `marked` | 18.1.2 | `marked.esm.js` | MIT (`LICENSE-marked.txt`) |

`index.html` declara el import map que resuelve `three`, `three/addons/` y
`marked` a estos ficheros.
