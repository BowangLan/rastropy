//! Bounded exact-byte storage for original ERFA `pnm06a` matrices.
//!
//! No astronomy is implemented here. Python must admit the original callable,
//! obtain an ordinary `(n, 3, 3)` native-f64 C array on a miss, and present its
//! exact bytes. Date/key handling below uses integer words, including signed
//! zeros, and never performs floating arithmetic. Retained-buffer accounting
//! excludes allocator bookkeeping, the owning class/counters, and transient
//! caller inputs or returned copies. It is not a process-memory bound.
//! Stateful methods additionally key the complete supported glibc FENV/errno
//! image and replay only a genuine learned same-thread image. Raw methods keep
//! their original disjoint namespace and entry layout. Full register contents,
//! asynchronous signals and arbitrary allocator/monitoring hooks are not saved.

use numpy::{PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDict, PyTuple};
use std::collections::hash_map::DefaultHasher;
use std::hash::{Hash, Hasher};
use std::thread::{self, ThreadId};

const MIN_N: usize = 256;
const MAX_N: usize = 131_072;
const MATRIX_BYTES: usize = 9 * std::mem::size_of::<f64>();
const MIN_BUDGET: usize = 32_768;
const MAX_BUDGET: usize = 134_217_728;
const STATE_IMAGE_BYTES: usize = 32 + std::mem::size_of::<i32>();
const STATE_KEY_WORDS: usize = 6;
type ProbeResult = (bool, Option<Py<PyBytes>>);
type StatefulPayload = Option<(Py<PyBytes>, Py<PnmRuntimeState>)>;

// The supported glibc x86_64 GNU fenv_t ABI is 32 bytes, aligned to four.
// Its complete image includes x87 control/status/tags/IP/selectors/opcode and
// MXCSR. This is an opaque copied image, not a reconstructed flags/mode subset.
// The independent C sizeof/offsetof assertions must pass for a qualified build.
#[repr(C, align(4))]
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
struct FenvImage {
    bytes: [u8; 32],
}

const _: [(); 32] = [(); std::mem::size_of::<FenvImage>()];
const _: [(); 4] = [(); std::mem::align_of::<FenvImage>()];

#[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
mod fenv_abi {
    use super::FenvImage;

    #[link(name = "m")]
    extern "C" {
        fn fegetenv(environment: *mut FenvImage) -> std::ffi::c_int;
        fn fesetenv(environment: *const FenvImage) -> std::ffi::c_int;
    }
    #[link(name = "c")]
    extern "C" {
        fn __errno_location() -> *mut std::ffi::c_int;
    }

    pub(super) fn capture() -> Option<(FenvImage, i32)> {
        // Capture errno first. Zero initialization prevents unwritten ABI
        // padding/reserved bytes from becoming uninitialized Rust values.
        unsafe {
            let errno = *__errno_location();
            let mut environment = FenvImage { bytes: [0; 32] };
            let success = fegetenv(&mut environment) == 0;
            *__errno_location() = errno;
            success.then_some((environment, errno))
        }
    }

    pub(super) fn restore(environment: &FenvImage, errno: i32) -> bool {
        // Only genuine captured opaque images reach this operation. Never
        // accept arbitrary bytes or an unchecked MXCSR value from Python.
        unsafe {
            let success = fesetenv(environment) == 0;
            *__errno_location() = errno;
            success
        }
    }
}

#[cfg(not(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu")))]
mod fenv_abi {
    use super::FenvImage;

    pub(super) fn capture() -> Option<(FenvImage, i32)> {
        None
    }

