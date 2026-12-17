//! Recognize a subset of Astropy 7.2.4's Generic/FITS grammar, without
//! touching the live unit registry. The caller evaluates with Astropy.
use pyo3::prelude::*;
use pyo3::types::{PyList, PyString, PyTuple};

type Factor = (String, Option<i16>);
type Product = Vec<Factor>;
type Expression = (Option<String>, Product, Product);

fn spaces(s: &str) -> &str {
    s.trim_matches(' ')
}

fn product(mut s: &str) -> Option<Product> {
    s = spaces(s);
    if let Some(inner) = s.strip_prefix('(') {
        s = spaces(inner.strip_suffix(')')?);
    }
    let mut terms = vec![];
    loop {
        if terms.len() == 16 {
            return None;
        }
        let end = s
            .bytes()
            .take_while(|c| c.is_ascii_alphabetic() || *c == b'_')
            .count();
        if end == 0 {
            return None;
        }
        let (word, rest) = s.split_at(end);
        if matches!(word, "sqrt" | "ln" | "exp" | "log" | "mag" | "dB" | "dex") {
            return None;
        }
        s = rest;
        let after = s.trim_start_matches(' ');
        let explicit = after.strip_prefix("**").or_else(|| after.strip_prefix('^'));
        let mut power = None;
        if explicit.is_some() || matches!(s.as_bytes().first(), Some(b'0'..=b'9' | b'+' | b'-')) {
            let value = explicit.map_or(s, |v| v.trim_start_matches(' '));
            let parens = value.starts_with('(');
            let value = value.strip_prefix('(').unwrap_or(value);
            let number = value.strip_prefix(['+', '-']).unwrap_or(value);
            let digits = number.bytes().take_while(u8::is_ascii_digit).count();
            if !(1..=2).contains(&digits) {
                return None;
            }
            power = Some(value[..value.len() - number.len() + digits].parse().ok()?);
            s = &number[digits..];
            if parens {
                s = s.strip_prefix(')')?;
            }
        }
        terms.push((word.to_owned(), power));
        if s.is_empty() {
            return Some(terms);
        }
        let tail = s.trim_start_matches(' ');
        if let Some(rest) = tail.strip_prefix('*') {
            s = rest.trim_start_matches(' ');
        } else if s.len() != tail.len() {
            s = tail;
        } else {
            return None;
        }
    }
}

fn exponent(s: &str) -> bool {
    let digits = s.strip_prefix(['+', '-']).unwrap_or(s);
    (1..=2).contains(&digits.len()) && digits.bytes().all(|v| v.is_ascii_digit())
}

fn factor(s: &str, fits: bool) -> Option<(&str, &str)> {
    let end = s.find([' ', '/'])?;
    let (number, rest) = s.split_at(end);
    let accepted = if let Some(power) = number.strip_prefix("10**") {
        let x = if let Some(inner) = power.strip_prefix('(') {
            inner.strip_suffix(')')?
        } else {
            power
        };
        exponent(x)
    } else if number.starts_with("10-") || number.starts_with("10+") {
        exponent(&number[2..])
    } else if !fits {
        if let Some((mantissa, power)) = number.split_once(['e', 'E']) {
            let decimal =
                |v: &str| (1..=9).contains(&v.len()) && v.bytes().all(|b| b.is_ascii_digit());
            let valid = match mantissa.split_once('.') {
                Some((a, b)) => decimal(a) && decimal(b),
                None => decimal(mantissa),
            };
            valid && exponent(power) && mantissa.bytes().any(|x| x != b'0' && x != b'.')
        } else {
            // UINT followed by '(' enters the power-of-ten grammar.
            number == "1" && !spaces(rest).starts_with('(')
        }
    } else {
        false
    };
    accepted.then(|| (number, spaces(rest)))
}

#[pyfunction]
pub(crate) fn unit_expression(text: &str, fits: bool) -> Option<Expression> {
    if text.len() > 256 || !text.is_ascii() {
        return None;
    }
    let text = spaces(text);
    let (scale, text) = if text.as_bytes().first()?.is_ascii_digit() {
        let (value, rest) = factor(text, fits)?;
        (Some(value.to_owned()), rest)
    } else {
        (None, text)
    };
    let (top, bottom) = match text.split_once('/') {
        None => return Some((scale, product(text)?, vec![])),
        Some((a, b)) => (spaces(a), spaces(b)),
    };
    let rhs = product(bottom)?;
    if top.is_empty() {
        // inverse_unit accepts one expression, possibly a grouped product.
        return (rhs.len() == 1 || bottom.starts_with('(')).then_some((scale, vec![], rhs));
    }
    Some((scale, product(top)?, rhs))
}

