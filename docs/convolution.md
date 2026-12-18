# Convolution compatibility contract

`rastropy.convolution` accelerates `convolve`, `interpolate_replace_nans`
and `discretize_model`. The signatures match Astropy.
Kernel classes and the default `convolve_fft` are Astropy objects.

## Repeated FFT convolution

To smooth a stack of images with one kernel, give the first plane to
Astropy and reuse its kernel spectrum and interpolation weights for
later matching planes. Rust checks every missing pixel and packs the
new image. NumPy still runs the forward and inverse transforms.

```python
import rastropy
from astropy.convolution import Gaussian2DKernel

kernel = Gaussian2DKernel(2.0)
with rastropy.reuse_fft_kernels() as convolve_fft:
    smoothed = [convolve_fft(plane, kernel) for plane in planes]
```

Use the returned function or look up `rastropy.convolution.convolve_fft`
inside the block. The scope leaves `astropy.convolution.convolve_fft`
and existing imports alone. A change in kernel bytes, image shape or
missing-pixel pattern requires fresh preparation. Only one entry is
kept and it expires on exit. Other algorithms and unsupported inputs
go to Astropy. See the [eligibility and parity checks](benchmarks/development315/PROOF.md)
and [spectral-cube timings](benchmarks/development315/README.md).

## Integrated Gaussians

For integration over detector pixels, `rastropy.convolution.discretize_model`
and `rastropy.convolution.utils.discretize_model` select a guarded Rust
path automatically on supported models. Existing imports and the original
kernel classes work inside `rastropy.accelerate_gaussian_integration()`.

```python
from astropy.convolution import Gaussian1DKernel, Gaussian2DKernel
from astropy.modeling.models import Gaussian2D
from rastropy import accelerate_gaussian_integration
from rastropy.convolution import discretize_model

psf = Gaussian2D(1.0, 0.32, -0.25, 1.2, 0.9, 0.3)
pixels = discretize_model(psf, (-4, 5), (-4, 5), mode="integrate")
with accelerate_gaussian_integration():
    spectrum_kernel = Gaussian1DKernel(2, mode="integrate")
    image_kernel = Gaussian2DKernel(1.1, mode="integrate")
```

Only the integration method changes. Center, linear and oversampled
models keep Astropy's own implementation. Rust constructs the 21-point
quadrature nodes and reduces each panel. Astropy evaluates the model.
If a panel requires subdivision the complete request uses SciPy. The
[M67 and SDSS study](benchmarks/development301/README.md) compares
all three sampling choices used in the experiment. The
[supported domain](benchmarks/development301/PROOF.md) describes
the pinned wheels, input bounds and unresolved numerical assumptions.

## Interpolating missing pixels

```python
from rastropy.convolution import Gaussian2DKernel, interpolate_replace_nans

repaired = interpolate_replace_nans(image, Gaussian2DKernel(2))
```

