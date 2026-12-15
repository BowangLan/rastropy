//! Evaluate quality cuts at decode time. Only magnitudes need to survive.
//! Every physical page is validated even when only a prefix is requested.

use super::{
    aligned, packed_indices, repetition, runs, take, Chunk, Page, Run, Vector, Visits, MAX_VALUES,
};
use numpy::{IntoPyArray, PyReadonlyArray1};
use pyo3::prelude::*;

struct Predicate {
    lookup: Vec<u8>,
    all_pass: bool,
}

impl Predicate {
    fn new(lookup: Vec<u8>) -> Self {
        let all_pass = !lookup.contains(&0);
        Self { lookup, all_pass }
    }
}

fn apply_codes(mut data: &[u8], predicate: &Predicate, mask: &mut [u8]) -> Option<()> {
    let lookup = &predicate.lookup;
    let bits = take(&mut data, 1)?[0] as usize;
    runs(data, bits, mask.len(), |pos, n, run| {
        let dst = &mut mask[pos..pos + n];
        match run {
            Run::Repeat(index) => {
                if *lookup.get(index)? == 0 {
                    dst.fill(0);
                }
            }
            Run::Packed(bytes) if predicate.all_pass => {
                // Timestamps often have an entirely finite dictionary.
                // The mask stays unchanged. The largest index witnesses
                // whether any code is out of range, excluding tail padding.
                if lookup.len() < 1 << bits {
                    let mut largest = 0;
                    packed_indices(bytes, bits, n, |_, code| {
                        largest = largest.max(code);
                        Some(())
                    })?;
                    if largest >= lookup.len() {
                        return None;
                    }
                }
            }
            Run::Packed(bytes) => {
                packed_indices(bytes, bits, n, |i, code| {
                    dst[i] &= *lookup.get(code)?;
                    Some(())
                })?;
            }
        }
        Some(())
    })
}

fn filter<const W: usize>(
    chunk: Chunk<'_>,
    reps: &[u8],
    scratch: &mut Vec<u8>,
    mask: &mut [u8],
    accept: impl Fn([u8; W]) -> bool,
) -> Option<()> {
    let mut lookup = None;
    chunk.visit::<W>(mask.len(), Some(reps), scratch, |range, page| {
        let dst = &mut mask[range];
        match page {
            Page::Plain(data) => {
                for (entry, flag) in data.chunks_exact(W).zip(dst) {
                    *flag &= accept(entry.try_into().unwrap()) as u8;
                }
                Some(())
            }
            Page::Codes(data, dict) => {
                // A chunk can have only one dictionary. Classify it once,
                // but check every code even when all entries pass the cut.
                let valid = lookup.get_or_insert_with(|| {
                    Predicate::new(
                        dict.chunks_exact(W)
                            .map(|x| accept(x.try_into().unwrap()) as u8)
                            .collect(),
                    )
                });
                apply_codes(data, valid, dst)
            }
        }
    })
}

#[derive(Default)]
struct Selected {
    rows: Vec<i64>,
    counts: Vec<i64>,
    values: Vec<f32>,
    missing: Vec<u8>,
    good: usize,
}