    pub(super) fn restore(_environment: &FenvImage, _errno: i32) -> bool {
        false
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
struct RuntimeImage {
    environment: FenvImage,
    errno: i32,
    owner: ThreadId,
}

// No #[new], getters, setters, buffer protocol or bytes deserializer. The type
// is deliberately not added to the Python module; legitimate values can only
// be obtained from capture or a successful stateful hit. Default non-subclassable
// PyO3 ownership plus the frozen payload prevent Python-level construction.
#[pyclass(module = "rastropy._native", name = "_PnmRuntimeState", frozen)]
struct PnmRuntimeState {
    image: RuntimeImage,
}

struct PreserveAmbient {
    captured: Option<(FenvImage, i32)>,
}

impl PreserveAmbient {
    fn new() -> Self {
        Self {
            captured: fenv_abi::capture(),
        }
    }

    fn restore(&self) -> bool {
        self.captured
            .as_ref()
            .is_some_and(|(environment, errno)| fenv_abi::restore(environment, *errno))
    }

    fn require_supported(&self) -> PyResult<()> {
        if self.captured.is_none() {
            return Err(PyValueError::new_err(
                "PNM runtime state capture unsupported",
            ));
        }
        Ok(())
    }

    fn disarm(&mut self) {
        self.captured = None;
    }
}

impl Drop for PreserveAmbient {
    fn drop(&mut self) {
        // Declared first in helpers, this guard drops last, after their own
        // payload/state/Python allocations. PyO3's final owned-object/None/bool
        // handoff is assumed not to execute arbitrary allocator/signal hooks.
        let _ = self.restore();
    }
}

fn validate_owner(image: &RuntimeImage) -> PyResult<()> {
    if image.owner != thread::current().id() {
        return Err(PyValueError::new_err(
            "PNM runtime state belongs to another thread",
        ));
    }
    Ok(())
}

#[pyfunction]
fn _pnm_state_supported() -> bool {
    let ambient = PreserveAmbient::new();
    ambient.restore()
}

#[pyfunction]
fn _pnm_capture_state(py: Python<'_>) -> PyResult<Option<Py<PnmRuntimeState>>> {
    let ambient = PreserveAmbient::new();
    let Some((environment, errno)) = ambient.captured else {
        return Ok(None);
    };
    // ThreadId acquisition may initialize Rust TLS. It occurs after the real
    // state capture and before the final restoration, as does Py allocation.
    let result = Py::new(
        py,
        PnmRuntimeState {
            image: RuntimeImage {
                environment,
                errno,
                owner: thread::current().id(),
            },
        },
    )?;
    if !ambient.restore() {
        return Err(PyRuntimeError::new_err(
            "PNM runtime state restoration failed",
        ));
    }
    Ok(Some(result))
}

#[pyfunction]
fn _pnm_restore_state(state: PyRef<'_, PnmRuntimeState>) -> PyResult<()> {
    let mut ambient = PreserveAmbient::new();
    ambient.require_supported()?;
    validate_owner(&state.image)?;
    if !fenv_abi::restore(&state.image.environment, state.image.errno) {
        return Err(PyRuntimeError::new_err(
            "PNM runtime state restoration failed",
        ));
    }
    // Keep the requested state rather than restoring this helper's entry state.
    ambient.disarm();
    Ok(())
}

#[pyfunction]
fn _pnm_state_key(py: Python<'_>, state: PyRef<'_, PnmRuntimeState>) -> PyResult<Py<PyBytes>> {
    let ambient = PreserveAmbient::new();
    ambient.require_supported()?;
    validate_owner(&state.image)?;
    // Owner validation is independent; all successful serializations belong
    // to the calling thread. Stateful cache access additionally binds an exact
    // ThreadId owner for its lifetime, so serialized keys need no owner token.
    let mut bytes = Vec::with_capacity(10 + 32 + std::mem::size_of::<i32>());
    bytes.extend_from_slice(b"PNM-FENV1\0");
    bytes.extend_from_slice(&state.image.environment.bytes);
    bytes.extend_from_slice(&state.image.errno.to_ne_bytes());
    Ok(PyBytes::new(py, &bytes).unbind())
}

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
struct Key {
    left: Vec<u64>,
    right: Vec<u64>,
}

impl Key {
    fn retained_bytes(&self) -> usize {
        (self.left.capacity() + self.right.capacity()) * std::mem::size_of::<u64>()
    }
}

struct Entry {
    hash: u64,
    key: Key,
    matrix: Vec<u8>,
}

impl Entry {
    fn retained_bytes(&self) -> usize {
        self.key.retained_bytes() + self.matrix.capacity()
    }
}

fn supported_len(n: usize) -> bool {
    n == 3 || n == 100 || (MIN_N..=MAX_N).contains(&n)
}

fn eligible(left: &[u64], right: &[u64]) -> bool {
    if left.len() != right.len() || !supported_len(left.len()) {
        return false;
    }
    // All positive JD1 values in this interval have exponent 21. Requiring
    // their lowest 31 significand bits to be zero admits exactly integers.
    // `to_bits` on constants is representation conversion, not FP arithmetic.
    let lo = 2_415_021_f64.to_bits();
    let hi = 2_488_069_f64.to_bits();
    let half = 0.5_f64.to_bits();
    left.iter().zip(right).all(|(&a, &b)| {
        let absolute = b & 0x7fff_ffff_ffff_ffff;
        a >= lo
            && a <= hi
            && a & ((1_u64 << 31) - 1) == 0
            && absolute <= half
            && (absolute == 0 || absolute >> 52 != 0)
    })
}

fn key_hash(key: &Key) -> u64 {
    let mut hash = DefaultHasher::new();
    key.hash(&mut hash);
    hash.finish()
}

fn key_with_state(left: Vec<u64>, mut right: Vec<u64>, before: &RuntimeImage) -> Key {
    // Raw API keys always have equal left/right lengths. A namespaced suffix
    // therefore makes stateful keys disjoint from every constructible raw key.
    right.reserve_exact(STATE_KEY_WORDS);
    right.push(u64::from_ne_bytes(*b"PNMENV01"));
    for chunk in before.environment.bytes.chunks_exact(8) {
        let mut bytes = [0_u8; 8];
        bytes.copy_from_slice(chunk);
        right.push(u64::from_ne_bytes(bytes));
    }
    let mut errno_bytes = [0_u8; 8];
    errno_bytes[..4].copy_from_slice(&before.errno.to_ne_bytes());
    right.push(u64::from_ne_bytes(errno_bytes));
    Key { left, right }
}

fn matrix_with_state(matrix: &[u8], after: &RuntimeImage) -> Vec<u8> {
    let mut bytes = Vec::with_capacity(matrix.len() + STATE_IMAGE_BYTES);
    bytes.extend_from_slice(matrix);
    bytes.extend_from_slice(&after.environment.bytes);
    bytes.extend_from_slice(&after.errno.to_ne_bytes());
    bytes
}

fn retained_after(matrix: &[u8], expected: usize, owner: ThreadId) -> PyResult<RuntimeImage> {
    if matrix.len() != expected + STATE_IMAGE_BYTES {
        return Err(PyRuntimeError::new_err(
            "PNM stateful entry has invalid payload length",
        ));
    }
    let mut bytes = [0_u8; 32];
    bytes.copy_from_slice(&matrix[expected..expected + 32]);
    let mut errno = [0_u8; 4];
    errno.copy_from_slice(&matrix[expected + 32..]);
    // These bytes can originate only in store_state's genuine opaque capture.
    // Python cannot create the unequal-length stateful key through raw store.
    Ok(RuntimeImage {
        environment: FenvImage { bytes },
        errno: i32::from_ne_bytes(errno),
        owner,
    })
}

fn state_probe_result(
    py: Python<'_>,
    eligible: bool,
    payload: StatefulPayload,
) -> PyResult<Py<PyTuple>> {
    // Allocate both the result tuple and any nested payload tuple before the
    // caller's PreserveAmbient drops. The outer PyO3 handoff then only moves
    // an already-owned Python object, rather than allocating tuples afterward.
    Ok((eligible, payload).into_pyobject(py)?.unbind())
}

fn owned(array: &PyReadonlyArray1<'_, f64>) -> PyResult<Vec<u64>> {
    if array.dtype().is_native_byteorder() != Some(true) {
        return Err(PyValueError::new_err("native byte order required"));
    }
    if array.data().align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err("aligned inputs required"));
    }
    // `as_slice` rejects noncontiguous arrays. No numerical conversion occurs.
    Ok(array
        .as_slice()?
        .iter()
        .map(|value| value.to_bits())
        .collect())
}

