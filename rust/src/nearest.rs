//! Exact 3D nearest queries for freshly constructed Astropy unit-sphere trees.
//! SciPy retains its public KDTree. Its row permutation is a locality hint,
//! never a pruning certificate. Every box is recomputed from its descendants.

use crate::geometry::{apply_chunks, chunk_size};
use numpy::{PyArray2, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const ROWS: usize = 5_000_000;
const LEAF: usize = 24;
const DEPTH: usize = 32;
const REGION: u32 = 768;
const MAX_VISITS: usize = 256;
type Point = [f64; 3];

#[inline(always)]
fn distance(a: Point, b: Point) -> f64 {
    let x = a[0] - b[0];
    let y = a[1] - b[1];
    let z = a[2] - b[2];
    (x * x + y * y) + z * z
}

#[inline(always)]
fn margin(d: f64) -> f64 {
    d * (1.0 + 1e-8) + 1e-290
}

#[derive(Clone, Copy)]
struct Bounds {
    lo: Point,
    hi: Point,
}

impl Bounds {
    const EMPTY: Self = Self {
        lo: [f64::INFINITY; 3],
        hi: [f64::NEG_INFINITY; 3],
    };

    #[inline(always)]
    fn extend(&mut self, other: Self) {
        for i in 0..3 {
            self.lo[i] = self.lo[i].min(other.lo[i]);
            self.hi[i] = self.hi[i].max(other.hi[i]);
        }
    }

    #[inline(always)]
    fn lower(&self, q: Point) -> f64 {
        let mut sum = 0.0;
        for (i, v) in q.into_iter().enumerate() {
            // Finite inputs. The same order of squares and sums as distance().
            let x = v - self.hi[i];
            let y = self.lo[i] - v;
            let gap = if x > y { x } else { y };
            let t = if gap > 0.0 { gap } else { 0.0 };
            sum += t * t;
        }
        sum
    }
}

struct Entry {
    x: Point,
    id: i64,
}

#[derive(Clone, Copy)]
struct Node {
    bounds: Bounds,
    // Internal nodes have children first and first+1. Leaves refer to entries.
    first: u32,
    count: u32,
    leaf_end: usize,
}

impl Node {
    const BLANK: Self = Self {
        bounds: Bounds::EMPTY,
        first: 0,
        count: 0,
        leaf_end: 0,
    };
}

struct Index {
    points: Vec<Entry>,
    nodes: Vec<Node>,
    node_limit: usize,
}

#[derive(Default)]
struct Hint {
    seed: Point,
    center: Point,
    radius2: f64,
    root: usize,
}

fn valid(values: &[f64]) -> bool {
    values
        .iter()
        .all(|&x| (x.to_bits() & 0x7fff_ffff_ffff_ffff) <= 2.0f64.to_bits())
}

impl Index {
    fn new(data: &[f64], order: &[i64]) -> Option<Self> {
        let n = order.len();
        if data.len() != 3 * n || !valid(data) {
            return None;
        }
        let mut points = Vec::new();
        points.try_reserve_exact(n).ok()?;
        let mut used = vec![false; n];
        let mut bounds = Bounds::EMPTY;
        for &id in order {
            let i = usize::try_from(id).ok()?;
            if i >= n || used[i] {
                return None;
            }
            used[i] = true;
            let x = [data[3 * i], data[3 * i + 1], data[3 * i + 2]];
            points.push(Entry { x, id });
            bounds.extend(Bounds { lo: x, hi: x });
        }
        // Bound extra memory even for highly unbalanced partitions.
        let node_limit = n / 4 + 65;
        let mut nodes = Vec::new();
        nodes.try_reserve_exact(node_limit).ok()?;
        nodes.push(Node::BLANK);
        let mut tree = Self {
            points,
            nodes,
            node_limit,
        };
        tree.divide(0, 0, n, bounds, 0)?;
        Some(tree)
    }

    fn divide(
        &mut self,
        node: usize,
        start: usize,
        end: usize,
        mut region: Bounds,
        depth: usize,
    ) -> Option<()> {
        if end - start <= LEAF || depth == DEPTH {
            if end - start > 256 {
                return None;
            }
            let mut bounds = Bounds::EMPTY;
            for p in &self.points[start..end] {
                bounds.extend(Bounds { lo: p.x, hi: p.x });
            }
            self.nodes[node] = Node {
                bounds,
                first: start as u32,
                count: 0,
                leaf_end: end,
            };
            return Some(());
        }
        let mut k = 0;
        for i in 1..3 {
            if region.hi[i] - region.lo[i] > region.hi[k] - region.lo[k] {
                k = i;
            }
        }
        // Guess a useful split in SciPy's sliding-midpoint order. Even an
        // unsorted permutation works because only the two ranges matter.
        let mut cut = (region.lo[k] + region.hi[k]) * 0.5;
        let section = &self.points[start..end];
        let mut split = start + section.partition_point(|p| p.x[k] < cut);
        if split == start {
            let v = section[0].x[k];
            cut = if v == 0.0 {
                f64::from_bits(1)
            } else if v < 0.0 {
                f64::from_bits(v.to_bits() - 1)
            } else {
                f64::from_bits(v.to_bits() + 1)
            };
            split = start + section.partition_point(|p| p.x[k] < cut);
        } else if split == end {
            cut = self.points[end - 1].x[k];
            split = start + section.partition_point(|p| p.x[k] < cut);
        }
        if split == start || split == end {
            split = (start + end) / 2;
        }

        let mut a = region;
        a.hi[k] = cut;
        region.lo[k] = cut;
        let left = self.nodes.len();
        if left + 2 > self.node_limit {
            return None;
        }
        self.nodes.extend_from_slice(&[Node::BLANK; 2]);
        self.divide(left, start, split, a, depth + 1)?;
        self.divide(left + 1, split, end, region, depth + 1)?;
        let mut bounds = self.nodes[left].bounds;
        bounds.extend(self.nodes[left + 1].bounds);
        self.nodes[node] = Node {
            bounds,
            first: left as u32,
            count: (end - start) as u32,
            leaf_end: 0,
        };
        Some(())
    }

    fn query(&self, q: Point, hint: &mut Hint) -> Option<(i64, f64)> {
        let mut stack = [(0usize, 0.0); DEPTH];
        let mut sp = 0;
        let mut best = f64::INFINITY;
        let mut limit = margin(distance(q, hint.seed));
        let mut id = 0;
        let mut unique = false;
        let mut visits = 0;
        // All points outside a cached subtree were at least twice its
        // safe radius from center. Bound both the query displacement and
        // distance to an actual candidate before using that subtree.
        let reuse = distance(q, hint.center).max(limit) < hint.radius2;
        let mut pos = if reuse { hint.root } else { 0 };
        let mut excluded = f64::INFINITY;
        let mut remember = !reuse;
        loop {
            while self.nodes[pos].leaf_end == 0 {
                visits += 1;
                if visits > MAX_VISITS {
                    return None;
                }
                let left = self.nodes[pos].first as usize;
                let right = left + 1;
                let a = self.nodes[left].bounds.lower(q);
                let b = self.nodes[right].bounds.lower(q);
                let (i, x, j, y) = if a < b {
                    (left, a, right, b)
                } else {
                    (right, b, left, a)
                };
                if x > limit {
                    break;
                }
                if y <= limit {
                    stack[sp] = (j, y);
                    sp += 1;
                }
                pos = i;
                if remember {
                    if y < excluded {
                        excluded = y;
                    }
                    if self.nodes[pos].count <= REGION {
                        hint.center = q;
                        hint.radius2 = excluded * 0.24;
                        hint.root = pos;
                        remember = false;
                    }
                }
            }
            let node = &self.nodes[pos];
            if node.leaf_end > 0 {
                for p in &self.points[node.first as usize..node.leaf_end] {
                    let d = distance(p.x, q);
                    if d <= limit {
                        if d < best {
                            limit = margin(d);
                            unique = best > limit;
                            best = d;
                            id = p.id;
                            hint.seed = p.x;
                        } else {
                            unique = false;
                        }
                    }
                }
            }
            // Only the first descent supplies a hint. A later subtree
            // does not have the same set of excluded siblings.
            remember = false;
            loop {
                if sp == 0 {
                    return Some((if unique { id } else { -1 }, best.sqrt()));
                }
                sp -= 1;
                let (next, d) = stack[sp];
                if d <= limit {
                    pos = next;
                    break;
                }
            }
        }
    }
}

type Hits<'py> = (Bound<'py, PyArray2<f64>>, Bound<'py, PyArray2<i64>>);

#[pyfunction]
pub(crate) fn nearest_rows<'py>(
    py: Python<'py>,
    queries: PyReadonlyArray2<'py, f64>,
    catalog: PyReadonlyArray2<'py, f64>,
    indices: PyReadonlyArray1<'py, i64>,
    workers: usize,
) -> PyResult<Option<Hits<'py>>> {
    let n = queries.shape()[0];
    let m = catalog.shape()[0];
    if !(1..=ROWS).contains(&n)
        || !(1..=ROWS).contains(&m)
        || queries.shape() != [n, 3]
        || catalog.shape() != [m, 3]
        || indices.len() != m
        || !(1..=8).contains(&workers)
        || !queries.is_c_contiguous()
        || !catalog.is_c_contiguous()
        || !indices.is_c_contiguous()
        || !queries.dtype().is(numpy::dtype::<f64>(py))
        || !catalog.dtype().is(numpy::dtype::<f64>(py))
        || !indices.dtype().is(numpy::dtype::<i64>(py))
        || queries.data().align_offset(8) != 0
        || catalog.data().align_offset(8) != 0
        || indices.data().align_offset(8) != 0
    {
        return Err(PyValueError::new_err(
            "invalid or unaligned nearest coordinate buffer",
        ));
    }
    let q = queries.as_slice()?;
    if !crate::short_stack_mad::short_stack_fp_supported() || !valid(q) {
        return Ok(None);
    }
    let Some(tree) = Index::new(catalog.as_slice()?, indices.as_slice()?) else {
        return Ok(None);
    };
    let dist = PyArray2::<f64>::zeros(py, [n, 1], false);
    let idx = PyArray2::<i64>::zeros(py, [n, 1], false);
    let chunk = chunk_size(n, workers);
    {
        let mut dd = dist.readwrite();
        let mut ii = idx.readwrite();
        let parts = dd
            .as_slice_mut()?
            .chunks_mut(chunk)
            .zip(ii.as_slice_mut()?.chunks_mut(chunk));
        if !apply_chunks(chunk, parts, |start, (ds, ids)| {
            let mut hint = Hint {
                seed: tree.points[0].x,
                ..Hint::default()
            };
            for ((d, i), v) in ds.iter_mut().zip(ids).zip(q[3 * start..].chunks_exact(3)) {
                let Some((index, distance)) = tree.query([v[0], v[1], v[2]], &mut hint) else {
                    return false;
                };
                *i = index;
                *d = distance;
            }
            true
        }) {
            return Ok(None);
        }
    }
    Ok(Some((dist, idx)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn recomputed_bounds_cover_permuted_points_even_with_stale_hints() {
        // An intentionally non-spatial order. Compare every accepted winner
        // with enumeration, including jumps back and forth across the data.
        let n = 2048;
        let order: Vec<i64> = (0..n).map(|i| (i * 379) % n).collect();
        let point = |i: i64| {
            [
                (i as f64 * 0.02).cos(),
                (i as f64 * 0.02).sin(),
                (i % 23) as f64 / 23.,
            ]
        };
        let data: Vec<_> = (0..n).flat_map(point).collect();
        let tree = Index::new(&data, &order).unwrap();
        let mut hint = Hint {
            seed: point(0),
            ..Hint::default()
        };
        for &i in order.iter().step_by(19) {
            let mut q = point(i);
            q[2] += 0.001;
            let expected = (0..n)
                .map(|j| (j, distance(q, point(j))))
                .min_by(|x, y| x.1.total_cmp(&y.1))
                .unwrap();
            assert_eq!(
                tree.query(q, &mut hint),
                Some((expected.0, expected.1.sqrt()))
            );
            assert_eq!(
                tree.query(q, &mut hint),
                Some((expected.0, expected.1.sqrt()))
            );
        }
    }

    #[test]
    fn budget_exhaustion_declines_and_duplicates_are_ambiguous() {
        for n in [256, 8192] {
            let data = vec![0.0; n * 3];
            let tree = Index::new(&data, &(0..n as i64).collect::<Vec<_>>()).unwrap();
            let hit = tree.query([0.; 3], &mut Hint::default());
            assert_eq!(hit, if n == 256 { Some((-1, 0.)) } else { None });
        }
    }
}
