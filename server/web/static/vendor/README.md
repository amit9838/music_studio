# Vendored libraries

The page uses these files as they are, with no build step. `index.html` maps the names
`preact`, `preact/hooks` and `htm` to them with an import map. `tests/test_vendor.py` checks each
file's size and SHA-256, so a changed copy fails the tests.

| File | Library | Version | From the npm package | Bytes | SHA-256 | Licence |
|---|---|---|---|---|---|---|
| preact.js | [Preact](https://preactjs.com) | 11.3.0 | `dist/preact.mjs` | 12064 | `948b322c19f2fe6f0e9a8ba7f893fe5336666f2c731809f108dcefe4f8b84911` | MIT, see LICENSE-preact |
| hooks.js | Preact hooks | 11.3.0 | `hooks/dist/hooks.mjs` | 3540 | `b1db41409d81e5217de2ad204c9cbedb9f2c9d25e98938b08cfa43c75966a354` | MIT, see LICENSE-preact |
| htm.js | [htm](https://github.com/developit/htm) | 3.1.1 | `dist/htm.mjs` | 1207 | `ab33dd3f38059b9be4d5f5350128eefb2356639c4e0bbe9d9e8b3ba75847e9e4` | Apache 2.0, see LICENSE-htm |

The packages came from `https://registry.npmjs.org/preact/-/preact-11.3.0.tgz` and
`https://registry.npmjs.org/htm/-/htm-3.1.1.tgz`, and matched the integrity hashes that npm
publishes for them. The `sourceMappingURL` comments name map files that are not copied.
Browsers only ask for them when the developer tools are open.

To update: download the new package, check its integrity hash against npm, read the changes,
copy the same files under the same names, then update this table and `tests/test_vendor.py`.
