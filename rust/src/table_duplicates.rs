//! NumPy 2.5.5 generic structured-argsort ordering for linear duplicate joins.
//!
//! This is a semantic port of `npy_aquicksort_impl` / `npy_aheapsort` at
//! NumPy afcbc6d21a88a7b59c5bfe115198e24ed51b3dae, followed by Astropy 7.2.4's
//! per-side scan and left-major Cartesian order. Ranks label COMPLETE keys in
//! their original left-then-right row positions. Start from identity indices;
//! a numeric argsort or an already-grouped permutation has different tie order.
//!
//! Source argument and Python surrogate: docs/prototypes/duplicate-join-design.
//! Only groups with at most one row on at least one side are admitted, so every
//! output has at most input N rows. All groups are checked before output arrays
//! are allocated. Python retains metadata/callback/error-construction ownership.

/*
Copyright (c) 2005-2025, NumPy Developers.
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

    * Redistributions of source code must retain the above copyright
       notice, this list of conditions and the following disclaimer.

    * Redistributions in binary form must reproduce the above
       copyright notice, this list of conditions and the following
       disclaimer in the documentation and/or other materials provided
       with the distribution.

    * Neither the name of the NumPy Developers nor the names of any
       contributors may be used to endorse or promote products derived
       from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
*/
/*
Copyright (c) 2011-2026, Astropy Developers

All rights reserved.

Redistribution and use in source and binary forms, with or without modification,
are permitted provided that the following conditions are met:

* Redistributions of source code must retain the above copyright notice, this
  list of conditions and the following disclaimer.
* Redistributions in binary form must reproduce the above copyright notice, this
  list of conditions and the following disclaimer in the documentation and/or
  other materials provided with the distribution.
* Neither the name of the Astropy Team nor the names of its contributors may be
  used to endorse or promote products derived from this software without
  specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR
ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON
ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
*/

use numpy::{
    IntoPyArray, PyArray1, PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray1,
    PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};

type JoinIndices = (Vec<isize>, Vec<bool>, Vec<isize>, Vec<bool>);
type JoinArrays<'py> = (
    Bound<'py, PyArray1<isize>>,
    Bound<'py, PyArray1<bool>>,
    Bound<'py, PyArray1<isize>>,
    Bound<'py, PyArray1<bool>>,
);

#[derive(Clone, Copy, Debug)]
enum Mode {
    Inner,
    Outer,
    Left,
    Right,
}

impl Mode {
    fn parse(mode: &str) -> Result<Self, &'static str> {
        match mode {
            "inner" => Ok(Self::Inner),
            "outer" => Ok(Self::Outer),
            "left" => Ok(Self::Left),
            "right" => Ok(Self::Right),
            _ => Err("native ranked join mode must be inner, outer, left or right"),
        }
    }
}

// Test-only counters disappear from the optimized production path. They are
// source-control-flow diagnostics, not instrumentation of compiled NumPy.
#[derive(Default)]
struct SortAudit {
    #[cfg(test)]
    heap_calls: usize,
    #[cfg(test)]
    minimum_depth: i32,
}

impl SortAudit {
    #[inline]
    fn initial(&mut self, depth: i32) {
        #[cfg(test)]
        {
            self.minimum_depth = depth;
        }
        #[cfg(not(test))]
        let _ = depth;
    }

    #[inline]
    fn partition(&mut self, depth: i32) {
        #[cfg(test)]
        {
            self.minimum_depth = self.minimum_depth.min(depth);
        }
        #[cfg(not(test))]
        let _ = depth;
    }

    #[inline]
    fn heap(&mut self) {
        #[cfg(test)]
        {
            self.heap_calls += 1;
        }
    }
}

