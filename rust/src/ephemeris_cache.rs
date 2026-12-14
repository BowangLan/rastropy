//! Private exact-byte cache; ERFA remains the sole astronomical calculation.
use numpy::{PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDict};
use std::collections::hash_map::DefaultHasher;
use std::hash::{Hash, Hasher};
const MIN_N: usize = 256;
const MAX_N: usize = 131_072;
const PV_BYTES: usize = 48;
type ProbeResult = (bool, Option<(Py<PyBytes>, Py<PyBytes>)>);
#[derive(Clone, PartialEq, Eq, Hash)]
struct Key {
    left: Vec<u64>,
    right: Vec<u64>,
}
impl Key {
    fn bytes(&self) -> usize {
        (self.left.len() + self.right.len()) * 8
    }
}
struct Entry {
    hash: u64,
    key: Key,
    a: Vec<u8>,
    b: Vec<u8>,
}
impl Entry {
    fn bytes(&self) -> usize {
        self.key.bytes() + self.a.len() + self.b.len()
    }
}
// Only observed small array lengths are added; scalar/other small lengths remain rejected.
fn supported_len(n: usize) -> bool {
    n == 3 || n == 100 || (MIN_N..=MAX_N).contains(&n)
}
fn eligible(left: &[u64], right: &[u64]) -> bool {
    if left.len() != right.len() || !supported_len(left.len()) {
        return false;
    }
    let lo = 2_415_021_f64.to_bits();
    let hi = 2_488_069_f64.to_bits();
    left.iter().zip(right).all(|(&a, &b)| {
        // Entire JD1 interval has exponent21: low31 significand bits must be0.
        let abs = b & 0x7fff_ffff_ffff_ffff;
        a >= lo
            && a <= hi
            && a & ((1_u64 << 31) - 1) == 0
            && abs <= 0.5_f64.to_bits()
            && (abs == 0 || abs >> 52 != 0)
    })
}
fn key_hash(key: &Key) -> u64 {
    let mut h = DefaultHasher::new();
    key.hash(&mut h);
    h.finish()
}
fn owned(array: &PyReadonlyArray1<'_, f64>) -> PyResult<Vec<u64>> {
    if array.dtype().is_native_byteorder() != Some(true) {
        return Err(PyValueError::new_err("native byte order required"));
    }
    if array.data().align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err("aligned inputs required"));
    }
    Ok(array.as_slice()?.iter().map(|x| x.to_bits()).collect())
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
    fn overhead(&self) -> usize {
        self.entries.capacity() * std::mem::size_of::<Entry>()
    }
    fn index(&self, key: &Key, hash: u64) -> Option<usize> {
        // Hash only prefilters; full ordered word equality resolves collisions.
        self.entries
            .iter()
            .position(|entry| entry.hash == hash && entry.key == *key)
    }
    fn store(&mut self, key: Key, hash: u64, a: Vec<u8>, b: Vec<u8>) -> bool {
        let entry = Entry { hash, key, a, b };
        let bytes = entry.bytes();
        if bytes + self.overhead() > self.max_bytes {
            return false;
        }
        if let Some(index) = self.index(&entry.key, hash) {
            let old = self.entries.remove(index);
            self.payload -= old.bytes();
        }
        while self.entries.len() >= self.max_entries
            || self.payload + bytes + self.overhead() > self.max_bytes
        {
            let old = self.entries.remove(0);
            self.payload -= old.bytes();
            self.evictions += 1;
        }
        self.payload += bytes;
        self.entries.push(entry);
        self.stores += 1;
        true
    }
}
#[pyclass(module = "rastropy._native")]
pub(crate) struct EphemerisCache {
    data: Data,
}
#[pymethods]
impl EphemerisCache {
    #[new]
    #[pyo3(signature=(max_bytes=67_108_864,max_entries=16))]
    fn new(max_bytes: usize, max_entries: usize) -> PyResult<Self> {
        if !(1..=32).contains(&max_entries) || !(32_768..=134_217_728).contains(&max_bytes) {
            return Err(PyValueError::new_err("bounded budget/entry count required"));
        }
        Ok(Self {
            data: Data {
                entries: Vec::with_capacity(max_entries),
                max_bytes,
                max_entries,
                payload: 0,
                hits: 0,
                misses: 0,
                rejected: 0,
                stores: 0,
                evictions: 0,
            },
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
            let result = (
                PyBytes::new(py, &entry.a).unbind(),
                PyBytes::new(py, &entry.b).unbind(),
            );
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
        a: PyReadonlyArray1<'_, u8>,
        b: PyReadonlyArray1<'_, u8>,
    ) -> PyResult<bool> {
        if left.len() != right.len() || !supported_len(left.len()) {
            return Ok(false);
        }
        let key = Key {
            left: owned(&left)?,
            right: owned(&right)?,
        };
        if !eligible(&key.left, &key.right) {
            return Ok(false);
        }
        let expected = key.left.len() * PV_BYTES;
        let a = a.as_slice()?;
        let b = b.as_slice()?;
        if a.len() != expected || b.len() != expected {
            return Err(PyValueError::new_err(
                "two exact n*48 byte outputs required",
            ));
        }
        if key.bytes() + a.len() + b.len() + self.data.overhead() > self.data.max_bytes {
            return Ok(false);
        }
        let hash = key_hash(&key);
        Ok(self.data.store(key, hash, a.to_vec(), b.to_vec()))
    }
    fn clear(&mut self) {
        self.data.entries.clear();
        self.data.payload = 0;
    }
    fn stats<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyDict>> {
        let d = PyDict::new(py);
        for (key, value) in [
            ("entries", self.data.entries.len()),
            ("payload_bytes", self.data.payload),
            ("entry_capacity_bytes", self.data.overhead()),
            ("accounted_bytes", self.data.payload + self.data.overhead()),
            ("max_bytes", self.data.max_bytes),
            ("max_entries", self.data.max_entries),
        ] {
            d.set_item(key, value)?;
        }
        for (key, value) in [
            ("hits", self.data.hits),
            ("misses", self.data.misses),
            ("rejected", self.data.rejected),
            ("stores", self.data.stores),
            ("evictions", self.data.evictions),
        ] {
            d.set_item(key, value)?;
        }
        Ok(d)
    }
}
#[cfg(target_os = "linux")]
#[link(name = "m")]
extern "C" {
    fn fegetround() -> std::ffi::c_int;
}
#[pyfunction]
fn ephemeris_rounding_nearest() -> bool {
    #[cfg(target_os = "linux")]
    // Linux/glibc FE_TONEAREST is0; only read thread-local mode, no flag writes.
    unsafe {
        fegetround() == 0
    }
    #[cfg(not(target_os = "linux"))]
    {
        false
    }
}
#[pyfunction]
fn ephemeris_cache_info<'py>(py: Python<'py>) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    d.set_item("crate_version", env!("CARGO_PKG_VERSION"))?;
    d.set_item("debug_assertions", cfg!(debug_assertions))?;
    d.set_item("threading", "GIL held; single owning Python context")?;
    d.set_item(
        "astronomical_math",
        "original ERFA only; cached byte copies",
    )?;
    Ok(d)
}
pub(crate) fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<EphemerisCache>()?;
    m.add_function(wrap_pyfunction!(ephemeris_rounding_nearest, m)?)?;
    m.add_function(wrap_pyfunction!(ephemeris_cache_info, m)?)?;
    Ok(())
}
#[cfg(test)]
mod tests {
    use super::*;
    fn key(day: f64) -> Key {
        Key {
            left: vec![day.to_bits(); 256],
            right: vec![0_f64.to_bits(); 256],
        }
    }
    fn data(bytes: usize, entries: usize) -> Data {
        Data {
            entries: Vec::with_capacity(entries),
            max_bytes: bytes,
            max_entries: entries,
            payload: 0,
            hits: 0,
            misses: 0,
            rejected: 0,
            stores: 0,
            evictions: 0,
        }
    }
    #[test]
    fn modern_domain_accepts_endpoints_2026_and_normal_fraction_fences() {
        for n in [3, 100, 256] {
            for day in [2_415_021_f64, 2_451_545_f64, 2_461_383_f64, 2_488_069_f64] {
                for fraction in [
                    -0.5_f64,
                    0.5_f64,
                    -f64::MIN_POSITIVE,
                    f64::MIN_POSITIVE,
                    -0_f64,
                    0_f64,
                ] {
                    assert!(eligible(
                        &vec![day.to_bits(); n],
                        &vec![fraction.to_bits(); n]
                    ));
                }
            }
        }
    }
    #[test]
    fn modern_domain_rejects_adjacent_noninteger_and_invalid_words() {
        let lo = 2_415_021_f64.to_bits();
        let hi = 2_488_069_f64.to_bits();
        let zero = vec![0_f64.to_bits(); 3];
        for word in [
            (2_415_020_f64).to_bits(),
            (2_488_070_f64).to_bits(),
            lo - 1,
            hi + 1,
            (2_415_021.5_f64).to_bits(),
            (2_488_068.5_f64).to_bits(),
            f64::INFINITY.to_bits(),
            f64::NEG_INFINITY.to_bits(),
            f64::NAN.to_bits(),
        ] {
            assert!(!eligible(&[word; 3], &zero));
        }
        let day = vec![2_461_383_f64.to_bits(); 3];
        for word in [
            1_u64,
            1_u64 | (1_u64 << 63),
            f64::MIN_POSITIVE.to_bits() - 1,
            (f64::MIN_POSITIVE.to_bits() - 1) | (1_u64 << 63),
            0.5_f64.to_bits() + 1,
            (-0.5_f64).to_bits() + 1,
            f64::INFINITY.to_bits(),
            f64::NEG_INFINITY.to_bits(),
            f64::NAN.to_bits(),
        ] {
            assert!(!eligible(&day, &[word; 3]));
        }
    }
    #[test]
    fn only_two_observed_small_lengths_are_added() {
        for n in [3, 100, 256, 257, MAX_N] {
            assert!(supported_len(n));
            assert!(eligible(
                &vec![2_457_545_f64.to_bits(); n],
                &vec![0_f64.to_bits(); n]
            ));
        }
        for n in [0, 1, 2, 4, 99, 101, 255, MAX_N + 1] {
            assert!(!supported_len(n));
            assert!(!eligible(
                &vec![2_457_545_f64.to_bits(); n],
                &vec![0_f64.to_bits(); n]
            ));
        }
    }
    #[test]
    fn small_domain_keeps_all_date_bit_fences() {
        for n in [3, 100] {
            let a = vec![2_457_545_f64.to_bits(); n];
            let mut b = vec![0_f64.to_bits(); n];
            b[0] = (-0_f64).to_bits();
            assert!(eligible(&a, &b));
            for bad in [
                1,
                f64::INFINITY.to_bits(),
                f64::NAN.to_bits(),
                0.5_f64.to_bits() + 1,
            ] {
                b[0] = bad;
                assert!(!eligible(&a, &b));
            }
            b[0] = 0_f64.to_bits();
            let mut fractional = a.clone();
            fractional[0] = 2_457_545.5_f64.to_bits();
            assert!(!eligible(&fractional, &b));
        }
    }
    #[test]
    fn domain_is_bit_exact() {
        let mut a = key(2457389.);
        assert!(eligible(&a.left, &a.right));
        a.right[0] = (-0_f64).to_bits();
        assert!(eligible(&a.left, &a.right));
        a.right[0] = 1;
        assert!(!eligible(&a.left, &a.right));
        a.right[0] = 0.5_f64.to_bits() + 1;
        assert!(!eligible(&a.left, &a.right));
        a = key(2457389.5);
        assert!(!eligible(&a.left, &a.right));
        a = key(f64::NAN);
        assert!(!eligible(&a.left, &a.right));
    }
    #[test]
    fn full_equality_resolves_forced_hash_collision() {
        let mut d = data(100000, 3);
        let a = key(2457389.);
        let b = key(2457390.);
        assert!(d.store(a.clone(), 7, vec![1; 12288], vec![2; 12288]));
        assert!(d.store(b.clone(), 7, vec![3; 12288], vec![4; 12288]));
        assert_ne!(d.index(&a, 7), d.index(&b, 7));
        assert!(d.index(&key(2457391.), 7).is_none());
    }
    #[test]
    fn exact_budget_and_eviction() {
        let mut d = data(60000, 2);
        assert!(d.store(key(2457389.), 1, vec![0; 12288], vec![0; 12288]));
        assert!(d.store(key(2457390.), 2, vec![0; 12288], vec![0; 12288]));
        assert!(d.store(key(2457391.), 3, vec![0; 12288], vec![0; 12288]));
        assert_eq!(d.entries.len(), 2);
        assert_eq!(d.evictions, 1);
        assert!(d.payload + d.overhead() <= d.max_bytes);
        let mut small = data(32768, 1);
        assert!(!small.store(key(2457389.), 1, vec![0; 20000], vec![0; 20000]));
        assert!(small.entries.is_empty());
    }
}
