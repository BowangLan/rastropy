//! Recognize a restricted, canonical subset of 2-D FITS WCS headers.
//! Keep the two WCSLIB inputs distinct. No parsed WCS or SIP is cached.

use numpy::{IntoPyArray, PyArray2, PyArrayMethods};
use pyo3::{prelude::*, types::PyBytes};
use std::collections::HashSet;

const CARD: usize = 80;
const MAX: usize = 4096 * CARD;
const NAMES: [&str; 4] = ["A", "B", "AP", "BP"];

struct Plan {
    probe: Vec<u8>,
    final_header: Vec<u8>,
    dimensions: [i64; 2],
    center: [f64; 2],
    polynomials: [Option<(usize, Vec<f64>)>; 4],
}

// Both Header.fromstring passes must preserve the remaining card images.
// Accept printable single-card strings without quote escapes, booleans and
// decimal numbers. In particular decline field specifiers and nonstandard
// exponent spellings, for which Card verification could change the bytes.
fn value(text: &str) -> Option<&str> {
    let text = text.trim_start();
    if let Some(rest) = text.strip_prefix('\'') {
        let (s, tail) = rest.split_once('\'')?;
        if s.contains(": ") || !(tail.trim().is_empty() || tail.trim_start().starts_with('/')) {
            return None;
        }
        return Some(&text[..s.len() + 2]);
    }
    let v = text.split('/').next()?.trim_end();
    if matches!(v, "T" | "F") {
        return Some(v);
    }
    if v.is_empty()
        || !v
            .bytes()
            .all(|b| matches!(b, b'0'..=b'9' | b'+' | b'-' | b'.' | b'E'))
    {
        return None;
    }
    v.parse::<f64>().ok()?.is_finite().then_some(v)
}

fn number(token: &str) -> Option<f64> {
    // FITS parses integral spelling as int, including the unsigned zero
    // resulting from "-0". Refuse integers beyond the exactly representable range.
    if !token.contains(['.', 'E']) {
        let i = token.parse::<i64>().ok()?;
        return (i.unsigned_abs() <= 1 << 53).then_some(i as f64);
    }
    let x = token.parse::<f64>().ok()?;
    x.is_finite().then_some(x)
}

