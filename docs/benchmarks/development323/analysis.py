"""Render the ZTF SkyCoord timing tables from the paired clocks."""

from statistics import median

from scripts.position_charts import SIZES, STAGES, measurements, read


def table(stage, cpu):
    print(f"## {STAGES[stage]} · {'process' if cpu else 'wall'} time\n")
    numeric = stage == "total"
    extra = " Numeric Astropy |" if numeric else ""
    print(
        f"| Positions | Rounds | Astropy | Repeat | Rastropy |{extra} Speedup | Astropy / repeat |"
    )
    print("|" + "---:|" * (8 if numeric else 7))
    for tier, n in SIZES.items():
        m = measurements(tier, stage, cpu=cpu)
        extra = f" {m['numeric']:,.3f} |" if numeric else ""
        lo, hi = m["repeat_interval"]
        speed = (
            f"{m['ratio']:.3f}× [{m['low']:.3f}, {m['high']:.3f}]"
            if m["stable"]
            else "Noisy repeat"
        )
        print(
            f"| [{n:,}]({tier}.json) | {m['rounds']} | {m['stock']:,.3f} | {m['repeat']:,.3f} | "
            f"{m['scoped']:,.3f} |{extra} {speed} | {m['control']:.3f}× [{lo:.3f}, {hi:.3f}] |"
        )
    print()


def report():
    print("""# ZTF decimal positions in Astropy and Rastropy

[Charts and calls](README.md) · [Run design](METHOD.md) · [Parity limits](PROOF.md) ·
[Code](https://github.com/BowangLan/rastropy/commit/41b8eb1fd0656686da36aa2a20b863c1273e7734) ·
[Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50254710669)

Times are medians in milliseconds. Ratios are medians within paired
rounds with 95% bootstrap intervals. Each size ran on its own runner.
The second stock process checks repeatability. A noisy repeat means its
ratio interval extends outside 0.95 to 1.05. The main charts use wall time.
The two clocks cover overlapping work. The file job includes the constructor.
Numeric Astropy loads the file as numbers and uses the original SkyCoord.
""")
    for cpu in (False, True):
        for stage in STAGES:
            table(stage, cpu)
    print("## Median process peak RSS in MiB\n")
    print(
        "The process high-water mark can include memory inherited from the launcher.\n"
        "The repeated 362 MiB values may reflect that floor. Avoid interpreting these\n"
        "peaks as incremental memory costs of the constructor.\n"
    )
    print("| Positions | Astropy | Repeat | Rastropy | Numeric Astropy | CPU |")
    print("|---:|---:|---:|---:|---:|---|")
    for tier, n in SIZES.items():
        d = read(tier)
        rss = [
            median(row["arms"][arm]["peak_kib"] for row in d["records"][1:]) / 1024
            for arm in ("stock", "control", "current", "numeric")
        ]
        print(f"| {n:,} | " + " | ".join(f"{a:.1f}" for a in rss) + f" | {d['host']['model']} |")


if __name__ == "__main__":
    report()
