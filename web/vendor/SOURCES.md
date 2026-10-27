# Vendored JS

Copias de ficheros de npm, sin pasar por CDN (repo privado; el navegador no
sale a la red). Se actualizan a mano con `npm pack <paquete>@<versión>`.

| Paquete | Versión | Ficheros | Licencia |
| --- | --- | --- | --- |
| `three` | 0.186.1 | `three.module.js`, `three.core.js`, `jsm/controls/OrbitControls.js`, `jsm/loaders/GLTFLoader.js`, `jsm/utils/BufferGeometryUtils.js`, `jsm/utils/SkeletonUtils.js` | MIT (`LICENSE-three.txt`) |
| `marked` | 18.1.2 | `marked.esm.js` | MIT (`LICENSE-marked.txt`) |
| `dompurify` | 3.4.17 | `purify.es.mjs` | MPL-2.0 OR Apache-2.0 (`LICENSE-dompurify.txt`) |

`index.html` declara el import map que resuelve `three`, `three/addons/`,
`marked` y `dompurify` a estos ficheros.

## Verificación

SHA-256 de cada fichero, para comprobar que lo que hay en el repo es lo que
dice la tabla (y no lo ha tocado nadie por el camino):

```text
3d79d07ecb686b4e5d93232eedab255331c1beef711e13164eaa1f68655a5f2b  jsm/controls/OrbitControls.js
131c0f78c01d19368ae495caa65b3adaa10487810a36a05bb5901b769a35ac16  jsm/loaders/GLTFLoader.js
9fb63427ce6641fa14fd0baff9cc4d1b5f9c3d85fd084bf2e90e803c44ec1797  jsm/utils/BufferGeometryUtils.js
b1632a703206c3d830de9fcbe515696770d04b71a15ee6b50afa6d2c3298c86f  jsm/utils/SkeletonUtils.js
cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30  LICENSE-dompurify.txt
8e3a3f82f59a60958f56ca08f445647c32a4733dc7ca6c2c46f6eb898471ab9c  LICENSE-marked.txt
8b378ebe60e2fe500158cb0ac71cb5e8b7d92953c2abcc63a0eb90499653b5bc  LICENSE-three.txt
e7b0919876c54c2d9ca6b927db18420a081f6fee8cf1ecfd7cb6ea97a3b55309  marked.esm.js
60c5d5ccbb466de3de3ba863461a92bf134f8c156cef7992da43e0f659bc5cbd  purify.es.mjs
9edde002b066a9a05676a6127f67735b62baf399bdea529f2f7e31657da769e6  three.core.js
9052042d676cb0fdc1ddfefe193053f34b7ac0513a616fdac4535d49987812ea  three.module.js
```

Comprobar en PowerShell (desde la raíz del repo):

```powershell
Get-ChildItem web\vendor -Recurse -File | Where-Object { $_.Extension -ne '.md' } |
  ForEach-Object { "{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(),
    ($_.FullName | Resolve-Path -Relative).Replace('\', '/').Replace('./web/vendor/', '') }
```

Y regenerar desde npm para comparar origen (requiere Node):

```powershell
npm pack three@0.186.1 marked@18.1.2 dompurify@3.4.17
tar -xzf three-0.186.1.tgz
tar -xzf marked-18.1.2.tgz
tar -xzf dompurify-3.4.17.tgz
# three: package/build/three.module.js, package/build/three.core.js
#        y package/examples/jsm/{controls,loaders,utils}/*.js
# marked: package/lib/marked.esm.js
# dompurify: package/dist/purify.es.mjs
```

Si un hash no cuadra, el fichero no viene de ahí: borrarlo y volver a copiar.
