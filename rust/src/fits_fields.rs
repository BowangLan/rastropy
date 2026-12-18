//! Scan one ordinary scalar FITS card. Leave general FITS syntax and errors to
//! Astropy. Integer and floating-point conversion still use CPython.
use pyo3::prelude::*;
use std::borrow::Cow;

// Keyword, conversion, token to convert, cached value spelling and comment.
type Fields<'a> = (&'a str, &'static str, Cow<'a, str>, &'a str, &'a str);

fn unsigned(s: &str) -> &str {
    s.strip_prefix(['+', '-']).unwrap_or(s)
}

fn digits(s: &str) -> bool {
    s.bytes().all(|b| b.is_ascii_digit())
}

fn scalar(image: &str) -> Option<Fields<'_>> {
    if image.len() != 80 || !image.bytes().all(|b| (32..=126).contains(&b)) {
        return None;
    }
    let key = super::fits_image::standard(image)?;
    if matches!(key, "" | "COMMENT" | "HISTORY" | "END" | "CONTINUE") {
        return None;
    }
    let text = image[10..].trim_matches(' ');
    let (kind, value, spelling, tail) = if let Some(rest) = text.strip_prefix('\'') {
        // Astropy's nonempty-string alternative precedes the empty one.
        // With ''/' it consumes the slash and closes at the third quote.
        // Let Astropy resolve any extra quote, even one after the separator.
        let len = rest.find('\'')?;
        let (spelling, tail) = text.split_at(len + 2);
        if tail.contains('\'') {
            return None;
        }
        ("str", Cow::Borrowed(&rest[..len]), spelling, tail)
    } else {
        let (head, tail) = text.split_at(text.find('/').unwrap_or(text.len()));
        let token = head.trim_end_matches(' ');
        if matches!(token, "T" | "F") {
            ("bool", Cow::Borrowed(token), token, tail)
        } else {
            let body = unsigned(token);
            let exp = body.find(['e', 'E', 'd', 'D']);
            let mantissa = match exp {
                Some(pos) => {
                    let power = unsigned(&body[pos + 1..]);
                    if power.is_empty() || !digits(power) {
                        return None;
                    }
                    &body[..pos]
                }
                None => body,
            };
            let real = if let Some((l, r)) = mantissa.split_once('.') {
                if (l.is_empty() && r.is_empty()) || !digits(l) || !digits(r) {
                    return None;
                }
                true
            } else {
                if mantissa.is_empty() || !digits(mantissa) {
                    return None;
                }
                exp.is_some()
            };
            let value = if token.contains(['d', 'D']) {
                Cow::Owned(token.replace(['d', 'D'], "E"))
            } else {
                Cow::Borrowed(token)
            };
            // Astropy's permissive numeric regex includes the spaces before
            // the slash in the value group only when there is no exponent.
            let spelling = if exp.is_none() { head } else { token };
            (if real { "float" } else { "int" }, value, spelling, tail)
        }
    };
    let tail = tail.trim_start_matches(' ');
    let comment = if tail.is_empty() {
        ""
    } else {
        tail.strip_prefix('/')?.trim_start_matches(' ')
    };
    Some((key, kind, value, spelling, comment))
}

#[pyfunction]
pub fn fits_card_fields(image: &[u8]) -> Option<Fields<'_>> {
    if image.len() != 80 {
        return None;
    }
    scalar(std::str::from_utf8(image).ok()?)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn value_spelling_and_slashes() {
        for (input, kind, value, raw) in [
            ("'a/b  '", "str", "a/b  ", "'a/b  '"),
            ("''", "str", "", "''"),
            ("F", "bool", "F", "F"),
            ("+007", "int", "+007", "+007   "),
            ("-0.", "float", "-0.", "-0.   "),
            ("-.3d-02", "float", "-.3E-02", "-.3d-02"),
        ] {
            let image = format!("{:80}", format!("X       = {input}   /  /test"));
            let fields = fits_card_fields(image.as_bytes()).unwrap();
            assert_eq!(fields, ("X", kind, Cow::Borrowed(value), raw, "/test"));
        }
    }

    #[test]
    fn invalid_lengths_bytes_and_ambiguous_forms() {
        for n in 0..=161 {
            let mut image = b"PIXEL   = 1".to_vec();
            image.resize(n, b' ');
            assert_eq!(fits_card_fields(&image).is_some(), n == 80);
        }
        for i in 0..80 {
            for b in (0..32).chain(127..=255) {
                let mut image = [b' '; 80];
                image[..15].copy_from_slice(b"KEY     = 0 / x");
                image[i] = b;
                assert!(fits_card_fields(&image).is_none());
            }
        }
        for s in [
            "",
            "+",
            ".",
            "1E",
            "2D-",
            "2.2.2",
            "T B",
            "''x",
            "''/'   / c",
            "'a''b'",
            "'AXIS.1: 2'",
            "1e2D2",
            "(1, 2)",
            "1 2",
        ] {
            assert!(scalar(&format!("{:80}", format!("TEST    = {s}"))).is_none());
        }
    }
}