// WCSLIB reports rejected cards at the Python call site. Let Astropy
// originate the warning (and apply its module filters) for unknown names,
// deprecated spellings and incompatible types. Do not change global filters.
#[rustfmt::skip]
fn standard_field(key: &str, token: &str) -> bool {
    match key {
        "CTYPE1P" | "CTYPE2P" | "CUNIT1P" | "CUNIT2P" | "WCSNAMEP"
        | "CUNIT1" | "CUNIT2" | "CNAME1" | "CNAME2" | "WCSNAME" | "RADESYS"
        | "DATE-OBS" | "DATE-END" | "DATE-BEG" | "DATE-AVG" | "DATEREF"
        | "TIMESYS" | "TIMEUNIT" | "TREFPOS" | "TREFDIR" | "PLEPHEM"
            => token.starts_with('\''),
        "WCSAXESP" => token == "2",
        "TIMEPIXR" => number(token).is_some_and(|v| (0.0..=1.0).contains(&v)),
        "CRPIX1P" | "CRPIX2P" | "CRVAL1P" | "CRVAL2P" | "CDELT1P" | "CDELT2P"
        | "CRVAL1" | "CRVAL2" | "CDELT1" | "CDELT2" | "CROTA2"
        | "CD1_1" | "CD1_2" | "CD2_1" | "CD2_2" | "PC1_1" | "PC1_2" | "PC2_1" | "PC2_2"
        | "EQUINOX" | "LONPOLE" | "LATPOLE" | "MJD-OBS" | "MJD-AVG" | "MJD-BEG" | "MJD-END"
        | "MJDREF" | "TIMEDEL" | "TELAPSE" | "TSTART" | "TSTOP" | "XPOSURE"
        | "OBSGEO-X" | "OBSGEO-Y" | "OBSGEO-Z" | "TIMSYER" | "TIMRDER" | "TIMEOFFS"
            => number(token).is_some(),
        // Structural, instrument, observing and pipeline metadata. DQUALITY
        // is a flag in TESS images. DQj distortion records remain excluded.
        "SIMPLE" | "XTENSION" | "BITPIX" | "EXTEND" | "BLOCKED" | "EXTNAME" | "EXTVER"
        | "PCOUNT" | "GCOUNT" | "INHERIT" | "BSCALE" | "BZERO" | "BUNIT" | "BLANK"
        | "CHECKSUM" | "DATASUM" | "DATAMIN" | "DATAMAX" | "ORIGIN" | "OBJECT" | "DATE"
        | "AUTHOR" | "OBSERVER" | "TELESCOP" | "INSTRUME" | "EXPTIME" | "EXPOSURE" | "FILTER"
        | "GAIN" | "AIRMASS" | "FILENAME" | "BMAJ" | "BMIN" | "BPA" | "CAMERA" | "CCD"
        | "KEPLERID" | "NPIXMISS" | "NPIXSAP" | "RA_OBJ" | "DEC_OBJ" | "BJDREFI" | "BJDREFF"
        | "BACKAPP" | "BARYCORR" | "BFROWE" | "BFROWS" | "BTC_PIX1" | "BTC_PIX2" | "DQUALITY"
        | "DEADAPP" | "DEADC" | "DEC_NOM" | "FRAMETIM" | "FXDOFF" | "IMAGTYPE" | "INT_TIME"
        | "LIVETIME" | "NREADOUT" | "NUM_FRM" | "RA_NOM" | "READTIME" | "ROLL_NOM" | "SCIROWE"
        | "SCIROWS" | "SIMDATA" | "SMROWE" | "SMROWS" | "TASSIGN" | "TIERRELA" | "TIMEREF"
        | "TMOFST43" | "VIGNAPP" | "VROWE" | "VROWS"
        | "AMASS_FC" | "BASE" | "CALID" | "DAYNUM" | "DXFS" | "DYFS" | "FN_PRFX" | "FOCUS"
        | "ICSVERSN" | "IS_OFF1" | "IS_OFF2" | "MAGZP" | "NUMFRMS" | "ORDATE" | "PIXNAM"
        | "POSITNID" | "RF_NLID" | "SCANDIR" | "SCANNO" | "SCHEDVER" | "SCRIPTFN" | "SCRPTVER"
        | "SEESH" | "SKIPRDOS" | "SKYSIG" | "SKYVAL" | "STRIP_ID" | "TELNAME" | "TIMER0"
        | "TIMER1" | "TIMER2" | "TYPE" | "USXREF" | "USYREF" | "UT" | "UT_DATE" | "UT_OFF1"
        | "WAVEF_P" | "XS_OFF1" | "XS_OFF2" => true,
        _ => match key.as_bytes() {
            [b'Q', b'T', a, b, c, d] => [a,b,c,d].iter().all(|x| x.is_ascii_digit()),
            [.., b'A'..=b'D'] if matches!(&key[..key.len()-1],
                "GAIN" | "LVCE" | "LVCS" | "MEANBLC" | "READNOI" | "SCCE"
                | "SCCS" | "SCICOLH" | "TVCE" | "TVCS") => true,
            [.., b'_', b'S' | b'E', b'O', b'S'] => matches!(&key[..key.len()-4],
                "AIRT" | "AM" | "ARYT" | "BAR" | "DATE" | "DEC" | "GRP2" | "HA"
                | "HUM" | "RA" | "SEE" | "ST" | "TELT" | "UT" | "WDIR" | "WSPD" | "ZD"),
            _ => false,
        }
    }
}

