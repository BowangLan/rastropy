//! Numeric Parquet V1 column chunks. The Arrow footer supplies both the
//! physical layout and exact byte range. Accept a chunk only after checking
//! every level, including list boundaries across pages. No file I/O here.
use numpy::{IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use parquet_format_safe::{
    thrift::protocol::TCompactInputProtocol, Encoding, PageHeader, PageType,
};
use pyo3::{exceptions::PyValueError, prelude::*};

const MAX_VALUES: usize = 16_000_000;
const MAX_BYTES: usize = 256 << 20;
const MAX_PAGE: usize = 32 << 20;
pub mod visits;

fn take<'a>(buf: &mut &'a [u8], n: usize) -> Option<&'a [u8]> {
    let (front, rest) = (buf.get(..n)?, buf.get(n..)?);
    *buf = rest;
    Some(front)
}

fn levels<'a>(buf: &mut &'a [u8]) -> Option<&'a [u8]> {
    let size = u32::from_le_bytes(take(buf, 4)?.try_into().ok()?);
    take(buf, size as usize)
}

// Hybrid RLE/bit-packing. A packed run can pad its final group of
// eight values. An RLE count is exact. Never use a count for allocation.
enum Run<'a> {
    Repeat(usize),
    Packed(&'a [u8]),
}