struct Data {
    entries: Vec<Entry>,
    max_bytes: usize,
    max_entries: usize,
    payload: usize,
    hits: u64,
    misses: u64,
    rejected: u64,
    stores: u64,
    evictions: u64,
}

impl Data {
    fn new(max_bytes: usize, max_entries: usize) -> Self {
        Self {
            entries: Vec::with_capacity(max_entries),
            max_bytes,
            max_entries,
            payload: 0,
            hits: 0,
            misses: 0,
            rejected: 0,
            stores: 0,
            evictions: 0,
        }
    }

    fn overhead(&self) -> usize {
        self.entries.capacity() * std::mem::size_of::<Entry>()
    }

    fn accounted(&self) -> usize {
        self.payload + self.overhead()
    }

    fn index(&self, key: &Key, hash: u64) -> Option<usize> {
        // Hashes only prefilter: full ordered word equality resolves collisions.
        self.entries
            .iter()
            .position(|entry| entry.hash == hash && entry.key == *key)
    }

    fn store(&mut self, key: Key, hash: u64, matrix: Vec<u8>) -> bool {
        let entry = Entry { hash, key, matrix };
        let retained = entry.retained_bytes();
        if retained + self.overhead() > self.max_bytes {
            // A failed insertion cannot destroy or reorder an existing entry.
            return false;
        }
        if let Some(index) = self.index(&entry.key, hash) {
            let previous = self.entries.remove(index);
            self.payload -= previous.retained_bytes();
        }
        while self.entries.len() >= self.max_entries
            || self.payload + retained + self.overhead() > self.max_bytes
        {
            let previous = self.entries.remove(0);
            self.payload -= previous.retained_bytes();
            self.evictions += 1;
        }
        self.payload += retained;
        self.entries.push(entry);
        self.stores += 1;
        true
    }

