# Third-party notices

The artifact's own code is distributed under the repository Apache License 2.0. The preserved third-party model examples are **lineage metadata only**, not original project SQL or executable source. These notices preserve attribution for their upstream source projects; inclusion does not extend third-party licenses to unrelated material.

## Jam516/BundleBear

Pinned source commit: `21ae90ae32cbdda42c966205c8937789309663b5`. Source repository license: MIT.

```text
MIT License

Copyright (c) 2025 Kofi

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## synccomputingcode/databricks-tpcdi

Pinned source commit: `7d6033848a7fb7635206f41557b5c699f2e489b3`. Source repository license: MIT.

```text
MIT License

Copyright (c) 2023 Stewart Bryson

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## DataHub and OpenMetadata deployment configuration

`compose.datahub*.yml` derive from DataHub Docker Compose quickstart configurations, licensed Apache-2.0 (DataHub contributors). `compose.openmetadata*.yml` derive from OpenMetadata deployment configuration, with original `Copyright 2021 Collate` Apache-2.0 notices preserved in those files. The repository `LICENSE` contains Apache License 2.0 terms. Catalog container images are downloaded separately and not included in the repository.


## Vendored upstream patch diffs

The four diffs in `protocols/v2/patches/upstream/` contain selected changes from upstream DataHub and OpenMetadata pull requests for controlled patch-validation experiments. Both upstream repositories distribute this code under the Apache License, Version 2.0; see the repository [LICENSE](LICENSE). The diffs retain the original upstream attribution and are not presented as original artifact code. Exact upstream revisions, base and patched file hashes, and package versions are recorded in [the patch manifest](protocols/v2/patches/upstream/manifest.json).

- **DataHub** — upstream NOTICE: (c) 2015 LinkedIn Corp. All rights reserved; DataHub contributors. Vendored source: [PR #21104, commit 9fe55686](https://github.com/datahub-project/datahub/commit/9fe556860f6b327ccd15c4040f3b80530dae6eb3) and [PR #21105, commit 469dff82](https://github.com/datahub-project/datahub/commit/469dff8286da197650261ab5c351fbc2500b16c0). [Upstream LICENSE](https://github.com/datahub-project/datahub/blob/9fe556860f6b327ccd15c4040f3b80530dae6eb3/LICENSE) and [NOTICE](https://github.com/datahub-project/datahub/blob/9fe556860f6b327ccd15c4040f3b80530dae6eb3/NOTICE).
- **OpenMetadata** — upstream NOTICE: OpenMetadata, Copyright 2021; OpenMetadata contributors. Vendored source: [PR #37429, commit 50f2e294](https://github.com/open-metadata/OpenMetadata/commit/50f2e294eea8afcc1b1325c0ddf9e1dacbeb2be0) and [PR #37430, commit 5c3512e6](https://github.com/open-metadata/OpenMetadata/commit/5c3512e6f2934b422474eaf4ec9d84722ac87a99). [Upstream LICENSE](https://github.com/open-metadata/OpenMetadata/blob/50f2e294eea8afcc1b1325c0ddf9e1dacbeb2be0/LICENSE) and [NOTICE](https://github.com/open-metadata/OpenMetadata/blob/50f2e294eea8afcc1b1325c0ddf9e1dacbeb2be0/NOTICE).

Only the patch diffs are vendored; upstream package distributions and unrelated dependencies are not included.