/// One-based conceptual heap indexing, without C's one-before-array pointer.
fn heap_range(ranks: &[u64], order: &mut [usize], base: usize, mut count: usize) {
    for parent in (1..=count / 2).rev() {
        let value = order[base + parent - 1];
        let (mut i, mut child) = (parent, parent * 2);
        while child <= count {
            // Equal children choose LEFT. Equality also stops a sift below.
            if child < count && ranks[order[base + child - 1]] < ranks[order[base + child]] {
                child += 1;
            }
            if ranks[value] < ranks[order[base + child - 1]] {
                order[base + i - 1] = order[base + child - 1];
                i = child;
                child *= 2;
            } else {
                break;
            }
        }
        order[base + i - 1] = value;
    }
    while count > 1 {
        let value = order[base + count - 1];
        order[base + count - 1] = order[base];
        count -= 1;
        let (mut i, mut child) = (1, 2);
        while child <= count {
            if child < count && ranks[order[base + child - 1]] < ranks[order[base + child]] {
                child += 1;
            }
            if ranks[value] < ranks[order[base + child - 1]] {
                order[base + i - 1] = order[base + child - 1];
                i = child;
                child *= 2;
            } else {
                break;
            }
        }
        order[base + i - 1] = value;
    }
}

/// Literal GENERIC index-sort control flow, never Rust's numeric sort_unstable.
fn generic_order(ranks: &[u64], audit: &mut SortAudit) -> Vec<usize> {
    let mut order: Vec<usize> = (0..ranks.len()).collect();
    if ranks.len() <= 1 {
        return order;
    }
    let (mut lo, mut hi) = (0isize, ranks.len() as isize - 1);
    let mut depth = ranks.len().ilog2() as i32 * 2;
    audit.initial(depth);
    let mut stack = Vec::with_capacity(usize::BITS as usize);
    loop {
        // Deliberately outside the inner while. Negative depth can continue
        // on the smaller side; the next check occurs after a stack pop.
        if depth < 0 {
            audit.heap();
            heap_range(ranks, &mut order, lo as usize, (hi - lo + 1) as usize);
        } else {
            while hi - lo > 15 {
                let middle = lo + ((hi - lo) >> 1);
                if ranks[order[middle as usize]] < ranks[order[lo as usize]] {
                    order.swap(middle as usize, lo as usize);
                }
                if ranks[order[hi as usize]] < ranks[order[middle as usize]] {
                    order.swap(hi as usize, middle as usize);
                }
                if ranks[order[middle as usize]] < ranks[order[lo as usize]] {
                    order.swap(middle as usize, lo as usize);
                }
                // The pivot is an index into the immutable ORIGINAL values.
                let pivot = order[middle as usize];
                let (mut i, mut j) = (lo, hi - 1);
                order.swap(middle as usize, j as usize);
                loop {
                    // C do/while evaluates comparison before crossing guard.
                    i += 1;
                    while ranks[order[i as usize]] < ranks[pivot] && i < j {
                        i += 1;
                    }
                    j -= 1;
                    while ranks[pivot] < ranks[order[j as usize]] && i < j {
                        j -= 1;
                    }
                    if i >= j {
                        break;
                    }
                    order.swap(i as usize, j as usize);
                }
                order.swap(i as usize, (hi - 1) as usize);
                depth -= 1;
                // Strict < is significant: equal spans enter the ELSE branch.
                if i - lo < hi - i {
                    stack.push((i + 1, hi, depth));
                    hi = i - 1;
                } else {
                    stack.push((lo, i - 1, depth));
                    lo = i + 1;
                }
                audit.partition(depth);
            }
            for i in (lo + 1)..=hi {
                let value = order[i as usize];
                let mut j = i;
                while j > lo && ranks[value] < ranks[order[(j - 1) as usize]] {
                    order[j as usize] = order[(j - 1) as usize];
                    j -= 1;
                }
                order[j as usize] = value;
            }
        }
        match stack.pop() {
            Some((next_lo, next_hi, next_depth)) => {
                lo = next_lo;
                hi = next_hi;
                depth = next_depth;
            }
            None => return order,
        }
    }
}

/// Use the same structured-array ordering for ordinary Table.argsort ties.
/// Numeric single-column sorts must never enter this generic comparator path.
pub(crate) fn structured_order(ranks: &[u64]) -> Vec<usize> {
    generic_order(ranks, &mut SortAudit::default())
}

fn group_stop(ranks: &[u64], order: &[usize], start: usize) -> usize {
    let key = ranks[order[start]];
    let mut stop = start + 1;
    while stop < order.len() && ranks[order[stop]] == key {
        stop += 1;
    }
    stop
}