// Astropy lowercases each candidate with Python, and tries a singular
// before difflib. SequenceMatcher cannot match more occurrences of any
// character than are present in both strings. Keep everything that can
// reach its 0.8 cutoff, including ties, and let Python rank the survivors.
fn possible(query: &str, candidate: &str, counts: &[u8; 128]) -> bool {
    if query.strip_suffix('s') == Some(candidate) {
        return true;
    }
    let n = candidate.chars().count();
    if 5 * query.len().min(n) < 2 * (query.len() + n) {
        return false;
    }
    let mut remaining = *counts;
    let mut matched = 0;
    for b in candidate.bytes().filter(u8::is_ascii) {
        let k = &mut remaining[b as usize];
        if *k > 0 {
            *k -= 1;
            matched += 1;
        }
    }
    5 * matched >= 2 * (query.len() + n)
}

/// Only candidate names matter to did_you_mean. Keeping the old tuple
/// alive precludes address reuse. Do not call custom key equality.
#[pyfunction]
pub(crate) fn unit_keys_match(old: &Bound<'_, PyTuple>, current: &Bound<'_, PyTuple>) -> bool {
    old.len() == current.len()
        && old
            .as_slice()
            .iter()
            .zip(current.as_slice())
            .all(|(a, b)| a.is(b))
}

#[pyfunction]
pub(crate) fn unit_candidates(query: &str, lower: &Bound<'_, PyList>) -> Option<Vec<usize>> {
    if !query.is_ascii() || query.is_empty() || query.len() > 128 || lower.len() > 8192 {
        return None;
    }
    let mut counts = [0; 128];
    for b in query.bytes() {
        counts[b as usize] += 1;
    }
    let mut keep = Vec::new();
    for (i, item) in lower.iter().enumerate() {
        let name = item.cast_exact::<PyString>().ok()?.to_str().ok()?;
        if name.len() > 256 {
            return None;
        }
        if possible(query, name, &counts) {
            keep.push(i);
        }
    }
    Some(keep)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn signs_and_association() {
        let (factor, a, b) = unit_expression(" W * m^2 / (s**(-2) Hz) ", false).unwrap();
        assert!(factor.is_none());
        assert_eq!(a, vec![("W".into(), None), ("m".into(), Some(2))]);
        assert_eq!(b, vec![("s".into(), Some(-2)), ("Hz".into(), None)]);
        assert_eq!(
            unit_expression("1 / (s cm2)", false).unwrap().0.as_deref(),
            Some("1")
        );
        assert!(unit_expression("1 / (s cm2)", true).is_none());
        assert!(unit_expression("10**(-17) erg / (s cm2)", true).is_some());
        assert!(unit_expression("1.0e-17 erg / (s cm2)", false).is_some());
        assert!(unit_expression("1e-17 / s", true).is_none());
        assert!(unit_expression("1 (m)", false).is_none());
    }

    #[test]
    fn declines_other_grammars() {
        for s in [
            "",
            " ",
            " / ",
            "1/cm2 s",
            "m / s / K",
            "s-",
            "m.S",
            "cm**",
            "m2e3",
            "m***2",
            "m**(-)",
            "m^100",
            "m^+2.",
            "℃",
            "(s/m)",
            "log(m)",
        ] {
            assert!(unit_expression(s, false).is_none(), "{s}");
        }
        assert!(unit_expression(&"m ".repeat(17), false).is_none());
        assert!(unit_expression(&"m".repeat(257), false).is_none());
    }

    #[test]
    fn singular_cutoff_and_multiset() {
        let check = |a: &str, b: &str| {
            let mut c = [0; 128];
            for v in a.bytes() {
                c[v as usize] += 1;
            }
            possible(a, b, &c)
        };
        assert!(check("as", "a"));
        assert!(check("alpha", "alphx"));
        assert!(check("alpha", "alphµ"));
        assert!(!check("abbbb", "aaabb"));
        assert!(!check("abcdefgh", "abcd"));
    }
}