    fn clear(&mut self) {
        self.entries.clear();
        self.payload = 0;
    }
}

#[pyclass(module = "rastropy._native")]
pub(crate) struct Pnm06aCache {
    data: Data,
    state_owner: Option<ThreadId>,
}

impl Pnm06aCache {
    fn validate_state_owner(&self, image: &RuntimeImage) -> PyResult<()> {
        validate_owner(image)?;
        if let Some(owner) = self.state_owner {
            if owner != image.owner {
                return Err(PyValueError::new_err(
                    "PNM stateful cache belongs to another thread",
                ));
            }
        }
        Ok(())
    }
}

#[pymethods]
impl Pnm06aCache {
    #[new]
    #[pyo3(signature=(max_bytes=67_108_864, max_entries=16))]
    fn new(max_bytes: usize, max_entries: usize) -> PyResult<Self> {
        if !(1..=32).contains(&max_entries) || !(MIN_BUDGET..=MAX_BUDGET).contains(&max_bytes) {
            return Err(PyValueError::new_err("bounded budget/entry count required"));
        }
        let data = Data::new(max_bytes, max_entries);
        // Account actual reported capacity rather than assuming reserve size.
        if data.overhead() > max_bytes {
            return Err(PyValueError::new_err("entry capacity exceeds byte budget"));
        }
        Ok(Self {
            data,
            state_owner: None,
        })
    }