fn runs(
    mut buf: &[u8],
    bits: usize,
    count: usize,
    mut consume: impl FnMut(usize, usize, Run<'_>) -> Option<()>,
) -> Option<()> {
    if bits > 24 || count > MAX_VALUES {
        return None;
    }
    let mut pos = 0;
    while pos < count {
        let mut header = 0_u32;
        for shift in [0, 7, 14, 21, 28] {
            let digit = take(&mut buf, 1)?[0];
            if shift == 28 && digit > 15 {
                return None;
            }
            header |= ((digit & 127) as u32) << shift;
            if digit < 128 {
                break;
            }
        }
        let size = (header >> 1) as usize;
        if size == 0 || size > count {
            return None;
        }
        let n = if header & 1 == 0 {
            if size > count - pos {
                return None;
            }
            let mut value = [0; 4];
            let width = bits.div_ceil(8);
            value[..width].copy_from_slice(take(&mut buf, width)?);
            let value = u32::from_le_bytes(value) as usize;
            if value >= 1 << bits {
                return None;
            }
            consume(pos, size, Run::Repeat(value))?;
            size
        } else {
            let total = size * 8;
            if total > count - pos + 7 {
                return None;
            }
            let n = total.min(count - pos);
            consume(pos, n, Run::Packed(take(&mut buf, size * bits)?))?;
            n
        };
        pos += n;
    }
    buf.is_empty().then_some(())
}

#[inline]
fn unpack(buf: &[u8], bits: usize, i: usize) -> usize {
    let lo = (i * bits) / 8;
    let shift = i * bits % 8;
    let mut word = [0; 4];
    if let Some(full) = buf.get(lo..lo + 4) {
        word.copy_from_slice(full);
    } else {
        let rest = &buf[lo..];
        word[..rest.len()].copy_from_slice(rest);
    }
    ((u32::from_le_bytes(word) >> shift) & ((1 << bits) - 1)) as usize
}

// A packed group of eight B-bit codes occupies exactly B bytes. Specializing
// on this size makes every shift and byte offset constant and removes the
// partial-word branches at the end of each group. No lookahead or padding
// beyond the group is needed.
#[inline]
fn eight<const B: usize>(data: &[u8]) -> [u32; 8] {
    let bytes: &[u8; B] = data.try_into().unwrap();
    std::array::from_fn(|i| unpack(bytes, B, i) as u32)
}

fn packed_group(data: &[u8]) -> [u32; 8] {
    macro_rules! widths {
        ($($b:literal),*) => {
            match data.len() {
                $($b => eight::<$b>(data),)*
                _ => unreachable!("runs checks bit widths"),
            }
        };
    }
    widths!(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24)
}

#[inline]
fn packed_indices(
    src: &[u8],
    bits: usize,
    n: usize,
    mut emit: impl FnMut(usize, usize) -> Option<()>,
) -> Option<()> {
    if bits == 0 {
        for i in 0..n {
            emit(i, 0)?;
        }
        return Some(());
    }
    let full = n / 8;
    for group in 0..full {
        let base = 8 * group;
        let codes = packed_group(&src[group * bits..(group + 1) * bits]);
        for (i, code) in codes.into_iter().enumerate() {
            emit(base + i, code as usize)?;
        }
    }
    // The last group can have up to seven non-data padding codes.
    for i in full * 8..n {
        emit(i, unpack(src, bits, i))?;
    }
    Some(())
}

fn check_definition(buf: &[u8], level: u8, n: usize) -> Option<()> {
    let bits = (8 - level.leading_zeros()) as usize;
    runs(buf, bits, n, |_, len, run| {
        let ok = match run {
            Run::Repeat(v) => v == level as usize,
            Run::Packed(data) => (0..len).all(|i| unpack(data, bits, i) == level as usize),
        };
        ok.then_some(())
    })
}

// A nonempty list of k values has one 0 followed by k-1 ones.
// Columns in a light curve must have identical offsets, not just totals.
fn repetition(lengths: &[i64], count: usize) -> Option<Vec<u8>> {
    // One bit per visit plus padding to read a word at any byte.
    let mut out = vec![0xff; count.div_ceil(8) + 8];
    let mut pos = 0;
    for &len in lengths {
        if len <= 0 || len > (count - pos) as i64 {
            return None;
        }
        out[pos / 8] &= !(1 << (pos % 8));
        pos += len as usize;
    }
    (pos == count).then_some(out)
}

fn check_repetition(buf: &[u8], expected: &[u8], base: usize, rows: usize) -> Option<()> {
    runs(buf, 1, rows, |offset, n, run| {
        // Compare at most 56 bits at once. The shift can be up to 7,
        // including when a data page begins inside a list.
        let start = base + offset;
        let mut pos = 0;
        while pos < n {
            let lo = (start + pos) / 8;
            let want =
                u64::from_le_bytes(expected.get(lo..lo + 8)?.try_into().ok()?) >> (start % 8);
            let actual = match run {
                Run::Repeat(0) => 0,
                Run::Repeat(_) => u64::MAX,
                Run::Packed(data) => {
                    let data = &data[pos / 8..];
                    if let Some(word) = data.get(..8) {
                        u64::from_le_bytes(word.try_into().ok()?)
                    } else {
                        let mut word = [0; 8];
                        word[..data.len()].copy_from_slice(data);
                        u64::from_le_bytes(word)
                    }
                }
            };
            let len = (n - pos).min(56);
            if ((actual ^ want) & ((1 << len) - 1)) != 0 {
                return None;
            }
            pos += len;
        }
        Some(())
    })
}

fn dictionary<const W: usize>(mut data: &[u8], dict: &[u8], out: &mut [u8]) -> Option<()> {
    let bits = take(&mut data, 1)?[0] as usize;
    let entries = dict.len() / W;
    runs(data, bits, out.len() / W, |pos, n, run| {
        let dst = &mut out[pos * W..(pos + n) * W];
        match run {
            Run::Repeat(v) => {
                if v >= entries {
                    return None;
                }
                let val = &dict[v * W..(v + 1) * W];
                for row in dst.chunks_exact_mut(W) {
                    row.copy_from_slice(val);
                }
            }
            Run::Packed(src) => {
                packed_indices(src, bits, n, |i, v| {
                    let row = dict.get(v * W..(v + 1) * W)?;
                    dst[i * W..(i + 1) * W].copy_from_slice(row);
                    Some(())
                })?;
            }
        }
        Some(())
    })
}

#[derive(Clone, Copy)]
struct Chunk<'a> {
    data: &'a [u8],
    snappy: bool,
    max_def: u8,
    uncompressed: usize,
}

enum Page<'a> {
    Plain(&'a [u8]),
    Codes(&'a [u8], &'a [u8]),
}