fn validate_bounds(total: usize, left_rows: usize) -> Result<(), &'static str> {
    if left_rows == 0
        || left_rows >= total
        || left_rows > i32::MAX as usize
        || total > isize::MAX as usize / std::mem::size_of::<usize>()
    {
        return Err(
            "native ranked joins require nonempty bounded sides and a valid C-int left split",
        );
    }
    Ok(())
}

/// No output vectors are created until this COMPLETE validation pass succeeds.
fn linear_output_len(
    ranks: &[u64],
    order: &[usize],
    left_rows: usize,
    mode: Mode,
) -> Result<Option<usize>, &'static str> {
    let (mut start, mut output) = (0, 0usize);
    while start < order.len() {
        let stop = group_stop(ranks, order, start);
        let left = order[start..stop]
            .iter()
            .filter(|&&i| i < left_rows)
            .count();
        let right = stop - start - left;
        if left > 1 && right > 1 {
            return Ok(None);
        }
        let (lcount, rcount) = match mode {
            Mode::Inner => (left, right),
            Mode::Outer => (left.max(1), right.max(1)),
            Mode::Left => (left, right.max(1)),
            Mode::Right => (left.max(1), right),
        };
        output = lcount
            .checked_mul(rcount)
            .and_then(|count| output.checked_add(count))
            .ok_or("native ranked join cardinality overflow")?;
        if output > ranks.len() {
            return Err("native ranked join exceeds its linear output bound");
        }
        start = stop;
    }
    Ok(Some(output))
}

fn push(indices: &mut JoinIndices, left: Option<usize>, right: Option<usize>) {
    indices.0.push(left.unwrap_or(0) as isize);
    indices.1.push(left.is_none());
    indices.2.push(right.unwrap_or(0) as isize);
    indices.3.push(right.is_none());
}

fn ranked_join(
    ranks: &[u64],
    left_rows: usize,
    mode: Mode,
) -> Result<Option<JoinIndices>, &'static str> {
    validate_bounds(ranks.len(), left_rows)?;
    let order = generic_order(ranks, &mut SortAudit::default());
    let Some(count) = linear_output_len(ranks, &order, left_rows, mode)? else {
        return Ok(None);
    };
    let mut indices = (
        Vec::with_capacity(count),
        Vec::with_capacity(count),
        Vec::with_capacity(count),
        Vec::with_capacity(count),
    );
    let mut start = 0;
    while start < order.len() {
        let stop = group_stop(ranks, &order, start);
        let group = &order[start..stop];
        let left_count = group.iter().filter(|&&i| i < left_rows).count();
        let right_count = group.len() - left_count;
        if left_count == 0 {
            if matches!(mode, Mode::Outer | Mode::Right) {
                for &i in group {
                    push(&mut indices, None, Some(i - left_rows));
                }
            }
        } else if right_count == 0 {
            if matches!(mode, Mode::Outer | Mode::Left) {
                for &i in group {
                    push(&mut indices, Some(i), None);
                }
            }
        } else if left_count == 1 {
            let left = group.iter().copied().find(|&i| i < left_rows).unwrap();
            // With one left row, source's inner loop follows right scan order.
            for &i in group {
                if i >= left_rows {
                    push(&mut indices, Some(left), Some(i - left_rows));
                }
            }
        } else {
            // Validated above: right_count == 1. Avoid a quadratic rescan of
            // the group for every left row while retaining left-major order.
            debug_assert_eq!(right_count, 1);
            let right = group.iter().copied().find(|&i| i >= left_rows).unwrap() - left_rows;
            for &i in group {
                if i < left_rows {
                    push(&mut indices, Some(i), Some(right));
                }
            }
        }
        start = stop;
    }
    debug_assert_eq!(indices.0.len(), count);
    Ok(Some(indices))
}

