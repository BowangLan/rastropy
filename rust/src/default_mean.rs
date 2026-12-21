//! Preparation only for Astropy's genuine default `nanmean_reduceat`.
//!
//! Do not reuse explicit np.nanmean: reduceat bit-copies the mapped first
//! element, then adds the NumPy pairwise sum of its tail in the input dtype.
//! Counts, global missingness and sums are returned; division, all-missing NaN
//! assignment and public class/mask reconstruction remain the caller's work.

use numpy::{
    IntoPyArray, PyArray1, PyArrayDescrMethods, PyArrayMethods, PyUntypedArray,
    PyUntypedArrayMethods,
};
use pyo3::{
    exceptions::{PyMemoryError, PyValueError},
    prelude::*,
};
use std::collections::TryReserveError;
use std::ops::{Add, AddAssign};

const MAX_ROWS: usize = 10_000_000;
const MAX_GROUPS: usize = 1_000_000;
const MAX_OWNED_BYTES: usize = 128 * 1024 * 1024;
const PAIRWISE_BLOCK: usize = 128;

#[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
mod avx2;

mod bootstrap_ambient;

type Arrays<'py> = (Bound<'py, PyAny>, Bound<'py, PyArray1<isize>>, bool);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Format {
    F32,
    F64,
}

impl Format {
    fn width(self) -> usize {
        match self {
            Self::F32 => 4,
            Self::F64 => 8,
        }
    }

