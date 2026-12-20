//! Extract the subset of HDU state read by Astropy's default info().
use super::{layout, number, Kind, BLOCK, CARD, LIMIT};
use pyo3::prelude::*;

// Span in bytes (padded header and payload), extension name, version, HDU class,
// logical card count, axes in FITS order or [rows, fields], displayed format.
type Summary<'a> = (
    usize,
    &'a str,
    usize,
    &'static str,
    usize,
    Vec<usize>,
    String,
);

fn literal(card: &[u8]) -> Option<&str> {
    let field = card.get(10..)?.strip_prefix(b"'")?;
    let end = field.iter().position(|&x| x == b'\'')?;
    Some(
        std::str::from_utf8(&field[..end])
            .ok()?
            .trim_end_matches(' '),
    )
}

fn column<'a>(key: &str, card: &'a [u8], formats: &mut [Option<&'a str>]) -> Option<()> {
    let index = key.strip_prefix("TFORM")?;
    if index.starts_with('0') || !index.as_bytes().iter().all(u8::is_ascii_digit) {
        return None;
    }
    let slot = formats.get_mut(index.parse::<usize>().ok()?.checked_sub(1)?)?;
    let value = literal(card)?;
    let (&kind, repeat) = value.as_bytes().split_last()?;
    if slot.is_some() || !b"LXBIJKAEDCM".contains(&kind) || !repeat.iter().all(u8::is_ascii_digit) {
        return None;
    }
    *slot = Some(value);
    Some(())
}

