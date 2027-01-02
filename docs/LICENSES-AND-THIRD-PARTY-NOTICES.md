# License Register and Third-Party Notices

**Reviewed:** 2 January 2027  
**Repository ref:** \`master\`  
**Primary source of package declarations:** \`pyproject.toml\`  
**Purpose:** maintain a traceable record of declared project licensing, direct Python dependencies, model provenance, system components, and unresolved licensing work.

This is technical compliance documentation, not legal advice. It is not a replacement for the actual license files, notices, model agreements, dataset terms, or a release-specific Software Bill of Materials (SBOM).

## 1. Executive status

| Area | Current record | Release status |
|---|---|---|
| SIFO project license | Project metadata declares AGPL-3.0-or-later; the root `LICENSE` contains the complete AGPL-3.0 text. | License text present; contributor-rights/provenance review remains a separate responsibility |
| Third-party notices | No root NOTICE or consolidated third-party license bundle found. | Not release-complete |
| Python dependencies | 27 direct package/build requirements are declared across build-system and optional extras. | Direct-dependency inventory only |
| Version pinning | Most requirements are ranges/lower bounds; no lockfile or complete pinned requirements file exists. | Not reproducible from source manifest alone |
| Molmo3-4B | Upstream model card states Apache-2.0; dataset and Ai2 use terms also apply. | Model license identified; dataset/use review remains open in SIFO manifest |
| OLMo3 Stage 4 checkpoint | Exact ArchSpace-Collection model page has no visible license declaration; SIFO manifest sets license_verified=false. | Unverified; do not make redistribution/commercial-use claims |
| LoRA seed corpus | \`training/sqlite_git_orchestration.jsonl\` has no explicit license/provenance statement. | Unverified |
| System libraries and fonts | Supplied by Linux distribution, GPU vendor, and user's system. | Must be captured per target image/device |

### Repository file audit

As of this review, the root of the current \`master\` branch contains \`LICENSE\` with the GNU AGPL version 3 text. The repository does not yet contain a root \`NOTICE\` or consolidated \`THIRD-PARTY-LICENSES\` bundle. The README and \`pyproject.toml\` declare AGPL-3.0-or-later. The project license text is present; release-specific third-party notices and verification of contributor rights remain outstanding.

Do not describe the absence of a license file as public domain or as “no copyright”. Absence means the relevant rights have not been documented in the expected repository location.

## 2. Project-owned source and documentation

### Declared project license

\`pyproject.toml\` contains:

~~~toml
[project]
license = { text = "AGPL-3.0-or-later" }
~~~

The README's License section repeats the same declaration. Treat AGPL-3.0-or-later as the project's declared licensing intent for project-owned SIFO source, subject to contributor rights, file provenance, and compatible third-party notices.

### Practical AGPL notes

AGPL-3.0-or-later is a strong-copyleft license. It provides permission to use, modify, and redistribute covered software, conditioned on compliance with its terms. Important areas include:

- Preserve copyright and license notices and provide the complete license text.
- When distributing covered modified or combined works, provide the corresponding source code and required notices under the applicable AGPL conditions.
- Section 13 applies to modified versions that support remote network interaction and requires an offer of corresponding source code to users interacting with that modified version over a network.
- The “or later” wording lets recipients choose a later GNU Affero GPL version if one is published by the Free Software Foundation.
- AGPL does not license independent model weights, datasets, fonts, user content, external media, trademarks, or unrelated system packages.

Canonical text: [GNU AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html) · [SPDX AGPL-3.0-or-later](https://spdx.org/licenses/AGPL-3.0-or-later.html).

This page summarizes the main operational consequences only. It does not decide whether a particular combination of SIFO, an external library, a model, or a service forms a derivative/combined work under the applicable law.

### Remaining project ownership and third-party notice work

Before release, the project owner should:

1. Confirm that all project-owned source and contributed material can be distributed under AGPL-3.0-or-later.
2. Keep the existing unmodified official AGPL license text at repository root as \`LICENSE\`; verify its provenance and project ownership.
3. Add copyright/author attribution and a \`NOTICE\` or third-party bundle for included components where their licenses or upstream packages require notices.
4. Decide how code, docs, schemas, policies, sample data, and training corpus are licensed; do not silently assume an independently sourced dataset inherits the software license.
5. Keep model licenses in model manifests and model-package metadata, separate from the SIFO code license.

## 3. Direct Python package inventory

The following 27 packages/build requirements are explicitly declared in the current \`pyproject.toml\`. License identifiers reflect upstream package metadata or their license files as reviewed on the audit date. The exact installed version and artifact still control; recheck each resolved package before a release.

| Package | Declared group(s) | Upstream license |
|---|---|---|
| hatchling | build-system | MIT |
| safetensors | import, reference, molmo3-reference | Apache-2.0 |
| numpy | import, inference, vulkan, molmo3-reference | BSD-3-Clause; bundled numerical libraries may add licenses |
| zstandard | import, inference, vulkan | BSD-3-Clause |
| tokenizers | import, inference, vulkan | Apache-2.0 |
| huggingface_hub | import | Apache-2.0 |
| jinja2 | inference | BSD-3-Clause |
| torch | reference, molmo3-reference, training | Composite: Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib (PyPI metadata for current release line) |
| transformers | reference, molmo3-reference, training | Apache-2.0 |
| accelerate | reference, molmo3-reference, training | Apache-2.0 |
| torchvision | molmo3-reference | BSD-3-Clause |
| pillow | molmo3-reference | MIT-CMU |
| torchcodec | molmo3-video-reference | BSD-3-Clause |
| fastapi | server | MIT |
| uvicorn | server | BSD-3-Clause |
| wgpu | vulkan | BSD-2-Clause |
| ddgs | websearch | MIT |
| yt-dlp | websearch | Unlicense for PyPI source/wheel artifacts |
| requests | websearch | Apache-2.0 |
| py7zr | websearch | LGPL-2.1-or-later |
| pypdf | attachments | BSD-3-Clause |
| openpyxl | attachments | MIT |
| python-pptx | attachments | MIT |
| fusepy | virtual-gguf | ISC |
| pytest | dev | MIT |
| ruff | dev | MIT |
| peft | training | Apache-2.0 |

### Current install profile

The packaged installer installs:

~~~bash
pip install "$ROOT[import,inference,vulkan,websearch,attachments]"
~~~

Therefore, the default packaged install directly selects the \`import\`, \`inference\`, \`vulkan\`, \`websearch\`, and \`attachments\` groups. These additional groups are optional and are not necessarily present on a normal user installation:

- \`reference\`
- \`molmo3-reference\`
- \`molmo3-video-reference\`
- \`server\`
- \`virtual-gguf\`
- \`dev\`
- \`training\`

The base \`[project].dependencies\` list is empty. Hatchling belongs to the build-system requirements and is normally installed in an isolated build environment. Do not confuse a declared optional extra with a dependency present in every installed copy of SIFO.

### Version and transitive-dependency limitation

Most dependencies use minimum versions such as \`numpy>=1.26\`, not a complete immutable version pin. The repository has no lockfile or full requirements lock. As a result:

- Different installations can resolve different versions.
- Transitive dependencies can change even when \`pyproject.toml\` does not.
- A license identified for the project today may differ in a future release or a vendor-specific wheel.
- The table is the complete direct-declaration list, but it is not a complete transitive SBOM.

A release process must generate the report from the exact resolved build and runtime environments.

### Package-specific components and exceptions

**PyTorch.** PyPI publishes a composite license expression for its distribution. Preserve all relevant license files and notices from the exact wheel/build. CUDA-enabled PyTorch builds and their external NVIDIA components must be audited separately.

**NumPy.** NumPy's main project license is BSD-3-Clause. Some wheel distributions bundle numerical libraries and compatibility code under other licenses, including BSD-3-Clause, BSD-3-Clause-Attribution, 0BSD, MIT, CC0-1.0, and (in some builds) libgfortran under GPL-3.0-with-GCC-exception. Inspect the selected wheel's license files instead of assuming the top-level BSD label covers every binary component.

**Pillow.** Pillow uses the MIT-CMU license. Retain the copyright and permission notice and any notices supplied with the particular binary distribution.

**py7zr.** The published package license expression is LGPL-2.1-or-later. Its upstream package documentation also identifies pylzma, 7-Zip, and the LZMA SDK; retain the license/provenance notices shipped with the package version selected.

**yt-dlp.** The SIFO declaration installs the Python package using the \`websearch\` extra. Upstream says its PyPI source distribution and wheel contain Unlicense code. This must not be generalized to every yt-dlp artifact: PyInstaller-bundled executables can include GPL-3.0-or-later and further third-party code; the upstream release includes separate third-party notices for some formats.

**TorchCodec.** The package's upstream license is BSD-3-Clause. CUDA-enabled builds or external CUDA libraries can add separate NVIDIA terms. The SIFO video reference extra is optional; capture the exact build and codec stack if it is shipped.

## 4. License summaries and obligations

These summaries are deliberately short. Always follow the full canonical license text and the notices included by the exact package.

| License | Description | Practical compliance checks |
|---|---|---|
| AGPL-3.0-or-later | Strong copyleft for covered software, including a network-source provision for modified network-interactive versions. | Provide license, preserve notices, comply with source obligations for the distributed/modified work, and assess section 13 when operating a modified version over a network. |
| Apache-2.0 | Permissive license with express patent grant and conditions. | Include license and applicable NOTICE; mark modified files; review patent-termination clause; no trademark rights. |
| MIT | Permissive license. | Retain copyright and permission notices in copies/substantial portions; preserve disclaimer. |
| BSD-3-Clause | Permissive three-clause BSD license. | Retain notice/conditions/disclaimer; no endorsement using contributor names without permission. |
| BSD-2-Clause | Permissive two-clause BSD license. | Retain copyright notice, conditions, and disclaimer. |
| ISC | Short permissive license similar in effect to MIT. | Include copyright and permission notice; retain disclaimer. |
| LGPL-2.1-or-later | Weak copyleft for libraries. | Preserve license/notices; provide source for LGPL-covered modifications and comply with relinking/reverse-engineering provisions applicable to the distribution. |
| Unlicense | Public-domain dedication, to the extent recognized, with fallback permissions. | Keep the dedication/disclaimer; inspect third-party notices for non-PyPI release formats. |
| MIT-CMU | Pillow's permissive license variant. | Keep copyright/permission statements; comply with its restriction on use of named parties in advertising/endorsement. |
| PyTorch composite | Multiple licenses/exception texts cover a single distribution. | Ship every included copyright/license notice, not one hand-selected license. |
| PSF-2.0 | Python Software Foundation license for the Python interpreter distribution. | Treat it separately from SIFO and from packages installed into Python. Review distro copyright files for bundled interpreter components. |

Canonical texts: [AGPL-3.0-or-later](https://www.gnu.org/licenses/agpl-3.0.html), [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0), [MIT](https://opensource.org/license/mit), [BSD-3-Clause](https://opensource.org/license/bsd-3-clause), [BSD-2-Clause](https://opensource.org/license/bsd-2-clause), [ISC](https://opensource.org/license/isc-license-txt), [LGPL-2.1](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html), [Unlicense](https://unlicense.org/), [MIT-CMU](https://github.com/python-pillow/Pillow/blob/main/LICENSE), and [Python Software Foundation License](https://docs.python.org/3/license.html).

## 5. Model, lineage, and dataset register

### Molmo3-4B

The SIFO manifest records the model as Apache-2.0 and names the source as \`allenai/Molmo3-4B\`. Ai2's official card states Apache-2.0 for the model. It also says the model was trained on third-party datasets that are subject to academic and non-commercial research use only. The card identifies Qwen3-4B-Instruct-2507 and Google SigLIP 2 so400m as initial model components, and both upstream model pages show Apache-2.0.

Required separations:

- Apache-2.0 applies to the model as stated on the model card.
- Ai2 Responsible Use Guidelines and website terms are separate use rules; the Guidelines say they govern Ai2 tools/artifacts alongside website terms and privacy notice.
- The third-party dataset caveat is not replaced by the model weight license.
- Qwen3 and SigLIP 2 remain separately attributed model lineage components.
- SIFO's current manifest sets \`license_and_dataset_terms_reviewed=false\`, so the full review is still open.

Sources: [Molmo3 model card](https://huggingface.co/allenai/Molmo3-4B), [Ai2 Responsible Use Guidelines](https://allenai.org/responsible-use), [Qwen3 model card/license](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507), [SigLIP 2 model page](https://huggingface.co/google/siglip2-so400m-patch14-384).

### OLMo3-1B Stage 4 Instruct checkpoint

The exact SIFO source is \`ArchSpace-Collection/OLMo3-1B-stage4-instruct\` at immutable revision \`927c7e727f830e647007195de7c3cdb6508b5d87\`. The current upstream page describes the Stage 4 checkpoint but does not provide an explicit license field in the visible model card. SIFO's model manifest sets \`license_verified=false\`.

The separate [AllenAI OLMo source-code repository](https://github.com/allenai/OLMo) uses Apache-2.0, but that license does not automatically establish the license of a third-party fine-tuned checkpoint published in another repository. Do not state that the Stage 4 weights are Apache-2.0 without permission evidence for the exact revision, tokenizer/assets, and training dataset.

### Training seed corpus

\`training/sqlite_git_orchestration.jsonl\` is described in \`training/README.md\` as a seed instruction corpus. Neither the JSONL file nor its README declares a separate license, a complete source/author attribution, or a dataset provenance manifest. Treat it as **license-unverified** until its origin, contributors, and permission to use/distribute it are documented. A training script being AGPL-licensed does not automatically license the training examples.

## 6. Operating-system and external asset licenses

The installer and runtime also interact with packages outside the Python project metadata. Examples include Python itself, Git, curl, wget, CA certificates, compiler/build tools, fontconfig, Vulkan loader, Mesa or vendor GPU drivers, codecs, and distribution libraries.

The project does not pin the Linux distribution package set. Do not write one blanket license for “Debian” or “Vulkan”. Record the actual package name/version and inspect its copyright file on the target image. For Debian-family systems:

~~~bash
less /usr/share/doc/python3.11/copyright
less /usr/share/doc/git/copyright
less /usr/share/doc/fontconfig/copyright
~~~

Python's interpreter has its own PSF license; Debian builds can include separately licensed modules and libraries. Git, curl, wget, OpenSSL/CA bundles, Mesa, NVIDIA drivers, CUDA, codecs, and firmware have their own distribution/vendor notices.

System fonts discovered by fontconfig are not bundled by SIFO. Each font's license controls embedding, modification, and redistribution. Search-result pages, websites, photographs, music, videos, captions, and other media remain subject to source-site terms and copyright. A user upload remains the user's/rights-holder's asset; uploading does not grant SIFO redistribution rights.

The repository's \`skills/README.md\` explicitly warns not to copy proprietary skill content without compatible licensing. Preserve that restriction when adding plugin/skill material.

## 7. Generate an installed-environment report

Use the exact installed Python interpreter for each release profile. The following example uses a separate tool environment so \`pip-licenses\` does not become a SIFO runtime dependency:

~~~bash
python3 -m venv /tmp/sifo-license-audit
/tmp/sifo-license-audit/bin/pip install pip-licenses

/tmp/sifo-license-audit/bin/pip-licenses \\
  --python "$HOME/.local/share/sifo/venv/bin/python" \\
  --from=mixed --format=markdown --with-urls \\
  --output-file=THIRD-PARTY-PYTHON-LICENSES.md

/tmp/sifo-license-audit/bin/pip-licenses \\
  --python "$HOME/.local/share/sifo/venv/bin/python" \\
  --from=mixed --format=plain-vertical --with-license-file \\
  --with-notice-file \\
  --output-file=THIRD-PARTY-PYTHON-LICENSE-TEXTS.txt
~~~

This captures installed Python distributions, not all operating-system packages, datasets, fonts, media, or third-party code inside unrelated external binaries. Manually review entries marked UNKNOWN. Run the audit for each optional release profile that is actually distributed and keep the generated report with release artifacts.

## 8. Release gate

Before publishing source, binary, container, \`.sifomodel\`, or a commercial product, confirm all of the following:

- [ ] A root \`LICENSE\` contains the official AGPL-3.0-or-later text after project ownership/contributor rights are verified.
- [ ] Third-party notices include exact versions, copyright lines, license texts, and upstream NOTICE files.
- [ ] A release-specific Python dependency inventory includes the resolved and transitive packages.
- [ ] Bundled OS, GPU driver, CUDA, codec, and font components have their licenses recorded.
- [ ] OLMo3 Stage 4 checkpoint rights and tokenizer/data provenance are documented.
- [ ] Molmo3's third-party dataset terms and Ai2 use guidelines are checked for the target use.
- [ ] The LoRA seed corpus has a declared license and traceable provenance.
- [ ] Model licenses remain separate from SIFO software licensing in manifests and release notices.
- [ ] Immutable model revisions, source URLs, checksums, and audit evidence are retained.

## 9. Primary records

- [SIFO pyproject.toml](../pyproject.toml)
- [SIFO README license declaration](../README.md)
- [OLMo3 Stage 4 SIFO manifest](../models/olmo3-1b-stage4-instruct.json)
- [Molmo3-4B SIFO manifest](../models/molmo3-4b.json)
- [ArchSpace OLMo3-1B Stage 4 model page](https://huggingface.co/ArchSpace-Collection/OLMo3-1B-stage4-instruct)
- [Ai2 Molmo3-4B model card](https://huggingface.co/allenai/Molmo3-4B)
- [Ai2 Responsible Use Guidelines](https://allenai.org/responsible-use)
- [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507)
- [Google SigLIP 2](https://huggingface.co/google/siglip2-so400m-patch14-384)
- [SPDX License List](https://spdx.org/licenses/)

The register records upstream metadata checked on 29 December 2026. Re-audit before every release because model cards, package versions, wheels, bundled binaries, and dataset agreements can change.