    fn probe(
        &mut self,
        py: Python<'_>,
        left: PyReadonlyArray1<'_, f64>,
        right: PyReadonlyArray1<'_, f64>,
    ) -> PyResult<ProbeResult> {
        if left.len() != right.len() || !supported_len(left.len()) {
            self.data.rejected += 1;
            return Ok((false, None));
        }
        let key = Key {
            left: owned(&left)?,
            right: owned(&right)?,
        };
        if !eligible(&key.left, &key.right) {
            self.data.rejected += 1;
            return Ok((false, None));
        }
        let hash = key_hash(&key);
        if let Some(index) = self.data.index(&key, hash) {
            self.data.hits += 1;
            let entry = self.data.entries.remove(index);
            // PyBytes copies the payload. The cache never returns a borrowed
            // buffer, and Python separately constructs a fresh owned ndarray.
            let result = PyBytes::new(py, &entry.matrix).unbind();
            self.data.entries.push(entry);
            Ok((true, Some(result)))
        } else {
            self.data.misses += 1;
            Ok((true, None))
        }
    }

    fn store(
        &mut self,
        left: PyReadonlyArray1<'_, f64>,
        right: PyReadonlyArray1<'_, f64>,
        matrix: PyReadonlyArray1<'_, u8>,
    ) -> PyResult<bool> {
        if left.len() != right.len() || !supported_len(left.len()) {
            return Ok(false);
        }
        let expected = left.len() * MATRIX_BYTES;
        let matrix = matrix.as_slice()?;
        if matrix.len() != expected {
            return Err(PyValueError::new_err(
                "one exact n*72 byte matrix output required",
            ));
        }
        // Necessary size preflight before key/payload copies. Actual retained
        // capacities are checked again before any cache entry is mutated.
        if left.len() * (2 * std::mem::size_of::<u64>() + MATRIX_BYTES) + self.data.overhead()
            > self.data.max_bytes
        {
            return Ok(false);
        }
        let key = Key {
            left: owned(&left)?,
            right: owned(&right)?,
        };
        if !eligible(&key.left, &key.right) {
            return Ok(false);
        }
        let hash = key_hash(&key);
        Ok(self.data.store(key, hash, matrix.to_vec()))
    }

    fn probe_state(
        &mut self,
        py: Python<'_>,
        left: PyReadonlyArray1<'_, f64>,
        right: PyReadonlyArray1<'_, f64>,
        before: PyRef<'_, PnmRuntimeState>,
    ) -> PyResult<Py<PyTuple>> {
        let ambient = PreserveAmbient::new();
        ambient.require_supported()?;
        self.validate_state_owner(&before.image)?;
        if left.len() != right.len() || !supported_len(left.len()) {
            let result = state_probe_result(py, false, None)?;
            self.data.rejected += 1;
            return Ok(result);
        }
        let left = owned(&left)?;
        let right = owned(&right)?;
        if !eligible(&left, &right) {
            let result = state_probe_result(py, false, None)?;
            self.data.rejected += 1;
            return Ok(result);
        }
        let expected = left.len() * MATRIX_BYTES;
        let key = key_with_state(left, right, &before.image);
        let hash = key_hash(&key);
        if let Some(index) = self.data.index(&key, hash) {
            // Complete every fallible allocation before changing LRU/counters.
            let entry = &self.data.entries[index];
            let after = retained_after(&entry.matrix, expected, before.image.owner)?;
            let bytes = PyBytes::new(py, &entry.matrix[..expected]).unbind();
            let after = Py::new(py, PnmRuntimeState { image: after })?;
            let result = state_probe_result(py, true, Some((bytes, after)))?;
            let entry = self.data.entries.remove(index);
            self.data.entries.push(entry);
            self.state_owner = Some(before.image.owner);
            self.data.hits += 1;
            Ok(result)
        } else {
            let result = state_probe_result(py, true, None)?;
            self.state_owner = Some(before.image.owner);
            self.data.misses += 1;
            Ok(result)
        }
    }