fn plan(raw: &[u8]) -> Option<Plan> {
    if !(CARD..=MAX).contains(&raw.len()) || !raw.iter().all(|b| (32..=126).contains(b)) {
        return None;
    }
    let data = std::str::from_utf8(raw).ok()?;
    let body = data.trim_end().strip_suffix("END")?;
    if body.len() % CARD != 0 || !(raw.len() % CARD == 0 || raw.len() == body.len() + 3) {
        return None;
    }
    // A short terminal END is retained as an actual card by Header.fromstring.
    // Header.tostring appends its own END in either case.
    let short = raw.len() % CARD == 3;
    let mut seen = HashSet::with_capacity(body.len() / CARD);
    let mut probe = Vec::with_capacity(raw.len() + CARD);
    let mut final_header = Vec::with_capacity(raw.len() + 2880);
    let mut sizes = [None; 2];
    let mut center = [None; 2];
    let mut ctype = [None; 2];
    let mut order = [None; 4];
    let mut coefficients = Vec::new();
    for bytes in body.as_bytes().chunks_exact(CARD) {
        let card = std::str::from_utf8(bytes).ok()?;
        let key = card[..8].trim_end();
        if matches!(key, "COMMENT" | "HISTORY") {
            probe.extend_from_slice(bytes);
            final_header.extend_from_slice(bytes);
            continue;
        }
        if key.is_empty()
            || !key
                .bytes()
                .all(|b| matches!(b,b'A'..=b'Z'|b'0'..=b'9'|b'-'|b'_'))
            || &card[8..10] != "= "
            || !seen.insert(key)
        {
            return None;
        }
        let token = value(&card[10..])?;
        match key {
            "NAXIS" | "WCSAXES" if token == "2" => {}
            "NAXIS1" | "NAXIS2" => {
                let n = token.parse::<i32>().ok()?;
                if n <= 0 {
                    return None;
                }
                sizes[usize::from(key == "NAXIS2")] = Some(i64::from(n));
            }
            "CTYPE1" | "CTYPE2" => {
                ctype[usize::from(key == "CTYPE2")] =
                    Some(token.strip_prefix('\'')?.strip_suffix('\'')?.trim_end());
            }
            "CRPIX1" | "CRPIX2" => center[usize::from(key == "CRPIX2")] = Some(number(token)?),
            "A_DMAX" | "B_DMAX" if number(token).is_some() => {}
            _ => {
                if let Some((name, suffix)) = key.split_once('_') {
                    if let Some(k) = NAMES.iter().position(|s| *s == name) {
                        if suffix == "ORDER" {
                            let m = token.parse::<usize>().ok()?;
                            if !(2..=9).contains(&m) {
                                return None;
                            }
                            order[k] = Some(m);
                            probe.extend_from_slice(bytes);
                        } else {
                            let [i, b'_', j] = *suffix.as_bytes() else {
                                return None;
                            };
                            if !(i.is_ascii_digit() && j.is_ascii_digit()) {
                                return None;
                            }
                            coefficients.push((
                                k,
                                usize::from(i - b'0'),
                                usize::from(j - b'0'),
                                number(token)?,
                            ));
                        }
                        continue;
                    }
                }
                if !standard_field(key, token) {
                    return None;
                }
            }
        }
        probe.extend_from_slice(bytes);
        final_header.extend_from_slice(bytes);
    }
    // An orphan alternative name warns at the Wcsprm call site.
    if seen.contains("WCSNAMEP") && !seen.contains("WCSAXESP") {
        return None;
    }
    let dimensions = match sizes {
        [Some(x), Some(y)] => [x, y],
        [None, None] if !seen.contains("NAXIS") => [0, 0],
        _ => return None,
    };
    let center = [center[0]?, center[1]?];
    let sip = match (ctype[0]?, ctype[1]?) {
        ("RA---TAN-SIP", "DEC--TAN-SIP") => true,
        ("RA---TAN", "DEC--TAN") | ("RA---SIN", "DEC--SIN") => false,
        _ => return None,
    };
    if order[0].is_some() != sip
        || order[1].is_some() != sip
        || order[2].is_some() != order[3].is_some()
        || (!sip && order[2].is_some())
    {
        return None;
    }
    let mut polynomials = order.map(|m| m.map(|m| (m + 1, vec![0.; (m + 1) * (m + 1)])));
    for (k, i, j, x) in coefficients {
        let (size, values) = polynomials[k].as_mut()?;
        if i + j >= *size {
            return None;
        }
        values[i * *size + j] = x;
    }
    if short {
        probe.extend_from_slice(b"END");
        probe.resize(probe.len() + CARD - 3, b' ');
    }
    probe.extend_from_slice(b"END");
    // The final WCSLIB call receives padding computed before removing all
    // complete END cards. Even a blank block at the boundary is significant.
    let ends = 1 + usize::from(short);
    let length = (final_header.len() + ends * CARD).div_ceil(2880) * 2880 - ends * CARD;
    final_header.resize(length, b' ');
    Some(Plan {
        probe,
        final_header,
        dimensions,
        center,
        polynomials,
    })
}

