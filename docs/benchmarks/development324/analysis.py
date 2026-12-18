"""Render matched stock, prior, current and alternate survey timings."""

from statistics import median

from scripts.position_charts import CURRENT, SIZES, STAGES, measurements, read


def interval(ratio, lo, hi):
    return f"{ratio:.3f}× [{lo:.3f}, {hi:.3f}]"


def row(tier, stage, cpu):
    m = measurements(tier, stage, cpu=cpu, study=CURRENT)
    name = f"{SIZES[tier]:,}" if tier in SIZES else "105,783"
    times = ["stock", "repeat"]
    if tier in SIZES:
        times.append("previous")
    times.append("scoped")
    if stage == "total":
        times.append("numeric")
    cells = [f"[{name}]({tier}.json)", str(m["rounds"]), *(f"{m[k]:,.3f}" for k in times)]
    noisy = "Noisy repeat"
    cells.append(interval(m["ratio"], m["low"], m["high"]) if m["stable"] else noisy)
    if tier in SIZES:
        cells.append(interval(*m["change"]) if m["stable"] else noisy)
    cells.append(interval(m["control"], *m["repeat_interval"]))
    return "| " + " | ".join(cells) + " |"


def report():
    print("""# Catalog text measurements

[Charts and calls](README.md) · [ZTF design](METHOD.md) · [SDSS design](SDSS.md) ·
[Parity](PROOF.md) · [ZTF run](https://github.com/BowangLan/rastropy/actions/runs/50258026522) ·
[SDSS run](https://github.com/BowangLan/rastropy/actions/runs/50259038024)

Times are medians in milliseconds. Each ratio uses paired rounds with
a 95% bootstrap interval. Speedup compares original Astropy with the
current Rust build. Prior/current compares the previous Rust build with
the current build on the same machine. The independent Astropy repeat
checks noise. A ratio interval outside 0.95–1.05 on that check withholds
speedups. Compare within rows. Each job used a separate runner.

The two ZTF timers overlap. The file job includes the constructor. Numeric
means NumPy reads both columns and stock Astropy handles the coordinates.
The SDSS job starts with strings already in memory. Fixed means NumPy
extracts digits at known offsets for this specific designation layout.
""")
    for cpu in (False, True):
        print(f"## {'Process' if cpu else 'Wall'} time\n")
        for stage, label in STAGES.items():
            print(f"### ZTF · {label}\n")
            extra = " Numeric |" if stage == "total" else ""
            print(
                f"| Positions | Rounds | Astropy | Repeat | Prior | Current |{extra}"
                " Speedup | Prior/current | Astropy/repeat |"
            )
            print("|" + "---:|" * (10 if extra else 9))
            for tier in SIZES:
                print(row(tier, stage, cpu))
            print()
        print("### SDSS · Galactic latitude selection\n")
        print("| Names | Rounds | Astropy | Repeat | Current | Fixed | Speedup | Astropy/repeat |")
        print("|" + "---:|" * 8)
        print(row("sdss", "total", cpu))
        print()
    print("## Median process peak RSS in MiB\n")
    print("Includes startup, priming and validation. Dashes mark unmeasured configurations.\n")
    print("| Sample | Astropy | Repeat | Prior | Current | Numeric or fixed | CPU |")
    print("|---|---:|---:|---:|---:|---:|---|")
    for tier in (*SIZES, "sdss"):
        d = read(tier, CURRENT)
        names = tier == "sdss"
        label = "SDSS" if names else f"ZTF {SIZES[tier]:,}"
        values = []
        for arm in ("stock", "control", "previous", "current", "fixed" if names else "numeric"):
            if names and arm == "previous":
                values.append("—")
            else:
                k = "peak" if names else "peak_kib"
                rss = median(row["arms"][arm][k] for row in d["records"][1:]) / 1024
                values.append(f"{rss:.1f}")
        print("| " + " | ".join([label, *values, d["host"]["model"]]) + " |")


if __name__ == "__main__":
    report()