#[pyfunction]
pub fn table_join_ranked_linear<'py>(
    py: Python<'py>,
    ranks: PyReadonlyArray1<'py, u64>,
    left_rows: usize,
    join_type: &str,
) -> PyResult<Option<JoinArrays<'py>>> {
    if !ranks.is_c_contiguous()
        || ranks.data().align_offset(std::mem::align_of::<u64>()) != 0
        || ranks.dtype().is_native_byteorder() != Some(true)
    {
        return Err(PyValueError::new_err(
            "native ranked joins require aligned C-contiguous native uint64 ranks",
        ));
    }
    validate_bounds(ranks.len(), left_rows).map_err(PyValueError::new_err)?;
    let mode = Mode::parse(join_type).map_err(PyValueError::new_err)?;
    // Alignment/contiguity are checked BEFORE numpy-rust constructs a slice.
    // No Python-owned rank buffer is accessed while the GIL is released.
    let owned = ranks.as_slice()?.to_vec();
    let result = py
        .detach(move || ranked_join(&owned, left_rows, mode))
        .map_err(PyValueError::new_err)?;
    Ok(result.map(|(left, left_mask, right, right_mask)| {
        (
            left.into_pyarray(py),
            left_mask.into_pyarray(py),
            right.into_pyarray(py),
            right_mask.into_pyarray(py),
        )
    }))
}

#[cfg(test)]
mod tests {
    use super::{
        generic_order, heap_range, linear_output_len, ranked_join, validate_bounds, Mode, SortAudit,
    };

    #[test]
    fn exact_generic_tie_order_small_and_threshold() {
        for (ranks, expected) in [
            (vec![], vec![]),
            (vec![9], vec![0]),
            (vec![1, 1, 0, 0], vec![2, 3, 0, 1]),
            (vec![0; 16], (0..16).collect()),
            (
                vec![0; 17],
                vec![0, 14, 13, 12, 11, 10, 9, 15, 8, 6, 5, 4, 3, 2, 1, 7, 16],
            ),
            (
                vec![0; 32],
                vec![
                    0, 29, 28, 27, 26, 25, 24, 23, 22, 21, 20, 19, 18, 17, 16, 15, 14, 13, 12, 11,
                    10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 30, 31,
                ],
            ),
        ] {
            assert_eq!(generic_order(&ranks, &mut SortAudit::default()), expected);
        }
    }

    #[test]
    fn exact_heap_ties_and_subrange_offsets() {
        let ranks = [0, 0, 0, 0];
        let mut order = vec![0, 1, 2, 3];
        heap_range(&ranks, &mut order, 0, 4);
        assert_eq!(order, vec![1, 2, 3, 0]);
        let ranks = [99, 1, 0, 1, 0, 99];
        let mut order = vec![0, 1, 2, 3, 4, 5];
        heap_range(&ranks, &mut order, 1, 4);
        assert_eq!(order[0], 0);
        assert_eq!(order[5], 5);
        assert_eq!(
            order[1..5].iter().map(|&i| ranks[i]).collect::<Vec<_>>(),
            vec![0, 0, 1, 1]
        );
    }

    fn adversary(n: usize) -> Vec<u64> {
        let mut values = Vec::with_capacity(n);
        for odd in (1..n / 2).step_by(2) {
            values.push((odd / 2) as u64);
            values.push(((odd + n / 2) / 2) as u64);
        }
        values.extend((2..=n).step_by(2).map(|i| (i / 2) as u64));
        values
    }

    fn fingerprint(order: &[usize]) -> u64 {
        order
            .iter()
            .fold(14_695_981_039_346_656_037u64, |hash, &i| {
                (i as u64).to_le_bytes().iter().fold(hash, |hash, &byte| {
                    (hash ^ byte as u64).wrapping_mul(1_099_511_628_211)
                })
            })
    }

    #[test]
    fn natural_depth_fallback_matches_pinned_surrogate_regression() {
        // Compact fingerprints supplement exact small vectors, sortedness and
        // permutation checks. Coordinated Python FFI tests compare full arrays.
        for (n, heap_calls, minimum_depth, expected) in [
            (1024, 3, -1, 0xd64c72b746d68c41),
            (8192, 48, -2, 0xfa13567a898960c5),
        ] {
            let ranks = adversary(n);
            let mut audit = SortAudit::default();
            let order = generic_order(&ranks, &mut audit);
            assert_eq!(audit.heap_calls, heap_calls);
            assert_eq!(audit.minimum_depth, minimum_depth);
            assert_eq!(fingerprint(&order), expected);
            assert!(order.windows(2).all(|w| ranks[w[0]] <= ranks[w[1]]));
            let mut permutation = order;
            permutation.sort_unstable();
            assert_eq!(permutation, (0..n).collect::<Vec<_>>());
        }
    }

