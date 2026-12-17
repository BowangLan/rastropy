//! Order statistics for Astropy display intervals. Keep the GIL, borrow
//! contiguous bytes read-only, and never partition the user's image.
use numpy::PyReadonlyArray1;
use pyo3::prelude::*;

const BINS: usize = 1 << 16;
const MAX_PIXELS: usize = 1 << 28;
type Brackets = (usize, [f64; 4]);

// A zero-based rank belongs to the first bucket whose cumulative count
// strictly exceeds it. Return the residual rank within that bucket.
fn locate(counts: &[u32], mut rank: u32) -> Option<(u64, u32)> {
    for (i, &count) in counts.iter().enumerate() {
        if rank < count {
            return Some((i as u64, rank));
        }
        rank -= count;
    }
    None
}

fn ranks(n: usize, q: [f64; 2]) -> [u32; 4] {
    let last = (n - 1) as u32;
    let [a, b] = q.map(|p| (p * last as f64) as u32);
    [a, (a + 1).min(last), b, (b + 1).min(last)]
}

fn integer<const SIZE: usize>(
    values: impl Iterator<Item = usize>,
    n: usize,
    q: [f64; 2],
    bias: i32,
) -> Option<Brackets> {
    let mut counts = vec![0u32; SIZE];
    for k in values {
        counts[k] += 1;
    }
    let mut out = [0.0; 4];
    for (i, rank) in ranks(n, q).into_iter().enumerate() {
        out[i] = (locate(&counts, rank)?.0 as i32 - bias) as f64;
    }
    Some((n, out))
}

// Map IEEE values to unsigned keys in numerical order. Reserve high
// words 0 and 1 for nonfinite values and negative zeros, respectively.
// Even the most negative finite f64 has high word 0x0010.
fn ordered(bits: u64, exponent: u64) -> u64 {
    const SIGN: u64 = 1 << 63;
    if (bits & exponent) == exponent {
        0
    } else if bits == SIGN {
        1 << 48
    } else if bits & SIGN != 0 {
        !bits
    } else {
        bits ^ SIGN
    }
}

fn invert(key: u64) -> u64 {
    if key >> 63 == 0 {
        !key
    } else {
        key ^ (1 << 63)
    }
}

fn floating<const WORDS: usize>(
    keys: impl Iterator<Item = u64> + Clone,
    n: usize,
    q: [f64; 2],
    decode: impl Fn(u64) -> f64,
) -> Option<Brackets> {
    let mut counts = vec![0u32; BINS];
    for k in keys.clone() {
        counts[(k >> 48) as usize] += 1;
    }
    let valid = n - counts[0] as usize;
    if valid == 0 || counts[1] != 0 {
        return None;
    }
    counts[0] = 0;
    let mut queries = [(0u64, 0u32); 4];
    for (i, rank) in ranks(valid, q).into_iter().enumerate() {
        queries[i] = locate(&counts, rank)?;
    }

    // Typical display cuts are in sparse tails. Keep at most 2 MiB of
    // complete keys and finish all four quantile neighbors there. Offsets
    // are in prefix order, independent of the order of the two percentiles.
    if WORDS == 4 {
        let mut heads = queries.map(|(head, _)| head as usize);
        heads.sort_unstable();
        let mut total = 0;
        let mut offsets = [0usize; 4];
        for (i, &head) in heads.iter().enumerate() {
            if i == 0 || heads[i - 1] != head {
                for (at, &(prefix, _)) in queries.iter().enumerate() {
                    if prefix as usize == head {
                        offsets[at] = total;
                    }
                }
                total += counts[head] as usize;
            }
        }
        if total <= 1 << 18 {
            counts.fill(0);
            for head in heads {
                counts[head] = 1;
            }
            let mut tail = Vec::with_capacity(total);
            for k in keys {
                if counts[(k >> 48) as usize] != 0 {
                    if tail.len() == total {
                        return None;
                    }
                    tail.push(k);
                }
            }
            if tail.len() != total {
                return None;
            }
            let mut out = [0.0; 4];
            for (i, &(_, rank)) in queries.iter().enumerate() {
                out[i] = decode(*tail.select_nth_unstable(offsets[i] + rank as usize).1);
            }
            return Some((valid, out));
        }
    }

    // Refine all ranks sharing a prefix in one scan. Bounded scratch
    // even for a constant sky or a highly quantized detector.
    for level in 1..WORDS {
        let shift = 64 - 16 * level;
        let previous = queries;
        for i in 0..4 {
            let prefix = previous[i].0;
            if previous[..i].iter().any(|x| x.0 == prefix) {
                continue;
            }
            counts.fill(0);
            for k in keys.clone() {
                if k >> shift == prefix {
                    counts[((k >> (shift - 16)) & 0xffff) as usize] += 1;
                }
            }
            for j in i..4 {
                if previous[j].0 == prefix {
                    let (bin, rank) = locate(&counts, previous[j].1)?;
                    queries[j] = ((prefix << 16) | bin, rank);
                }
            }
        }
    }
    Some((valid, queries.map(|(key, _)| decode(key))))
}