/// Read one HDU from a bounded prefix. All offsets refer to this HDU.
/// Never retain a pointer into a mapping or read a data block via a calculated offset.
#[pyfunction]
pub fn fits_info_hdu(data: &[u8], remaining: usize, primary: bool) -> Option<Summary<'_>> {
    if data.len() > remaining
        || data.len() > LIMIT
        || data.len() % BLOCK != 0
        || remaining % BLOCK != 0
    {
        return None;
    }
    let hdu = layout::<true>(data, remaining, primary)?;
    let span = hdu.used.checked_add(hdu.payload)?;
    let header = &data[..hdu.used];
    let pixel = std::str::from_utf8(&header[CARD + 10..CARD + 30]).ok()?;
    let row = |i: usize| &header[i * CARD..(i + 1) * CARD];
    let bitpix = pixel.trim().parse::<i16>().ok()?;
    let rank = number(row(2), b"NAXIS   ")?;
    let mut dims = Vec::with_capacity(rank);
    for i in 0..rank {
        let mut key = *b"NAXIS1  ";
        key[5] += i as u8;
        dims.push(number(row(3 + i), &key)?);
    }
    let mut name = if primary { "PRIMARY" } else { "" };
    let mut version = 1;
    let mut count = 0;
    let mut scale = false;
    let mut offset = false;
    let mut checksum = false;
    let table = hdu.kind == Kind::Table;
    let mut formats = if table {
        vec![None; number(row(7), b"TFIELDS ")?]
    } else {
        Vec::new()
    };
    for card in header.chunks_exact(CARD) {
        let key: &[u8; 8] = card[..8].try_into().ok()?;
        match key {
            b"END     " => break,
            b"CONTINUE" => continue,
            b"EXTNAME " => {
                name = literal(card)?;
                if primary && name != "PRIMARY" {
                    return None;
                }
            }
            b"EXTVER  " => {
                version = number(card, b"EXTVER  ")?;
                if primary && version != 1 {
                    return None;
                }
            }
            b"BZERO   " => {
                if offset || number(card, b"BZERO   ")? != 2147483648 {
                    return None;
                }
                offset = true;
            }
            b"BSCALE  " => {
                if scale || number(card, b"BSCALE  ")? != 1 {
                    return None;
                }
                scale = true;
            }
            b"CHECKSUM" => {
                // Default Astropy does not verify the data checksum. Only accept
                // the canonical single string and leave explicit checks to it.
                let value = literal(card)?;
                if checksum
                    || value.len() != 16
                    || !value.as_bytes().iter().all(u8::is_ascii_alphanumeric)
                {
                    return None;
                }
                checksum = true;
            }
            k if table && k.starts_with(b"TFORM") => {
                column(std::str::from_utf8(k).ok()?.trim_end(), card, &mut formats)?
            }
            _ => {}
        }
        count += 1;
    }
    if scale != offset || (scale && (table || bitpix != 32 || rank == 0)) {
        return None;
    }
    let (class, format) = if table {
        let columns = formats.into_iter().collect::<Option<Vec<_>>>()?;
        dims = vec![dims[1], columns.len()];
        ("BinTableHDU", format!("[{}]", columns.join(", ")))
    } else {
        let class = if primary { "PrimaryHDU" } else { "ImageHDU" };
        let dtype = match bitpix {
            _ if rank == 0 => "",
            8 => "uint8",
            16 => "int16",
            32 if scale => "int32 (rescales to uint32)",
            32 => "int32",
            64 => "int64",
            -32 => "float32",
            -64 => "float64",
            _ => return None,
        };
        (class, dtype.to_owned())
    };
    Some((span, name, version, class, count, dims, format))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn header(lines: &[&str]) -> Vec<u8> {
        let mut h = vec![b' '; BLOCK];
        for (i, line) in lines.iter().chain([&"END"]).enumerate() {
            h[CARD * i..CARD * i + line.len()].copy_from_slice(line.as_bytes());
        }
        h
    }

    const PRIMARY: [&str; 4] = [
        "SIMPLE  =                    T",
        "BITPIX  =                    8",
        "NAXIS   =                    0",
        "EXTEND  =                    T",
    ];

    const TABLE: [&str; 8] = [
        "XTENSION= 'BINTABLE'",
        "BITPIX  =                    8",
        "NAXIS   =                    2",
        "NAXIS1  =                   12",
        "NAXIS2  =                  241",
        "PCOUNT  =                    0",
        "GCOUNT  =                    1",
        "TFIELDS =                    2",
    ];

    #[test]
    fn bounds_and_logical_cards() {
        let mut cards = PRIMARY.to_vec();
        cards.extend([
            "TEXT    = 'begin&'",
            "CONTINUE  'middle&'",
            "CONTINUE  'end'",
            "COMMENT other",
        ]);
        let mut raw = header(&cards);
        assert_eq!(
            fits_info_hdu(&raw, BLOCK, true),
            Some((BLOCK, "PRIMARY", 1, "PrimaryHDU", 6, vec![], String::new()))
        );
        assert!(fits_info_hdu(&raw, BLOCK, false).is_none());
        for n in 0..BLOCK {
            assert!(fits_info_hdu(&raw[..n], BLOCK, true).is_none());
            assert!(fits_info_hdu(&raw, n, true).is_none());
        }
        assert!(fits_info_hdu(&raw, usize::MAX, true).is_none());
        raw.resize(LIMIT + BLOCK, 0);
        assert!(fits_info_hdu(&raw, raw.len(), true).is_none());
    }

    #[test]
    fn require_one_format_per_field_in_column_order() {
        let mut cards = TABLE.to_vec();
        cards.extend([
            "EXTVER  =                    2",
            "EXTNAME = 'Stars   '",
            "TFORM2  = '2J      '",
            "TFORM1  = 'E       '",
        ]);
        let raw = header(&cards);
        assert_eq!(
            fits_info_hdu(&raw, 3 * BLOCK, false),
            Some((
                3 * BLOCK,
                "Stars",
                2,
                "BinTableHDU",
                12,
                vec![241, 2],
                "[E, 2J]".to_owned()
            ))
        );
        assert!(fits_info_hdu(&raw, 2 * BLOCK, false).is_none());
        assert!(fits_info_hdu(&raw, 3 * BLOCK, true).is_none());
        for line in [
            "TFORM0  = 'E       '",
            "TFORM01 = 'E       '",
            "TFORM2  = 'E       '",
            "TFORM3  = 'E       '",
            "TFORM1  = '        '",
            "TFORM1  = 'PD(42)  '",
            "TFORM1  =                    1",
            "TFORM1  = '1.5D    '",
        ] {
            cards[11] = line;
            assert!(
                fits_info_hdu(&header(&cards), 3 * BLOCK, false).is_none(),
                "{line}"
            );
        }
    }

    #[test]
    fn summary_only_syntax_does_not_change_editable_header_grammar() {
        for row in [
            "CHECKSUM= 'ag0c123456ABCDEF'",
            "EXTNAME = 'PRIMARY '",
            "EXTVER  =                    1",
            "SCPID   =                      / unavailable",
        ] {
            let mut cards = PRIMARY.to_vec();
            cards.push(row);
            let raw = header(&cards);
            assert!(fits_info_hdu(&raw, BLOCK, true).is_some(), "{row}");
            assert!(super::super::fits_local_header(&raw, BLOCK, 0).is_none());
            cards.push(row);
            if !row.starts_with("SCPID") {
                assert!(fits_info_hdu(&header(&cards), BLOCK, true).is_none());
            }
        }
    }
}