// A record may straddle several data pages. At each page end, row
// identifies the next unfinished record. The provisional tail holds
// either good magnitudes or all slots and their mask. Only the number
// of good measurements determines whether the record can be committed.
fn gather<const MASKED: bool>(
    chunk: Chunk<'_>,
    reps: &[u8],
    scratch: &mut Vec<u8>,
    mask: &mut [u8],
    lengths: &[i64],
    minimum: usize,
) -> Option<Selected> {
    let mut out = Selected::default();
    let mut row = 0;
    let mut record_start = 0;
    let mut committed = 0;
    let mut visible = 0;
    let mut decoded = Vec::new();
    let mut limit = 0;
    let mut candidates = 0;
    for &length in lengths {
        limit += length as usize;
        if length as usize >= minimum {
            candidates += length as usize;
        }
    }
    // Avoid resizing a partially filled magnitude vector at page boundaries.
    // Keep the reservation bounded for very sparse quality masks.
    out.values.reserve_exact(candidates.min(2_000_000));
    if MASKED {
        out.missing.reserve_exact(candidates.min(2_000_000));
    }
    chunk.visit::<4>(mask.len(), Some(reps), scratch, |range, page| {
        let data = match page {
            Page::Plain(bytes) => bytes,
            Page::Codes(..) => {
                let size = range.len() * 4;
                if decoded.len() < size {
                    decoded.resize(size, 0);
                }
                page.write::<4>(&mut decoded[..size])?;
                &decoded[..size]
            }
        };
        let end = range.end.min(limit);
        if range.start >= end {
            return Some(());
        }
        let valid = &mut mask[range.start..end];
        for (flag, val) in valid.iter_mut().zip(data.chunks_exact(4)) {
            *flag &=
                ((u32::from_le_bytes(val.try_into().unwrap()) & 0x7fff_ffff) < 0x7f80_0000) as u8;
        }
        // Count every good visit even when a short record cannot qualify.
        out.good += valid.iter().map(|&x| x as usize).sum::<usize>();
        while record_start < end {
            let length = lengths[row] as usize;
            let record_end = record_start + length;
            if length >= minimum {
                let lo = record_start.saturating_sub(range.start);
                let hi = record_end.min(end) - range.start;
                let vals = data[4 * lo..4 * hi].chunks_exact(4);
                if MASKED {
                    // Decode hidden payloads bit for bit, including signaling
                    // NaNs. Validity is always 0 or 1, in Astropy True hides.
                    let flags = &valid[lo..hi];
                    visible += flags.iter().map(|&x| x as usize).sum::<usize>();
                    out.missing.extend(flags.iter().map(|&x| x ^ 1));
                    out.values
                        .extend(vals.map(|bytes| f32::from_le_bytes(bytes.try_into().unwrap())));
                } else {
                    for (&flag, bytes) in valid[lo..hi].iter().zip(vals) {
                        if flag != 0 {
                            out.values
                                .push(f32::from_le_bytes(bytes.try_into().unwrap()));
                        }
                    }
                }
            }
            if record_end > end {
                break;
            }
            let count = out.values.len() - committed;
            let accepted = if MASKED { visible } else { count };
            if accepted >= minimum {
                out.rows.push(row as i64);
                out.counts.push(count as i64);
                committed = out.values.len();
            } else {
                out.values.truncate(committed);
                if MASKED {
                    out.missing.truncate(committed);
                }
            }
            visible = 0;
            row += 1;
            record_start = record_end;
        }
        Some(())
    })?;
    (row == lengths.len() && record_start == limit).then_some(out)
}

fn select<const MASKED: bool>(
    lengths: &[i64],
    prefix: usize,
    minimum: usize,
    fields: [Chunk<'_>; 4],
) -> Option<Selected> {
    if lengths.is_empty() || lengths.len() > MAX_VALUES || prefix > lengths.len() || minimum == 0 {
        return None;
    }
    let n = lengths.iter().try_fold(0usize, |pos, &len| {
        (len > 0 && len <= (MAX_VALUES - pos) as i64).then(|| pos + len as usize)
    })?;
    for field in fields {
        field.check(n, true)?;
    }
    let [times, values, errors, flags] = fields;
    let reps = repetition(lengths, n)?;
    let mut mask = vec![1u8; n];
    let mut scratch = Vec::new();
    filter::<8>(times, &reps, &mut scratch, &mut mask, |bytes| {
        (u64::from_le_bytes(bytes) & 0x7fff_ffff_ffff_ffff) < 0x7ff0_0000_0000_0000
    })?;
    filter::<4>(errors, &reps, &mut scratch, &mut mask, |bytes| {
        (1..0x7f80_0000).contains(&u32::from_le_bytes(bytes))
    })?;
    filter::<4>(flags, &reps, &mut scratch, &mut mask, |bytes| {
        u32::from_le_bytes(bytes) == 0
    })?;
    gather::<MASKED>(
        values,
        &reps,
        &mut scratch,
        &mut mask,
        &lengths[..prefix],
        minimum,
    )
}

type Input<'py> = (PyReadonlyArray1<'py, u8>, bool, u8, usize);