    /// Integer-only classification. Return whether this is a quiet NaN.
    /// Infinity, sNaN, nonzero subnormals and magnitude risks are declined,
    /// including when an input mask would have hidden the offending value.
    fn classify(self, word: u64) -> Option<bool> {
        match self {
            Self::F32 => {
                let magnitude = (word as u32) & 0x7fff_ffff;
                if magnitude >> 23 == 0xff {
                    return (magnitude & 0x0040_0000 != 0).then_some(true);
                }
                (magnitude == 0
                    || ((1e-30_f32).to_bits()..=(1e30_f32).to_bits()).contains(&magnitude))
                .then_some(false)
            }
            Self::F64 => {
                let magnitude = word & 0x7fff_ffff_ffff_ffff;
                if magnitude >> 52 == 0x7ff {
                    return (magnitude & 0x0008_0000_0000_0000 != 0).then_some(true);
                }
                (magnitude == 0
                    || ((1e-100_f64).to_bits()..=(1e100_f64).to_bits()).contains(&magnitude))
                .then_some(false)
            }
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Order {
    Little,
    Big,
}

impl Order {
    fn native() -> Self {
        if cfg!(target_endian = "little") {
            Self::Little
        } else {
            Self::Big
        }
    }

    fn from_dtype(value: u8) -> Option<Self> {
        match value {
            b'=' => Some(Self::native()),
            b'<' => Some(Self::Little),
            b'>' => Some(Self::Big),
            _ => None,
        }
    }

    #[cfg(test)]
    fn word(self, bytes: &[u8], format: Format) -> u64 {
        match format {
            Format::F32 => {
                let bytes: [u8; 4] = bytes.try_into().expect("validated f32 word width");
                match self {
                    Self::Little => u32::from_le_bytes(bytes) as u64,
                    Self::Big => u32::from_be_bytes(bytes) as u64,
                }
            }
            Format::F64 => {
                let bytes: [u8; 8] = bytes.try_into().expect("validated f64 word width");
                match self {
                    Self::Little => u64::from_le_bytes(bytes),
                    Self::Big => u64::from_be_bytes(bytes),
                }
            }
        }
    }
}

fn owned_bytes(n: usize, groups: usize, format: Format, has_mask: bool) -> Option<usize> {
    if n == 0 || n > MAX_ROWS || groups == 0 || groups > MAX_GROUPS || groups > n {
        return None;
    }
    let values = n.checked_mul(format.width())?;
    let mask = if has_mask { n } else { 0 };
    let per_group = std::mem::size_of::<isize>()
        .checked_mul(2)?
        .checked_add(format.width())?;
    let bytes = values
        .checked_add(mask)?
        .checked_add(groups.checked_mul(per_group)?)?;
    (bytes <= MAX_OWNED_BYTES && bytes <= isize::MAX as usize).then_some(bytes)
}

fn valid_starts(n: usize, starts: &[isize]) -> bool {
    if n == 0
        || n > MAX_ROWS
        || starts.is_empty()
        || starts.len() > MAX_GROUPS
        || starts.len() > n
        || starts[0] != 0
    {
        return false;
    }
    starts.iter().enumerate().all(|(index, &start)| {
        start >= 0
            && (start as usize) < n
            && starts
                .get(index + 1)
                .map_or(true, |&next| next > start && (next as usize) < n)
    })
}

pub(crate) trait Float: Copy + Add<Output = Self> + AddAssign {
    const NEG_ZERO: Self;
    fn ordinary_result(self) -> bool;
}

impl Float for f32 {
    const NEG_ZERO: Self = -0.0;

    fn ordinary_result(self) -> bool {
        let magnitude = self.to_bits() & 0x7fff_ffff;
        magnitude == 0 || (magnitude >> 23 != 0 && magnitude >> 23 != 0xff)
    }
}

impl Float for f64 {
    const NEG_ZERO: Self = -0.0;

    fn ordinary_result(self) -> bool {
        let magnitude = self.to_bits() & 0x7fff_ffff_ffff_ffff;
        magnitude == 0 || (magnitude >> 52 != 0 && magnitude >> 52 != 0x7ff)
    }
}

/// Integer snapshot elements paired with their bit-identical float type.
///
/// # Safety
/// Implementations must be integer types for which every bit pattern is valid,
/// with the same size, alignment and bit representation as their Float type.
/// No padding or references are permitted. Only u32/f32 and u64/f64 are used.
unsafe trait Word: Copy {
    type Float: Float;
    const FORMAT: Format;
    const ZERO: Self;
    fn swap_bytes(self) -> Self;
    fn as_u64(self) -> u64;

    /// Integer-only SIMD mapping.
    ///
    /// # Safety
    /// Caller must first detect CPU+OS AVX2 support. Production supplies the
    /// same strict partition and canonical mask checked before scalar mapping.
    #[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
    unsafe fn map_avx2<const SWAP: bool, const MASKED: bool>(
        words: &mut [Self],
        starts: &[isize],
        mask: &[u8],
        counts: &mut Vec<isize>,
    ) -> Option<bool>;
}

// Enforce the representation/alignment part of the unsafe implementations on
// the compilation target, rather than relying only on the qualified ABI.
const _: () = {
    assert!(std::mem::size_of::<u32>() == std::mem::size_of::<f32>());
    assert!(std::mem::align_of::<u32>() == std::mem::align_of::<f32>());
    assert!(std::mem::size_of::<u64>() == std::mem::size_of::<f64>());
    assert!(std::mem::align_of::<u64>() == std::mem::align_of::<f64>());
};

// SAFETY: u32/f32 are equally sized/aligned, have no padding, and f32's
// IEEE-754 representation accepts all initialized u32 bit patterns.
unsafe impl Word for u32 {
    type Float = f32;
    const FORMAT: Format = Format::F32;
    const ZERO: Self = 0;

    fn swap_bytes(self) -> Self {
        u32::swap_bytes(self)
    }

    fn as_u64(self) -> u64 {
        self as u64
    }

    #[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
    unsafe fn map_avx2<const SWAP: bool, const MASKED: bool>(
        words: &mut [Self],
        starts: &[isize],
        mask: &[u8],
        counts: &mut Vec<isize>,
    ) -> Option<bool> {
        // SAFETY: the caller has checked CPU+OS AVX2; map32 validates memory
        // extents by safe slices before each unaligned intrinsic load/store.
        unsafe { avx2::map32::<SWAP, MASKED>(words, starts, mask, counts) }
    }
}

// SAFETY: u64/f64 have the corresponding size/alignment/no-padding and
// IEEE-754 representation guarantees. Every initialized u64 word is valid.
unsafe impl Word for u64 {
    type Float = f64;
    const FORMAT: Format = Format::F64;
    const ZERO: Self = 0;

    fn swap_bytes(self) -> Self {
        u64::swap_bytes(self)
    }

    fn as_u64(self) -> u64 {
        self
    }

    #[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
    unsafe fn map_avx2<const SWAP: bool, const MASKED: bool>(
        words: &mut [Self],
        starts: &[isize],
        mask: &[u8],
        counts: &mut Vec<isize>,
    ) -> Option<bool> {
        // SAFETY: identical feature/extent contract to the u32 mapping above.
        unsafe { avx2::map64::<SWAP, MASKED>(words, starts, mask, counts) }
    }
}

/// Borrow the normalized, fully preflighted words without another N-value copy.
fn float_slice<W: Word>(words: &[W]) -> &[W::Float] {
    debug_assert_eq!(std::mem::size_of::<W>(), std::mem::size_of::<W::Float>());
    debug_assert_eq!(std::mem::align_of::<W>(), std::mem::align_of::<W::Float>());
    // SAFETY: Word's unsafe contract supplies equal size/alignment, no padding
    // and valid Float bit representations. This is only a shared borrow of
    // initialized owned words, not an ownership/deallocation conversion. The
    // returned lifetime is tied to words, which is not mutated while borrowed.
    // The caller has classified and normalized EVERY raw word using integers
    // before making this view or performing any floating-point arithmetic.
    unsafe { std::slice::from_raw_parts(words.as_ptr().cast::<W::Float>(), words.len()) }
}

/// Port of FLOAT/DOUBLE_pairwise_sum's addition tree on a typed readonly slice.
/// No widened f32 accumulator, whole-segment +0, FMA or reassociation.
pub(crate) fn pairwise<F: Float>(values: &[F]) -> F {
    let n = values.len();
    if n < 8 {
        let mut result = F::NEG_ZERO;
        for &value in values {
            result += value;
        }
        result
    } else if n <= PAIRWISE_BLOCK {
        let mut lanes = [F::NEG_ZERO; 8];
        for (index, lane) in lanes.iter_mut().enumerate() {
            *lane = values[index];
        }
        let stop = n - n % 8;
        for base in (8..stop).step_by(8) {
            for (index, lane) in lanes.iter_mut().enumerate() {
                *lane += values[base + index];
            }
        }
        let mut result = ((lanes[0] + lanes[1]) + (lanes[2] + lanes[3]))
            + ((lanes[4] + lanes[5]) + (lanes[6] + lanes[7]));
        for &value in &values[stop..] {
            result += value;
        }
        result
    } else {
        let middle = (n / 2) - (n / 2) % 8;
        let (left, right) = values.split_at(middle);
        pairwise::<F>(left) + pairwise::<F>(right)
    }
}

fn sums_into<F: Float>(values: &[F], starts: &[isize], output: &mut Vec<F>) -> bool {
    let n = values.len();
    for (index, &start) in starts.iter().enumerate() {
        let start = start as usize;
        let stop = starts.get(index + 1).map_or(n, |&next| next as usize);
        let first = values[start];
        let sum = if stop - start == 1 {
            first
        } else {
            first + pairwise::<F>(&values[start + 1..stop])
        };
        if !sum.ordinary_result() {
            // Defensive post-FP decline. Under the stated bounded IEEE/RNE
            // assumptions every intermediate is finite and normal-or-zero.
            // This is not a promise of state-neutral fallback after arithmetic.
            return false;
        }
        output.push(sum);
    }
    true
}

#[derive(Debug)]
enum Sums {
    F32(Vec<f32>),
    F64(Vec<f64>),
}

#[derive(Debug)]
struct Prepared {
    sums: Sums,
    counts: Vec<isize>,
    any_missing: bool,
}

#[derive(Debug)]
enum Words {
    F32(Vec<u32>),
    F64(Vec<u64>),
}

struct TypedPrepared<F> {
    sums: Vec<F>,
    counts: Vec<isize>,
    any_missing: bool,
}

/// Map/count whole segments with no FP operations and one count write/group.
/// SWAP and MASKED are selected once, outside the per-word loop.
fn map_segments<W: Word, const SWAP: bool, const MASKED: bool>(
    words: &mut [W],
    starts: &[isize],
    mask: &[u8],
    counts: &mut Vec<isize>,
) -> Option<bool> {
    #[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
    if std::is_x86_feature_detected!("avx2") {
        // SAFETY: runtime detection covers CPU+OS AVX2 support. Production's
        // integer preflight checked partition, lengths and canonical mask; the
        // SIMD functions additionally bound each raw access with safe slices.
        return unsafe { W::map_avx2::<SWAP, MASKED>(words, starts, mask, counts) };
    }
    map_segments_scalar::<W, SWAP, MASKED>(words, starts, mask, counts)
}

/// The previous typed integer implementation, retained for other architectures
/// and x86 CPUs without AVX2, and as the direct SIMD comparison model in tests.
fn map_segments_scalar<W: Word, const SWAP: bool, const MASKED: bool>(
    words: &mut [W],
    starts: &[isize],
    mask: &[u8],
    counts: &mut Vec<isize>,
) -> Option<bool> {
    let n = words.len();
    let mut any_missing = false;
    for (group, &start) in starts.iter().enumerate() {
        let start = start as usize;
        let stop = starts.get(group + 1).map_or(n, |&next| next as usize);
        let segment_mask = if MASKED { &mask[start..stop] } else { &[] };
        let mut missing = 0;
        for (index, word) in words[start..stop].iter_mut().enumerate() {
            if SWAP {
                *word = word.swap_bytes();
            }
            // ALWAYS classify raw values, even those hidden by a true mask.
            let is_nan = W::FORMAT.classify(word.as_u64())?;
            if is_nan || (MASKED && segment_mask[index] != 0) {
                *word = W::ZERO; // +0; keep every row at its original position.
                missing += 1;
            }
        }
        counts.push((stop - start - missing) as isize);
        any_missing |= missing != 0;
    }
    Some(any_missing)
}

fn prepare_typed<W: Word>(
    mut words: Vec<W>,
    starts: Vec<isize>,
    mask: Option<Vec<u8>>,
    order: Order,
    before_sum: impl FnOnce(),
) -> Result<Option<TypedPrepared<W::Float>>, TryReserveError> {
    let n = words.len();
    if owned_bytes(n, starts.len(), W::FORMAT, mask.is_some()).is_none()
        || !valid_starts(n, &starts)
        || mask
            .as_ref()
            .is_some_and(|m| m.len() != n || m.iter().any(|&byte| byte > 1))
    {
        return Ok(None);
    }
    let mut counts = Vec::new();
    counts.try_reserve_exact(starts.len())?;
    // This COMPLETE phase, including unsupported values hidden by masks,
    // uses only integer words. Never sum an early valid segment before a
    // later segment/raw hidden word has passed the same preflight.
    let any_missing = match (order != Order::native(), mask.as_deref()) {
        (false, None) => map_segments::<W, false, false>(&mut words, &starts, &[], &mut counts),
        (true, None) => map_segments::<W, true, false>(&mut words, &starts, &[], &mut counts),
        (false, Some(mask)) => {
            map_segments::<W, false, true>(&mut words, &starts, mask, &mut counts)
        }
        (true, Some(mask)) => map_segments::<W, true, true>(&mut words, &starts, mask, &mut counts),
    };
    let Some(any_missing) = any_missing else {
        return Ok(None);
    };
    let mut sums = Vec::new();
    sums.try_reserve_exact(starts.len())?;
    // A rejection up to here has done no floating arithmetic. Consume the
    // guard now, even if the defensive post-sum check later rejects a sum.
    before_sum();
    // Shared view only after the entire integer phase has succeeded. The
    // original Word allocation remains alive and is never mutated thereafter.
    if !sums_into(float_slice(&words), &starts, &mut sums) {
        return Ok(None);
    }
    Ok(Some(TypedPrepared {
        sums,
        counts,
        any_missing,
    }))
}

fn prepare_guarded(
    words: Words,
    starts: Vec<isize>,
    mask: Option<Vec<u8>>,
    order: Order,
    before_sum: impl FnOnce(),
) -> Result<Option<Prepared>, TryReserveError> {
    match words {
        Words::F32(words) => Ok(prepare_typed(words, starts, mask, order, before_sum)?.map(
            |result| Prepared {
                sums: Sums::F32(result.sums),
                counts: result.counts,
                any_missing: result.any_missing,
            },
        )),
        Words::F64(words) => Ok(prepare_typed(words, starts, mask, order, before_sum)?.map(
            |result| Prepared {
                sums: Sums::F64(result.sums),
                counts: result.counts,
                any_missing: result.any_missing,
            },
        )),
    }
}

#[cfg(test)]
fn prepare_words(
    words: Words,
    starts: Vec<isize>,
    mask: Option<Vec<u8>>,
    order: Order,
) -> Result<Option<Prepared>, TryReserveError> {
    prepare_guarded(words, starts, mask, order, || {})
}

/// Preserve old raw-byte fixtures while exercising the production typed core.
/// The extra byte fixture allocation/conversion is compiled out of production.
#[cfg(test)]
fn prepare_owned(
    raw: Vec<u8>,
    starts: Vec<isize>,
    mask: Option<Vec<u8>>,
    format: Format,
    order: Order,
) -> Result<Option<Prepared>, TryReserveError> {
    let width = format.width();
    if raw.len() % width != 0 {
        return Ok(None);
    }
    let words = match format {
        Format::F32 => {
            let mut words = Vec::new();
            words.try_reserve_exact(raw.len() / width)?;
            words.extend(
                raw.chunks_exact(width)
                    .map(|bytes| Order::native().word(bytes, format) as u32),
            );
            Words::F32(words)
        }
        Format::F64 => {
            let mut words = Vec::new();
            words.try_reserve_exact(raw.len() / width)?;
            words.extend(
                raw.chunks_exact(width)
                    .map(|bytes| Order::native().word(bytes, format)),
            );
            Words::F64(words)
        }
    };
    drop(raw);
    prepare_words(words, starts, mask, order)
}

fn exact_array<'a, 'py>(
    value: &'a Bound<'py, PyAny>,
    label: &str,
) -> PyResult<&'a Bound<'py, PyUntypedArray>> {
    if !value.is_exact_instance_of::<PyUntypedArray>() {
        return Err(PyValueError::new_err(format!(
            "native default mean {label} needs an exact ndarray"
        )));
    }
    let array = value.cast::<PyUntypedArray>()?;
    if array.ndim() != 1 || !array.is_c_contiguous() {
        return Err(PyValueError::new_err(format!(
            "native default mean {label} needs rank1 C layout"
        )));
    }
    let dtype = array.dtype();
    if !dtype.getattr("metadata")?.is_none()
        || !dtype.getattr("fields")?.is_none()
        || !dtype.getattr("subdtype")?.is_none()
    {
        return Err(PyValueError::new_err(
            "native default mean dtype metadata/fields are unsupported",
        ));
    }
    Ok(array)
}

fn data_pointer(array: &Bound<'_, PyUntypedArray>) -> *const u8 {
    // SAFETY: callers have an exact ndarray kept alive by its Bound reference;
    // numpy-rust has checked the NumPy C-ABI before this array handle exists.
    unsafe { (*array.as_array_ptr()).data.cast::<u8>() }
}

fn snapshot(array: &Bound<'_, PyUntypedArray>, bytes: usize) -> PyResult<Vec<u8>> {
    let pointer = data_pointer(array);
    if bytes > isize::MAX as usize || (bytes != 0 && pointer.is_null()) {
        return Err(PyValueError::new_err(
            "native default mean invalid data pointer/extent",
        ));
    }
    let mut output = Vec::new();
    output
        .try_reserve_exact(bytes)
        .map_err(|_| PyMemoryError::new_err("native default mean snapshot allocation failed"))?;
    if bytes != 0 {
        // SAFETY: exact rank1 C layout, canonical fixed-width dtype and checked
        // extent precede this call. The Bound owner and GIL remain held, and
        // output is a distinct newly reserved allocation. Only initialized raw
        // bytes are copied; no f32/f64/bool reference is created. As elsewhere,
        // valid NumPy allocations/strides, initialized buffers and absence of
        // active foreign native write borrows/out-of-band mutation are required.
        // Malicious as_strided/ctypes pointers are outside this private contract.
        unsafe {
            std::ptr::copy_nonoverlapping(pointer, output.as_mut_ptr(), bytes);
            output.set_len(bytes);
        }
    }
    Ok(output)
}

fn snapshot_words<W: Word>(array: &Bound<'_, PyUntypedArray>, n: usize) -> PyResult<Vec<W>> {
    let pointer = data_pointer(array);
    let bytes = n
        .checked_mul(std::mem::size_of::<W>())
        .filter(|&bytes| bytes <= isize::MAX as usize)
        .ok_or_else(|| PyValueError::new_err("native default mean invalid data pointer/extent"))?;
    if bytes != 0 && pointer.is_null() {
        return Err(PyValueError::new_err(
            "native default mean invalid data pointer/extent",
        ));
    }
    let mut output = Vec::<W>::new();
    output
        .try_reserve_exact(n)
        .map_err(|_| PyMemoryError::new_err("native default mean snapshot allocation failed"))?;
    if bytes != 0 {
        // SAFETY: exact rank1 C layout, matching fixed width and checked bounds
        // precede this call. The Bound owner and GIL remain held. Vec<W> owns
        // a distinct allocation with W's alignment and at least n capacity;
        // copying n*sizeof(W) initialized bytes initializes every output word.
        // Word's unsafe contract allows ALL integer bit patterns, including
        // unsupported floating encodings that have not been classified yet.
        // No float/bool reference is made here. As in the prior byte snapshot,
        // valid initialized NumPy allocations and no out-of-band native writes
        // are required; malicious ctypes/as_strided pointers are unsupported.
        unsafe {
            std::ptr::copy_nonoverlapping(pointer, output.as_mut_ptr().cast::<u8>(), bytes);
            output.set_len(n);
        }
    }
    Ok(output)
}

/// Private preparation only: return None for unsupported partitions/numerics.
/// Structural array/dtype/layout/mask-shape misuse raises ValueError; allocation
/// failures raise MemoryError. Invalid public inputs must use literal Original.
#[pyfunction(signature = (values, starts, mask=None))]
pub fn default_nanmean_prepare<'py>(
    py: Python<'py>,
    values: &Bound<'py, PyAny>,
    starts: &Bound<'py, PyAny>,
    mask: Option<&Bound<'py, PyAny>>,
) -> PyResult<Option<Arrays<'py>>> {
    // Cover the extra binding and integer preflight, before any science FP.
    let bootstrap = bootstrap_ambient::BootstrapAmbient::new();
    let values = exact_array(values, "values")?;
    let dtype = values.dtype();
    let format = if dtype.num() == numpy::dtype::<f32>(py).num()
        && dtype.kind() == b'f'
        && dtype.itemsize() == 4
        && dtype.alignment() == std::mem::align_of::<f32>()
    {
        Format::F32
    } else if dtype.num() == numpy::dtype::<f64>(py).num()
        && dtype.kind() == b'f'
        && dtype.itemsize() == 8
        && dtype.alignment() == std::mem::align_of::<f64>()
    {
        Format::F64
    } else {
        return Err(PyValueError::new_err(
            "native default mean values require f4 or f8 dtype",
        ));
    };
    let order = Order::from_dtype(dtype.byteorder())
        .ok_or_else(|| PyValueError::new_err("native default mean unsupported float byte order"))?;
    if data_pointer(values).align_offset(format.width()) != 0 {
        return Err(PyValueError::new_err(
            "native default mean values must be aligned",
        ));
    }
    let starts = exact_array(starts, "starts")?
        .cast::<PyArray1<isize>>()
        .map_err(|_| PyValueError::new_err("native default mean starts require native intp"))?;
    if starts.dtype().is_native_byteorder() != Some(true)
        || starts.data().align_offset(std::mem::align_of::<isize>()) != 0
    {
        return Err(PyValueError::new_err(
            "native default mean starts require native aligned intp",
        ));
    }
    let n = values.shape()[0];
    let mask = mask.map(|value| exact_array(value, "mask")).transpose()?;
    if let Some(mask) = mask {
        let dtype = mask.dtype();
        if dtype.num() != numpy::dtype::<bool>(py).num()
            || dtype.kind() != b'b'
            || dtype.itemsize() != 1
            || mask.shape()[0] != n
        {
            return Err(PyValueError::new_err(
                "native default mean mask needs bool shape(values)",
            ));
        }
    }
    if owned_bytes(n, starts.shape()[0], format, mask.is_some()).is_none() {
        return Ok(None);
    }
    let starts_borrow = starts
        .try_readonly()
        .map_err(|_| PyValueError::new_err("native default mean starts have conflicting borrow"))?;
    let starts_slice = starts_borrow
        .as_slice()
        .map_err(|_| PyValueError::new_err("native default mean starts must be contiguous"))?;
    if !valid_starts(n, starts_slice) {
        return Ok(None);
    }
    let mut owned_starts = Vec::new();
    owned_starts
        .try_reserve_exact(starts_slice.len())
        .map_err(|_| PyMemoryError::new_err("native default mean starts allocation failed"))?;
    owned_starts.extend_from_slice(starts_slice);
    // Allocate directly in the correctly aligned integer type. No second
    // N-value byte/float buffer, Vec::from_raw_parts or allocation cast exists.
    let owned_words = match format {
        Format::F32 => Words::F32(snapshot_words::<u32>(values, n)?),
        Format::F64 => Words::F64(snapshot_words::<u64>(values, n)?),
    };
    let owned_mask = mask.map(|array| snapshot(array, n)).transpose()?;
    drop(starts_borrow);
    // PyO3 runs this closure synchronously on the calling OS thread. Move
    // the captured environment inside it. On an integer decline the unused
    // FnOnce drops there, before reattachment can run deferred finalizers.
    // On success it restores and disarms immediately before the first sum.
    let result = py
        .detach(move || {
            prepare_guarded(owned_words, owned_starts, owned_mask, order, move || {
                bootstrap.finish()
            })
        })
        .map_err(|_| PyMemoryError::new_err("native default mean result allocation failed"))?;
    Ok(result.map(|result| {
        let sums = match result.sums {
            Sums::F32(values) => values.into_pyarray(py).into_any(),
            Sums::F64(values) => values.into_pyarray(py).into_any(),
        };
        (sums, result.counts.into_pyarray(py), result.any_missing)
    }))
}

#[cfg(test)]
mod tests;
