//! Bound and validate the HDU span before using the existing lazy-card scanner.
//! The public wrapper provides file size, exact bytes and extension 0 or 1.
use crate::fits_image::{scan, Cards};
use pyo3::prelude::*;

pub mod info;

const CARD: usize = 80;
const BLOCK: usize = 2880;
const LIMIT: usize = 16 * BLOCK;

#[derive(Debug, PartialEq, Eq, Clone, Copy)]
enum Kind {
    Primary,
    Image,
    Table,
    Headerlet,
}

#[derive(Debug, PartialEq, Eq)]
struct Layout {
    kind: Kind,
    used: usize,
    payload: usize,
}

// A wrapping subtraction maps ASCII space through tilde onto 0..=94.
// Reducing a fixed-size card avoids a branch for every single byte.
fn printable(card: &[u8]) -> bool {
    card.iter()
        .fold(0u8, |bad, &b| bad | u8::from(b.wrapping_sub(b' ') > 94))
        == 0
}

fn spaces(x: &[u8]) -> bool {
    x.iter().all(|&b| b == b' ')
}

fn tail(x: &[u8]) -> bool {
    matches!(x.iter().find(|&&b| b != b' '), None | Some(b'/'))
}

fn fixed(row: &[u8], pattern: &[u8]) -> bool {
    row.starts_with(pattern) && tail(&row[pattern.len()..])
}

// Require a right-aligned decimal ending at column 30. This rules out
// alternate structural values, exponents and accidental partial matches.
fn number(row: &[u8], key: &[u8; 8]) -> Option<usize> {
    if &row[..8] != key || &row[8..10] != b"= " || !tail(&row[30..]) {
        return None;
    }
    let digits = &row[10..30];
    let n = digits.iter().position(|&b| b != b' ')?;
    let digits = &digits[n..];
    if digits.len() > 10
        || (digits.len() > 1 && digits[0] == b'0')
        || !digits.iter().all(u8::is_ascii_digit)
    {
        return None;
    }
    std::str::from_utf8(digits).ok()?.parse().ok()
}

fn blocks(bytes: usize) -> Option<usize> {
    bytes.div_ceil(BLOCK).checked_mul(BLOCK)
}

fn shape<const IMAGE_DATA: bool>(data: &[u8], primary: bool) -> Option<(Kind, usize, usize, bool)> {
    let row = |n: usize| &data[n * CARD..(n + 1) * CARD];
    let kind = if primary {
        if !fixed(row(0), b"SIMPLE  =                    T") {
            return None;
        }
        Kind::Primary
    } else if fixed(row(0), b"XTENSION= 'BINTABLE'") {
        Kind::Table
    } else if fixed(row(0), b"XTENSION= 'IMAGE   '") {
        Kind::Image
    } else if IMAGE_DATA && fixed(row(0), b"XTENSION= 'HDRLET  '") {
        Kind::Headerlet
    } else {
        return None;
    };
    let pixel = row(1);
    if !pixel.starts_with(b"BITPIX  = ") || !tail(&pixel[30..]) {
        return None;
    }
    let width: usize = match &pixel[10..30] {
        b"                   8" => 1,
        b"                  16" => 2,
        b"                  32" | b"                 -32" => 4,
        b"                  64" | b"                 -64" => 8,
        _ => return None,
    };
    let axes = number(row(2), b"NAXIS   ")?;
    if axes > 4
        || (kind == Kind::Table && (width != 1 || axes != 2))
        || (kind == Kind::Headerlet && (width != 1 || axes != 1))
    {
        return None;
    }
    let mut length = if axes == 0 { 0 } else { width };
    for i in 0..axes {
        let mut key = *b"NAXIS1  ";
        key[5] += i as u8;
        let n = number(row(3 + i), &key)?;
        if n == 0 && !(kind == Kind::Table && i == 1) {
            return None;
        }
        length = length.checked_mul(n)?;
    }
    let mut at = 3 + axes;
    let mut single = false;
    if primary {
        if fixed(row(at), b"EXTEND  =                    T") {
            at += 1;
        } else if IMAGE_DATA && axes > 0 && &row(at)[..8] != b"EXTEND  " {
            // Only admit the missing keyword when this HDU fills the file.
            // Astropy would otherwise insert EXTEND into the returned header.
            single = true;
        } else {
            return None;
        }
    } else {
        if number(row(at), b"PCOUNT  ")? != 0 || number(row(at + 1), b"GCOUNT  ")? != 1 {
            return None;
        }
        at += 2;
        if kind == Kind::Table {
            let fields = number(row(at), b"TFIELDS ")?;
            if !(1..=999).contains(&fields) {
                return None;
            }
            at += 1;
        }
    }
    Some((kind, at, blocks(length)?, single))
}