fn decode<const MASKED: bool>(
    lengths: PyReadonlyArray1<'_, i64>,
    prefix: usize,
    minimum: usize,
    columns: [Input<'_>; 4],
) -> PyResult<Option<Selected>> {
    fn field<'a>(input: &'a Input<'_>) -> PyResult<Chunk<'a>> {
        Ok(Chunk {
            data: aligned(&input.0)?,
            snappy: input.1,
            max_def: input.2,
            uncompressed: input.3,
        })
    }
    let [t, v, e, f] = &columns;
    let fields = [field(t)?, field(v)?, field(e)?, field(f)?];
    Ok(select::<MASKED>(
        aligned(&lengths)?,
        prefix,
        minimum,
        fields,
    ))
}

#[pyfunction]
pub fn parquet_visits<'py>(
    py: Python<'py>,
    lengths: PyReadonlyArray1<'py, i64>,
    prefix: usize,
    minimum: usize,
    columns: [Input<'py>; 4],
) -> PyResult<Option<Visits<'py>>> {
    Ok(
        decode::<false>(lengths, prefix, minimum, columns)?.map(|out| {
            (
                out.rows.into_pyarray(py),
                out.counts.into_pyarray(py),
                out.values.into_pyarray(py),
                out.good,
            )
        }),
    )
}

type MaskedVisits<'py> = (
    Vector<'py, i64>,
    Vector<'py, i64>,
    Vector<'py, f32>,
    Vector<'py, u8>,
    usize,
);

#[pyfunction]
pub fn parquet_masked_visits<'py>(
    py: Python<'py>,
    lengths: PyReadonlyArray1<'py, i64>,
    prefix: usize,
    minimum: usize,
    columns: [Input<'py>; 4],
) -> PyResult<Option<MaskedVisits<'py>>> {
    Ok(
        decode::<true>(lengths, prefix, minimum, columns)?.map(|out| {
            (
                out.rows.into_pyarray(py),
                out.counts.into_pyarray(py),
                out.values.into_pyarray(py),
                out.missing.into_pyarray(py),
                out.good,
            )
        }),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn all_code_widths_and_final_padding() {
        for width in 0usize..=24 {
            let mut seed = 0xc40b37d7u32;
            for _ in 0..97 {
                let bytes: Vec<_> = (0..width * 5)
                    .map(|_| {
                        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
                        (seed >> 24) as u8
                    })
                    .collect();
                for n in 33..=40 {
                    let mut consumed = 0;
                    packed_indices(&bytes, width, n, |i, x| {
                        let mut expected = 0;
                        for k in 0..width {
                            let bit = i * width + k;
                            expected |= ((bytes[bit / 8] as usize >> (bit % 8)) & 1) << k;
                        }
                        assert_eq!(i, consumed);
                        assert_eq!(x, expected);
                        consumed += 1;
                        Some(())
                    })
                    .unwrap();
                    assert_eq!(consumed, n);
                }
            }
        }
    }

    #[test]
    fn invalid_dictionary_codes_are_checked_even_for_rejected_samples() {
        // 2-bit packed codes 0, 1, 2, 3 followed by padding.
        let data = [2, 3, 0b1110_0100, 0xff];
        for initial in [0, 1] {
            let mut mask = [initial; 4];
            apply_codes(&data, &Predicate::new(vec![1, 0, 1]), &mut mask[..3]).unwrap();
            assert_eq!(mask, [initial, 0, initial, initial]);
            assert!(apply_codes(&data, &Predicate::new(vec![1, 1, 1]), &mut mask).is_none());
            assert!(apply_codes(&[2, 8, 3], &Predicate::new(vec![1, 0, 1]), &mut mask).is_none());
            assert!(apply_codes(&[2, 3, 0], &Predicate::new(vec![1, 0, 1]), &mut mask).is_none());
            assert!(
                apply_codes(&[25, 8, 0, 0, 0, 0], &Predicate::new(vec![1]), &mut mask).is_none()
            );
        }
    }
}
