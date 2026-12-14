"""Render stored benchmark data without importing/timing the measured library."""

import argparse
import html
import json
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
CONTROL_LABELS = {
    "numpy_histogram_integer_bins": "NumPy histogram (integer bins)",
    "astropy_convolve_fft": "Existing Astropy convolve_fft",
    "astropy_ufunc_reduceat": "Existing Astropy ufunc.reduceat",
    "numpy_regular_cadence_reduction": "NumPy regular-cadence reduction",
    "numpy_regular_cadence_pipeline": "NumPy regular-cadence pipeline",
    "numpy_lexsort": "NumPy lexsort",
    "numpy_lexsort_regular_pipeline": "NumPy lexsort + regular-cadence pipeline",
    "numpy_lexsort_padded_pipeline": "NumPy lexsort + padded-group pipeline",
    "numpy_lexsort_exact_length_pipeline": "NumPy lexsort + exact-length pipeline",
}


def _algorithm_controls(rows):
    for row in rows:
        for label, control in (row.get("algorithm_controls") or {}).items():
            yield row, label, control


def _markdown(value):
    return html.escape(str(value), quote=False).replace("|", "\\|").replace("\n", " ")


def _ratio(value):
    return f"{value:.2f}×" if isinstance(value, (int, float)) else "unrecorded"


def _interval(values):
    return f"{values[0]:.2f}–{values[1]:.2f}×" if values is not None else "unrecorded"


