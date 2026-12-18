# Astropy image rendering

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md) ·
[Timed revision](https://github.com/BowangLan/rastropy/tree/1731f9faf0c07a262738eb168d9c992a2732b512) ·
[Hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50401411114)

Each row shows median elapsed milliseconds after warmup. Stock and
repeat run unmodified astronomy packages. Prior enables Gaussian
rendering for the guide or FITS acceleration for the frames, plus
display percentiles in both. Current adds only
`accelerate_image_rendering()`. All arms use one logical CPU.
Only the 35-block guide counts towards the ten-project comparison.

|Job and records|Rounds|Processor|Stock|Repeat|Prior|Current|
|---|---:|---|---:|---:|---:|---:|
|[35 blocks · 4 renders](guide.json)|24|INTEL(R) XEON(R) PLATINUM 8573C|439.519|438.342|392.004|390.178|
|[1 frame · 8.6 M pixels](medium.json)|16|INTEL(R) XEON(R) PLATINUM 8573C|157.416|157.341|98.537|60.637|
|[8 frames · 68.7 M pixels](large.json)|12|INTEL(R) XEON(R) PLATINUM 8573C|1,228.634|1,221.833|801.005|469.128|
|[24 frames · 206.1 M pixels](super.json)|8|INTEL(R) XEON(R) PLATINUM 8573C|4,129.071|4,126.114|2,445.227|1,356.436|

## Inside the detector jobs

These clocks sum the individual calls over all exposures and already
contribute to the full times above. The complete operation starts with
FITS input and ends with all color planes ready for a viewer. The
optional PNG encoder in the example runs outside this benchmark.

|Call|Sample|Stock|Repeat|Prior|Current|
|---|---|---:|---:|---:|---:|
|ImageNormalize|1 frame · 8.6 M pixels|32.934|33.010|32.533|19.153|
|ImageNormalize|8 frames · 68.7 M pixels|262.694|262.299|267.611|141.330|
|ImageNormalize|24 frames · 206.1 M pixels|801.738|799.179|816.812|419.680|
|Colormap|1 frame · 8.6 M pixels|52.934|52.635|54.996|30.421|
|Colormap|8 frames · 68.7 M pixels|429.975|425.503|437.024|252.661|
|Colormap|24 frames · 206.1 M pixels|1,303.605|1,301.689|1,332.981|716.051|

## Paired estimates

Each ratio is the median within matched rounds, with a 95% bootstrap
interval from 10,000 draws. An unstable stock repeat withholds both
speed claims. Ratios remain in the table. A change under 5% is
inconclusive even if the interval excludes one.

|Task|Sample|Stock / current|Prior / current|Stock / repeat|vs stock|vs prior|
|---|---|---|---|---|---|---|
|Aperture photometry|35 blocks · 4 renders|1.123× [1.118, 1.127]|1.005× [1.001, 1.007]|1.001× [0.997, 1.004]|Faster|Inconclusive|
|FITS to RGBA|1 frame · 8.6 M pixels|2.594× [2.570, 2.610]|1.627× [1.580, 1.650]|1.001× [0.996, 1.007]|Faster|Faster|
|FITS to RGBA|8 frames · 68.7 M pixels|2.605× [2.583, 2.633]|1.694× [1.686, 1.718]|1.001× [0.994, 1.013]|Faster|Faster|
|FITS to RGBA|24 frames · 206.1 M pixels|3.046× [3.033, 3.062]|1.808× [1.796, 1.817]|1.002× [0.994, 1.007]|Faster|Faster|
|ImageNormalize|1 frame · 8.6 M pixels|1.703× [1.683, 1.724]|1.685× [1.582, 1.739]|0.995× [0.989, 1.006]|Faster|Faster|
|ImageNormalize|8 frames · 68.7 M pixels|1.853× [1.836, 1.891]|1.884× [1.867, 1.893]|1.000× [0.993, 1.009]|Faster|Faster|
|ImageNormalize|24 frames · 206.1 M pixels|1.907× [1.895, 1.924]|1.959× [1.928, 1.969]|1.003× [0.997, 1.008]|Faster|Faster|
|Colormap|1 frame · 8.6 M pixels|1.738× [1.722, 1.754]|1.801× [1.777, 1.826]|1.002× [0.993, 1.011]|Faster|Faster|
|Colormap|8 frames · 68.7 M pixels|1.693× [1.674, 1.709]|1.712× [1.707, 1.746]|1.002× [0.996, 1.014]|Faster|Faster|
|Colormap|24 frames · 206.1 M pixels|1.819× [1.813, 1.834]|1.862× [1.854, 1.890]|1.005× [0.999, 1.008]|Faster|Faster|

## Resources

CPU times are process medians in milliseconds. RSS is the high-water
mark in MiB from a separate fresh audit process per configuration.

|Metric|Sample|Stock|Repeat|Prior|Current|
|---|---|---:|---:|---:|---:|
|CPU|35 blocks · 4 renders|439.323|438.335|391.984|390.160|
|CPU|1 frame · 8.6 M pixels|157.404|157.339|98.547|60.640|
|CPU|8 frames · 68.7 M pixels|1,228.411|1,221.751|801.001|469.090|
|CPU|24 frames · 206.1 M pixels|4,128.842|4,125.927|2,445.047|1,356.284|
|Peak RSS|35 blocks · 4 renders|201.734|201.973|203.516|198.930|
|Peak RSS|1 frame · 8.6 M pixels|384.473|384.652|376.832|246.324|
|Peak RSS|8 frames · 68.7 M pixels|614.062|613.961|606.336|483.688|
|Peak RSS|24 frames · 206.1 M pixels|1,138.113|1,137.844|1,130.492|1,007.688|
