# Why can two stock FITS files differ?

Within **each timed host**, all four processes produced byte-identical
FITS files on every visit. A local run on an AMD EPYC guest produced a
different hash from the Intel Xeon workers. Every retained ID, right
ascension and declination matched exactly. The differences were in the
angular distances, calculated **after** the list constructor by unmodified
Astropy. The following checks ran without importing Rastropy.

## Vary one NumPy setting

[Two processes](hosts.py) computed the same cone search with stock Astropy
and float64 array inputs. One used the machine's default NumPy dispatch.
The other set `NPY_DISABLE_CPU_FEATURES=X86_V4` before Python started.
The [first remote run](https://github.com/BowangLan/rastropy/actions/runs/50576965535)
and [independent repeat](https://github.com/BowangLan/rastropy/actions/runs/50577324039)
agreed on all fingerprints and difference counts.

| Input rows | Selected | Selected radii with different bits | Largest change in degrees |
| ---: | ---: | ---: | ---: |
| 16,384 | 12,799 | 7 | 2.22 × 10⁻¹⁶ |
| 131,072 | 41,131 | 20 | 4.44 × 10⁻¹⁶ |
| 899,259 | 420,574 | 183 | 4.44 × 10⁻¹⁶ |

On the Intel probe CPU the sine and cosine results and both arguments to
`arctan2` were identical. The first observed difference was the result
of `arctan2`. The default used X86_V4 and the reduced process used the
baseline X86_V2 routine. On the local CPU both settings used the same
routines and every byte matched. See the [local](cpu-local.json),
[remote](cpu-remote.json) and [repeat](cpu-repeat.json) records.

After timing, we compared the FITS and radius hashes with the two
independent Intel runs. The medium and large measurements on Intel
matched the default run. The full partition on the AMD EPYC 7763
worker matched the reduced run. The timed jobs did not record the
NumPy dispatch routine, so this agreement cannot identify which
routine the AMD worker used. The original timing checks compare each
worker to its own stock process. This later comparison has no effect
on acceptance or the reported speedups.

## Compare the two machines

Even after disabling X86_V4, the remote result differed from the local
one. A [separate check](math_probe.py) recorded the actual inputs to
`np.hypot` for **all** 899,259 objects, including the scalar center's
sine and cosine and both arrays passed into the operation. The
[local](math-local.json) and [remote](math-remote.json) input hashes and
NumPy extension hash were identical. The `hypot` outputs differed.
Calling the host's own `libm.hypot` individually on those same pairs
reproduced its NumPy output exactly on each machine. The math library
binaries differ. This observation does not isolate a specific compiler,
CPU instruction or operating system release as the cause.

The [local Ubuntu 26.04 container run](cpu-container.json) also matched
the local Ubuntu 24.04 results, even though its glibc version matched
the hosted machine. The container's `libm.so.6` hash began `37b9e6c9`,
while the host's began `ec8ce271`. Version numbers alone are insufficient
to identify the executable math implementation.

For every input size, the retained radii from both settings on both
machines were within 1.14 × 10⁻¹⁴ degrees of the independent unit-vector
calculation on that machine. The nearest object to the cut in the full
partition was about 1.50 × 10⁻⁷ degrees away. No membership changed.
These finite-data bounds are empirical. They are neither cross-platform
bitwise guarantees nor error bounds for other sky positions. Recheck
near-threshold objects when reproducing a selection on another system.

## Repeat without measuring speed

At [the probe revision](https://github.com/BowangLan/rastropy/tree/d352c86e222625cd144ed6f3f4bbc74f0e389432),
use the commands from the [stock-only workflow](../../../.github/workflows/ztf-angle-hosts.yml).
It installs the locked numeric packages with `uv`, starts the stock
interpreters on one CPU and exports the records. The container control
used image `ubuntu@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd`
on the local CPU. It ran `hosts.py --child INPUT NEW_DIRECTORY` with the
same uv interpreter and dependencies mounted read-only, a new empty
output directory and network access disabled. The [record verifier](check_hosts.py)
checks the source and job identities, reduction settings and reported
differences against the pinned selected IDs and measurement records.