    fn store_state(
        &mut self,
        left: PyReadonlyArray1<'_, f64>,
        right: PyReadonlyArray1<'_, f64>,
        before: PyRef<'_, PnmRuntimeState>,
        after: PyRef<'_, PnmRuntimeState>,
        matrix: PyReadonlyArray1<'_, u8>,
    ) -> PyResult<bool> {
        let ambient = PreserveAmbient::new();
        ambient.require_supported()?;
        self.validate_state_owner(&before.image)?;
        validate_owner(&after.image)?;
        if left.len() != right.len() || !supported_len(left.len()) {
            return Ok(false);
        }
        let expected = left.len() * MATRIX_BYTES;
        let matrix = matrix.as_slice()?;
        if matrix.len() != expected {
            return Err(PyValueError::new_err(
                "one exact n*72 byte matrix output required",
            ));
        }
        if left.len() * (2 * std::mem::size_of::<u64>() + MATRIX_BYTES)
            + STATE_KEY_WORDS * std::mem::size_of::<u64>()
            + STATE_IMAGE_BYTES
            + self.data.overhead()
            > self.data.max_bytes
        {
            return Ok(false);
        }
        let left = owned(&left)?;
        let right = owned(&right)?;
        if !eligible(&left, &right) {
            return Ok(false);
        }
        let key = key_with_state(left, right, &before.image);
        let hash = key_hash(&key);
        let stored = self
            .data
            .store(key, hash, matrix_with_state(matrix, &after.image));
        if stored {
            self.state_owner = Some(before.image.owner);
        }
        Ok(stored)
    }

    fn clear(&mut self) {
        self.data.clear();
    }

    fn stats<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyDict>> {
        let result = PyDict::new(py);
        for (key, value) in [
            ("entries", self.data.entries.len()),
            ("payload_bytes", self.data.payload),
            ("entry_capacity_bytes", self.data.overhead()),
            ("accounted_bytes", self.data.accounted()),
            ("max_bytes", self.data.max_bytes),
            ("max_entries", self.data.max_entries),
        ] {
            result.set_item(key, value)?;
        }
        for (key, value) in [
            ("hits", self.data.hits),
            ("misses", self.data.misses),
            ("rejected", self.data.rejected),
            ("stores", self.data.stores),
            ("evictions", self.data.evictions),
        ] {
            result.set_item(key, value)?;
        }
        Ok(result)
    }
}

