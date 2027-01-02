# Licenses and Third-Party Notices

**Audit date:** 2 January 2027  
**Scope:** the current \`master\` tree, the package metadata in \`pyproject.toml\`, the model manifests in \`models/\`, and the upstream license/model-card records linked below.

This is a repository inventory and engineering guide, not legal advice. A license summary is not a substitute for reading the complete license and the notices shipped with the exact version being used.

## 1. Four different licensing layers

Do not treat every file and downloaded artifact as if it shared one license.

1. **SIFO source and documentation.** The project metadata and README declare AGPL-3.0-or-later for the SIFO project.
2. **Python and system dependencies.** Every dependency keeps its own license, including optional extras and transitive dependencies.
3. **Model weights, tokenizers, processors, and training data.** A model license is independent from the SIFO code license. Dataset terms and acceptable-use policies may add separate restrictions.
4. **External content and user assets.** Search results, websites, images, video/audio, uploaded files, fonts, and operating-system packages keep their own rights and terms.

The SIFO license does not re-license a third-party model, dataset, media file, font, dependency, or user upload.

## 2. Current repository licensing status

| Item | What is present in this repository | Status |
|---|---|---|
| Project license declaration | \`pyproject.toml\` declares \`AGPL-3.0-or-later\`; README repeats the declaration. | Declared |
| Root license text | The root LICENSE file contains the GNU AGPL version 3 text; pyproject.toml declares AGPL-3.0-or-later. | Present; confirm project ownership and contributor rights |
| Third-party notices | No root \`NOTICE\`, \`THIRD-PARTY-LICENSES\`, or equivalent consolidated notice bundle is present. | Missing; release work remains |
| Dependency lock | No Python lockfile or pinned requirements file is present; \`pyproject.toml\` mostly declares lower version bounds. | Not pinned |
| Model license records | The two model manifests have different verification states. | Mixed |
| Training corpus license | \`training/sqlite_git_orchestration.jsonl\` has no explicit license/provenance declaration in the corpus file or its README. | Unverified |

**Important release issue:** the repository does ship the root LICENSE containing GNU AGPL version 3 text, matching the AGPL-3.0-or-later project declaration. The remaining distribution gap is the absence of a consolidated third-party notices bundle. Before publishing binaries, generate that bundle from the exact resolved dependencies and preserve required upstream notices. Contributor rights and file provenance must also be verified; this documentation page does not itself grant or change any license.

## 3. SIFO project license: AGPL-3.0-or-later

The declared project license is the GNU Affero General Public License, version 3 or (at your option) any later version.

At a high level, AGPL is a strong-copyleft license. For covered SIFO code and derivative works:

- Users may run, study, modify, and redistribute the covered software under the license conditions.
- Distribution of modified or combined covered works triggers source-code and license-notice obligations. The exact obligations depend on what is combined and how it is conveyed.
- Section 13 includes a source-offer obligation for a modified version that supports remote network interaction: users interacting with that modified version over a network must be offered access to its corresponding source code under the AGPL terms.
- Copyright and license notices must be retained; the complete license contains the conditions, warranty disclaimer, and liability limits.
- AGPL does not grant rights to third-party models, datasets, trademarks, media, or other materials merely because SIFO can load or display them.

Read the full text: [GNU AGPL-3.0-or-later](https://www.gnu.org/licenses/agpl-3.0.html) · [SPDX identifier](https://spdx.org/licenses/AGPL-3.0-or-later.html).

The project license declaration is not evidence that every file in the repository was independently audited for ownership or compatible inbound licensing. Contributions should identify their author, origin, and license compatibility.

## 4. Model and model-lineage licenses

Model weights have their own terms. Never infer a checkpoint license from the license of the runtime, the model architecture, or a different upstream repository.

| Model/artifact | License evidence | SIFO status and notes |
|---|---|---|
| Molmo3-4B checkpoint | The official [Ai2 Hugging Face model card](https://huggingface.co/allenai/Molmo3-4B) declares Apache-2.0 for the model. | SIFO's manifest records Apache-2.0, but also records \`license_and_dataset_terms_reviewed: false\`. Do not treat dataset review as complete. |
| Molmo3-4B usage terms | The model card points to [Ai2 Responsible Use Guidelines](https://allenai.org/responsible-use). The card also says the model was trained on third-party datasets subject to academic and non-commercial research use only. | These use guidelines and dataset terms are separate from the Apache-2.0 model license. Inspect the individual dataset/source terms before commercial use, redistribution, or building a product on the checkpoint. |
| Qwen3-4B-Instruct-2507 lineage | The [Qwen model repository](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) publishes Apache-2.0. | Listed as a Molmo3-4B initialization/base component. This does not replace the Molmo3 model card or dataset review. |
| SigLIP 2 so400m patch14-384 lineage | The [Google SigLIP 2 model repository](https://huggingface.co/google/siglip2-so400m-patch14-384) publishes Apache-2.0. | Listed as the Molmo3 vision-encoder initialization. Preserve its provenance separately. |
| OLMo3-1B Stage 4 Instruct checkpoint | SIFO pins \`ArchSpace-Collection/OLMo3-1B-stage4-instruct\` at revision \`927c7e727f830e647007195de7c3cdb6508b5d87\`. The current model page does not display an explicit license field for this exact checkpoint. | SIFO's manifest correctly records \`license_verified: false\`. Treat the checkpoint as **license-unverified** until the uploader confirms the rights for the exact fine-tuned weights, tokenizer/assets, and training data. Do not assume Apache-2.0 solely because the separate AllenAI OLMo source-code repository is Apache-2.0. |
| OLMo official source code | The separate [AllenAI OLMo repository](https://github.com/allenai/OLMo) carries Apache-2.0. | This is evidence for that source-code repository, not automatic proof of the license for the separately published ArchSpace Stage 4 checkpoint. |
| SIFO model manifests | \`models/molmo3-4b.json\` and \`models/olmo3-1b-stage4-instruct.json\` are SIFO metadata files. | The manifest describes provenance and verification; it is not itself a license grant for the referenced weights. |

### Molmo3: Apache-2.0 is not the whole usage review

Apache-2.0 is a permissive license with copyright and patent grants, notice-preservation conditions, and no trademark grant. The Molmo3 card nevertheless calls out additional Ai2 usage guidance and third-party dataset terms. Keep the layers separate:

- Model weight license: Apache-2.0, according to Ai2's model card.
- Responsible-use guidance: Ai2 Responsible Use Guidelines and applicable website terms.
- Training-data terms: third-party datasets may be limited to academic/non-commercial research.
- Base-model lineage: Qwen3 and SigLIP 2 have their own Apache-2.0 provenance.

The Ai2 guidelines state that they govern use of Ai2 tools and artifacts alongside Ai2's website terms and privacy notice. See the [guidelines](https://allenai.org/responsible-use) and the [Molmo3 model card](https://huggingface.co/allenai/Molmo3-4B).

### OLMo3 Stage 4: do not fill the license gap by assumption

The exact checkpoint currently pinned by SIFO is published by ArchSpace-Collection, not the AllenAI source-code repository. The current model page describes the checkpoint and its architecture but does not show a license declaration. SIFO's own manifest marks license verification as false. Until the exact checkpoint's rights are confirmed, do not make a commercial-use, redistribution, or relicensing promise for that checkpoint.

Required follow-up evidence: a license file or explicit written declaration from the checkpoint publisher; source revision and weight provenance; tokenizer/config/template asset terms; and the relevant training-dataset/source terms.

## 5. Direct Python dependencies declared by SIFO

The table below covers packages explicitly named in \`pyproject.toml\`, not every transitive package pulled in by pip. The license column reflects the upstream project's published license metadata or license file. Validate the installed version during every release audit because dependency versions are not locked in this repository.

| Package | Declared extra / purpose | Upstream license |
|---|---|---|
| [hatchling](https://pypi.org/project/hatchling/) | Build backend | MIT |
| [safetensors](https://pypi.org/project/safetensors/) | Import, reference, and Molmo3 model files | Apache-2.0 |
| [numpy](https://pypi.org/project/numpy/) | Import, inference, Vulkan, model reference | BSD-3-Clause; wheels may include separately licensed numerical libraries |
| [zstandard](https://pypi.org/project/zstandard/) | Import, inference, Vulkan compression | BSD-3-Clause |
| [tokenizers](https://pypi.org/project/tokenizers/) | Import, inference, Vulkan tokenizer | Apache-2.0 |
| [huggingface-hub](https://pypi.org/project/huggingface-hub/) | Model import/download tooling | Apache-2.0 |
| [Jinja2](https://pypi.org/project/Jinja2/) | Inference templates | BSD-3-Clause |
| [torch](https://pypi.org/project/torch/) | Reference, Molmo3 reference, training | Composite expression reported by PyPI: Apache-2.0, Apache-2.0 WITH LLVM-exception, BSD-2-Clause, BSD-3-Clause, BSL-1.0, ISC, MIT, and Zlib |
| [transformers](https://pypi.org/project/transformers/) | Reference, Molmo3 reference, training | Apache-2.0 |
| [accelerate](https://pypi.org/project/accelerate/) | Reference, Molmo3 reference, training | Apache-2.0 |
| [torchvision](https://pypi.org/project/torchvision/) | Molmo3 reference / vision support | BSD-3-Clause |
| [Pillow](https://pypi.org/project/Pillow/) | Molmo3 reference / image processing | MIT-CMU |
| [torchcodec](https://pypi.org/project/torchcodec/) | Optional Molmo3 video reference | BSD-3-Clause |
| [fastapi](https://pypi.org/project/fastapi/) | Optional server extra | MIT |
| [uvicorn](https://pypi.org/project/uvicorn/) | Optional server extra | BSD-3-Clause |
| [wgpu](https://pypi.org/project/wgpu/) | Vulkan/WebGPU compute | BSD-2-Clause |
| [ddgs](https://pypi.org/project/ddgs/) | Web search | MIT |
| [yt-dlp](https://pypi.org/project/yt-dlp/) | Video/media search and extraction | Unlicense for the Python source/wheel distribution; standalone bundled executables can contain other licenses |
| [requests](https://pypi.org/project/requests/) | Web search HTTP client | Apache-2.0 |
| [py7zr](https://pypi.org/project/py7zr/) | Archive extraction | LGPL-2.1-or-later; see its upstream third-party component notices |
| [pypdf](https://pypi.org/project/pypdf/) | Attachment/PDF support | BSD-3-Clause |
| [openpyxl](https://pypi.org/project/openpyxl/) | XLSX attachment support | MIT |
| [python-pptx](https://pypi.org/project/python-pptx/) | PPTX attachment support | MIT |
| [fusepy](https://pypi.org/project/fusepy/) | Optional virtual-GGUF/FUSE extra | ISC |
| [pytest](https://pypi.org/project/pytest/) | Development/test extra | MIT |
| [ruff](https://pypi.org/project/ruff/) | Development/lint extra | MIT |
| [peft](https://pypi.org/project/peft/) | Optional LoRA training extra | Apache-2.0 |

### Dependency scope matters

- \`[project].dependencies\` is empty. Most Python packages are optional extras.
- The current packaged installer installs the \`import\`, \`inference\`, \`vulkan\`, \`websearch\`, and \`attachments\` extras.
- \`reference\`, \`molmo3-reference\`, \`molmo3-video-reference\`, \`server\`, \`virtual-gguf\`, \`dev\`, and \`training\` are optional groups; they are not all installed in every user's environment.
- \`hatchling\` is a build-system requirement, normally used in an isolated build environment.
- Version strings in \`pyproject.toml\` are mostly lower bounds, not a reproducible lock. A package name in this table does not prove that every optional extra is present in a particular installation.

### Package-specific notices worth retaining

- **PyTorch:** the distribution contains components under more than one license. Preserve the notices shipped with the exact wheel/build; a single “BSD” label is insufficient.
- **NumPy:** the main project is BSD-3-Clause, but packaged wheels may include OpenBLAS, libgfortran, and other vendored components with their own notices and license expressions.
- **Pillow:** upstream calls its license MIT-CMU. Retain its copyright and permission notices.
- **py7zr:** its published license is LGPL-2.1-or-later; its distribution also identifies upstream components such as pylzma, 7-Zip, and the LZMA SDK. Keep the package's own notice files.
- **yt-dlp:** the PyPI source/wheel distribution is Unlicense. Upstream documents additional licenses in some other release formats; notably, PyInstaller-bundled standalone executables can be GPL-3.0-or-later and include further third-party code. SIFO's declared dependency is the Python package, not a promise that every yt-dlp release format has the same license set.
- **TorchCodec:** its upstream license is BSD-3-Clause; CUDA-enabled builds may introduce NVIDIA CUDA terms that must be audited separately.

## 6. License families and practical obligations

This section is a quick operational guide. The full canonical texts control if a summary conflicts with them.

| License | General character | Main points to check before redistribution |
|---|---|---|
| AGPL-3.0-or-later | Strong copyleft | Preserve notices and license; provide corresponding source in covered distribution cases; section 13 addresses modified network-interactive versions. |
| Apache-2.0 | Permissive, with express patent grant | Include license and applicable NOTICE; mark modified files; respect patent-termination terms; no trademark rights. |
| MIT | Permissive | Preserve copyright and permission notice in copies/substantial portions; retain warranty disclaimer. |
| BSD-3-Clause | Permissive | Retain copyright, conditions, and disclaimer; do not use contributor/copyright-holder names to endorse derived products without permission. |
| BSD-2-Clause | Permissive | Retain copyright, conditions, and disclaimer. |
| ISC | Permissive | Include copyright and permission notice; retain disclaimer. |
| LGPL-2.1-or-later | Weak copyleft library license | Preserve notices and license; comply with source/relinking requirements for modifications and distribution of the library; do not remove users' rights under LGPL. |
| Unlicense | Public-domain dedication where recognized, with fallback permission | Keep the declaration/disclaimer when supplied; still respect third-party code and content included in other release formats. |
| MIT-CMU | Permissive | Preserve copyright and permission notices; do not use the named parties for advertising/endorsement without permission. |
| PyTorch composite licenses | Multiple permissive licenses and exceptions | Retain all notices supplied with the exact wheel/build and any included component. |
| PSF-2.0 (Python interpreter) | Python Software Foundation license | Applies to the Python interpreter distribution, not to SIFO source or installed pip packages. Check the operating-system package copyright files for bundled components. |

Canonical texts: [AGPL-3.0-or-later](https://www.gnu.org/licenses/agpl-3.0.html) · [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0) · [MIT](https://opensource.org/license/mit) · [BSD-3-Clause](https://opensource.org/license/bsd-3-clause) · [BSD-2-Clause](https://opensource.org/license/bsd-2-clause) · [ISC](https://opensource.org/license/isc-license-txt) · [LGPL-2.1](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html) · [Unlicense](https://unlicense.org/) · [MIT-CMU](https://github.com/python-pillow/Pillow/blob/main/LICENSE) · [PSF License](https://docs.python.org/3/license.html).

## 7. System packages, fonts, and external content

The installer and runtime can rely on software outside Python's \`pyproject.toml\`, including Git, Python, curl, wget, CA certificates, compiler/build tools, fontconfig, Vulkan loader/drivers, and distribution GPU libraries. These are installed or supplied by the operating system; they are not re-licensed by SIFO. Their exact versions and licenses depend on the Linux distribution and GPU vendor.

On Debian-based systems, review the copyright file for every installed package, for example:

~~~bash
less /usr/share/doc/python3.11/copyright
less /usr/share/doc/git/copyright
less /usr/share/doc/fontconfig/copyright
~~~

Only inspect paths for packages actually installed on that system. Vulkan drivers (Mesa or vendor drivers), CUDA components, codecs, and hardware firmware may have separate licenses.

Other asset boundaries:

- **System fonts:** SIFO discovers fonts via fontconfig; it does not bundle their font files. Each font retains its own license and embedding/redistribution permissions.
- **Web/media search:** SIFO's code license does not grant rights to search-result pages, photographs, video, music, captions, or downloaded media. Follow the source site's terms, copyright, and API conditions.
- **User uploads and prompts:** users retain their rights; uploading a file does not transfer its copyright to SIFO or grant SIFO permission to redistribute it.
- **External skills/plugins:** do not copy proprietary or third-party skill content into \`skills/\` unless the license allows it. The repository's Skills README already warns about incompatible proprietary skill content.

## 8. Reproducible license audit for an installed environment

Because Python dependency versions are not locked, generate a license report from the exact environment intended for the release. Do not rely only on this source-level list.

Example using an isolated audit-tool environment so the audit utility does not become a SIFO runtime dependency:

~~~bash
python3 -m venv /tmp/sifo-license-audit
/tmp/sifo-license-audit/bin/pip install pip-licenses

/tmp/sifo-license-audit/bin/pip-licenses \\
  --python "$HOME/.local/share/sifo/venv/bin/python" \\
  --from=mixed --format=markdown --with-urls \\
  --output-file=THIRD-PARTY-PYTHON-LICENSES.md

/tmp/sifo-license-audit/bin/pip-licenses \\
  --python "$HOME/.local/share/sifo/venv/bin/python" \\
  --from=mixed --format=plain-vertical \\
  --with-license-file --with-notice-file \\
  --output-file=THIRD-PARTY-PYTHON-LICENSE-TEXTS.txt
~~~

The tool reports installed Python distributions, not every system library, model dataset, font, website asset, or license embedded in external binaries. Review any package reported as UNKNOWN manually. Keep the report with release artifacts and compare it after every dependency update.

## 9. Release checklist

Before publishing a SIFO source archive, binary, container, model package, or commercial product:

- [ ] Add the official AGPL-3.0-or-later text to a root \`LICENSE\` file after confirming the project's contributor/ownership basis.
- [ ] Create a third-party notices bundle containing exact package versions, license texts, copyright notices, and applicable NOTICE files.
- [ ] Generate the report from the exact resolved dependency environment, including optional extras actually shipped.
- [ ] Record operating-system, GPU driver, CUDA, codec, and font dependencies where bundled or redistributed.
- [ ] Resolve the OLMo3 Stage 4 checkpoint license and its tokenizer/data provenance before redistribution or commercial promises.
- [ ] Review Molmo3's third-party dataset terms and Ai2 Responsible Use Guidelines for the intended use case.
- [ ] Establish the license and provenance of \`training/sqlite_git_orchestration.jsonl\` before distributing or using it in a training release.
- [ ] Keep model licenses separate from the SIFO software license in every \`.sifomodel\` manifest and release notice.
- [ ] Preserve source links, immutable revisions, checksums, and evidence for every model and third-party component.

## 10. Audit sources

- SIFO's declared metadata: [\`pyproject.toml\`](../pyproject.toml) and [README License section](../README.md).
- SIFO model manifests: [OLMo3 Stage 4](../models/olmo3-1b-stage4-instruct.json) and [Molmo3-4B](../models/molmo3-4b.json).
- Upstream OLMo3 checkpoint: [ArchSpace-Collection model page](https://huggingface.co/ArchSpace-Collection/OLMo3-1B-stage4-instruct).
- Molmo3 and terms: [Ai2 Molmo3-4B model card](https://huggingface.co/allenai/Molmo3-4B) and [Ai2 Responsible Use Guidelines](https://allenai.org/responsible-use).
- Base model lineage: [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) and [SigLIP 2](https://huggingface.co/google/siglip2-so400m-patch14-384).
- Dependency declarations: [\`pyproject.toml\`](../pyproject.toml). Package license links are listed in section 5.

The audit reflects metadata and upstream sources reviewed on 29 December 2026. Recheck them before each release; an upstream model card, dependency version, bundled binary, or dataset agreement may change.