fn plain_name(raw: &[u8]) -> bool {
    let n = raw.iter().position(|&b| b == b' ').unwrap_or(8);
    n > 0
        && spaces(&raw[n..])
        && raw[..n]
            .iter()
            .all(|b| b.is_ascii_uppercase() || b.is_ascii_digit() || matches!(b, b'_' | b'-'))
}

// For a quoted field, accept one literal and the optional slash comment.
// Continue only a string ending in an ampersand, with one or more whole
// CONTINUE cards. Astropy still owns value/comment decoding and verification.
fn continued(card: &[u8]) -> Option<bool> {
    if card[10] != b'\'' {
        return None;
    }
    let end = 11 + card[11..].iter().position(|&b| b == b'\'')?;
    if !tail(&card[end + 1..]) {
        return None;
    }
    let s = &card[11..end];
    if s.windows(2).any(|x| x == b": ") {
        return None;
    }
    Some(s.last() == Some(&b'&'))
}

// Hubble science arrays have record-valued distortion lookup fields.
// These exact one-digit metadata records cannot change image storage.
// Card construction still delegates their keyword parsing to Astropy.
fn distortion(row: &[u8]) -> bool {
    let Some(field) = row[8..].strip_prefix(b"= '") else {
        return false;
    };
    let Some(end) = field.iter().position(|&b| b == b'\'') else {
        return false;
    };
    let Some((&digit, name)) = field[..end].split_last() else {
        return false;
    };
    (b'1'..=b'9').contains(&digit)
        && matches!(name, b"EXTVER: " | b"NAXES: " | b"AXIS.1: " | b"AXIS.2: ")
        && tail(&field[end + 1..])
}

// The summary and image paths can skip passive checksums, undefined
// fields and known unsigned flags. The editable reader keeps its own
// narrower syntax. Extra image options never expand the info() domain.
fn layout<const SUMMARY: bool, const IMAGE_DATA: bool, const UNSIGNED: bool>(
    data: &[u8],
    size: usize,
    primary: bool,
) -> Option<Layout> {
    if data.len() < BLOCK {
        return None;
    }
    let (kind, first, payload, single) = shape::<IMAGE_DATA>(data, primary)?;
    let mut more = false;
    let mut groups = false;
    let mut named = false;
    let mut versioned = false;
    for (i, row) in data.chunks_exact(CARD).take(LIMIT / CARD).enumerate() {
        if !printable(row) {
            return None;
        }
        if i < first {
            continue;
        }
        if more {
            if !row.starts_with(b"CONTINUE  ") {
                return None;
            }
            more = continued(row)?;
            continue;
        }
        let name: &[u8; 8] = row[..8].try_into().ok()?;
        match name {
            b"END     " => {
                let used = blocks((i + 1) * CARD)?;
                let span = used.checked_add(payload)?;
                if !spaces(data.get(i * CARD + 8..used)?) || span > size || (single && span != size)
                {
                    return None;
                }
                return Some(Layout {
                    kind,
                    used,
                    payload,
                });
            }
            b"        " | b"COMMENT " | b"HISTORY " => continue,
            b"GROUPS  " => {
                if !primary || groups || !fixed(row, b"GROUPS  =                    F") {
                    return None;
                }
                groups = true;
                continue;
            }
            b"EXTNAME " => {
                if (primary && !SUMMARY) || named || continued(row)? {
                    return None;
                }
                named = true;
            }
            b"EXTVER  " => {
                if (primary && !SUMMARY) || versioned || number(row, b"EXTVER  ")? == 0 {
                    return None;
                }
                versioned = true;
            }
            b"DP1     " | b"DP2     " | b"D2IM1   " | b"D2IM2   "
                if IMAGE_DATA && kind == Kind::Image && distortion(row) =>
            {
                continue
            }
            b"DATASUM " if IMAGE_DATA => {}
            // Some CCD controllers store a primed one-letter filter as
            // 'i'      '. This non-structural field is left for Astropy
            // to interpret from the unchanged card image, including quotes.
            b"FILTER  "
                if UNSIGNED
                    && primary
                    && &row[8..11] == b"= '"
                    && row[11].is_ascii_alphabetic()
                    && &row[12..20] == b"'      '"
                    && tail(&row[20..]) =>
            {
                continue
            }
            b"CHECKSUM" | b"BSCALE  " | b"BZERO   " if SUMMARY => {}
            b"SIMPLE  " | b"XTENSION" | b"BITPIX  " | b"EXTEND  " | b"PCOUNT  " | b"GCOUNT  "
            | b"BSCALE  " | b"BZERO   " | b"BLANK   " | b"TFIELDS " | b"THEAP   " | b"EXTLEVEL"
            | b"ZIMAGE  " | b"ZTABLE  " | b"ZCMPTYPE" | b"ZSIMPLE " | b"CHECKSUM" | b"DATASUM "
            | b"HIERARCH" | b"CONTINUE" => return None,
            _ => {}
        }
        if name.starts_with(b"NAXIS") || !plain_name(name) || &row[8..10] != b"= " {
            return None;
        }
        if row[10] == b'\'' {
            more = continued(row)?;
        } else {
            let value = row[10..].split(|&b| b == b'/').next()?;
            if (!SUMMARY && spaces(value))
                || !value.iter().all(|b| {
                    matches!(
                        b,
                        b' ' | b'0'..=b'9' | b'-' | b'+' | b'.' | b'D' | b'E' | b'F' | b'T'
                    )
                })
            {
                return None;
            }
        }
    }
    None
}