The [Astropy helper](https://docs.astropy.org/en/stable/api/astropy.convolution.interpolate_replace_nans.html)
returns a copy. Rust scans for missing samples, evaluates the original
kernel in reverse over each neighborhood and updates only those sites in
the copy. A supplied mask excludes neighbors. A masked finite value
is still copied unchanged. No replacement becomes a neighbor of a later
replacement. The helper accepts `boundary="fill"`, `"extend"`, `"wrap"` and
`None`. An out-of-bounds kernel with `None` yields zero at that site,
provided the kernel fits somewhere along every axis.

The native path accepts ordinary NumPy float32 and float64 arrays in
one to three dimensions with at most 2²⁷ samples, including reversed,
strided and byte-swapped inputs. It needs the original direct callback,
default NumPy error handling and the pinned Astropy 7.2.4 and NumPy 2.5.5
on Linux x86-64 with round-to-nearest and gradual underflow. A supported
kernel is a plain numeric array or an ordinary Astropy kernel, matching
the data rank with odd positive axes. It has at most 2²⁰ nonnegative
weights, nonzero weights in [10⁻¹⁰⁰, 10¹⁰⁰] and a sum of at least
0.010001. The mask may be a matching boolean or integer array. At most
2²² effective missing sites and 2²⁸ kernel visits are admitted. Finite
input and padding magnitudes must be at most 10³⁰ in their working type.

Empty support, signaling NaNs in the image, infinities, signed filters,
custom callbacks, unsupported options and larger workloads delegate to
Astropy. This includes warning and exception handling when a gap is too
wide. Use `with rastropy.use_backend("astropy"):` to force delegation.
Retain the original quality mask for analysis. Interpolation does not
recover the measured flux of a saturated source.

See [the tests](../tests/test_interpolate.py) and the
[Palomar study](benchmarks/development250/REPORT.md) for the exact
comparison method, bounds and remaining proof obligations.

## Dispatch domain

The accelerator accepts plain NumPy real floating/integer arrays in one, two or
three dimensions and supported finite odd-size kernels. Nonnegative kernels
retain the missing-data interpolation path; signed kernels additionally cover
finite wavelet and PSF-difference filtering, or explicit missing-data filling. Kernels may be plain
arrays or standard Astropy `Kernel` classes. Custom kernel subclasses delegate
before reading their `.array` property, retaining reference property-access
semantics. Ordinary Boolean options, finite fill values, default NumPy floating
error policy and a nonnegative finite normalization tolerance are required.
The kernel must have at least 81 elements, and image size × kernel size must be
at least 2,000,000. Both input and kernel compute in float64, matching Astropy.

NaNs in the image and an optional plain boolean NumPy mask with exactly the
image's shape are supported. A mask value of `True` is treated exactly as an
input NaN. Both `nan_treatment='interpolate'` and `'fill'`, both normalization
options and `preserve_nan` are supported. Infinities, signed missing-data interpolation, NumPy
masked-array objects, quantities, NDData, lists, nonboolean/broadcast masks,
small workloads and invalid arguments delegate to Astropy. Tiny or extreme
overall magnitudes delegate. This is a hybrid compatibility layer, not an
independent implementation of all of Astropy.

Normalization follows Astropy's 0.01 minimum kernel sum and
`normalization_zero_tol` guard. The same normalization check is required when
NaN interpolation is active, even if `normalize_kernel=False`. Cases failing
that guard delegate, retaining exact exceptions and messages.

## Boundary and state behavior

The finite path computes linear convolution using Rust `rustfft`
double-precision FFTs. Zero extension, constant fill, nearest-edge extension
and periodic padding implement the reference boundary definitions.
`boundary=None` explicitly zeros the excluded border. Other boundaries support
kernels larger than the image. `preserve_nan=True` restores original NaN/mask
positions after convolution and border handling, including border positions.

Input, mask and kernel are never modified. Result shape, floating dtype
(including byte order), integer-to-float64 promotion and C-contiguous layout
are checked. Noncontiguous and read-only inputs are accepted. Kernel arrays are
read on every call, so mutation does not invalidate structural assumptions.
Inputs must not be concurrently modified during dispatch and snapshotting;
concurrent writers are outside the validated domain. Native entry points copy
inputs into Rust-owned buffers and release the GIL while transforming. Each
axis uses a transform length smooth in factors 2, 3 and 5. No persistent kernel
FFT cache or data-result cache exists.

## Missing-pixel identity and guard

For `nan_treatment='fill'`, missing values are replaced by `fill_value` before
ordinary convolution. For interpolation, write `M=1` for valid input pixels and
`M=0` for NaN/masked pixels. Let `X0` contain valid image values and zero at
missing pixels. For nonnegative kernel `K`, the normalized interpolant is

```
Y = convolution(K, X0) / convolution(K, M)
```

For `normalize_kernel=False`, multiply this interpolant by `sum(K)`. Boundary
padding applies identically to `X0` and `M`: outside `boundary='fill'`, the
signal is `fill_value` and the support is **one**, because exterior fill is a
valid value. For `'extend'` and `'wrap'`, extend/wrap the support mask alongside
the image. Treating exterior zero fill as missing would incorrectly brighten
image edges, so that case is explicitly tested.

The Rust weighted entry point computes numerator and support with the same FFT
helper. If any cropped support is nonfinite or no greater than 5% of the full
kernel sum, it returns `None`; Python delegates the entire original call to
Astropy. A nonfinite quotient similarly delegates. This conservative guard
avoids division by empty/poorly conditioned support and retains Astropy's exact
large-hole warnings and resulting NaNs. It can also delegate numerically safe
images with dense masks or concentrated kernels. In particular, excluded border
support can trigger fallback for `boundary=None`. No warning is emitted for the
speculative native computation; observable warnings come from the reference.
All-NaN interpolation images delegate before native execution. All-NaN fill
images can execute natively.

## Evidence and obligations

Discrete convolution's convolution theorem, padding/cropping identities and
the weighted quotient above justify equivalence **in exact arithmetic**. This
is mathematical reasoning, not a machine-checked proof of this implementation.
Rust FFT and direct summation have different rounding order, so results are not
bitwise equivalent. Tests empirically check

```
abs(error) <= 64 * eps * max(1, max(abs(valid image)), abs(fill_value)) * factor
```

where `eps=max(eps(output dtype), eps(float64))`, and `factor` is
`sum(abs(K))/abs(sum(K))` for normalized kernels, or the kernel's L1 norm
otherwise. For nonnegative normalized kernels this factor is one. NaN locations are checked
exactly. Masked pixels do not affect the valid signal. This tolerance is a
validation target, **not a proven floating-point bound** for every supported
array size or weight pattern. Interpolation error is amplified by the inverse
support; the 5% guard bounds that conditioning factor in exact arithmetic but
does not prove the FFT's support error. FFT error also depends on transform
size and data dynamic range. Values close to zero have an absolute, rather than
relative, target. Images mixing extreme scales may lose small components;
per-pixel relative accuracy is not promised. Float16/32 final rounding is
included in the same tolerance. Long-double inputs intentionally compute in
float64, matching the reference's computation precision.

Differential tests cover seeded random inputs, multiple dimensions, boundary
modes, normalized/raw kernels, data types, asymmetric and mutated kernels,
input/mask immutability, fresh outputs, zero kernels, singleton axes, large
kernels and property-based cases. Missing-pixel cases compare NaN positions,
warning lists and numerical values. An explicit tap-by-tap weighted sum checks
the quotient identity independently of both FFT and Astropy. Dense holes and
poor support test exact reference fallback, and custom kernel properties check
state transitions. Delegation tests compare exception classes/messages and
warning classes/messages. Empirical tests do not establish every supported
floating-point case or a percentage of astronomers' workflows.

`use_backend('astropy')` disables the accelerator. `capture_dispatch()` records
`rust` only for a successfully accepted native result; speculative weighted
attempts that delegate report `astropy`. Benchmarks include conversion, mask
construction, snapshots and all FFT setup on every call. Performance depends
strongly on image/kernel size and mask support; weighted interpolation performs
two convolutions and is slower than the fully finite fast path.

Dense-hole preflight uses an exact boolean rectangular-support maximum filter
when enough missing values exist to fill a kernel stencil. An all-missing
stencil has exactly zero support for every accepted nonnegative kernel, so the
call goes directly to Astropy without wasted FFTs. This only moves an existing
zero-support fallback earlier; it does not reject a well-conditioned native
case. Kernels with zero weights and other conditioning cases still use the
native denominator check. Boundary extension/fill semantics are retained.


## Signed kernels (0.4)

Finite signed kernels support the same odd shapes, boundaries, original output
dtypes, fill values and caller-buffer invariants. With `nan_treatment='fill'`,
NaNs/masked pixels are replaced by the original fill value before ordinary
convolution; `preserve_nan` restores their original positions afterward.
Interpolation with any actually missing pixel and any negative kernel weight
uses the reference, because the nonnegative-support denominator guard does not
bound signed cancellation. Finite signed data with the default interpolation
option do not require interpolation and can run natively.

The signed native domain additionally requires `1e-100 <= sum(abs(K)) <= 1e6`.
Normalized kernels must satisfy Astropy's original positive-sum/minimum checks
and `sum(abs(K))/abs(sum(K)) <= 1e4`. Unnormalized zero-sum wavelets and negative
sums are accepted; tiny nonzero kernel sums retain conservative delegation.
These bounds restrict dynamic range and normalization conditioning. They are
engineering guards, not a proved FFT roundoff bound over every accepted shape.
The empirical error budget above explicitly includes signed L1 amplification.

Tests compare Ricker wavelets, asymmetric PSF differences, exact zero-sum and
negative kernels; random signed normalized/raw filters across one to three
dimensions; all boundary options; float32/64, endianness/layout/read-only inputs;
mask/NaN fill and preservation; exact reference warnings/errors for unsupported
interpolation, near cancellation and normalization failures. NumPy float32
scalar/kernel guards use Python scalar magnitudes so checking a valid value
against the upper limit does not create an extra overflow warning.
