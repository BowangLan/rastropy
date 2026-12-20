# Common Astropy calls on the same CPU

[Guide](README.md) · [Protocol](METHOD.md) · [Source](https://github.com/BowangLan/rastropy/tree/467168233005403067a1dc8280b45bd36a6c03d2) ·
[Hosted job](https://github.com/BowangLan/rastropy/actions/runs/50643462961/job/156268665141) · [Manifest](pins.json)

Each time is the median elapsed time in milliseconds for **one batch**
of calls, including the Python loop and scope. Each method has two
independent workers, each with one warm-up and 48 timed visits.
Only the first worker in each pair contributes to the speedup.
Compare paired ratios with both repeat checks. A median of ratios
can differ from a ratio of medians.

* **10 faster**, **1 slower**,
  0 inconclusive and 0 withheld on 11 primary examples.
* 0 of 11 cleared 100× at the lower end of the interval.
* The last row uses `Quantity` on a list. It has no additional vote.
  The source survey identifies names and argument forms. It does
  not measure how often the particular data types occur.
* AMD EPYC 7763 64-Core Processor, one logical CPU, Linux x86-64, CPython 3.12.16,
  Astropy 7.2.4, NumPy 2.5.5, Rastropy 0.13.0 built in release mode.
  Files are warm and local.

| Same call | Batch size | Astropy ms | Rastropy ms | Speedup and 95% interval | Result |
|---|---:|---:|---:|---:|---|
| `fits.open(path)` | 15 files | 23.739 | 10.478 | 2.270× [2.257118, 2.283277] | Faster |
| `Table.read(path)` | 546,856 rows | 80.657 | 63.336 | 1.273× [1.263521, 1.278484] | Faster |
| `fits.getdata(path)` | 5 images | 10.146 | 5.828 | 1.743× [1.726152, 1.756389] | Faster |
| `Table(records)` | 546,856 rows | 365.968 | 78.445 | 4.674× [4.625891, 4.713391] | Faster |
| `fits.getheader(path, 1)` | 15 headers | 21.099 | 2.005 | 10.519× [10.357582, 10.643109] | Faster |
| `SkyCoord(ra=ra, dec=dec)` | 546,856 positions | 5.606 | 1.598 | 3.507× [3.468351, 3.557706] | Faster |
| `fits.getval(path, "DETECTOR")` | 15 files | 13.853 | 0.689 | 20.009× [19.861155, 20.286024] | Faster |
| `WCS(header)` | 20 headers | 197.346 | 53.235 | 3.703× [3.690740, 3.710359] | Faster |
| `fits.info(path)` | 15 files | 51.583 | 1.855 | 27.837× [27.638607, 27.966602] | Faster |
| `u.Quantity(value, u.deg)` | 4,096 scalars | 7.611 | 8.739 | 0.872× [0.867244, 0.876919] | Slower |
| `u.Unit(word)` | 102 strings | 66.471 | 5.809 | 11.470× [11.413213, 11.509364] | Faster |
| `u.Quantity(points, u.deg)` | 4,096 values | 9.781 | 0.327 | Withheld | Unstable |

The 95% intervals come from resampling 48 rounds 10,000 times.
Withhold a speedup when either repeat interval extends outside
0.95–1.05. Call a result faster when its median exceeds 1.05
and the lower endpoint exceeds 1. A slowdown requires a median
below 0.95 and an upper endpoint below 1. These intervals do not
include cross-host variation or any multiple-testing adjustment.

## Per-worker timings and repeat checks

### Read science and error planes

Primary · [`fits.open(path)`](https://github.com/BowangLan/rastropy/blob/467168233005403067a1dc8280b45bd36a6c03d2/examples/common_calls.py#L18)
· 15 files · [Raw visits](open.json)

| Method | First ms | Repeat ms | First / repeat and 95% interval |
|---|---:|---:|---:|
| Astropy | 23.739 | 23.933 | 0.993× [0.988690, 0.996631] |
| Rastropy | 10.478 | 10.525 | 0.997× [0.988963, 1.003279] |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 23.742 | 23.936 | 97.191 | 97.195 |
| Rastropy | 10.478 | 10.529 | 101.523 | 101.406 |

Dispatch during the Rastropy warm-up

* 30 × `fits.open · rust · image`
* 15 × `fits.open · rust · materialize header`
* 15 × `fits.open · rust · primary`

### Read a FITS table

Primary · [`Table.read(path)`](https://github.com/BowangLan/rastropy/blob/467168233005403067a1dc8280b45bd36a6c03d2/examples/common_calls.py#L24)
· 546,856 rows · [Raw visits](read.json)

| Method | First ms | Repeat ms | First / repeat and 95% interval |
|---|---:|---:|---:|
| Astropy | 80.657 | 80.774 | 0.997× [0.987953, 1.008662] |
| Rastropy | 63.336 | 63.087 | 1.002× [0.997848, 1.007812] |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 80.662 | 80.759 | 191.758 | 191.590 |
| Rastropy | 63.330 | 63.091 | 195.852 | 195.691 |

Dispatch during the Rastropy warm-up

* 1 × `fits.table_read · rust · complete`

### Read unsigned CCD images

Primary · [`fits.getdata(path)`](https://github.com/BowangLan/rastropy/blob/467168233005403067a1dc8280b45bd36a6c03d2/examples/common_calls.py#L28)
· 5 images · [Raw visits](getdata.json)

| Method | First ms | Repeat ms | First / repeat and 95% interval |
|---|---:|---:|---:|
| Astropy | 10.146 | 10.241 | 0.991× [0.988344, 0.994942] |
| Rastropy | 5.828 | 5.824 | 1.005× [0.991409, 1.012404] |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 10.150 | 10.243 | 95.191 | 95.258 |
| Rastropy | 5.819 | 5.828 | 97.770 | 97.812 |

Dispatch during the Rastropy warm-up

* 5 × `fits.getdata · rust · unsigned copy`

### Copy FITS records and decode text

Primary · [`Table(records)`](https://github.com/BowangLan/rastropy/blob/467168233005403067a1dc8280b45bd36a6c03d2/examples/common_calls.py#L32)
· 546,856 rows · [Raw visits](table.json)

| Method | First ms | Repeat ms | First / repeat and 95% interval |
|---|---:|---:|---:|
| Astropy | 365.968 | 367.071 | 0.998× [0.993270, 1.002390] |
| Rastropy | 78.445 | 77.873 | 1.007× [0.999432, 1.011485] |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 365.928 | 366.985 | 403.977 | 404.109 |
| Rastropy | 78.387 | 77.872 | 408.047 | 408.062 |

Dispatch during the Rastropy warm-up

* 1 × `fits.decode_ascii · rust · fixed width`
* 1 × `table.records · rust · column copies`

### Read editable science headers

Primary · [`fits.getheader(path, 1)`](https://github.com/BowangLan/rastropy/blob/467168233005403067a1dc8280b45bd36a6c03d2/examples/common_calls.py#L36)
· 15 headers · [Raw visits](header.json)

| Method | First ms | Repeat ms | First / repeat and 95% interval |
|---|---:|---:|---:|
| Astropy | 21.099 | 20.955 | 1.005× [0.999178, 1.010012] |
| Rastropy | 2.005 | 2.042 | 0.985× [0.968882, 1.003330] |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 21.101 | 20.958 | 91.211 | 90.859 |
| Rastropy | 2.008 | 2.045 | 94.934 | 94.891 |

Dispatch during the Rastropy warm-up

* 15 × `fits.getheader · rust · image`

### Build ICRS coordinates

Primary · [`SkyCoord(ra=ra, dec=dec)`](https://github.com/BowangLan/rastropy/blob/467168233005403067a1dc8280b45bd36a6c03d2/examples/common_calls.py#L40)
· 546,856 positions · [Raw visits](sky.json)

| Method | First ms | Repeat ms | First / repeat and 95% interval |
|---|---:|---:|---:|
| Astropy | 5.606 | 5.595 | 1.000× [0.995457, 1.004912] |
| Rastropy | 1.598 | 1.578 | 1.012× [1.004789, 1.023561] |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 5.611 | 5.599 | 202.297 | 202.270 |
| Rastropy | 1.602 | 1.582 | 230.777 | 231.027 |

Dispatch during the Rastropy warm-up

* 1 × `coordinates.SkyCoord.columns · rust · canonical degrees`

### Get one detector name per file

Primary · [`fits.getval(path, "DETECTOR")`](https://github.com/BowangLan/rastropy/blob/467168233005403067a1dc8280b45bd36a6c03d2/examples/common_calls.py#L44)
· 15 files · [Raw visits](getval.json)

| Method | First ms | Repeat ms | First / repeat and 95% interval |
|---|---:|---:|---:|
| Astropy | 13.853 | 13.975 | 0.991× [0.988504, 0.997806] |
| Rastropy | 0.689 | 0.706 | 0.980× [0.965703, 1.000283] |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 13.860 | 13.973 | 91.242 | 91.359 |
| Rastropy | 0.691 | 0.709 | 95.094 | 95.062 |

Dispatch during the Rastropy warm-up

* 15 × `fits.getval · rust · text`

### Build sky projections

Primary · [`WCS(header)`](https://github.com/BowangLan/rastropy/blob/467168233005403067a1dc8280b45bd36a6c03d2/examples/common_calls.py#L48)
· 20 headers · [Raw visits](wcs.json)

| Method | First ms | Repeat ms | First / repeat and 95% interval |
|---|---:|---:|---:|
| Astropy | 197.346 | 200.506 | 0.983× [0.981187, 0.986455] |
| Rastropy | 53.235 | 53.355 | 0.999× [0.995263, 1.002975] |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 197.329 | 200.490 | 112.117 | 112.516 |
| Rastropy | 53.234 | 53.357 | 114.691 | 114.688 |

Dispatch during the Rastropy warm-up

* 20 × `wcs.init · rust · SIP`

### Print extension summaries

Primary · [`fits.info(path)`](https://github.com/BowangLan/rastropy/blob/467168233005403067a1dc8280b45bd36a6c03d2/examples/common_calls.py#L53)
· 15 files · [Raw visits](info.json)

| Method | First ms | Repeat ms | First / repeat and 95% interval |
|---|---:|---:|---:|
| Astropy | 51.583 | 52.162 | 0.987× [0.983398, 0.990177] |
| Rastropy | 1.855 | 1.868 | 0.987× [0.970557, 0.993102] |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 51.586 | 52.158 | 91.371 | 91.445 |
| Rastropy | 1.858 | 1.870 | 95.023 | 95.148 |

Dispatch during the Rastropy warm-up

* 15 × `fits.info · rust · HDU summaries`

### Attach units to individual numbers

Primary · [`u.Quantity(value, u.deg)`](https://github.com/BowangLan/rastropy/blob/467168233005403067a1dc8280b45bd36a6c03d2/examples/common_calls.py#L57)
· 4,096 scalars · [Raw visits](scalar.json)

| Method | First ms | Repeat ms | First / repeat and 95% interval |
|---|---:|---:|---:|
| Astropy | 7.611 | 7.552 | 1.008× [1.005195, 1.013890] |
| Rastropy | 8.739 | 8.685 | 1.006× [0.998031, 1.012502] |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 7.614 | 7.555 | 88.883 | 88.316 |
| Rastropy | 8.742 | 8.688 | 95.016 | 95.098 |

Dispatch during the Rastropy warm-up

* Scalar delegation. Astropy handles every value.

### Parse public unit literals

Primary · [`u.Unit(word)`](https://github.com/BowangLan/rastropy/blob/467168233005403067a1dc8280b45bd36a6c03d2/examples/common_calls.py#L64)
· 102 strings · [Raw visits](unit.json)

| Method | First ms | Repeat ms | First / repeat and 95% interval |
|---|---:|---:|---:|
| Astropy | 66.471 | 66.442 | 1.002× [0.999462, 1.003333] |
| Rastropy | 5.809 | 5.721 | 1.014× [1.007217, 1.024807] |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 66.473 | 66.437 | 88.820 | 88.875 |
| Rastropy | 5.812 | 5.724 | 95.090 | 95.000 |

Dispatch during the Rastropy warm-up

* 14 × `units.parse · astropy · reference`
* 60 × `units.parse · rust · generic`
* 2 × `units.suggest · rust · character bound`
* 12 × `units.suggest · rust · same registry`

### Combine individual measurements

Additional · [`u.Quantity(points, u.deg)`](https://github.com/BowangLan/rastropy/blob/467168233005403067a1dc8280b45bd36a6c03d2/examples/common_calls.py#L72)
· 4,096 values · [Raw visits](collect.json)

| Method | First ms | Repeat ms | First / repeat and 95% interval |
|---|---:|---:|---:|
| Astropy | 9.781 | 9.754 | 1.005× [1.000433, 1.010903] |
| Rastropy | 0.327 | 0.312 | 1.051× [1.008778, 1.078933] |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy | 9.784 | 9.757 | 88.348 | 88.652 |
| Rastropy | 0.330 | 0.315 | 95.047 | 95.062 |

Dispatch during the Rastropy warm-up

* 1 × `Quantity.__new__ · rust · collection options`
* 1 × `Quantity.stack · rust · common unit`

Peak memory includes imports, input preparation and correctness checks.
Dispatch recording was disabled during timing. All samples passed the
[output checks](outcome.py). See the [survey](SOURCES.md) and
[ten project measurements](../../workflow-timings.md) before
extrapolating these examples.
