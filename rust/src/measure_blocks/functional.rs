//! Functional pruning for the Gaussian Bayesian Blocks recurrence.
//!
//! Forward sums let us evaluate a scattered set of starts. Rounding can
//! differ from Astropy's reverse sums. Keep an outer interval of possible
//! means, subtract only an inner interval of strictly dominated means, and
//! require separated scores on the final path. If a decision is uncertain,
//! the caller continues its reverse scan. See docs/benchmarks/gaussian_pruning/PROOF.md.

#[derive(Clone, Copy)]
struct Interval {
    lo: f64,
    hi: f64,
}

impl Interval {
    const ALL: Self = Self {
        lo: f64::NEG_INFINITY,
        hi: f64::INFINITY,
    };
    const EMPTY: Self = Self {
        lo: f64::INFINITY,
        hi: f64::NEG_INFINITY,
    };

    fn around(center: f64, radius: f64) -> Self {
        Self {
            lo: center - radius,
            hi: center + radius,
        }
    }

    // Only union overlapping intervals. Never fill an unproved gap.
    fn extend(&mut self, other: Self) {
        if self.lo <= other.hi && self.hi >= other.lo {
            self.lo = self.lo.min(other.lo);
            self.hi = self.hi.max(other.hi);
        }
    }

    fn retain(&mut self, outer: Self, excluded: Self) -> bool {
        self.lo = self.lo.max(outer.lo);
        self.hi = self.hi.min(outer.hi);
        self.lo <= self.hi && (self.lo < excluded.lo || self.hi > excluded.hi)
    }
}

struct Start {
    index: usize,
    previous: f64,
    a: f64,
    b: f64,
    score: f64,
    possible: Interval,
    excluded: Interval,
}

impl Start {
    fn new(index: usize, previous: f64, excluded: Interval) -> Self {
        Self {
            index,
            previous,
            a: 0.0,
            b: 0.0,
            score: 0.0,
            possible: Interval::ALL,
            excluded,
        }
    }

    fn advance(&mut self, weight: f64, flux: f64, prior: f64) {
        self.a += weight;
        self.b += flux;
        self.score = (self.b * self.b / (2.0 * self.a) - prior) + self.previous;
    }

    fn interval(&self, margin: f64) -> Interval {
        Interval::around(self.b / self.a, (2.0 * margin / self.a).sqrt())
    }
}

pub(super) struct Proposal {
    pub(super) last: Vec<usize>,
    #[cfg(test)]
    pub(super) work: usize,
}

const UNRESOLVED: usize = usize::MAX;

// Bound the error from summing an interval in opposite directions.
// E bounds the sum of squared signal-to-noise. For quiet series we can
// bound |B| sum|b| / A more tightly by the range of all prefix sums
// times max |b/a|. The extra term covers rounding of both endpoints.
fn scale(a: &[f64], b: &[f64], prior: f64, d: f64) -> (f64, bool) {
    let mut weight = 0.0;
    let (mut total, mut l1, mut energy) = (0.0, 0.0, 0.0);
    let (mut lo, mut hi, mut peak) = (0.0_f64, 0.0_f64, 0.0_f64);
    for (&w, &y) in a.iter().zip(b) {
        weight += w;
        total += y;
        lo = lo.min(total);
        hi = hi.max(total);
        l1 += y.abs();
        peak = peak.max(y.abs() / w);
        energy += y * y / w;
    }
    let range = (hi - lo + 4.0 * d * l1) * peak;
    let bound = 1.01 * (1.0 + prior + energy.min(range) + (prior * energy).sqrt() + 1e-6 * energy);
    // Even allowing a separate mean for each point cannot gain more
    // than half the weighted residual sum of squares over one block.
    let residual = 0.5 * energy - total * total / (2.0 * weight);
    let unsplit = residual + 128.0 * d * (1.0 + prior + energy) < prior;
    (bound, unsplit)
}