impl Page<'_> {
    fn write<const W: usize>(self, out: &mut [u8]) -> Option<()> {
        match self {
            Page::Plain(data) => {
                out.copy_from_slice(data);
                Some(())
            }
            Page::Codes(data, dict) => dictionary::<W>(data, dict, out),
        }
    }
}

impl Chunk<'_> {
    fn check(&self, count: usize, repeated: bool) -> Option<()> {
        (count > 0
            && count <= MAX_VALUES
            && !self.data.is_empty()
            && self.data.len() <= MAX_BYTES
            && self.uncompressed <= MAX_BYTES
            && self.max_def <= 4
            && (!repeated || self.max_def != 0))
            .then_some(())
    }

    fn decode<const W: usize>(&self, count: usize, lengths: Option<&[i64]>) -> Option<Vec<u8>> {
        self.check(count, lengths.is_some())?;
        let reps = match lengths {
            Some(x) => Some(repetition(x, count)?),
            None => None,
        };
        let mut output = vec![0; count * W];
        self.visit::<W>(count, reps.as_deref(), &mut Vec::new(), |range, page| {
            page.write::<W>(&mut output[range.start * W..range.end * W])
        })?;
        Some(output)
    }

    // Shared by ordinary column decoding and the streaming visit filter.
    // The caller checks the size limits before allocating any output.
    fn visit<const W: usize>(
        &self,
        count: usize,
        reps: Option<&[u8]>,
        scratch: &mut Vec<u8>,
        mut emit: impl FnMut(std::ops::Range<usize>, Page<'_>) -> Option<()>,
    ) -> Option<()> {
        let Self {
            data: mut chunk,
            snappy,
            max_def,
            uncompressed,
        } = *self;
        let mut written = 0;
        let mut dict = None;
        let mut pages = 0;
        let mut bytes = 0;
        let mut codec = snap::raw::Decoder::new();
        while !chunk.is_empty() {
            pages += 1;
            if pages > 16384 {
                return None;
            }
            let before = chunk.len();
            let header = PageHeader::read_from_in_protocol(&mut TCompactInputProtocol::new(
                &mut chunk,
                1 << 16,
            ))
            .ok()?;
            let header_size = before - chunk.len();
            let size = usize::try_from(header.uncompressed_page_size).ok()?;
            let compressed = usize::try_from(header.compressed_page_size).ok()?;
            if size > MAX_PAGE
                || compressed > MAX_PAGE
                || header_size > 65536
                || header.index_page_header.is_some()
                || header.data_page_header_v2.is_some()
                || header.crc.is_some()
            {
                return None;
            }
            bytes += header_size + size;
            if bytes > uncompressed {
                return None;
            }
            let payload = take(&mut chunk, compressed)?;
            let mut page = if snappy {
                if snap::raw::decompress_len(payload).ok()? != size {
                    return None;
                }
                if scratch.len() < size {
                    scratch.resize(size, 0);
                }
                if codec.decompress(payload, &mut scratch[..size]).ok()? != size {
                    return None;
                }
                &scratch[..size]
            } else {
                if compressed != size {
                    return None;
                }
                payload
            };
            match header.type_ {
                PageType::DICTIONARY_PAGE => {
                    let info = header.dictionary_page_header?;
                    if pages != 1
                        || header.data_page_header.is_some()
                        || info.num_values <= 0
                        || !matches!(info.encoding, Encoding::PLAIN | Encoding::PLAIN_DICTIONARY)
                        || size % W != 0
                        || size / W != info.num_values as usize
                    {
                        return None;
                    }
                    dict = Some(page.to_vec());
                }
                PageType::DATA_PAGE => {
                    let info = header.data_page_header?;
                    let n = usize::try_from(info.num_values).ok()?;
                    // Arrow can flush an empty page when a record ends at the
                    // encoder's batch boundary. Parse the level streams and
                    // codes even then. The outer loop advances by header bytes.
                    if n > count - written || header.dictionary_page_header.is_some() {
                        return None;
                    }
                    if let Some(reps) = reps {
                        if info.repetition_level_encoding != Encoding::RLE {
                            return None;
                        }
                        check_repetition(levels(&mut page)?, reps, written, n)?;
                    }
                    if max_def != 0 {
                        if info.definition_level_encoding != Encoding::RLE {
                            return None;
                        }
                        check_definition(levels(&mut page)?, max_def, n)?;
                    }
                    let parsed = match info.encoding {
                        Encoding::PLAIN if page.len() == n * W => Page::Plain(page),
                        Encoding::PLAIN_DICTIONARY | Encoding::RLE_DICTIONARY => {
                            Page::Codes(page, dict.as_deref()?)
                        }
                        _ => return None,
                    };
                    emit(written..written + n, parsed)?;
                    written += n;
                }
                _ => return None,
            }
        }
        (written == count && bytes == uncompressed).then_some(())
    }
}

