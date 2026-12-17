//! Decode only conventional string-valued binary-table definitions.
//! The caller checks the live header index and commits lazy values only
//! after Astropy has accepted every format, dimension and display option.

use pyo3::prelude::*;

type Field<'a> = (usize, &'a str, &'static str, &'a str, &'a str);

fn numeric(form: &str) -> bool {
    let Some((code, repeat)) = form.as_bytes().split_last() else {
        return false;
    };
    matches!(code, b'B' | b'I' | b'J' | b'K' | b'E' | b'D' | b'C' | b'M')
        && (repeat.is_empty()
            || (repeat.len() <= 8 && repeat[0] != b'0' && repeat.iter().all(u8::is_ascii_digit)))
}

fn decode(data: &[u8], count: usize) -> Option<Vec<Field<'_>>> {
    if !(1..=999).contains(&count)
        || !(2 * count * 80..=5 * count * 80).contains(&data.len())
        || data.len() % 80 != 0
        || !data.iter().all(|x| (32..=126).contains(x))
    {
        return None;
    }
    let mut seen = vec![0_u8; count];
    let mut result = Vec::with_capacity(data.len() / 80);
    for bytes in data.chunks_exact(80) {
        // ASCII check above establishes all slicing boundaries.
        let image = std::str::from_utf8(bytes).ok()?;
        let key = image[..8].trim_end();
        let split = key.find(|ch: char| ch.is_ascii_digit())?;
        let (label, number) = key.split_at(split);
        let (attr, bit) = match label {
            "TTYPE" => ("name", 1),
            "TFORM" => ("format", 2),
            "TUNIT" => ("unit", 4),
            "TDISP" => ("disp", 8),
            "TDIM" => ("dim", 16),
            _ => return None,
        };
        if number.starts_with('0') || !number.bytes().all(|v| v.is_ascii_digit()) {
            return None;
        }
        let idx = number.parse::<usize>().ok()?.checked_sub(1)?;
        let mask = seen.get_mut(idx)?;
        if *mask & bit != 0 {
            return None;
        }
        *mask |= bit;
        let tail = image[8..].strip_prefix("= '")?;
        let (raw, comment) = tail.split_once('\'')?;
        let after = comment.trim_start();
        let value = raw.trim_end();
        if (!after.is_empty() && !after.starts_with('/'))
            || raw.contains(": ")
            || value.ends_with('&')
            || value.is_empty()
        {
            return None;
        }
        if label == "TTYPE"
            && !value
                .bytes()
                .all(|c| c.is_ascii_alphanumeric() || c == b'_')
        {
            return None;
        }
        if label == "TFORM" && !numeric(value) {
            return None;
        }
        let quoted = &image[10..12 + raw.len()];
        result.push((idx, key, attr, raw, quoted));
    }
    seen.iter().all(|mask| mask & 3 == 3).then_some(result)
}

#[pyfunction]
pub fn fits_column_cards(data: &[u8], count: usize) -> Option<Vec<Field<'_>>> {
    decode(data, count)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn cards(values: &[&str]) -> String {
        values.iter().map(|v| format!("{v:<80}")).collect()
    }

    #[test]
    fn order_raw_spelling_and_dimensions() {
        let images = cards(&[
            "TFORM2  = '96E     ' / vector",
            "TTYPE1  = 'X' / coordinate",
            "TDIM2   = '(6,16)'",
            "TUNIT1  = 'deg     '",
            "TFORM1  = '1D'",
            "TTYPE2  = 'MASK_123'",
        ]);
        let fields = decode(images.as_bytes(), 2).unwrap();
        assert_eq!(fields[0], (1, "TFORM2", "format", "96E     ", "'96E     '"));
        assert_eq!(fields[1], (0, "TTYPE1", "name", "X", "'X'"));
        assert_eq!(fields[2].3, "(6,16)");
        assert_eq!(fields[3].3, "deg     ");
        assert_eq!(fields[5].3, "MASK_123");
    }

    #[test]
    fn reject_before_publication() {
        let name = "TTYPE1  = 'x'";
        let form = "TFORM1  = 'D'";
        for bad in [
            "TTYPE1  = 'again'",
            "TUNIT1  = 's: 1'",
            "TUNIT01 = 's'",
            "TDISP1  = 'x'1",
            "TTYPE2  = 'next'",
            "TUNIT1  = 'x''y'",
            "TUNIT1  = 'next&'",
            "TZERO1  = 1",
            "TNULL1  = '0'",
        ] {
            assert!(
                decode(cards(&[name, form, bad]).as_bytes(), 1).is_none(),
                "{bad}"
            );
        }
        for bad in ["0D", "01D", "L", "X", "P", "QE(9)", "S", "-D", "d", "J1"] {
            assert!(decode(cards(&[name, &format!("TFORM1  = '{bad}'")]).as_bytes(), 1).is_none());
        }
        let data = cards(&[name, form]);
        for end in 0..data.len() {
            assert!(decode(&data.as_bytes()[..end], 1).is_none());
        }
        assert!(decode(data.as_bytes(), usize::MAX).is_none());
    }
}
