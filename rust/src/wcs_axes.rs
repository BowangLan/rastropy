//! WCSLIB still selects the axes and normalizes the linear coefficients.
//! Keep no projection state between calls.

use numpy::{PyArray1, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::{
    exceptions::PyValueError,
    prelude::*,
    types::{PyBool, PyDict, PyInt, PyList, PyString},
};

const TAGS: [&str; 4] = ["axis0", "axis1", "axis2", "axis3"];

fn scales(cdelt: &[f64], pc: &[f64]) -> Option<[f64; 4]> {
    let n = cdelt.len();
    if !(2..=4).contains(&n)
        || pc.len() != n * n
        || !cdelt.iter().chain(pc).all(|v| {
            let a = v.abs();
            a == 0. || (1e-60..=1e60).contains(&a)
        })
    {
        return None;
    }
    // diag(cdelt) @ pc has one possibly nonzero term per entry.
    // A sign change on zero is erased by squaring. At most four rows
    // means NumPy reduces the squared matrix in row order.
    let mut norms = [0.0; 4];
    for (s, row) in cdelt.iter().zip(pc.chunks_exact(n)) {
        for (out, val) in norms.iter_mut().zip(row) {
            let x = s * val;
            *out += x * x;
        }
    }
    for x in &mut norms[..n] {
        *x = x.sqrt();
    }
    Some(norms)
}

#[pyfunction]
pub fn wcs_pixel_scales<'py>(
    py: Python<'py>,
    cdelt: PyReadonlyArray1<'py, f64>,
    pc: PyReadonlyArray2<'py, f64>,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    let n = cdelt.len();
    if !cdelt.is_c_contiguous()
        || !pc.is_c_contiguous()
        || !cdelt.dtype().is(numpy::dtype::<f64>(py))
        || !pc.dtype().is(numpy::dtype::<f64>(py))
        || cdelt.data().align_offset(8) != 0
        || pc.data().align_offset(8) != 0
    {
        return Err(PyValueError::new_err(
            "expected aligned native WCS coefficients",
        ));
    }
    if !(2..=4).contains(&n)
        || pc.shape() != [n, n]
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let Some(norms) = scales(cdelt.as_slice()?, pc.as_slice()?) else {
        return Ok(None);
    };
    // Allocate through NumPy just like np.sqrt, including flags and base.
    let result = PyArray1::zeros(py, n, false);
    result
        .readwrite()
        .as_slice_mut()?
        .copy_from_slice(&norms[..n]);
    Ok(Some(result))
}

fn keys(d: &Bound<'_, PyDict>, names: &[&str]) -> bool {
    d.is_exact_instance_of::<PyDict>()
        && d.len() == names.len()
        && d.iter().zip(names).all(|((key, _), name)| {
            key.cast_exact::<PyString>()
                .is_ok_and(|s| s.to_str().ok() == Some(*name))
        })
}

type Components<'py> = (Bound<'py, PyDict>, Bound<'py, PyAny>);

#[pyfunction]
pub fn wcs_celestial_components<'py>(
    py: Python<'py>,
    state: &Bound<'py, PyDict>,
    wcs: &Bound<'py, PyAny>,
    selector: i32,
) -> PyResult<Option<Components<'py>>> {
    // Check all metadata before touching WCSLIB. Any non-default state
    // can contain aliases, custom copiers or observable callbacks.
    if !keys(
        state,
        &[
            "_preserve_units",
            "_init_kwargs",
            "naxis",
            "_naxis",
            "_pixel_bounds",
        ],
    ) {
        return Ok(None);
    }
    let preserve = state.get_item("_preserve_units")?.unwrap();
    let kwargs = state.get_item("_init_kwargs")?.unwrap();
    let axes = state.get_item("naxis")?.unwrap();
    let lengths = state.get_item("_naxis")?.unwrap();
    let (Ok(init), Ok(dims)) = (
        kwargs.cast_exact::<PyDict>(),
        lengths.cast_exact::<PyList>(),
    ) else {
        return Ok(None);
    };
    let n = dims.len();
    if !(2..=4).contains(&n)
        || !preserve.is(PyBool::new(py, false))
        || !state.get_item("_pixel_bounds")?.unwrap().is_none()
        || !keys(init, &["keysel", "colsel", "preserve_units"])
        || !init.get_item("keysel")?.unwrap().is_none()
        || !init.get_item("colsel")?.unwrap().is_none()
        || !init.get_item("preserve_units")?.unwrap().is(&preserve)
        || !axes.is_exact_instance_of::<PyInt>()
        || axes.extract::<usize>().ok() != Some(n)
    {
        return Ok(None);
    }
    let mut shape = false;
    for dim in dims.iter() {
        if !dim.is_exact_instance_of::<PyInt>() {
            return Ok(None);
        }
        let Ok(length) = dim.extract::<usize>() else {
            return Ok(None);
        };
        shape |= length != 0;
    }
    if wcs.getattr("naxis")?.extract::<usize>()? != n {
        return Ok(None);
    }

    // As in WCS.sub, temporarily tag the copy. WCSLIB's selection uses
    // CTYPE and returns the tags in its own axis order. No CNAME from the
    // input is ever overwritten, including empty or duplicated names.
    let clone = wcs.call_method1("__deepcopy__", (PyDict::new(py),))?;
    clone.setattr("cname", PyList::new(py, &TAGS[..n])?)?;
    let sub = clone.call_method1("sub", (vec![selector],))?;
    let nout: usize = sub.getattr("naxis")?.extract()?;
    let retained = sub.getattr("cname")?;
    let original = wcs.getattr("cname")?;
    let names = PyList::empty(py);
    let selected = PyList::empty(py);
    for k in 0..nout {
        let marker = retained.get_item(k)?;
        let label = marker.cast::<PyString>()?.to_str()?;
        if let Some(i) = TAGS[..n].iter().position(|&t| t == label) {
            names.append(original.get_item(i)?)?;
            selected.append(dims.get_item(i)?)?;
        } else {
            names.append("")?;
            selected.append(py.None())?;
        }
    }
    sub.setattr("cname", names)?;
    let copied = state.copy()?;
    copied.set_item("_init_kwargs", init.copy()?)?;
    copied.set_item("naxis", nout)?;
    // Astropy leaves _naxis unchanged when pixel_shape is None, even
    // when a spectral axis was dropped from a zero-length source shape.
    copied.set_item(
        "_naxis",
        if shape {
            selected
        } else {
            dims.get_slice(0, n)
        },
    )?;
    Ok(Some((copied, sub)))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn projection_scales_preserve_column_order() {
        assert_eq!(
            scales(&[3., -4.], &[1., 0., 1., -1.]),
            Some([5., 4., 0., 0.])
        );
        assert_eq!(
            scales(&[1., 1., 1.], &[3., 4., 0., 4., -3., 0., 0., 0., 2.]),
            Some([5., 5., 2., 0.])
        );
        assert!(scales(&[1.], &[1.]).is_none());
        assert!(scales(&[1., 1.], &[1., 0.]).is_none());
        for invalid in [f64::NAN, f64::INFINITY, -1e61, 1e-61] {
            assert!(scales(&[1., invalid], &[1., 0., 0., 1.]).is_none());
        }
    }
}