fn compute(raw: &[u8], kind: &str, little: bool, q: [f64; 2]) -> Option<Brackets> {
    let width = match kind {
        "u1" => 1,
        "u2" | "i2" => 2,
        "f4" => 4,
        "f8" => 8,
        _ => return None,
    };
    let n = raw.len() / width;
    if raw.len() % width != 0
        || !(1..=MAX_PIXELS).contains(&n)
        || !q.iter().all(|p| (0.0..=1.0).contains(p))
    {
        return None;
    }
    macro_rules! words {
        ($t:ty) => {
            raw.chunks_exact(std::mem::size_of::<$t>()).map(|chunk| {
                let bytes = chunk.try_into().expect("exact word");
                if little {
                    <$t>::from_le_bytes(bytes)
                } else {
                    <$t>::from_be_bytes(bytes)
                }
            })
        };
    }
    match kind {
        "u1" => integer::<256>(raw.iter().map(|&v| v as usize), n, q, 0),
        "u2" => integer::<BINS>(words!(u16).map(usize::from), n, q, 0),
        "i2" => integer::<BINS>(words!(u16).map(|v| usize::from(v ^ 0x8000)), n, q, 32768),
        "f4" => floating::<2>(
            words!(u32).map(|v| ordered((v as u64) << 32, 0x7f80_0000_0000_0000)),
            n,
            q,
            |key| f32::from_bits((invert(key << 32) >> 32) as u32) as f64,
        ),
        "f8" => floating::<4>(
            words!(u64).map(|v| ordered(v, 0x7ff0_0000_0000_0000)),
            n,
            q,
            |key| f64::from_bits(invert(key)),
        ),
        _ => None,
    }
}

#[pyfunction]
pub fn image_limit_ranks(
    pixels: PyReadonlyArray1<'_, u8>,
    kind: &str,
    little: bool,
    q: [f64; 2],
) -> PyResult<Option<Brackets>> {
    Ok(compute(pixels.as_slice()?, kind, little, q))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn radix_crosses_boundaries() {
        let mut v = [-1e8f64, -3., -2., -1., 0., 1., 2., 3., 5., f64::MAX];
        for _ in 0..10 {
            v.rotate_right(1);
            let bytes: Vec<_> = v.iter().flat_map(|f| f.to_be_bytes()).collect();
            assert_eq!(
                compute(&bytes, "f8", false, [0., 1.]),
                Some((10, [-1e8, -3., f64::MAX, f64::MAX]))
            );
            assert_eq!(
                compute(&bytes, "f8", false, [0.5, 0.5]),
                Some((10, [0., 1., 0., 1.]))
            );
        }
    }
    #[test]
    fn exclude_invalid_and_guard_sentinels() {
        let data = [f32::NEG_INFINITY, 1., f32::NAN, -1., f32::INFINITY];
        let mut bytes: Vec<_> = data.iter().flat_map(|f| f.to_le_bytes()).collect();
        assert_eq!(
            compute(&bytes, "f4", true, [1., 0.]),
            Some((2, [1., 1., -1., 1.]))
        );
        bytes.extend((-0.0f32).to_le_bytes());
        assert_eq!(compute(&bytes, "f4", true, [0., 1.]), None);
        assert_eq!(compute(&[0], "i2", true, [0., 1.]), None);
        assert_eq!(compute(&[0], "u1", true, [0., f64::NAN]), None);
    }
}
