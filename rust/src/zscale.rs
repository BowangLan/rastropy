//! Select exactly the byte patterns Astropy would sample from a compacted image.
//! Sorting, fitting, clipping and the final endpoints stay in ZScaleInterval.

use numpy::PyReadonlyArray1;
use pyo3::prelude::*;
use pyo3::types::PyBytes;

const BLOCK: usize = 256;
const MAX_SAMPLES: usize = 1 << 16;
const MAX_PIXELS: usize = 1 << 30;

fn regular(raw: &[u8], width: usize, samples: usize) -> Vec<u8> {
    let n = raw.len() / width;
    let stride = (n / samples).max(1);
    let mut result = Vec::with_capacity(n.min(samples) * width);
    for word in raw.chunks_exact(width).step_by(stride).take(samples) {
        result.extend_from_slice(word);
    }
    result
}

// Count valid pixels per block. This takes two bytes per 256 pixels and
// permits skipping whole blocks while looking up ranks, even with gaps.
fn filtered<const W: usize>(
    raw: &[u8],
    mask: Option<&[u8]>,
    samples: usize,
    finite: impl Fn(&[u8]) -> bool,
) -> Vec<u8> {
    let n = raw.len() / W;
    let blocks = raw.chunks(BLOCK * W);
    let mut valid = Vec::with_capacity(blocks.len());
    let mut total = 0;
    for (b, block) in blocks.clone().enumerate() {
        let words = block.chunks_exact(W);
        let count = if let Some(flags) = mask {
            words
                .zip(&flags[b * BLOCK..])
                .map(|(x, flag)| (finite(x) & (*flag == 0)) as u16)
                .sum::<u16>()
        } else {
            words.map(|x| finite(x) as u16).sum::<u16>()
        };
        valid.push(count);
        total += usize::from(count);
    }
    if total == n {
        return regular(raw, W, samples);
    }

    let count = total.min(samples);
    let stride = (total / samples).max(1);
    let mut out = Vec::with_capacity(count * W);
    let mut before = 0;
    let mut rank = 0;
    for (b, (block, size)) in blocks.zip(valid).enumerate() {
        if rank >= count * stride {
            break;
        }
        let end = before + usize::from(size);
        if rank >= end {
            before = end;
            continue;
        }
        if usize::from(size) * W == block.len() {
            while rank < end && rank < count * stride {
                let i = (rank - before) * W;
                out.extend_from_slice(&block[i..i + W]);
                rank += stride;
            }
        } else {
            for (i, word) in block.chunks_exact(W).enumerate() {
                if mask.is_some_and(|flags| flags[b * BLOCK + i] != 0) || !finite(word) {
                    continue;
                }
                if before == rank {
                    out.extend_from_slice(word);
                    rank += stride;
                    if rank >= end || rank >= count * stride {
                        break;
                    }
                }
                before += 1;
            }
        }
        before = end;
    }
    debug_assert_eq!(out.len(), count * W);
    out
}

fn sample(
    raw: &[u8],
    code: &str,
    little: bool,
    samples: usize,
    mask: Option<&[u8]>,
) -> Option<Vec<u8>> {
    let width = match code {
        "u1" | "i1" => 1,
        "u2" | "i2" => 2,
        "u4" | "i4" | "f4" => 4,
        "u8" | "i8" | "f8" => 8,
        _ => return None,
    };
    let n = raw.len() / width;
    if !(1..=MAX_SAMPLES).contains(&samples)
        || !(1..=MAX_PIXELS).contains(&n)
        || raw.len() % width != 0
        || mask.is_some_and(|a| a.len() != n)
    {
        return None;
    }
    // Integer exponent tests leave signaling NaNs and signed zeros untouched.
    let result = match code {
        "f4" => {
            let exp = if little {
                0x7f80_0000u32.to_le()
            } else {
                0x7f80_0000u32.to_be()
            };
            filtered::<4>(raw, mask, samples, |x| {
                u32::from_ne_bytes(x.try_into().expect("exact word")) & exp != exp
            })
        }
        "f8" => {
            let exp = if little {
                0x7ff0_0000_0000_0000u64.to_le()
            } else {
                0x7ff0_0000_0000_0000u64.to_be()
            };
            filtered::<8>(raw, mask, samples, |x| {
                u64::from_ne_bytes(x.try_into().expect("exact word")) & exp != exp
            })
        }
        _ if mask.is_none() => regular(raw, width, samples),
        _ => match width {
            1 => filtered::<1>(raw, mask, samples, |_| true),
            2 => filtered::<2>(raw, mask, samples, |_| true),
            4 => filtered::<4>(raw, mask, samples, |_| true),
            8 => filtered::<8>(raw, mask, samples, |_| true),
            _ => unreachable!(),
        },
    };
    Some(result)
}

