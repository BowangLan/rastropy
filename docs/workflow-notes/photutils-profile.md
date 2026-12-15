# Photutils annular-background execution profile: resolve-only

> Historical report. [Archive contents and limits](README.md) · [Workflow guide](../workflow-mix.md)

The isolated profile locks **CPython3.12 / Astropy7.2.4 / NumPy2.5.5 / SciPy1.18.1 / Photutils3.1.1**, plus **Matplotlib3.11.2** because the selected section contains plotting code. `.python-version` selects the existing CPython3.12.16 patch release. The lock targets CPython on Linux x86_64. It resolved18 packages with uv0.13.13 and preserved every requested scientific pin. Matplotlib3.11.2 is a necessary explicit plotting pin, verified against its [primary release metadata](https://pypi.org/project/matplotlib/3.11.2/).

**Nothing was installed, built, synchronized or scientifically executed.** There is no `.venv` in this profile. `uv lock --no-build --no-sources --no-python-downloads` used the existing interpreter and public package metadata; the isolated uv cache contains index/metadata files, not downloaded wheel/sdist payloads. A solvable lock and advertised compatible wheels do not prove importability, ABI compatibility, recipe parity, or a speedup.

The selected workflow is the exact [Photutils3.1.1 aperture guide, lines1004–1159](https://github.com/astropy/photutils/blob/08f0104dacaf205a85692ec64367ff4b861e9981/docs/user_guide/aperture.rst#L1004-L1159), at commit `08f0104dacaf205a85692ec64367ff4b861e9981`. All54 retained archive members were checked against `docs/workflow-evidence/source-index.json`; the15 retained Photutils source/data/license files were also checked against their original Git blobs. Archive SHA256 is `b079c6b338b75228147720d6e92749141c026e80b94f5f11288097285bed9e2d`. Additional tiny pinned source files establish plotting and metadata semantics; no external image data was fetched.

- `pyproject.toml`, `.python-version`, `uv.lock`: isolated exact dependency profile.
- `lock-result.json`: exact command, versions, advertised wheel hashes and status; no runtime admission claim.
- `block-inventory.json`: all33 ordinary source statements, one complete plot block, exact original lines/raw source/expected output/imports, zero source skips/failures, and the explicit earlier NumPy import prerequisite.
- `execution-plan.json`: complete ordered plan, dependency rationale, plot contexts, data hashes and unresolved admission decisions.
- `source-provenance.json`, `additional-source-manifest.json`, `matplotlib-source-manifest.json`: original source/archive provenance and hash checks.
- `sources/`: retained upstream bytes. Original recipe and parameter table remain separate from the plan; no import rewriting has been applied.
- `prepare_admission.py`: stdlib-only extraction/checking tool; it never imports a scientific package or executes a recipe block.

## Complete selected scope

The source computes ordinary annular means, aperture flux/error/overlap areas, formatted QTable columns and background-subtracted fluxes; then it computes SigmaClip-based annular medians and the `local_bkg` variant. Preserve both branches and their rebindings. There are33 doctest statements and a separate plot directive, not34 independent workflows. The earlier line296 `import numpy as np` is a disclosed standalone-extraction prerequisite. The section contains no SKIP, expected exception, IPython syntax or remote-data directive.

The packaged fixture is synthetic300×500 with100 Gaussians, background5, noiseσ=2 and seed0; only three positions are measured. Its original ECSV parameter bytes are pinned locally, SHA256 `411f1fe1979e29f4835f11c85d060b414a88482b6c2eeb69bf7ab49d08981171`. Generated array bytes remain unmaterialized until a future authorized run validates the installed distribution's packaged data. This is not observational image coverage or a large-data performance case.

## Plot semantics are part of admission

P01 imports Matplotlib, Astropy `simple_norm`, and Photutils helpers, regenerates the same image/apertures, creates a6×6 figure, draws the cutout, aperture/annulus overlays and legend. It has no `:context:` option: the inspected Matplotlib plot driver uses a **fresh separate namespace**, not the ordinary doctest namespace. It closes prior figures, resets rcParams, executes the block, renders all configured outputs, then clears plot state. Photutils' pinned `docs/conf.py` sets `plot_pre_code=''`, `plot_apply_rcparams=True`, specific rcParams and output formats `png,hires.png,pdf,svg`. Keep these settings, including an empty plot pre-code; do not rely on Sphinx's default implicit NumPy import. Source snippets and planned DPI are in `execution-plan.json`.

This minimal code-block profile deliberately excludes the full Sphinx documentation build and its site/theme/extensions. Future replay must implement and admit the documented plot-block context/render contract explicitly; it must not claim a full upstream Sphinx build. If actual Sphinx-driver/site equivalence is required, create a separate exact lock for Sphinx/sphinx-astropy/site extensions rather than silently expanding this profile. No PNG/PDF/SVG artifact has been rendered here.

## Remaining blockers before execution

Photutils `_get_meta()` embeds `datetime.now()` and installed package versions in aperture metadata, which `to_table()` copies into QTable metadata. Independent runs therefore need an explicit clock-observation policy; silently dropping or normalizing timestamps would not meet strict parity. `_get_version_info()` attempts optional `gwcs`/Bottleneck imports and records missing versions as None; this profile intentionally leaves both absent. Regions/Shapely are not needed for the explicit CircularAperture/CircularAnnulus inputs; region conversion is a different branch. Fonts, backend, rcParams, output timestamps/IDs and renderer versions need a predeclared figure comparison contract.

Next steps are environment installation/verification in this separate profile, package-data byte checks, plot/clock/observation admission, then complete independent reference/candidate runs. Caller-only Astropy import rewriting reaches the caller's forwarded SigmaClip class and visualization helper, while Photutils' internal Astropy bindings and compiled batch drivers remain unchanged. No runtime pass, speed or population-frequency claim follows from this preparation.
