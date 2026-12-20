//! Index one validated primary FITS header. A hit requires all the same header
//! bytes including END and padding. No file descriptors or Python objects survive.
use pyo3::prelude::*;

const BLOCK: usize = 2880;
const CARD: usize = 80;
const LIMIT: usize = BLOCK * 16;
const REQUIRED: [&[u8; 30]; 4] = [
    b"SIMPLE  =                    T",
    b"BITPIX  =                    8",
    b"NAXIS   =                    0",
    b"EXTEND  =                    T",
];

fn token(c: u8) -> bool {
    c.is_ascii_uppercase() || c.is_ascii_digit() || matches!(c, b'-' | b'_')
}

fn query(key: &str) -> Option<[u8; 8]> {
    if !(1..=8).contains(&key.len()) {
        return None;
    }
    let mut name = [b' '; 8];
    for (dest, c) in name.iter_mut().zip(key.bytes()) {
        *dest = c.to_ascii_uppercase();
        if !token(*dest) {
            return None;
        }
    }
    match &name {
        b"COMMENT " | b"HISTORY " | b"END     " | b"HIERARCH" | b"CONTINUE" => None,
        _ => Some(name),
    }
}

fn spaces(s: &[u8]) -> bool {
    s.iter().all(|&v| v == b' ')
}

fn tail(bytes: &[u8]) -> bool {
    matches!(bytes.iter().find(|&&b| b != b' '), None | Some(b'/'))
}

#[derive(Clone, Copy, Debug, PartialEq)]
struct Field {
    name: [u8; 8],
    index: usize,
    // Exclusive end of the simple literal, or 0 for Astropy scalar parsing.
    end: usize,
}

fn field(card: &[u8], index: usize) -> Option<Field> {
    let name: [u8; 8] = card[..8].try_into().ok()?;
    let n = name.iter().position(|&v| v == b' ').unwrap_or(8);
    if n == 0
        || !spaces(&name[n..])
        || !name[..n].iter().copied().all(token)
        || &card[8..10] != b"= "
    {
        return None;
    }
    if index < REQUIRED.len() {
        if !card.starts_with(REQUIRED[index]) || !tail(&card[30..]) {
            return None;
        }
    } else if name.starts_with(b"NAXIS")
        || matches!(
            &name,
            b"SIMPLE  "
                | b"BITPIX  "
                | b"EXTEND  "
                | b"PCOUNT  "
                | b"GCOUNT  "
                | b"GROUPS  "
                | b"XTENSION"
                | b"BSCALE  "
                | b"BZERO   "
                | b"BLANK   "
                | b"EXTNAME "
                | b"EXTVER  "
                | b"EXTLEVEL"
                | b"HIERARCH"
                | b"CONTINUE"
                | b"ZIMAGE  "
                | b"ZTABLE  "
                | b"END     "
                | b"CHECKSUM"
                | b"DATASUM "
        )
    {
        return None;
    }
    let end = if card[10] == b'\'' {
        let quote = 11 + card[11..].iter().position(|&c| c == b'\'')?;
        let s = &card[11..quote];
        // No doubled quotes, continued strings or record-valued keyword syntax.
        if s.len() < 8
            || !tail(&card[quote + 1..])
            || s.contains(&b'&')
            || s.windows(2).any(|pair| pair == b": ")
        {
            return None;
        }
        11 + s.iter().rposition(|&v| v != b' ').map_or(0, |i| i + 1)
    } else {
        // Numeric and logical cards still go through Card.value. Limit the
        // admission grammar to ordinary tokens, without a quoted field.
        let raw = card[10..].split(|&b| b == b'/').next()?;
        if raw.iter().all(|&v| v == b' ')
            || !raw.iter().all(|&v| {
                matches!(
                    v,
                    b' ' | b'0'..=b'9' | b'+' | b'-' | b'.' | b'E' | b'D' | b'T' | b'F'
                )
            })
        {
            return None;
        }
        0
    };
    Some(Field { name, index, end })
}

fn scan(bytes: &[u8]) -> Option<(usize, Vec<Field>)> {
    let mut fields = Vec::new();
    for (i, card) in bytes.chunks_exact(CARD).enumerate() {
        if !card.iter().all(|b| (32..=126).contains(b)) {
            return None;
        }
        if i >= 4 {
            match &card[..8] {
                b"END     " => {
                    let used = ((i + 1) * CARD).div_ceil(BLOCK) * BLOCK;
                    if !spaces(bytes.get(i * CARD + 8..used)?) {
                        return None;
                    }
                    return Some((used, fields));
                }
                b"        " | b"COMMENT " | b"HISTORY " => continue,
                _ => {}
            }
        }
        fields.push(field(card, i)?);
    }
    None
}

#[pyclass(module = "rastropy._native")]
#[derive(Default)]
pub struct PrimaryHeader {
    image: Vec<u8>,
    fields: Vec<Field>,
}

impl PrimaryHeader {
    fn find(&mut self, data: &[u8], keyword: &str) -> Option<(u8, &str)> {
        let key = query(keyword)?;
        if data.len() < BLOCK || data.len() > LIMIT || data.len() % BLOCK != 0 {
            return None;
        }
        if self.image.is_empty() || !data.starts_with(&self.image) {
            let (used, fields) = scan(data)?;
            self.image.clear();
            self.image.extend_from_slice(&data[..used]);
            self.fields = fields;
        }
        self.selected(key)
    }

