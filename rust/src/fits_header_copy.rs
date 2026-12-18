//! Shallow card copies for fits.Header.copy. Each occurrence gets a distinct
//! object, even when several positions in the source refer to the same card.
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PyString, PyType};

fn normalized(key: &str) -> bool {
    key.len() <= 8
        && key
            .bytes()
            .all(|b| b.is_ascii_uppercase() || b.is_ascii_digit() || matches!(b, b'_' | b'-'))
}

type HeaderParts<'py> = (Bound<'py, PyList>, Bound<'py, PyDict>);

#[pyfunction]
pub fn fits_header_copy<'py>(
    py: Python<'py>,
    cards: &Bound<'py, PyList>,
    kind: &Bound<'py, PyType>,
) -> PyResult<Option<HeaderParts<'py>>> {
    if !cards.is_exact_instance_of::<PyList>() || !(8..=262_144).contains(&cards.len()) {
        return Ok(None);
    }

    let state = pyo3::intern!(py, "__dict__");
    let keyword = pyo3::intern!(py, "_keyword");
    let field = pyo3::intern!(py, "_field_specifier");
    let indices = PyDict::new(py);
    let mut rows = Vec::with_capacity(cards.len());
    for (idx, src) in cards.iter().enumerate() {
        if !src.get_type().is(kind) {
            return Ok(None);
        }
        let obj = src.getattr(state)?;
        let Ok(attrs) = obj.cast_into_exact::<PyDict>() else {
            return Ok(None);
        };
        if attrs.len() > 32 || !attrs.get_item(field)?.is_some_and(|v| v.is_none()) {
            return Ok(None);
        }
        for (name, _) in attrs.iter() {
            let Ok(s) = name.cast_exact::<PyString>() else {
                return Ok(None);
            };
            if !s.to_str().is_ok_and(|k| !k.starts_with("__")) {
                return Ok(None);
            }
        }
        let Some(key) = attrs.get_item(keyword)? else {
            return Ok(None);
        };
        let Ok(s) = key.cast_exact::<PyString>() else {
            return Ok(None);
        };
        if !s.to_str().is_ok_and(normalized) {
            return Ok(None);
        }
        match indices.get_item(s)? {
            Some(positions) => positions.cast::<PyList>()?.append(idx)?,
            None => indices.set_item(s, PyList::new(py, [idx])?)?,
        }
        rows.push(attrs);
    }

    // Accepted Card classes use object.__new__ and have no slots or copy
    // hooks. CPython's copy._reconstruct updates the new instance dictionary.
    let new = kind.getattr(pyo3::intern!(py, "__new__"))?;
    let copies = PyList::empty(py);
    for attrs in rows {
        let dst = new.call1((kind,))?;
        dst.getattr(state)?
            .cast::<PyDict>()?
            .update(attrs.as_mapping())?;
        copies.append(dst)?;
    }
    Ok(Some((copies, indices)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn canonical_keyword_alphabet_and_lengths() {
        for i in 0..=255 {
            let c = char::from(i);
            let expected = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_".contains(c);
            for p in 0..8 {
                let s = format!("{}{}{}", "Z".repeat(p), c, "0".repeat(7 - p));
                assert_eq!(normalized(&s), expected);
            }
        }
        for n in 0..100 {
            assert_eq!(normalized(&"A".repeat(n)), n <= 8);
        }
    }
}