fn select(data: &[u8], size: usize, ext: usize) -> Option<(Kind, &[u8])> {
    if ext > 1
        || size % BLOCK != 0
        || data.len() > size
        || data.len() > 2 * LIMIT
        || data.len() % BLOCK != 0
    {
        return None;
    }
    let first = layout::<false, false, false>(data, size, true)?;
    if ext == 0 {
        return Some((first.kind, &data[..first.used]));
    }
    if first.payload != 0 {
        return None;
    }
    let after = &data[first.used..];
    let next = layout::<false, false, false>(after, size - first.used, false)?;
    Some((next.kind, &after[..next.used]))
}

#[pyfunction]
pub fn fits_local_header(data: &[u8], size: usize, ext: usize) -> Option<(u8, Cards<'_>)> {
    let (kind, span) = select(data, size, ext)?;
    let tag = match kind {
        Kind::Primary => 0,
        Kind::Image => 1,
        Kind::Table => 2,
        Kind::Headerlet => return None,
    };
    Some((tag, scan(span)?))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn put(b: &mut [u8], i: usize, value: &str) {
        let dest = &mut b[i * CARD..(i + 1) * CARD];
        dest.fill(b' ');
        dest[..value.len()].copy_from_slice(value.as_bytes());
    }

    fn file(cards: &[&str], end: usize) -> Vec<u8> {
        let mut raw = vec![b' '; blocks((end + 1) * CARD).unwrap()];
        for (i, card) in cards.iter().enumerate() {
            put(&mut raw, i, card);
        }
        put(&mut raw, end, "END");
        raw
    }
    fn primary(end: usize) -> Vec<u8> {
        file(
            &[
                "SIMPLE  =                    T",
                "BITPIX  =                   16",
                "NAXIS   =                    0",
                "EXTEND  =                    T",
                "GROUPS  =                    F",
                "DETECTOR= 'COS'",
            ],
            end,
        )
    }

    fn tab(rows: usize) -> Vec<u8> {
        file(
            &[
                "XTENSION= 'BINTABLE'",
                "BITPIX  =                    8",
                "NAXIS   =                    2",
                "NAXIS1  =                    9",
                &format!("NAXIS2  = {rows:20}"),
                "PCOUNT  =                    0",
                "GCOUNT  =                    1",
                "TFIELDS =                    4",
                "EXTNAME = 'EVENTS  '",
            ],
            10,
        )
    }

    #[test]
    fn printable_test_all_positions_and_byte_values() {
        for position in 0..CARD {
            let mut row = [b' '; CARD];
            for value in u8::MIN..=u8::MAX {
                row[position] = value;
                assert_eq!(printable(&row), (32..=126).contains(&value));
            }
        }
    }

    #[test]
    fn end_positions_and_block_edges() {
        for end in 6..LIMIT / CARD {
            let mut p = primary(end);
            let length = p.len();
            let t = tab(0);
            p.extend_from_slice(&t);
            let (kind, h) = select(&p, p.len(), 0).unwrap();
            assert_eq!(kind, Kind::Primary);
            assert_eq!(h.len(), length);
            assert_eq!(select(&p, p.len(), 1), Some((Kind::Table, t.as_slice())));
            assert_eq!(select(&p, p.len(), 2), None);
            p[length - 1] = 0;
            assert!(select(&p, p.len(), 0).is_none());
            assert!(select(&p, p.len(), 1).is_none());
        }
        let p = primary(LIMIT / CARD);
        assert_eq!(select(&p, p.len(), 0), None);
    }

    #[test]
    fn table_data_and_length_checks() {
        for n in [0, 1, 319, 320, 321, 1280, 64001] {
            let mut raw = primary(9);
            raw.extend(tab(n));
            let expected = 2 * BLOCK + blocks(n * 9).unwrap();
            assert!(select(&raw, expected, 1).is_some());
            assert!(select(&raw, expected - BLOCK, 1).is_none());
            assert!(select(&raw, expected - 1, 1).is_none());
            assert!(select(&raw[..BLOCK], expected, 1).is_none());
            let short = &raw[..raw.len() - 1];
            assert!(select(short, expected, 1).is_none());
        }
        assert!(select(&vec![b' '; 2 * LIMIT + BLOCK], 2 * LIMIT + BLOCK, 0).is_none());
        assert!(blocks(usize::MAX).is_none());
        assert!(select(&[], 0, 0).is_none());
    }

    #[test]
    fn pictures_and_axis_overflow() {
        let mut p = file(
            &[
                "SIMPLE  =                    T",
                "BITPIX  =                  -32",
                "NAXIS   =                    2",
                "NAXIS1  =                  100",
                "NAXIS2  =                   24",
                "EXTEND  =                    T",
            ],
            7,
        );
        assert!(select(&p, 5 * BLOCK, 0).is_some());
        assert!(select(&p, 4 * BLOCK, 0).is_none());
        assert!(select(&p, 5 * BLOCK, 1).is_none());
        put(&mut p, 3, "NAXIS1  =           9999999999");
        put(&mut p, 4, "NAXIS2  =           9999999999");
        assert!(select(&p, 5 * BLOCK, 0).is_none());
        let p = primary(6);
        let mut data = p.clone();
        data.extend(file(
            &[
                "XTENSION= 'IMAGE   '",
                "BITPIX  =                  -64",
                "NAXIS   =                    1",
                "NAXIS1  =                  360",
                "PCOUNT  =                    0",
                "GCOUNT  =                    1",
            ],
            7,
        ));
        assert_eq!(
            select(&data, 3 * BLOCK, 1),
            Some((Kind::Image, &data[BLOCK..]))
        );
        assert!(select(&data, 2 * BLOCK, 1).is_none());
    }

    #[test]
    fn no_ambiguous_or_partial_continuations() {
        let mut p = primary(8);
        put(&mut p, 6, "FOOT    = 'a&'");
        assert!(select(&p, p.len(), 0).is_none());
        put(&mut p, 7, "CONTINUE  'b' / ending");
        let (_, cards) = fits_local_header(&p, p.len(), 0).unwrap();
        assert_eq!(cards.len(), 7);
        assert_eq!(cards.last().unwrap().0.len(), 2 * CARD);
        for text in [
            "FOOT    = 'a'",
            "FOOT    = 'first: 2&'",
            "FOOT    = 'a''b&'",
            "FOOT    =           1",
        ] {
            put(&mut p, 6, text);
            assert!(select(&p, p.len(), 0).is_none());
        }
    }

    #[test]
    fn reject_conflicting_and_malformed_controls() {
        let mut p = primary(10);
        for text in [
            "NAXIS   =                    1",
            "NAXIS1  =                   -1",
            "XTENSION= 'IMAGE   '",
            "EXTEND  =                    T",
            "GROUPS  =                    F",
            "BSCALE  =                  1.0",
            "EXTVER  =                    1",
            "ZIMAGE  =                    F",
            "DATASUM = '0'",
            "END      invalid",
            "lower   = 'ok'",
            "HEL LO  =                    T",
            "CONTINUE  'xx'",
            "HIERARCH abc = 15",
            "B       = 'no' more",
            "HEADING = 'unterminated",
            "FIELD   =                    / missing",
        ] {
            put(&mut p, 7, text);
            assert!(select(&p, p.len(), 0).is_none(), "{text}");
        }
        let mut p = primary(16);
        for i in 0..p.len() {
            let old = p[i];
            p[i] = 127;
            assert!(select(&p, p.len(), 0).is_none());
            p[i] = old;
        }
    }
}