def _source_provenance(directory, reports):
    index_path = directory / "source-index.json"
    index = json.loads(index_path.read_text()) if index_path.exists() else {}
    records = index.get("revisions", [])
    legacy = index.get("experiments", [])
    result = {}
    for name, report in reports.items():
        filename = name + ".json"
        digest = report["metadata"].get("source_sha256")
        candidates = [r for r in records if filename in r.get("reports", [])]
        candidates += [r for r in legacy if r.get("report") == filename]
        matches = [r for r in candidates if digest and r.get("source_sha256") == digest]
        proof = {
            "source_sha256": digest,
            "status": "unindexed",
            "index": "source-index.json" if index_path.exists() else None,
        }
        if len(matches) == 1 and matches[0].get("archive"):
            revision = matches[0]
            proof.update(
                status="indexed",
                revision=revision.get("id", "legacy index"),
                archive=revision["archive"],
                archive_url=quote(revision["archive"], safe="/"),
            )
        result[name] = proof
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "benchmarks")
    args = parser.parse_args()
    directory = args.directory.resolve()
    reports = {}
    preferred = [
        "balanced",
        "ragged",
        "compiled_controls",
        "smoke",
        "medium",
        "large",
        "super",
        "histogram_medium",
        "histogram_large",
        "histogram_super",
        "observed",
        "observed_photometry_g",
        "observed_photometry_all",
        "observed_all",
        "observed_g",
        "resource_guards",
        "broad",
    ]
    paths = sorted(
        directory.glob("*.json"),
        key=lambda p: (preferred.index(p.stem) if p.stem in preferred else 999, p.stem),
    )
    for path in paths:
        payload = json.loads(path.read_text())
        if "metadata" in payload and "results" in payload:
            reports[path.stem] = payload
    provenance = _source_provenance(directory, reports)
    lines = [
        "# Measured benchmark results",
        "",
        "These are measured cases on the recorded host, not a 90% workflow-coverage study.",
        "Generated fixtures are synthetic unless marked observed. Each speedup compares",
        "the same public workflow to Astropy; fallbacks remain visible. Full raw samples,",
        "A/A controls, source hashes, build metadata and RSS live in the linked JSON files.",
        "",
    ]
    for tier, report in reports.items():
        proof = provenance[tier]
        lines += [
            f"## {tier.capitalize()}",
            "",
            f"[Raw results]({tier}.json)",
            "",
            f"Source digest: `{proof['source_sha256'] or 'unrecorded'}`.",
            (
                f"Indexed revision **{_markdown(proof['revision'])}**: "
                f"[{_markdown(proof['archive'])}]({proof['archive_url']})."
                if proof["status"] == "indexed"
                else "Source archive: unindexed for this report/digest."
            ),
            (
                "[Source index](source-index.json). Links match report filename "
                "and recorded source digest; "
                "the renderer does not validate archive contents."
                if proof["index"]
                else "No source revision index was provided."
            ),
            "",
            "| Workflow | Elements | Backend | Median speedup | "
            "Bootstrap 95% interval | A/A ratio | Verdict |",
            "| --- | ---: | --- | ---: | --- | ---: | --- |",
        ]
        for row in report["results"]:
            if row["status"] != "passed":
                lines.append(f"| {row['case']} | — | {row['status']} | — | — | — | — |")
                continue
            native = any(d["backend"] == "rust" for d in row["dispatch"])
            interval = row["speedup_bootstrap_95_interval"]
            backend = row.get("backend", "Rust" if native else "Astropy")
            lines.append(
                f"| {row['case']} | {row['elements']:,} | {backend} | "
                f"{row['speedup']:.2f}× | {interval[0]:.2f}–{interval[1]:.2f}× | "
                f"{row['aa_ratio']:.3f} | {row.get('performance_verdict', 'unrecorded')} |"
            )
        lines.append("")
        passed = [r for r in report["results"] if r["status"] == "passed"]
        controls = list(_algorithm_controls(passed))
        if controls:
            lines += [
                "### Named algorithm controls",
                "",
                "These ratios compare Rastropy with the named NumPy or existing Astropy FFT "
                "alternative, rather than attributing the public Astropy speedup to Rust alone. "
                "Intervals describe paired comparisons; there is no separate control/control "
                "noise screen or performance verdict for these alternatives.",
                "",
                "| Workflow | Elements | Named control | Control median | Control speedup vs "
                "Astropy | Rastropy speedup vs named control | Paired 95% interval | Parity |",
                "| --- | ---: | --- | ---: | ---: | ---: | --- | --- |",
            ]
            for row, label, control in controls:
                seconds = row["timings"].get(control["timing_key"], {}).get("median_seconds")
                median = f"{seconds:.6f}s" if seconds is not None else "unrecorded"
                lines.append(
                    f"| {_markdown(row['case'])} | {row['elements']:,} | "
                    f"{_markdown(CONTROL_LABELS.get(label, label))} | "
                    f"{median} | {_ratio(control.get('speedup_vs_astropy'))} | "
                    f"{_ratio(control.get('rastropy_speedup_vs_control'))} | "
                    f"{_interval(control.get('rastropy_vs_control_bootstrap_95_interval'))} | "
                    f"{_markdown(control.get('parity', {}).get('status', 'unrecorded'))} |"
                )
            interpretations = dict.fromkeys(
                control["interpretation"]
                for row, label, control in controls
                if control.get("interpretation")
            )
            lines += ["", *[_markdown(text) for text in interpretations], ""]
        by_category = {}
        for row in passed:
            category = row.get("category", "unclassified")
            bucket = by_category.setdefault(category, [0, 0])
            bucket[1] += 1
            bucket[0] += any(d["backend"] == "rust" for d in row["dispatch"])
        if by_category and set(by_category) != {"unclassified"}:
            lines += ["Accelerator routes in this **selected, unweighted corpus**:", ""]
            for name, (native, total) in by_category.items():
                lines.append(f"- {name}: {native}/{total} cases use Rust (including mixed routes).")
            lines += [
                "",
                "These counts are not astronomer-population coverage or speedup claims.",
                "",
            ]
    extra = directory / "fft_baseline.json"
    if extra.exists():
        fft = json.loads(extra.read_text())
        lines += [
            "## Existing FFT algorithm control",
            "",
            f"On the 512² / 257² case, Rastropy is **{fft['speedup_vs_astropy_fft']:.2f}×** "
            "relative to Astropy `convolve_fft`, compared with the much larger gain over "
            "Astropy direct `convolve`. These APIs differ; this is an algorithm comparison.",
            "[Raw FFT comparison](fft_baseline.json)",
            "",
        ]
    lines += [
        "## Limits",
        "",
        "All results are empirical. Five samples and a bootstrap interval do not establish "
        "cross-machine performance. High-redshift and delegated namespace "
        "controls are expected to remain near parity. Only the cases and sizes in the linked "
        "raw reports were measured; omitted workloads are not measured results. "
        "RSS includes imports and data setup; see the methodology for interpretation. "
        "The full 100× / 90% target is not established.",
        "",
    ]
    (directory / "results.md").write_text("\n".join(lines))
    # Compact interactive in-thread report; no external scripts, fonts or network.
    title = "Rastropy measured workflows"
    template = r"""<!doctype html><html><head><meta charset="utf-8">
<style>
:root { font-family:var(--font-sans,system-ui); color:var(--foreground); }
body { margin:0; } h2 { font-size:19px; margin:0 0 10px; } p { line-height:1.5; }
select { padding:7px; border-radius:var(--radius,6px); background:var(--secondary);
 color:var(--foreground); border:1px solid var(--border); font:inherit; }
.muted { color:var(--muted-foreground); font-size:13px; }
svg { width:100%; display:block; } svg text { fill:currentColor; font-size:12px; }
.bar { fill:var(--chart-1,currentColor); opacity:.85; }
.grid { stroke:currentColor; opacity:.15; } .interval { stroke:currentColor; stroke-width:2; }
table { width:100%; border-collapse:collapse; font-size:12px; margin-top:12px; }
th,td { text-align:right; border-bottom:1px solid var(--border); padding:7px 3px; }
th:first-child,td:first-child { text-align:left; } details { margin-top:12px; }
</style></head><body>

<label for="tier">Dataset: </label><select id="tier"></select>
<p class="muted" id="description"></p><div id="chart"></div>
<p class="muted" id="provenance" style="overflow-wrap:anywhere"></p>
<p class="muted">Speedup versus Astropy, logarithmic scale; whiskers show bootstrap 95% intervals.
Cases using Rust shown above. Routes describe audited hooks; constructors,
containers and ERFA calendar work can remain reference even on a Rust-labelled route.
Faded bars and * mark inconclusive noise-screen results.
All cases remain in the table.</p>
<details><summary>All workflows and absolute timings</summary><div id="table"></div></details>
<details id="algorithm-controls"><summary>Named algorithm controls and paired ratios</summary>
<p class="muted">Rastropy versus the named NumPy or existing Astropy FFT alternative.
These comparisons separate algorithm choice from the main public-API speedup; they do not
measure a pure language effect. Paired intervals have no separate control/control noise screen.</p>
<div id="controls" style="overflow-x:auto"></div></details>
<p id="fft" class="muted"></p>
<p><strong>100× across 90% of workflows is not established.</strong>
Compatibility fallbacks reuse Astropy. Results apply to the recorded host and cases.</p>
<script>
const data = __DATA__;
const provenance = __PROVENANCE__;
const fft = __FFT__;
const names = {balanced:'Balanced groups',ragged:'Ragged groups',reductions:'Grouped reductions',
 compiled_controls:'Compiled algorithm controls',
 observed_photometry_g:'Observed photometry · G band',
 observed_photometry_all:'Observed photometry · all bands',
 observed_all:'Observed photometry · all bands',observed_g:'Observed photometry · g band',
 histogram_medium:'Histograms · medium tier',histogram_large:'Histograms · large tier',
 histogram_super:'Histograms · super tier',
 wide_medium:'Wide IDs · medium',wide_large:'Wide IDs · large',
 medium:'Medium tier',large:'Large tier',super:'Super tier',
 huge:'Huge tier',extreme:'Extreme tier',observed:'Observed inputs',smoke:'Smoke tier',
 broad:'Broad-kernel cases',guard_checks:'Final guard checks',
 resource_guards:'Resource guard checks'};
const labels = {grouped_median:'Grouped median',grouped_std:'Grouped standard deviation',
 grouped_var:'Grouped variance',grouped_min:'Grouped minimum',grouped_max:'Grouped maximum',
 epoch_catalog:'Epoch catalog summary',epoch_catalog_wide:'Epoch summary · wide IDs',
 epoch_catalog_string:'Epoch summary · string IDs',
 epoch_catalog_multikey:'Epoch summary · source + band',
 epoch_catalog_multikey_wide:'Epoch summary · wide ID + band',
 ztf_group:'ZTF object/filter grouping',ztf_unique:'ZTF first measurement',
 ztf_catalog:'ZTF float32 summary',ztf_catalog_io:'ZTF summary with warm input I/O',
 histogram_uniform:'Uniform-bin histogram',histogram_blocks:'Bayesian Blocks histogram',
 histogram_blocks_edges:'Bayesian Blocks edges',histogram_scott:'Scott-rule histogram',
 image_wavelet:'Wavelet filtering',image_dog:'Difference of Gaussians',
 table_group_wide:'Group wide IDs',table_unique_wide:'Unique wide IDs',
 table_join_wide:'Join wide IDs',
 cosmology_distance:'Comoving distance',cosmology_catalog:'Cosmology catalog',
 image_psf:'Gaussian PSF',image_psf_broad:'Broad Gaussian PSF',robust_mad:'Robust scatter',
 sigma_clip:'Mean sigma clipping',sigma_clip_median:'Default median clipping',
 sigma_clipped_stats:'Clipped background',mad_axis:'Per-source MAD',
 cosmology_planck_distance:'Planck18 distances',cosmology_planck_lookback:'Planck18 lookback',
 cosmology_planck_age:'Planck18 age',image_masked:'Bad-pixel smoothing',
 imaging_pipeline:'FITS processing pipeline',coordinates:'ICRS → Galactic',
 coordinates_separation:'Catalog separations',coordinates_position_angle:'Position angles',
 table_group:'Catalog grouping',table_unique:'Unique catalog rows',table_join:'Catalog ID join',
 table_group_multi:'Group integer keys',table_unique_multi:'Unique integer keys',
 table_group_u64:'Group unsigned 64-bit IDs',table_unique_u64:'Unique unsigned 64-bit IDs',
 survey_catalog:'Survey catalog pipeline',time_iso:'UTC → ISO',time_isot:'UTC → ISOT',
 time_yday:'UTC → year/day',time_datetime64:'UTC → datetime64',
 time_datetime64_day:'UTC → datetime64 days',time_datetime64_minute:'UTC → datetime64 minutes',
 wcs:'TAN pixel → sky',wcs_inverse:'TAN sky → pixel',biweight_location:'Biweight location',
 biweight_midvariance:'Biweight midvariance',biweight_scale:'Biweight scale',
 bayesian_events:'Bayesian event bins'};
const esc = s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const count = r=>Number.isFinite(r.elements)?Number(r.elements).toLocaleString():'unrecorded';
const ratio = value=>Number.isFinite(value)?value.toFixed(2)+'×':'unrecorded';
const interval = values=>Array.isArray(values)?
 values.map(v=>v.toFixed(2)).join('–')+'×':'unrecorded';
const controlLabels = {numpy_histogram_integer_bins:'NumPy histogram (integer bins)',
 astropy_convolve_fft:'Existing Astropy convolve_fft',
 astropy_ufunc_reduceat:'Existing Astropy ufunc.reduceat',
 numpy_regular_cadence_reduction:'NumPy regular-cadence reduction',
 numpy_regular_cadence_pipeline:'NumPy regular-cadence pipeline',
 numpy_lexsort:'NumPy lexsort',
 numpy_lexsort_regular_pipeline:'NumPy lexsort + regular-cadence pipeline',
 numpy_lexsort_padded_pipeline:'NumPy lexsort + padded-group pipeline'};
const select = document.querySelector('#tier');
for (const key of Object.keys(data)) { const opt=document.createElement('option');
 opt.value=key; opt.textContent=names[key]||key; select.append(opt); }
function draw(){
 const key=select.value, report=data[key], rows=report.results.filter(r=>r.status==='passed');
 const native=rows.filter(r=>r.dispatch.some(d=>d.backend==='rust'));
 const observed=key==='observed'||key.startsWith('observed_')||
  Object.keys(report.metadata.sources||{}).length>0;
 document.querySelector('#description').textContent=
  `Requested ${report.metadata.repeats} randomized rounds · ${rows.length} parity passes · `+
 `${report.results.length-rows.length} skips/failures · `+
  (observed?'Observed inputs':'Seeded synthetic astronomy workloads')+
  '. Tier names are presets; each row shows its recorded actual element count.';
 const proof=provenance[key];
 let source=`Source digest: <code>${esc(proof.source_sha256||'unrecorded')}</code>. `;
 source+=proof.status==='indexed'?
  `Indexed revision ${esc(proof.revision)}: <a href="${esc(proof.archive_url)}">`+
  `${esc(proof.archive)}</a>. `:'Source archive: unindexed for this report/digest. ';
 source+=proof.index?'<a href="source-index.json">Source index</a>. '+
  'Links match filename and source digest; archive contents are not verified by the renderer.':
  'No source revision index was provided.';
 document.querySelector('#provenance').innerHTML=source;
 const width=680,left=170,right=606,top=32,rowHeight=42,height=top+rowHeight*native.length+36;
 const ratios=native.flatMap(r=>[r.speedup,...r.speedup_bootstrap_95_interval])
  .filter(v=>Number.isFinite(v)&&v>0);
 const lower=Math.min(.5,ratios.reduce((a,b)=>Math.min(a,b),.5)*.8);
 const upper=Math.max(1000,ratios.reduce((a,b)=>Math.max(a,b),1000)*1.2);
 const logLower=Math.log10(lower),logUpper=Math.log10(upper);
 const x=v=>left+(Math.log10(Math.max(lower,v))-logLower)/(logUpper-logLower)*(right-left);
 let svg=`<svg role="img" aria-label="Native workflow speedups" viewBox="0 0 ${width} ${height}"`+
 ` style="height:${height}px">`;
 for(let power=Math.ceil(logLower);power<=Math.floor(logUpper);power++){
 const tick=10**power;svg+=`<line class="grid" x1="${x(tick)}" x2="${x(tick)}"`+
 ` y1="20" y2="${height-24}"/><text x="${x(tick)}" y="14" text-anchor="middle">${tick}×</text>`;}
 native.forEach((r,i)=>{const y=top+i*rowHeight,ci=r.speedup_bootstrap_95_interval;
 svg+=`<text x="0" y="${y+12}">${esc(labels[r.case]||r.case)}</text>`+
 `<text x="0" y="${y+29}" style="font-size:10px;opacity:.7">${esc(count(r))} elements</text>`+
 `<rect class="bar" style="opacity:${r.performance_verdict==='inconclusive'?0.3:0.85}"`+
 ` x="${Math.min(x(1),x(r.speedup))}" y="${y+2}"
 width="${Math.abs(x(r.speedup)-x(1))}" height="22"/>`+
 `<line class="interval" x1="${x(ci[0])}" x2="${x(ci[1])}" y1="${y+13}" y2="${y+13}"/>`+
 `<text x="${Math.min(637,x(r.speedup)+10)}" y="${y+18}">${r.speedup.toFixed(1)}×`+
 `${r.performance_verdict==='inconclusive'?' *':''}</text>`;});
 document.querySelector('#chart').innerHTML=svg+'</svg>';
 let table='<table><tr><th>Workflow</th><th>Elements</th><th>Astropy</th><th>Rastropy</th>'+
 '<th>Speedup</th><th>Route</th><th>Verdict</th></tr>';
 report.results.forEach(r=>{
 if(r.status!=='passed'){table+=`<tr><td>${esc(r.case)}</td><td colspan="6">`+
 `${esc(r.status+': '+(r.reason||r.error||''))}</td></tr>`;return;}
 table+=`<tr><td>${esc(labels[r.case]||r.case)}</td><td>${esc(count(r))}</td>`+
 `<td>${r.timings.astropy.median_seconds.toFixed(4)}s</td>`+
 `<td>${r.timings.rastropy.median_seconds.toFixed(4)}s</td><td>${r.speedup.toFixed(2)}×</td>`+
 `<td>${esc(r.backend||(r.dispatch.some(d=>d.backend==='rust')?'Rust':'Astropy'))}</td>`+
 `<td>${esc(r.performance_verdict||'unrecorded')}</td></tr>`;});
 document.querySelector('#table').innerHTML=table+'</table>';
 const controls=rows.flatMap(r=>
 Object.entries(r.algorithm_controls||{}).map(([label,c])=>({r,label,c})));
 document.querySelector('#algorithm-controls').hidden=controls.length===0;
 let controlTable='<table><tr><th>Workflow</th><th>Elements</th><th>Named control</th>'+
 '<th>Control median</th><th>Control vs Astropy</th><th>Rastropy vs named control</th>'+
 '<th>Paired 95% interval</th><th>Parity</th></tr>';
 controls.forEach(({r,label,c})=>{
 const seconds=r.timings[c.timing_key]?.median_seconds;
 controlTable+=`<tr><td>${esc(labels[r.case]||r.case)}</td><td>${esc(count(r))}</td>`+
 `<td>${esc(controlLabels[label]||label)}</td>`+
 `<td>${Number.isFinite(seconds)?seconds.toFixed(6)+'s':'unrecorded'}</td>`+
 `<td>${ratio(c.speedup_vs_astropy)}</td><td>${ratio(c.rastropy_speedup_vs_control)}</td>`+
 `<td>${interval(c.rastropy_vs_control_bootstrap_95_interval)}</td>`+
 `<td>${esc(c.parity?.status||'unrecorded')}</td></tr>`;
 if(c.interpretation){
 controlTable+=`<tr><td colspan="8" class="muted">${esc(c.interpretation)}</td></tr>`;
 }
 });
 document.querySelector('#controls').innerHTML=controls.length?controlTable+'</table>':'';
 document.querySelector('#fft').textContent=fft?
  `Algorithm control: ${fft.speedup_vs_astropy_fft.toFixed(2)}× `+
  'versus Astropy’s existing convolve_fft '+
  'on the broad-PSF task. The larger direct-convolution gain includes algorithm selection.':'';
}
select.addEventListener('change',draw); draw();
</script></body></html>"""
    template = template.replace("__DATA__", json.dumps(reports).replace("</", "<\\/"))
    template = template.replace("__PROVENANCE__", json.dumps(provenance).replace("</", "<\\/"))
    template = template.replace(
        "__FFT__", extra.read_text().replace("</", "<\\/") if extra.exists() else "null"
    )
    (directory / "report.html").write_text(template)
    print(html.escape(title))


if __name__ == "__main__":
    main()