    fn selected(&self, key: [u8; 8]) -> Option<(u8, &str)> {
        if self.image.is_empty() {
            return None;
        }
        let data = &self.image;
        // Header[key] uses the first physical occurrence of an ordinary name.
        let Some(field) = self.fields.iter().find(|field| field.name == key) else {
            return Some((0, ""));
        };
        let start = field.index * CARD;
        let (kind, s) = if field.end == 0 {
            (2, &data[start..start + CARD])
        } else {
            (1, &data[start + 11..start + field.end])
        };
        Some((kind, std::str::from_utf8(s).ok()?))
    }
}

#[pymethods]
impl PrimaryHeader {
    #[new]
    fn new() -> Self {
        Self::default()
    }
    fn snapshot(&self, keyword: &str) -> Option<(u8, String)> {
        self.selected(query(keyword)?)
            .map(|(kind, text)| (kind, text.to_owned()))
    }

    fn lookup(&mut self, data: &[u8], keyword: &str) -> Option<(u8, String)> {
        self.find(data, keyword)
            .map(|(kind, text)| (kind, text.to_owned()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn padded(blocks: usize, pos: usize) -> Vec<u8> {
        let mut buf = vec![b' '; blocks * BLOCK];
        for (i, keyword) in REQUIRED.iter().enumerate() {
            put(&mut buf, i, keyword.as_slice());
        }
        put(&mut buf, 4, b"OBJECT  = 'Target  '           / source");
        put(&mut buf, 5, b"OBJECT  = 'Other   '");
        put(&mut buf, pos, b"END");
        buf
    }

    fn put(data: &mut [u8], row: usize, text: &[u8]) {
        let slot = &mut data[row * CARD..(row + 1) * CARD];
        slot.fill(b' ');
        slot[..text.len()].copy_from_slice(text);
    }

    #[test]
    fn bounds_and_every_end_position() {
        let mut index = PrimaryHeader::new();
        assert_eq!(index.snapshot("OBJECT"), None);
        for i in 6..LIMIT / CARD {
            let raw = padded((i + 1).div_ceil(36), i);
            assert_eq!(index.find(&raw, "ObJeCt"), Some((1, "Target")));
            assert_eq!(index.image.len(), raw.len());
            assert_eq!(index.find(&raw, "OTHER"), Some((0, "")));
        }
        let data = padded(17, 6);
        for n in [0, 1, 79, 80, 2879, 2881, LIMIT - 1, LIMIT + 1, BLOCK * 17] {
            assert!(index.find(&data[..n], "OBJECT").is_none());
        }
    }

    #[test]
    fn reuse_and_validation_order() {
        let mut index = PrimaryHeader::new();
        let mut data = padded(2, 35);
        assert_eq!(index.find(&data, "OBJECT"), Some((1, "Target")));
        assert_eq!(index.image.len(), BLOCK);
        data[BLOCK] = 0xff;
        assert_eq!(index.find(&data, "OBJECT"), Some((1, "Target")));
        data[4 * CARD + 11] = b'M';
        assert_eq!(index.find(&data, "OBJECT"), Some((1, "Marget")));
        data[BLOCK - 1] = 0;
        assert_eq!(index.find(&data, "OBJECT"), None);
        data[BLOCK - 1] = b' ';
        assert!(index
            .find(&data, "BITPIX")
            .unwrap()
            .1
            .starts_with("BITPIX  ="));
    }

    #[test]
    fn reject_ambiguous_syntax_and_unsupported_queries() {
        let mut index = PrimaryHeader::new();
        let mut data = padded(1, 12);
        for k in [
            "",
            "COMMENT",
            "history",
            "HierArch",
            "LongerKey",
            "A?",
            "D.P",
            "é",
            "CONTINUE",
            "END",
            " value",
        ] {
            assert_eq!(index.find(&data, k), None);
        }
        for special in [
            "HIERARCH longname = 'value'",
            "A       = 'abc''defg'",
            "B       = 'abc: 1  '",
            "NAME    = 'short'",
            "CONTINUE  'more'",
            "B       = 'abc     &'",
            "SIMPLE  =                    F",
            "OBJECT  = '12345678' x",
            "X X     =                    7",
            "NAXIS3  =                    4",
            "GROUPS  =                    F",
            "lower   =                    0",
            "END     =                    T",
            "BLANK   =                    1",
            "ABC     =                   $1",
        ] {
            put(&mut data, 6, special.as_bytes());
            assert_eq!(index.find(&data, "OBJECT"), None, "{special}");
        }
    }

    #[test]
    fn no_non_ascii_or_control_through_last_card() {
        let mut index = PrimaryHeader::new();
        let mut data = padded(1, 35);
        for pos in 0..BLOCK {
            let old = data[pos];
            for byte in [0, 10, 31, 127, 255] {
                data[pos] = byte;
                assert!(index.find(&data, "OBJECT").is_none());
            }
            data[pos] = old;
        }
        assert_eq!(index.find(&data, "OBJECT"), Some((1, "Target")));
    }
}
