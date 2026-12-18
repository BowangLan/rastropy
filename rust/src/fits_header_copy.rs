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
// Strip removes only the first occurrence of each structural keyword.
// In particular THEAP without a suffix and TTYPE01 are not in the loops.
fn structural(key: &str, axes: usize, fields: usize) -> bool {
    if matches!(
        key,
        "SIMPLE"
            | "XTENSION"
            | "BITPIX"
            | "NAXIS"
            | "EXTEND"
            | "PCOUNT"
            | "GCOUNT"
            | "GROUPS"
            | "BSCALE"
            | "BZERO"
            | "TFIELDS"
    ) {
        return true;
    }
    let base = key.trim_end_matches(|b: char| b.is_ascii_digit());
    let count = match base {
        "NAXIS" => axes,
        "TFORM" | "TSCAL" | "TZERO" | "TNULL" | "TTYPE" | "TUNIT" | "TDISP" | "TDIM" | "THEAP"
        | "TBCOL" => fields,
        _ => return false,
    };
    let suffix = &key[base.len()..];
    !suffix.starts_with('0') && suffix.parse::<usize>().is_ok_and(|n| n <= count)
}

// Return the number of survivors and replace each keep marker by its exclusive
// rank. A removed card keeps the sentinel at every stage.
const REMOVED: usize = usize::MAX;
fn rank(rows: &mut [usize]) -> usize {
    let mut next = 0;
    for item in rows {
        if *item != REMOVED {
            *item = next;
            next += 1;
        }
    }
    next
}

/// One compaction for a standard Header. Validate the complete old index and
/// stage all survivors before changing any caller-owned list. Keep the GIL.
#[pyfunction]
#[pyo3(signature=(cards, indices, kind, axes, fields, selection=None))]
pub fn fits_header_compact<'py>(
    py: Python<'py>,
    cards: &Bound<'py, PyList>,
    indices: &Bound<'py, PyDict>,
    kind: &Bound<'py, PyType>,
    axes: usize,
    fields: usize,
    selection: Option<Vec<usize>>,
) -> PyResult<Option<usize>> {
    use pyo3::types::PyInt;
    let n = cards.len();
    if !(16..=262_144).contains(&n)
        || !cards.is_exact_instance_of::<PyList>()
        || indices.len() > n
        || axes > 999
        || fields > 999
    {
        return Ok(None);
    }
    let strip = selection.is_none();
    let mut rows = vec![0usize; n];
    if let Some(positions) = selection {
        for at in positions {
            if at >= n || rows[at] == REMOVED {
                return Ok(None);
            }
            rows[at] = REMOVED;
        }
    }
    let keyword = pyo3::intern!(py, "_keyword");
    let field = pyo3::intern!(py, "_field_specifier");
    let mut groups = Vec::with_capacity(indices.len());
    let mut original = Vec::with_capacity(n);
    let mut seen = vec![false; n];
    for (key, value) in indices.iter() {
        let (Ok(s), Ok(items)) = (
            key.cast_exact::<PyString>(),
            value.cast_into_exact::<PyList>(),
        ) else {
            return Ok(None);
        };
        let Ok(name) = s.to_str() else {
            return Ok(None);
        };
        if !normalized(name) || items.is_empty() || items.len() > n - original.len() {
            return Ok(None);
        }
        let start = original.len();
        for position in items.iter() {
            let Ok(num) = position.cast_exact::<PyInt>() else {
                return Ok(None);
            };
            let Ok(i) = num.extract::<usize>() else {
                return Ok(None);
            };
            if i >= n || seen[i] || (original.len() > start && i <= original[original.len() - 1]) {
                return Ok(None);
            }
            let card = cards.get_item(i)?;
            if !card.get_type().is(kind) {
                return Ok(None);
            }
            let Ok(actual) = card.getattr(keyword) else {
                return Ok(None);
            };
            if !actual
                .cast_exact::<PyString>()
                .is_ok_and(|v| v.to_str().is_ok_and(|x| x == name))
                || !card.getattr(field).is_ok_and(|v| v.is_none())
            {
                return Ok(None);
            }
            seen[i] = true;
            original.push(i);
        }
        if strip && structural(name, axes, fields) {
            rows[original[start]] = REMOVED;
        }
        groups.push((key, items, start..original.len()));
    }
    if original.len() != n {
        return Ok(None);
    }
    let keep = rank(&mut rows);
    if keep == n {
        return Ok(Some(0));
    }
    let survivors = PyList::empty(py);
    for (card, &to) in cards.iter().zip(&rows) {
        if to != REMOVED {
            survivors.append(card)?;
        }
    }
    let mut edits = Vec::with_capacity(groups.len());
    for (key, items, range) in groups {
        let old = &original[range];
        if rows[*old.last().unwrap()] == *old.last().unwrap() {
            continue;
        }
        let mut shifted = Vec::new();
        for &i in old {
            if rows[i] != REMOVED {
                shifted.push(rows[i]);
            }
        }
        let replacement = if shifted.is_empty() {
            None
        } else {
            Some(PyList::new(py, shifted)?)
        };
        edits.push((key, items, replacement));
    }
    for (key, items, replace) in edits {
        if let Some(new) = replace {
            items.set_slice(0, items.len(), &new)?;
        } else {
            items.del_slice(0, items.len())?;
            indices.del_item(key)?;
        }
    }
    cards.set_slice(0, n, &survivors)?;
    Ok(Some(n - keep))
}

#[cfg(test)]
mod compaction_tests {
    use super::*;
    #[test]
    fn first_match_names() {
        for fields in [0, 1, 2, 98, 99, 100, 998, 999] {
            for n in 0..=1000 {
                for base in [
                    "TFORM", "TSCAL", "TZERO", "TNULL", "TTYPE", "TUNIT", "TDISP", "TDIM", "THEAP",
                    "TBCOL",
                ] {
                    assert_eq!(
                        structural(&format!("{base}{n}"), 2, fields),
                        n > 0 && n <= fields
                    );
                    assert!(!structural(&format!("{base}0{n}"), 2, fields));
                }
                assert_eq!(
                    structural(&format!("NAXIS{n}"), 2, fields),
                    n == 1 || n == 2
                );
            }
        }
        for name in [
            "THEAP", "TDIM", "TTYPE", "NAXIS-1", "TTYPE+1", "BUNIT", "TCTYP1", "TFORM1A",
        ] {
            assert!(!structural(name, 999, 999));
        }
    }
    #[test]
    fn all_small_removals() {
        for len in 0..=15 {
            for pattern in 0..(1u32 << len) {
                let mut rows: Vec<_> = (0..len)
                    .map(|i| if (pattern >> i) & 1 == 1 { REMOVED } else { 0 })
                    .collect();
                let count = rank(&mut rows);
                assert_eq!(count, len - pattern.count_ones() as usize);
                for (i, &r) in rows.iter().enumerate() {
                    let deleted = (pattern & ((1 << i) - 1)).count_ones() as usize;
                    assert_eq!(
                        r,
                        if (pattern >> i) & 1 == 1 {
                            REMOVED
                        } else {
                            i - deleted
                        }
                    );
                }
            }
        }
    }
}