pub(super) fn solve(a: &[f64], b: &[f64], prior: f64) -> Option<Proposal> {
    let n = a.len();
    let d = f64::EPSILON * n as f64;
    let (mut magnitude, unsplit) = scale(a, b, prior, d);
    if unsplit {
        return Some(Proposal {
            last: vec![0; n + 1],
            #[cfg(test)]
            work: 0,
        });
    }
    if 128.0 * d * magnitude >= prior {
        return None;
    }
    let mut active = vec![Start::new(0, 0.0, Interval::EMPTY)];
    let mut last = Vec::with_capacity(n + 1);
    last.push(0);
    let mut work = 0usize;
    for end in 1..=n {
        work += active.len();
        if work > 1024 * n {
            return None;
        }
        let mut best = f64::NEG_INFINITY;
        let mut second = f64::NEG_INFINITY;
        let mut index = 0;
        for (k, old) in active.iter_mut().enumerate() {
            old.advance(a[end - 1], b[end - 1], prior);
            if old.score > best {
                second = best;
                best = old.score;
                index = k;
            } else {
                second = second.max(old.score);
            }
        }
        magnitude = magnitude.max(best.abs());
        let guard = 128.0 * d * magnitude;
        if guard >= prior {
            return None;
        }
        let winner = &active[index];
        // The value of the maximum is still bounded even if the identity
        // of a maximizing start is unknown. Check the latter on traceback.
        last.push(if best - second > guard {
            winner.index
        } else {
            UNRESOLVED
        });
        if end == n {
            break;
        }
        let mut excluded = winner.interval(prior - guard);
        active.retain_mut(|s| {
            // At fixed mean m the difference from starting at end is
            // margin - A/2 * (m - B/A)^2, up to bounded rounding error.
            let margin = (s.score - best) + prior;
            let upper = margin + guard;
            if upper < 0.0 {
                return false;
            }
            let center = s.b / s.a;
            if margin > guard {
                excluded.extend(Interval::around(
                    center,
                    (2.0 * (margin - guard) / s.a).sqrt(),
                ));
            }
            let outer = Interval::around(center, (2.0 * upper / s.a).sqrt());
            s.possible.retain(outer, s.excluded)
        });
        active.push(Start::new(end, best, excluded));
    }
    let mut end = n;
    while end > 0 {
        end = last[end];
        if end == UNRESOLVED {
            return None;
        }
    }
    Some(Proposal {
        last,
        #[cfg(test)]
        work,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::measure_blocks::{backtrack, budget, solve as reverse};

    fn compare(a: &[f64], b: &[f64], p: f64) -> Option<usize> {
        let expected = reverse::<false>(a, b, p, f64::INFINITY);
        let adaptive = reverse::<true>(a, b, p, budget(a, b, p));
        assert_eq!(backtrack(&adaptive), backtrack(&expected));
        let out = solve(a, b, p)?;
        assert_eq!(out.last.len(), expected.len());
        for (j, &k) in out.last.iter().enumerate() {
            if k != UNRESOLVED {
                assert_eq!(k, expected[j], "prefix {j}");
            }
        }
        assert_eq!(backtrack(&out.last), backtrack(&expected));
        Some(out.work)
    }

    fn generator(seed: u64) -> impl FnMut() -> f64 {
        let mut state = seed;
        move || {
            state = state.wrapping_mul(6364136223846793005).wrapping_add(1);
            ((state >> 32) as f64 + 0.5) / 4294967296.0
        }
    }

    #[test]
    fn forward_and_reverse_winners() {
        let mut draw = generator(20261220);
        let mut certified = [0; 4];
        for trial in 0..256 {
            let len = 50 + (draw() * 200.) as usize;
            let mut a = Vec::with_capacity(len);
            let mut b = Vec::with_capacity(len);
            for i in 0..len {
                let w = match trial % 4 {
                    0 => 10.0_f64.powf(60.0 * draw() - 30.0),
                    1 => {
                        if i % 2 == 0 {
                            1e-30
                        } else {
                            1e30
                        }
                    }
                    2 => 1.0,
                    _ => 0.01 + draw() * 100.,
                };
                let level = if trial % 5 == 0 {
                    (i / 16 % 2) as f64 * 8.0
                } else {
                    0.0
                };
                a.push(w);
                b.push(w.sqrt() * (level + (draw() - 0.5) * 6.0));
            }
            let p = 10.0 * draw();
            if compare(&a, &b, p).is_some() {
                certified[trial % 4] += 1;
            }
        }
        // Ordinary weights should be decisive. At extreme weight ratios
        // different starts can be numerically indistinguishable.
        assert_eq!(&certified[2..], &[64, 64]);
        assert!(certified[0] < 64 && certified[1] < 64, "{certified:?}");
    }

    #[test]
    fn unresolved_choice_matters_only_on_traceback() {
        let a = [1.0; 3];
        let b = [0.0, 2.0, 2.0];
        assert!(solve(&a[..2], &b[..2], 1.0).is_none());
        let out = solve(&a, &b, 1.0).expect("unambiguous final split after sample one");
        assert_eq!(out.last, vec![0, 0, UNRESOLVED, 1]);
        assert_eq!(backtrack(&out.last), vec![0, 1, 3]);
        assert!(solve(&a, &b, 0.0).is_none());
    }

    #[test]
    fn exact_and_adjacent_priors_keep_the_leftmost_tie() {
        let a = [1.0; 1024];
        let mut b = [0.0; 1024];
        b[512..].fill(1.0);
        for bits in 128.0_f64.to_bits() - 1..=128.0_f64.to_bits() + 1 {
            let p = f64::from_bits(bits);
            assert_eq!(compare(&a, &b, p), None);
        }
        let p = 128.;
        assert_eq!(
            backtrack(&reverse::<true>(&a, &b, p, budget(&a, &b, p))),
            vec![0, 1024]
        );
    }

    #[test]
    fn quiet_long_suffix_and_sparse_excursion() {
        let mut draw = generator(123456);
        let a = vec![1.0; 4096];
        let mut b = (0..4096).map(|_| (draw() - 0.5) * 3.).collect::<Vec<_>>();
        for offset in [0., 8.] {
            for x in &mut b[2250..2280] {
                *x += offset;
            }
            let n = compare(&a, &b, 7.0).expect("decisive boundary");
            assert!(n >= a.len() && n < 32 * a.len(), "unexpected work {n}");
        }
    }

    #[test]
    fn constant_values_and_extreme_scales() {
        let a = [1.; 1025];
        let b = [1.; 1025];
        assert_eq!(compare(&a, &b, 6.), Some(0));
        let tiny = [f64::from_bits(1); 1025];
        assert_eq!(compare(&a, &tiny, 6.), Some(0));
        let explosive = [1e40; 1025];
        assert_eq!(compare(&[1e-30; 1025], &explosive, 6.), None);
        assert_eq!(compare(&a, &b, 0.), None);
    }

    #[test]
    fn do_not_bridge_two_excluded_intervals() {
        let mut forbidden = Interval::around(-2.0, 1.0);
        forbidden.extend(Interval::around(2., 1.));
        let mut viable = Interval::ALL;
        assert!(viable.retain(Interval::around(0., 0.5), forbidden));
        forbidden.extend(Interval::around(0., 1.));
        assert!(!viable.retain(Interval::ALL, forbidden));
        let mut point = Interval::ALL;
        assert!(point.retain(Interval::around(0., 0.), Interval::EMPTY));
    }
}