fn aligned<'a, T: numpy::Element>(arg: &'a PyReadonlyArray1<'_, T>) -> PyResult<&'a [T]> {
    if !arg.is_c_contiguous() || arg.data().align_offset(std::mem::align_of::<T>()) != 0 {
        return Err(PyValueError::new_err(
            "expected aligned, contiguous buffers",
        ));
    }
    Ok(arg.as_slice()?)
}

#[pyfunction]
#[pyo3(signature=(chunk,snappy,width,count,max_def,uncompressed,lengths=None))]
pub fn parquet_leaf<'py>(
    chunk: &Bound<'py, pyo3::types::PyBytes>,
    snappy: bool,
    width: usize,
    count: usize,
    max_def: u8,
    uncompressed: usize,
    lengths: Option<PyReadonlyArray1<'py, i64>>,
) -> PyResult<Option<Bound<'py, PyArray1<u8>>>> {
    let py = chunk.py();
    let input = Chunk {
        data: chunk.as_bytes(),
        snappy,
        max_def,
        uncompressed,
    };
    let sizes = lengths.as_ref().map(aligned).transpose()?;
    let data = match width {
        4 => input.decode::<4>(count, sizes),
        8 => input.decode::<8>(count, sizes),
        _ => None,
    };
    Ok(data.map(|buf| buf.into_pyarray(py)))
}

type Vector<'py, T> = Bound<'py, PyArray1<T>>;
type Visits<'py> = (Vector<'py, i64>, Vector<'py, i64>, Vector<'py, f32>, usize);