#[pyfunction]
#[pyo3(signature = (values, code, little, samples, mask=None))]
pub fn zscale_sample(
    py: Python<'_>,
    values: PyReadonlyArray1<'_, u8>,
    code: &str,
    little: bool,
    samples: usize,
    mask: Option<PyReadonlyArray1<'_, u8>>,
) -> Option<Py<PyBytes>> {
    let flags = match &mask {
        Some(v) => Some(v.as_slice().ok()?),
        None => None,
    };
    let result = sample(values.as_slice().ok()?, code, little, samples, flags)?;
    Some(PyBytes::new(py, &result).unbind())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn reference(values: &[u8], width: usize, valid: &[bool], samples: usize) -> Vec<u8> {
        let remaining: Vec<_> = values
            .chunks_exact(width)
            .zip(valid)
            .filter_map(|(x, b)| b.then_some(x))
            .collect();
        let stride = (remaining.len() / samples).max(1);
        remaining
            .into_iter()
            .step_by(stride)
            .take(samples)
            .flatten()
            .copied()
            .collect()
    }

    #[test]
    fn every_small_mask_and_stride() {
        for n in 1..=10 {
            let x: Vec<u8> = (0..n as u8).collect();
            for bits in 0..1 << n {
                let mask: Vec<_> = (0..n).map(|i| ((bits >> i) & 1) as u8).collect();
                let valid: Vec<_> = mask.iter().map(|&m| m == 0).collect();
                for m in 1..=n + 1 {
                    let y = sample(&x, "i1", true, m, Some(&mask)).unwrap();
                    assert_eq!(y, reference(&x, 1, &valid, m));
                }
            }
        }
    }

    #[test]
    fn filtered_bytes_across_whole_and_partial_blocks() {
        for n in [1, 255, 256, 257, 511, 512, 513, 1293, 10001] {
            let mask: Vec<u8> = (0..n)
                .map(|i| match i / BLOCK % 4 {
                    0 => 0,
                    1 => 3,
                    _ => {
                        if i % 5 <= 1 {
                            0x80
                        } else {
                            0
                        }
                    }
                })
                .collect();
            for (code, w) in [("f4", 4), ("f8", 8)] {
                for little in [false, true] {
                    let mut raw = Vec::new();
                    let mut valid = Vec::new();
                    for (i, flag) in mask.iter().enumerate() {
                        let v = match i % 13 {
                            0 if i / BLOCK % 3 != 0 => f64::INFINITY,
                            1 if i / BLOCK % 3 != 0 => f64::NAN,
                            2 => -0.0,
                            _ => (i as f64) - 0.5,
                        };
                        valid.push(v.is_finite() && *flag == 0);
                        let mut word = if w == 4 {
                            (v as f32).to_le_bytes().to_vec()
                        } else {
                            v.to_le_bytes().to_vec()
                        };
                        if !little {
                            word.reverse();
                        }
                        raw.extend(word);
                    }
                    for m in [1, 2, 3, 17, 255, 256, 999, 1000, MAX_SAMPLES] {
                        let selected = sample(&raw, code, little, m, Some(&mask)).unwrap();
                        assert_eq!(selected, reference(&raw, w, &valid, m));
                    }
                }
            }
        }
    }

    #[test]
    fn integer_order_and_exact_sampling_cap() {
        for (width, code) in [(1, "i1"), (2, "u2"), (4, "i4"), (8, "u8")] {
            for n in [999, 1000, 1001, 1999, 2000, 2001, 131071] {
                let raw: Vec<_> = (0..width * n).map(|i| (37 * i) as u8).collect();
                let valid = vec![true; n];
                let expected = reference(&raw, width, &valid, 1000);
                assert_eq!(sample(&raw, code, true, 1000, None).unwrap(), expected);
                assert_eq!(
                    sample(&raw, code, false, 1000, Some(&vec![0; n])).unwrap(),
                    expected
                );
            }
        }
    }

    #[test]
    fn reject_incomplete_and_unbounded_inputs() {
        let x = [0; 32];
        assert!(sample(&x, "f2", true, 1000, None).is_none());
        assert!(sample(&x, "f4", true, 0, None).is_none());
        assert!(sample(&x, "f4", true, MAX_SAMPLES + 1, None).is_none());
        assert!(sample(&[], "u1", true, 3, None).is_none());
        assert!(sample(&x[..31], "f8", true, 3, None).is_none());
        assert!(sample(&x, "u2", true, 1, Some(&x)).is_none());
    }
}