    #[test]
    fn sparse_full_width_ranks_retain_comparison_order() {
        let dense = [0, 2, 1, 2, 0, 1, 2, 0, 1, 0, 1, 2, 0, 2, 1, 0, 2];
        let wide: Vec<_> = dense
            .iter()
            .map(|&i| [0, 1 << 63, u64::MAX][i as usize])
            .collect();
        assert_eq!(
            generic_order(&dense, &mut SortAudit::default()),
            generic_order(&wide, &mut SortAudit::default())
        );
    }

    #[test]
    fn one_to_many_and_many_to_one_preserve_unstable_scans() {
        let ranks = vec![0; 32];
        for mode in [Mode::Inner, Mode::Outer, Mode::Left, Mode::Right] {
            let (left, lm, right, rm) = ranked_join(&ranks, 1, mode).unwrap().unwrap();
            assert_eq!(left, vec![0; 31]);
            assert_eq!(
                right,
                (0..=28).rev().chain([29, 30]).collect::<Vec<isize>>()
            );
            assert_eq!(lm, vec![false; 31]);
            assert_eq!(rm, vec![false; 31]);
            let (left, lm, right, rm) = ranked_join(&ranks, 31, mode).unwrap().unwrap();
            assert_eq!(
                left,
                std::iter::once(0)
                    .chain((1..=29).rev())
                    .chain([30])
                    .collect::<Vec<isize>>()
            );
            assert_eq!(right, vec![0; 31]);
            assert_eq!(lm, vec![false; 31]);
            assert_eq!(rm, vec![false; 31]);
        }
    }

    #[test]
    fn unmatched_rows_keep_placeholder_zero_and_exact_masks() {
        let ranks = [0, 0, 2, 1, 3, 3];
        let outer = ranked_join(&ranks, 3, Mode::Outer).unwrap().unwrap();
        assert_eq!(outer.0, vec![0, 1, 0, 2, 0, 0]);
        assert_eq!(outer.1, vec![false, false, true, false, true, true]);
        assert_eq!(outer.2, vec![0, 0, 0, 0, 1, 2]);
        assert_eq!(outer.3, vec![true, true, false, true, false, false]);
        assert_eq!(
            ranked_join(&ranks, 3, Mode::Inner).unwrap().unwrap(),
            (vec![], vec![], vec![], vec![])
        );
        let left = ranked_join(&ranks, 3, Mode::Left).unwrap().unwrap();
        assert_eq!(left.0, vec![0, 1, 2]);
        assert_eq!(left.3, vec![true; 3]);
        let right = ranked_join(&ranks, 3, Mode::Right).unwrap().unwrap();
        assert_eq!(right.1, vec![true; 3]);
        assert_eq!(right.2, vec![0, 1, 2]);
    }

    #[test]
    fn reject_any_many_to_many_group_before_output_phase() {
        for ranks in [vec![0, 0, 0, 0], vec![9, 9, 0, 1, 9, 9]] {
            let left_rows = if ranks.len() == 4 { 2 } else { 3 };
            let order = generic_order(&ranks, &mut SortAudit::default());
            for mode in [Mode::Inner, Mode::Outer, Mode::Left, Mode::Right] {
                assert_eq!(
                    linear_output_len(&ranks, &order, left_rows, mode).unwrap(),
                    None
                );
                assert_eq!(ranked_join(&ranks, left_rows, mode).unwrap(), None);
            }
        }
    }

    #[test]
    fn invalid_bounds_and_modes_are_explicit() {
        for (total, left) in [(0, 0), (1, 0), (1, 1), (2, 2), (2, 3)] {
            assert!(validate_bounds(total, left).is_err());
        }
        assert!(validate_bounds(i32::MAX as usize + 2, i32::MAX as usize + 1).is_err());
        assert!(validate_bounds(usize::MAX, 1).is_err());
        assert!(Mode::parse("cartesian").is_err());
        assert!(Mode::parse("INNER").is_err());
        assert!(validate_bounds(2, 1).is_ok());
    }
}
