# Box least squares on ZTF DR24

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md) · [Source](https://github.com/BowangLan/rastropy/tree/320c5524ba0fabd2a30ab2dbd762138c3b817eef)

Eight paired rounds on one CPU per survey after warmup. Wall and CPU times
are medians in seconds. Peak RSS is the maximum process high-water mark
in MiB. Stock and Repeat use Astropy. Prior and Current enable the same
Rastropy scope with different Rust implementations. Each job begins with
selected measurements in memory and ends with periods, masks and models.
The two largest jobs are the primary comparisons.

## ZTF field 558

[Measurements](ztf.json) · [Public run](https://github.com/BowangLan/rastropy/actions/runs/50406119266) · AMD EPYC 7763 64-Core Processor

|Sample|Work|Stock|Repeat|Prior|Current|
|---|---|---:|---:|---:|---:|
|1 star|77 visits · 2,048 trials|0.386944|0.387045|0.005502|0.004504|
|8 stars|1,253 visits · 16,384 trials|3.870256|3.874651|0.064083|0.041319|
|32 stars|4,144 visits · 65,536 trials|14.482671|14.468008|0.206468|0.136660|

Paired median ratios with 95% bootstrap intervals. An unstable repeat withholds both speed claims for that row.

|Sample|Stock / current|Decision|Prior / current|Decision|Stock / repeat|
|---|---|---|---|---|---|
|1 star|85.878× [84.357, 87.604]|Faster|1.230× [1.192, 1.249]|Faster|0.999× [0.995, 1.004]|
|8 stars|93.989× [92.531, 94.756]|Faster|1.551× [1.529, 1.561]|Faster|0.996× [0.992, 1.003]|
|32 stars|106.055× [104.931, 106.371]|Faster|1.520× [1.493, 1.530]|Faster|1.001× [1.001, 1.002]|

|Sample|Metric|Stock|Repeat|Prior|Current|
|---|---|---:|---:|---:|---:|
|1 star|CPU seconds|0.386941|0.387037|0.005506|0.004507|
|1 star|RSS MiB|155.00|155.00|155.00|155.00|
|8 stars|CPU seconds|3.870065|3.874481|0.064088|0.041324|
|8 stars|RSS MiB|155.00|155.00|155.00|155.00|
|32 stars|CPU seconds|14.478736|14.467381|0.206459|0.136660|
|32 stars|RSS MiB|155.00|155.00|155.00|155.00|

## White dwarf candidates

[Measurements](holdout.json) · [Public run](https://github.com/BowangLan/rastropy/actions/runs/50406119266) · INTEL(R) XEON(R) PLATINUM 8573C

|Sample|Work|Stock|Repeat|Prior|Current|
|---|---|---:|---:|---:|---:|
|4 candidates|307 visits · 2,048 trials|1.215367|1.214080|0.006297|0.005054|
|16 candidates|1,266 visits · 8,192 trials|5.095555|5.128338|0.021469|0.015291|
|64 candidates|5,194 visits · 32,768 trials|21.052765|20.933075|0.081593|0.057009|

Paired median ratios with 95% bootstrap intervals. An unstable repeat withholds both speed claims for that row.

|Sample|Stock / current|Decision|Prior / current|Decision|Stock / repeat|
|---|---|---|---|---|---|
|4 candidates|240.521× [231.348, 244.237]|Faster|1.242× [1.194, 1.259]|Faster|0.998× [0.991, 1.020]|
|16 candidates|333.446× [329.775, 338.715]|Faster|1.400× [1.370, 1.458]|Faster|0.999× [0.991, 1.004]|
|64 candidates|368.920× [366.104, 372.790]|Faster|1.438× [1.407, 1.452]|Faster|1.005× [1.003, 1.009]|

|Sample|Metric|Stock|Repeat|Prior|Current|
|---|---|---:|---:|---:|---:|
|4 candidates|CPU seconds|1.215359|1.214060|0.006301|0.005066|
|4 candidates|RSS MiB|82.71|82.71|83.20|83.19|
|16 candidates|CPU seconds|5.092716|5.128240|0.021474|0.015296|
|16 candidates|RSS MiB|82.71|82.71|83.26|83.38|
|64 candidates|CPU seconds|21.046667|20.932660|0.081599|0.057013|
|64 candidates|RSS MiB|82.71|82.71|83.18|83.26|