pub(crate) fn register(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<Pnm06aCache>()?;
    module.add_function(wrap_pyfunction!(_pnm_state_supported, module)?)?;
    module.add_function(wrap_pyfunction!(_pnm_capture_state, module)?)?;
    module.add_function(wrap_pyfunction!(_pnm_restore_state, module)?)?;
    module.add_function(wrap_pyfunction!(_pnm_state_key, module)?)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn key(day: f64, n: usize) -> Key {
        Key {
            left: vec![day.to_bits(); n],
            right: vec![0_f64.to_bits(); n],
        }
    }

    fn store(data: &mut Data, key: Key, hash: u64, word: u8) -> bool {
        let n = key.left.len();
        data.store(key, hash, vec![word; n * MATRIX_BYTES])
    }

    #[test]
    fn admitted_lengths_and_integer_word_date_fences() {
        for n in [3, 100, 256, 257, MAX_N] {
            for day in [2_415_021_f64, 2_461_383_f64, 2_488_069_f64] {
                for fraction in [0_f64, -0_f64, -0.5_f64, 0.5_f64, f64::MIN_POSITIVE] {
                    let mut values = key(day, n);
                    values.right.fill(fraction.to_bits());
                    assert!(eligible(&values.left, &values.right));
                }
            }
        }
        for n in [0, 1, 2, 4, 99, 101, 255, MAX_N + 1] {
            let values = key(2_461_383_f64, n);
            assert!(!eligible(&values.left, &values.right));
        }
    }

    #[test]
    fn rejects_noninteger_days_and_nonfinite_or_subnormal_fractions() {
        let mut values = key(2_461_383_f64, 3);
        for word in [
            2_415_020_f64.to_bits(),
            2_488_070_f64.to_bits(),
            2_461_383.5_f64.to_bits(),
            2_461_383_f64.to_bits() + 1,
            f64::INFINITY.to_bits(),
            f64::NEG_INFINITY.to_bits(),
            f64::NAN.to_bits(),
        ] {
            values.left[0] = word;
            assert!(!eligible(&values.left, &values.right));
        }
        values.left[0] = 2_461_383_f64.to_bits();
        for word in [
            1_u64,
            1_u64 | (1_u64 << 63),
            f64::MIN_POSITIVE.to_bits() - 1,
            0.5_f64.to_bits() + 1,
            (-0.5_f64).to_bits() + 1,
            f64::INFINITY.to_bits(),
            f64::NAN.to_bits(),
        ] {
            values.right[0] = word;
            assert!(!eligible(&values.left, &values.right));
        }
    }

    #[test]
    fn signed_zero_and_full_key_equality_resolve_hash_collisions() {
        let mut data = Data::new(100_000, 4);
        let a = key(2_461_383_f64, 256);
        let mut b = a.clone();
        b.right[0] = (-0_f64).to_bits();
        let c = key(2_461_384_f64, 256);
        assert!(store(&mut data, a.clone(), 7, 1));
        assert!(store(&mut data, b.clone(), 7, 2));
        assert!(store(&mut data, c.clone(), 7, 3));
        assert_ne!(data.index(&a, 7), data.index(&b, 7));
        assert_ne!(data.index(&b, 7), data.index(&c, 7));
        assert!(data.index(&key(2_461_385_f64, 256), 7).is_none());
    }

    #[test]
    fn exact_capacity_budget_and_byte_eviction() {
        let mut data = Data::new(100_000, 2);
        let a = key(2_461_383_f64, 256);
        let bytes = a.retained_bytes() + 256 * MATRIX_BYTES;
        data.max_bytes = data.overhead() + bytes;
        assert!(store(&mut data, a.clone(), 1, 1));
        assert_eq!(data.accounted(), data.max_bytes);
        assert!(store(&mut data, key(2_461_384_f64, 256), 2, 2));
        assert!(data.index(&a, 1).is_none());
        assert_eq!(data.evictions, 1);
        assert_eq!(data.entries.len(), 1);
        assert!(data.accounted() <= data.max_bytes);
    }

    #[test]
    fn oversized_store_cannot_remove_or_reorder_existing_entries() {
        let mut data = Data::new(100_000, 3);
        let a = key(2_461_383_f64, 256);
        let b = key(2_461_384_f64, 256);
        assert!(store(&mut data, a.clone(), 1, 1));
        assert!(store(&mut data, b.clone(), 2, 2));
        let before = data.accounted();
        assert!(!data.store(a.clone(), 1, vec![0; 100_000]));
        assert_eq!(data.accounted(), before);
        assert_eq!(data.index(&a, 1), Some(0));
        assert_eq!(data.index(&b, 2), Some(1));
        assert_eq!(data.stores, 2);
        assert_eq!(data.evictions, 0);
    }

    #[test]
    fn replacement_becomes_most_recent_and_clear_drops_all_payloads() {
        let mut data = Data::new(100_000, 2);
        let a = key(2_461_383_f64, 256);
        let b = key(2_461_384_f64, 256);
        assert!(store(&mut data, a.clone(), 1, 1));
        assert!(store(&mut data, b.clone(), 2, 2));
        assert!(store(&mut data, a.clone(), 1, 9));
        assert_eq!(data.index(&a, 1), Some(1));
        assert_eq!(data.entries[1].matrix, vec![9; 256 * MATRIX_BYTES]);
        assert!(store(&mut data, key(2_461_385_f64, 256), 3, 3));
        assert!(data.index(&b, 2).is_none());
        let overhead = data.overhead();
        let stores = data.stores;
        data.clear();
        assert!(data.entries.is_empty());
        assert_eq!(data.payload, 0);
        assert_eq!(data.accounted(), overhead);
        assert_eq!(data.stores, stores);
    }

    fn image(word: u8, errno: i32) -> RuntimeImage {
        RuntimeImage {
            environment: FenvImage { bytes: [word; 32] },
            errno,
            owner: thread::current().id(),
        }
    }

    #[test]
    fn stateful_keys_keep_all_fenv_errno_bits_and_raw_namespace_separate() {
        let a = key(2_461_383_f64, 256);
        let one = image(0, 0);
        let mut two = one.clone();
        two.environment.bytes[28] = 1;
        let mut three = one.clone();
        three.environment.bytes[31] = 0x80;
        let four = image(0, -73);
        let keys: Vec<_> = [&one, &two, &three, &four]
            .iter()
            .map(|state| key_with_state(a.left.clone(), a.right.clone(), state))
            .collect();
        for (index, value) in keys.iter().enumerate() {
            assert_eq!(value.right.len(), 256 + STATE_KEY_WORDS);
            assert_ne!(value, &a);
            for other in keys.iter().skip(index + 1) {
                assert_ne!(value, other);
            }
        }
        let mut data = Data::new(200_000, 8);
        assert!(store(&mut data, a.clone(), 7, 1));
        for (index, value) in keys.iter().enumerate() {
            assert!(data.store(
                value.clone(),
                7,
                matrix_with_state(&[index as u8; 256 * MATRIX_BYTES], &one)
            ));
        }
        let positions: Vec<_> = keys.iter().map(|value| data.index(value, 7)).collect();
        assert!(positions.iter().all(Option::is_some));
        assert_eq!(data.index(&a, 7), Some(0));
        for (index, position) in positions.iter().enumerate() {
            assert_eq!(*position, Some(index + 1));
        }
    }

    #[test]
    fn state_metadata_roundtrips_exactly_and_uses_accounted_capacities() {
        let before = image(17, 137);
        let after = image(231, -9);
        let original_key = key(2_461_383_f64, 256);
        let raw_bytes = original_key.retained_bytes();
        let state_key = key_with_state(original_key.left, original_key.right, &before);
        assert!(state_key.retained_bytes() >= raw_bytes + STATE_KEY_WORDS * 8);
        let payload = vec![47_u8; 256 * MATRIX_BYTES];
        let stored = matrix_with_state(&payload, &after);
        assert_eq!(stored.len(), payload.len() + STATE_IMAGE_BYTES);
        assert_eq!(&stored[..payload.len()], &payload);
        assert_eq!(
            retained_after(&stored, payload.len(), after.owner).unwrap(),
            after
        );
        let mut data = Data::new(100_000, 1);
        let exact_budget = data.overhead() + state_key.retained_bytes() + stored.capacity();
        let rejected_key = state_key.clone();
        let rejected_payload = stored.clone();
        data.max_bytes =
            data.overhead() + rejected_key.retained_bytes() + rejected_payload.capacity() - 1;
        assert!(!data.store(rejected_key, 3, rejected_payload));
        assert_eq!(data.payload, 0);
        data.max_bytes = exact_budget;
        assert!(data.store(state_key, 3, stored));
        assert_eq!(data.accounted(), exact_budget);
    }

    #[test]
    fn runtime_state_images_have_exact_recorded_size_and_alignment() {
        assert_eq!(std::mem::size_of::<FenvImage>(), 32);
        assert_eq!(std::mem::align_of::<FenvImage>(), 4);
        assert_eq!(STATE_IMAGE_BYTES, 36);
        #[cfg(target_pointer_width = "64")]
        assert_eq!(std::mem::size_of::<Entry>(), 80);
    }
}