/// Quality cuts on aligned curves. Keep all good visits of a source
/// iff their number reaches the threshold. Preserve sample order.
#[pyfunction]
pub fn select_visits<'py>(
    py: Python<'py>,
    lengths: PyReadonlyArray1<'py, i64>,
    times: PyReadonlyArray1<'py, f64>,
    values: PyReadonlyArray1<'py, f32>,
    errors: PyReadonlyArray1<'py, f32>,
    flags: PyReadonlyArray1<'py, i32>,
    minimum: usize,
) -> PyResult<Visits<'py>> {
    let (lengths, t, v, e, f) = (
        aligned(&lengths)?,
        aligned(&times)?,
        aligned(&values)?,
        aligned(&errors)?,
        aligned(&flags)?,
    );
    let n = t.len();
    let invalid = || PyValueError::new_err("inconsistent light curve buffers");
    if n > MAX_VALUES
        || v.len() != n
        || e.len() != n
        || f.len() != n
        || minimum == 0
        || lengths.len() > n
    {
        return Err(invalid());
    }
    let mut indices = Vec::new();
    let mut sizes = Vec::new();
    let mut good = 0;
    let mut pos = 0;
    // Separate classification from compaction. Large contiguous slices
    // let the compiler vectorize the four predicates even for short records.
    let mut valid = vec![0u8; n];
    for k in 0..n {
        valid[k] = ((f[k] == 0)
            & t[k].is_finite()
            & v[k].is_finite()
            & (1..0x7f80_0000).contains(&e[k].to_bits())) as u8;
    }
    let mut mag = Vec::with_capacity(n);
    for (i, &len) in lengths.iter().enumerate() {
        if len <= 0 || len > (n - pos) as i64 {
            return Err(invalid());
        }
        let end = pos + len as usize;
        let kept: usize = valid[pos..end].iter().map(|&x| x as usize).sum();
        good += kept;
        if kept >= minimum {
            indices.push(i as i64);
            sizes.push(kept as i64);
            if kept == len as usize {
                mag.extend_from_slice(&v[pos..end]);
            } else {
                for k in pos..end {
                    if valid[k] != 0 {
                        mag.push(v[k]);
                    }
                }
            }
        }
        pos = end;
    }
    if pos != n {
        return Err(invalid());
    }
    Ok((
        indices.into_pyarray(py),
        sizes.into_pyarray(py),
        mag.into_pyarray(py),
        good,
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn arbitrary_page_starts_and_run_boundaries() {
        let lens = [427, 3, 111, 1, 15, 29, 331];
        let n = lens.iter().sum::<i64>() as usize;
        let want = repetition(&lens, n).unwrap();
        let oracle: Vec<_> = lens
            .iter()
            .flat_map(|&len| (0..len).map(|i| u8::from(i != 0)))
            .collect();
        for start in 0..n {
            for width in [1, 7, 8, 9, 55, 56, 57, 63, 64, 65, 443] {
                let size = width.min(n - start);
                let groups = size.div_ceil(8);
                let mut encoded = vec![0; 1 + groups];
                encoded[0] = (groups * 2 + 1) as u8;
                for i in 0..size {
                    encoded[1 + i / 8] |= oracle[start + i] << (i % 8);
                }
                assert!(check_repetition(&encoded, &want, start, size).is_some());
                let k = size - 1;
                encoded[1 + k / 8] ^= 1 << (k % 8);
                assert!(check_repetition(&encoded, &want, start, size).is_none());
            }
        }
        assert_eq!(
            check_repetition(&[2, 0, 0xd4, 0x06, 1], &want, 0, 427),
            Some(())
        );
        assert!(check_repetition(&[2, 0, 0xd4, 0x06, 1], &want, 1, 427).is_none());
        for lengths in [&[0, 1][..], &[-1, 3], &[1, i64::MAX], &[1, 1], &[3, 1]] {
            assert!(repetition(lengths, 3).is_none());
        }
    }

    #[test]
    fn packed_codes_all_widths() {
        for bits in 0..=24 {
            let mask = (1usize << bits) - 1;
            let mut bytes = vec![0; bits * 4];
            for i in 0..32 {
                let code = (i * 779341 + 33) & mask;
                for j in 0..bits {
                    let off = i * bits + j;
                    bytes[off / 8] |= (((code >> j) & 1) as u8) << (off % 8);
                }
            }
            for i in 0..32 {
                assert_eq!(unpack(&bytes, bits, i), (i * 779341 + 33) & mask);
            }
            for n in 1usize..=32 {
                let mut got = Vec::new();
                packed_indices(&bytes[..bits * n.div_ceil(8)], bits, n, |i, v| {
                    assert_eq!(i, got.len());
                    got.push(v);
                    Some(())
                })
                .unwrap();
                assert_eq!(
                    got,
                    (0..n).map(|i| (i * 779341 + 33) & mask).collect::<Vec<_>>()
                );
            }
        }
    }

    #[test]
    fn bounded_hybrid_stream() {
        let mut out = [0; 24];
        let dict = [1, 2, 3, 4, 5, 6, 7, 8];
        dictionary::<4>(&[1, 4, 1, 3, 0b1010], &dict, &mut out).unwrap();
        for (i, ix) in [1, 1, 0, 1, 0, 1].iter().copied().enumerate() {
            assert_eq!(&out[i * 4..i * 4 + 4], &dict[ix * 4..ix * 4 + 4]);
        }
        for bad in [
            &[][..],
            &[25],
            &[2, 12, 3],
            &[2, 3, 0xff, 0xff],
            &[1, 12, 2],
            &[0, 0],
            &[0, 14],
            &[1, 3],
            &[2, 12, 0, 1],
            &[0, 255, 255, 255, 255, 255],
        ] {
            assert!(dictionary::<4>(bad, &dict, &mut out).is_none());
        }
        assert!(check_definition(&[12, 4], 4, 6).is_some());
        assert!(check_definition(&[12, 3], 4, 6).is_none());
        assert!(check_definition(&[3, 0x55], 1, 6).is_none());
    }
}
