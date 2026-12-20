//! Inspect HDU state for summaries, delayed images and local image reads.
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
    Some(inspect::<false, false>(data, remaining, primary)?.summary)
}

struct Inspection<'a> {
    summary: Summary<'a>,
    header: usize,
    image: Option<Fields>,
}

// Only fields consumed while the Astropy image is still delayed.
// The editable header, when requested, uses the original card images.
struct Fields {
    bitpix: i16,
    unsigned: bool,
    checksum: bool,
    datasum: bool,
}

type DelayedImage = (usize, usize, i16, Vec<usize>, bool, bool, bool);

/// Return FITS axis order (not array order), including an empty primary.
/// A false control flag means the constructor uses its ordinary default.
#[pyfunction]
pub fn fits_delayed_image(data: &[u8], remaining: usize, primary: bool) -> Option<DelayedImage> {
    let info = inspect::<true, false>(data, remaining, primary)?;
    let image = info.image?;
    Some((
        info.summary.0,
        info.header,
        image.bitpix,
        info.summary.5,
        image.unsigned,
        image.checksum,
        image.datasum,
    ))
}

type ImageLocation = (usize, usize, Option<(i16, Vec<usize>)>);

/// Return padded HDU and header lengths. Only unscaled, nonempty images
/// have a dtype and NumPy shape. Other validated HDUs may be skipped.
#[pyfunction]
pub fn fits_image_hdu(data: &[u8], remaining: usize, primary: bool) -> Option<ImageLocation> {
    let info = inspect::<true, false>(data, remaining, primary)?;
    let (span, _, _, _, _, mut dims, _) = info.summary;
    let image = info
        .image
        .filter(|f| !f.unsigned && !dims.is_empty())
        .map(|f| {
            dims.reverse();
            (f.bitpix, dims)
        });
    Some((span, info.header, image))
}

type PixelLocation = (usize, usize, Option<(i16, Vec<usize>, bool)>);

/// Also admit unsigned physical pixels. Only the direct read path may
/// use this wider contract. The default info and delayed readers never do.
#[pyfunction]
pub fn fits_unsigned_hdu(data: &[u8], remaining: usize, primary: bool) -> Option<PixelLocation> {
    let info = inspect::<true, true>(data, remaining, primary)?;
    let (span, _, _, _, _, mut dims, _) = info.summary;
    let image = info.image.filter(|_| !dims.is_empty()).map(|f| {
        dims.reverse();
        (f.bitpix, dims, f.unsigned)
    });
    Some((span, info.header, image))
}

// Match the exact right-aligned integer or a decimal with only fractional
// zeros and optionally a zero exponent. Do not round nearby values to 1 or
// 2^(BITPIX-1). The caller already checked the keyword and "= " separator.
fn exact_scale(card: &[u8], digits: &[u8]) -> bool {
    if !super::tail(&card[30..]) {
        return false;
    }
    let aligned = &card[10..30];
    let leading = aligned.iter().take_while(|&&c| c == b' ').count();
    let field = &aligned[leading..];
    let field = field.strip_suffix(b"E+00").unwrap_or(field);
    field.strip_prefix(digits).is_some_and(|rest| {
        rest.is_empty()
            || rest
                .strip_prefix(b".")
                .is_some_and(|tail| tail.iter().all(|&b| b == b'0'))
    })
}