type WcsInput<'py> = (
    Bound<'py, PyBytes>,
    Bound<'py, PyBytes>,
    [i64; 2],
    [f64; 2],
    Vec<Option<Bound<'py, PyArray2<f64>>>>,
);

#[pyfunction]
pub fn wcs_header<'py>(py: Python<'py>, raw: &[u8]) -> PyResult<Option<WcsInput<'py>>> {
    let Some(p) = plan(raw) else { return Ok(None) };
    let mut matrices = Vec::with_capacity(4);
    for x in p.polynomials {
        matrices.push(match x {
            Some((n, values)) => Some(values.into_pyarray(py).reshape([n, n])?),
            None => None,
        });
    }
    Ok(Some((
        PyBytes::new(py, &p.probe),
        PyBytes::new(py, &p.final_header),
        p.dimensions,
        p.center,
        matrices,
    )))
}

#[cfg(test)]
mod tests {
    use super::*;
    fn header(sip: bool, extra: &[&str]) -> String {
        let tag = if sip { "-SIP" } else { "" };
        let mut raw = String::new();
        for s in [
            format!("CTYPE1  = 'RA---TAN{tag}'"),
            format!("CTYPE2  = 'DEC--TAN{tag}'"),
            "CRPIX1  = 1.5".into(),
            "CRPIX2  = 1".into(),
        ] {
            raw += &format!("{s:<80}");
        }
        for text in extra {
            raw += &format!("{text:<80}");
        }
        raw + "END"
    }

    #[test]
    fn padding_after_deletion() {
        let mut short = header(false, &[]);
        for n in 4..110 {
            for extra in [0, 77] {
                let data = short.clone() + &" ".repeat(extra);
                let p = plan(data.as_bytes()).unwrap();
                let ends = if extra == 0 { 2 } else { 1 };
                assert_eq!(p.probe.len(), (n + ends - 1) * 80 + 3);
                assert_eq!(
                    p.final_header.len() + ends * 80,
                    ((n + ends) * 80).div_ceil(2880) * 2880
                );
                assert!(p.final_header[n * 80..].iter().all(|b| *b == b' '));
            }
            short.insert_str(0, &format!("{:<80}", "COMMENT OK"));
        }
    }

    #[test]
    fn sip_layout_and_declines() {
        assert!(plan(header(false, &["DQUALITY= 0"]).as_bytes()).is_some());
        let s = header(
            true,
            &[
                "A_ORDER = 2",
                "B_ORDER = 3",
                "B_1_2   = -5.25E-9",
                "A_0_0   = -0",
            ],
        );
        let p = plan(s.as_bytes()).unwrap();
        assert_eq!(p.polynomials[1].as_ref().unwrap().1[6], -5.25e-9);
        assert_eq!(p.polynomials[0].as_ref().unwrap().1[0].to_bits(), 0);
        for bad in ["B_3_1", "B_1_2A", "B_0_A", "B_01_2"] {
            assert!(plan(s.replace("B_1_2", bad).as_bytes()).is_none());
        }
        for bad in [
            "B_ORDER = 2",
            "NAXIS   = 3",
            "CTYPE1  = 'RA---TAN'",
            "HIERARCH= 0",
            "PV1_5   = 1",
            "CPDIS1  = 'LOOKUP'",
            "DQ1     = 'LOOKUP'",
            "X       = + 1",
            "BAD     = 'a: 2'",
        ] {
            assert!(plan(header(false, &[bad]).as_bytes()).is_none());
        }
    }
}