fn inspect<const IMAGE_DATA: bool, const UNSIGNED: bool>(
    data: &[u8],
    remaining: usize,
    primary: bool,
) -> Option<Inspection<'_>> {
    if data.len() > remaining
        || data.len() > LIMIT
        || data.len() % BLOCK != 0
        || remaining % BLOCK != 0
    {
        return None;
    }
    let hdu = layout::<true, IMAGE_DATA, UNSIGNED>(data, remaining, primary)?;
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
    let mut datasum = false;
    let table = hdu.kind == Kind::Table;
    let embedded = hdu.kind == Kind::Headerlet;
    let mut uncompressed = false;
    let mut formats = if table {
        vec![None; number(row(7), b"TFIELDS ")?]
    } else {
        Vec::new()
    };
    for card in header.chunks_exact(CARD) {
        let key: &[u8; 8] = card[..8].try_into().ok()?;
        match key {
            b"END     " => break,
            b"COMPRESS" if embedded => {
                if uncompressed || !super::fixed(card, b"COMPRESS=                    F") {
                    return None;
                }
                uncompressed = true;
            }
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
                let valid = if UNSIGNED {
                    let expected: &[u8] = match bitpix {
                        16 => b"32768",
                        32 => b"2147483648",
                        64 => b"9223372036854775808",
                        _ => return None,
                    };
                    exact_scale(card, expected)
                } else {
                    number(card, b"BZERO   ")? == 2147483648
                };
                if offset || !valid {
                    return None;
                }
                offset = true;
            }
            b"BSCALE  " => {
                let valid = if UNSIGNED {
                    exact_scale(card, b"1")
                } else {
                    number(card, b"BSCALE  ")? == 1
                };
                if scale || !valid {
                    return None;
                }
                scale = true;
            }
            b"DATASUM " if IMAGE_DATA => {
                let value = literal(card)?;
                if datasum
                    || value.len() > 10
                    || !value.as_bytes().iter().all(u8::is_ascii_digit)
                    || value.parse::<u32>().is_err()
                {
                    return None;
                }
                datasum = true;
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
    if scale != offset || (scale && (table || (!UNSIGNED && bitpix != 32) || rank == 0)) {
        return None;
    }
    // The default reader visits all HDUs when the primary is empty.
    // HST headerlets are opaque blocks here. They can never provide pixels.
    if embedded {
        if name != "HDRLET" || !uncompressed || dims[0] % BLOCK != 0 {
            return None;
        }
        return Some(Inspection {
            summary: (
                span,
                name,
                version,
                "NonstandardExtHDU",
                count,
                dims,
                String::new(),
            ),
            header: hdu.used,
            image: None,
        });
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
            16 if scale => "int16 (rescales to uint16)",
            16 => "int16",
            32 if scale => "int32 (rescales to uint32)",
            32 => "int32",
            64 if scale => "int64 (rescales to uint64)",
            64 => "int64",
            -32 => "float32",
            -64 => "float64",
            _ => return None,
        };
        (class, dtype.to_owned())
    };
    Some(Inspection {
        summary: (span, name, version, class, count, dims, format),
        header: hdu.used,
        image: (!table).then_some(Fields {
            bitpix,
            unsigned: scale,
            checksum,
            datasum,
        }),
    })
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

    fn unsigned(width: i16, scale: &str, zero: &str, tail: &str) -> Vec<u8> {
        header(&[
            PRIMARY[0],
            &format!("BITPIX  = {width:>20}"),
            "NAXIS   =                    2",
            "NAXIS1  =                    7",
            "NAXIS2  =                   12",
            "EXTEND  =                    T",
            &format!("BSCALE  = {scale:>20} / scale"),
            &format!("BZERO   = {zero:>20} / offset"),
            tail,
        ])
    }

    #[test]
    fn unsigned_locations_keep_the_exact_word_width() {
        for (width, offset) in [
            (16, "32768"),
            (32, "2147483648"),
            (64, "9223372036854775808"),
        ] {
            for scale in ["1", "1.", "1.0000000E+00", "1.0000000000000000"] {
                for suffix in ["", "."] {
                    let h = unsigned(width, scale, &format!("{offset}{suffix}"), "HISTORY pixels");
                    assert_eq!(
                        fits_unsigned_hdu(&h, 2 * BLOCK, true),
                        Some((2 * BLOCK, BLOCK, Some((width, vec![12, 7], true))))
                    );
                    assert!(fits_unsigned_hdu(&h, BLOCK, true).is_none());
                    assert!(fits_unsigned_hdu(&h, 2 * BLOCK + 1, true).is_none());
                    if width != 32 || scale != "1" || !suffix.is_empty() {
                        assert!(fits_delayed_image(&h, 2 * BLOCK, true).is_none());
                        assert!(fits_image_hdu(&h, 2 * BLOCK, true).is_none());
                        assert!(fits_info_hdu(&h, 2 * BLOCK, true).is_none());
                    }
                }
            }
        }
        let filter = "FILTER  = 'i'      '            / Filter description";
        let p = unsigned(16, "1.0000000E+00", "32768.", filter);
        assert_eq!(
            fits_unsigned_hdu(&p, 2 * BLOCK, true),
            Some((2 * BLOCK, BLOCK, Some((16, vec![12, 7], true))))
        );
    }

    #[test]
    fn reject_nearby_scale_words_blank_and_ambiguous_primed_filters() {
        for scale in [
            "",
            "0",
            "-1",
            "+1",
            "01",
            "1.1",
            "1.0000000000000001",
            "1E+01",
            "1.E-00",
            "1D+00",
            "1E+00E+00",
            "'1'",
            "1/",
            "1 0",
            "1.0 ",
            "1..",
        ] {
            let h = unsigned(16, scale, "32768", "COMMENT invalid");
            assert!(fits_unsigned_hdu(&h, 2 * BLOCK, true).is_none(), "{scale}");
        }
        for (width, offset) in [
            (16, "32767"),
            (16, "32768.00000000001"),
            (16, "32768.0E+01"),
            (16, "2147483648"),
            (32, "32768"),
            (64, "9223372036854775807"),
            (-32, "2147483648"),
            (8, "-128"),
        ] {
            let h = unsigned(width, "1", offset, "COMMENT offset");
            assert!(fits_unsigned_hdu(&h, 2 * BLOCK, true).is_none());
        }
        for tail in [
            "BSCALE  =                    1",
            "BZERO   =                32768",
            "BLANK   =                    0",
            "FILTER  = 'g'      'X",
            "FILTER  = 'g'      ' &",
            "FILTER  = '&'      '",
        ] {
            let h = unsigned(16, "1", "32768", tail);
            assert!(fits_unsigned_hdu(&h, 2 * BLOCK, true).is_none(), "{tail}");
        }
    }

    #[test]
    fn preserve_structural_state_in_fits_axis_order() {
        let primary = header(&PRIMARY);
        assert_eq!(
            fits_delayed_image(&primary, BLOCK, true),
            Some((BLOCK, BLOCK, 8, vec![], false, false, false))
        );
        for width in [8_i16, 16, 32, 64, -32, -64] {
            let pixel = format!("BITPIX  = {width:20}");
            let mut rows = vec![
                "XTENSION= 'IMAGE   '",
                pixel.as_str(),
                "NAXIS   =                    2",
                "NAXIS1  =                   15",
                "NAXIS2  =                   24",
                "PCOUNT  =                    0",
                "GCOUNT  =                    1",
                "CHECKSUM= 'hC6fiC3chC3chC3c'",
            ];
            assert_eq!(
                fits_delayed_image(&header(&rows), 2 * BLOCK, false),
                Some((2 * BLOCK, BLOCK, width, vec![15, 24], false, true, false))
            );
            rows.push("DATASUM = '4013982201'");
            assert_eq!(
                fits_delayed_image(&header(&rows), 2 * BLOCK, false),
                Some((2 * BLOCK, BLOCK, width, vec![15, 24], false, true, true))
            );
            rows.extend([
                "BSCALE  =                    1",
                "BZERO   =           2147483648",
            ]);
            assert_eq!(
                fits_delayed_image(&header(&rows), 2 * BLOCK, false),
                (width == 32).then(|| (2 * BLOCK, BLOCK, 32, vec![15, 24], true, true, true))
            );
            assert!(fits_delayed_image(&header(&rows), BLOCK, false).is_none());
        }
    }

    #[test]
    fn skip_nonimage_hdus_and_keep_terminal_offsets_bounded() {
        let table = header(&[
            "XTENSION= 'BINTABLE'",
            "BITPIX  =                    8",
            "NAXIS   =                    2",
            "NAXIS1  =                    8",
            "NAXIS2  =                    1",
            "PCOUNT  =                    0",
            "GCOUNT  =                    1",
            "TFIELDS =                    1",
            "TFORM1  = 'D       '",
        ]);
        assert!(fits_delayed_image(&table, 2 * BLOCK, false).is_none());
        assert!(fits_image_hdu(&table, 2 * BLOCK, false).is_some());
        let primary = header(&PRIMARY);
        for n in [0, BLOCK - 1, BLOCK + 1, LIMIT - 1] {
            assert!(fits_delayed_image(&primary, n, true).is_none());
        }
        assert!(fits_delayed_image(&primary, BLOCK, false).is_none());
        assert!(fits_delayed_image(&primary[..BLOCK - 1], BLOCK, true).is_none());
        let mut too_long = primary;
        too_long.resize(LIMIT + BLOCK, b' ');
        assert!(fits_delayed_image(&too_long, too_long.len(), true).is_none());
    }

    #[test]
    fn distinguish_empty_skippable_hdus_and_readable_images() {
        assert_eq!(
            fits_image_hdu(&header(&PRIMARY), BLOCK, true),
            Some((BLOCK, BLOCK, None))
        );
        let mut cards = TABLE.to_vec();
        cards.extend(["TFORM1  = 'D       '", "TFORM2  = 'J       '"]);
        assert_eq!(
            fits_image_hdu(&header(&cards), 3 * BLOCK, false),
            Some((3 * BLOCK, BLOCK, None))
        );
        for bitpix in [8i16, 16, 32, 64, -32, -64] {
            let bits = format!("BITPIX  = {bitpix:>20}");
            let mut h = vec![
                "XTENSION= 'IMAGE   '",
                &bits,
                "NAXIS   =                    3",
                "NAXIS1  =                   72",
                "NAXIS2  =                   40",
                "NAXIS3  =                    2",
                "PCOUNT  =                    0",
                "GCOUNT  =                    1",
            ];
            let span = BLOCK * (1 + 2 * usize::from(bitpix.unsigned_abs()) / 8);
            let image = header(&h);
            assert_eq!(
                fits_image_hdu(&image, span, false),
                Some((span, BLOCK, Some((bitpix, vec![2, 40, 72]))))
            );
            assert!(fits_image_hdu(&image, span - 1, false).is_none());
            assert!(fits_image_hdu(&image, span - BLOCK, false).is_none());
            assert!(fits_image_hdu(&image, span, true).is_none());
            if bitpix == 32 {
                h.extend([
                    "BSCALE  =                    1",
                    "BZERO   =           2147483648",
                ]);
                assert_eq!(
                    fits_image_hdu(&header(&h), span, false),
                    Some((span, BLOCK, None))
                );
            }
        }
    }

    #[test]
    fn image_only_forms_do_not_expand_the_summary_or_editable_grammar() {
        let sensor = [
            "SIMPLE  =                    T",
            "BITPIX  =                    8",
            "NAXIS   =                    1",
            "NAXIS1  =                    6",
        ];
        let raw = header(&sensor);
        assert!(fits_image_hdu(&raw, 2 * BLOCK, true).is_some());
        assert!(fits_image_hdu(&raw, 3 * BLOCK, true).is_none());
        assert!(fits_info_hdu(&raw, 2 * BLOCK, true).is_none());
        assert!(super::super::fits_local_header(&raw, 2 * BLOCK, 0).is_none());
        for (line, accepted) in [
            ("DATASUM = '4294967295'", true),
            ("DATASUM = '1       '", true),
            ("DATASUM = '4294967296'", false),
            ("DATASUM = '123.123 '", false),
            ("DATASUM =                    1", false),
        ] {
            let mut h = sensor.to_vec();
            h.extend(["EXTEND  =                    T", line]);
            let raw = header(&h);
            assert_eq!(fits_image_hdu(&raw, 2 * BLOCK, true).is_some(), accepted);
            assert!(fits_info_hdu(&raw, 2 * BLOCK, true).is_none());
            h.push(line);
            assert!(fits_image_hdu(&header(&h), 2 * BLOCK, true).is_none());
        }
        for (line, accepted) in [
            ("DP1     = 'NAXES: 2' / dimension", true),
            ("D2IM2   = 'AXIS.2: 1'", true),
            ("DP2     = 'EXTVER: 2'", true),
            ("DP1     = 'NAXES: 0'", false),
            ("DP3     = 'NAXES: 2'", false),
            ("D2IM1   = 'AXIS.2: 3'and more", false),
            ("D2IM2   = 'AXIS.1: 4&'", false),
        ] {
            let raw = header(&[
                "XTENSION= 'IMAGE   '",
                "BITPIX  =                    8",
                "NAXIS   =                    1",
                "NAXIS1  =                    6",
                "PCOUNT  =                    0",
                "GCOUNT  =                    1",
                line,
            ]);
            assert_eq!(fits_image_hdu(&raw, 2 * BLOCK, false).is_some(), accepted);
            assert!(fits_info_hdu(&raw, 2 * BLOCK, false).is_none());
        }
    }

    #[test]
    fn opaque_headerlet_is_only_skippable() {
        let mut h = [
            "XTENSION= 'HDRLET  '",
            "BITPIX  =                    8",
            "NAXIS   =                    1",
            "NAXIS1  =                 5760",
            "PCOUNT  =                    0",
            "GCOUNT  =                    1",
            "COMPRESS=                    F",
            "EXTNAME = 'HDRLET  '",
        ];
        let raw = header(&h);
        assert_eq!(
            fits_image_hdu(&raw, 3 * BLOCK, false),
            Some((3 * BLOCK, BLOCK, None))
        );
        assert!(fits_info_hdu(&raw, 3 * BLOCK, false).is_none());
        for (i, line) in [
            (0, "XTENSION= 'OTHER   '"),
            (1, "BITPIX  =                   16"),
            (3, "NAXIS1  =                 5759"),
            (6, "COMPRESS=                    T"),
            (7, "EXTNAME = 'ANOTHER '"),
        ] {
            let old = h[i];
            h[i] = line;
            assert!(fits_image_hdu(&header(&h), 5 * BLOCK, false).is_none());
            h[i] = old;
        }
    }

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
