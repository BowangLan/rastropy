//! Functional pruning of the event-mode Bayesian Blocks recurrence.
//!
//! A start remains viable only if some Poisson rate could make it optimal.
//! All pruning tests use inclusions, never an approximate root as an exact
//! boundary. See docs/benchmarks/development261/PROOF.md for assumptions.

const EPS: f64 = f64::EPSILON;
const PAD: f64 = 128.0 * EPS;

#[derive(Clone, Copy)]
struct Interval {
    lo: f64,
    hi: f64,
}

impl Interval {
    const EMPTY: Self = Self {
        lo: f64::INFINITY,
        hi: -1.0,
    };
    const ALL: Self = Self {
        lo: 0.0,
        hi: f64::INFINITY,
    };

    // Keep a single connected forbidden interval. Forgetting another component
    // can cost work, but filling in the gap could discard a real solution.
    fn join(&mut self, other: Self) {
        if other.hi >= self.lo && other.lo <= self.hi {
            self.lo = self.lo.min(other.lo);
            self.hi = self.hi.max(other.hi);
        }
    }
}

#[derive(Clone, Copy)]
struct Curve {
    count: f64,
    width: f64,
    rate: f64,
    score: f64,
}

// For i < j the difference between the two starts' objective functions
// at fixed rate lambda is a constant minus n*(x-1-log x), x=lambda/rate.
// Its maximum is score(i,j) + prior - best[j]. For n=0 it is linear.
impl Curve {
    fn inside(self, margin: f64) -> Interval {
        if margin <= 0.0 {
            return Interval::EMPTY;
        }
        if self.count == 0.0 {
            return Interval {
                lo: 0.0,
                hi: (margin / self.width) * (1.0 - PAD),
            };
        }
        // Inner interval on which the older candidate definitely dominates.
        let u = margin / self.count;
        Interval {
            lo: self.rate * (1.0 + PAD) / (1.0 + u + (u * (u + 2.0)).sqrt()),
            hi: self.rate * (1.0 - PAD) * (1.0 + (2.0 * u).sqrt()),
        }
    }

    fn outside(self, margin: f64) -> Interval {
        if margin < 0.0 {
            return Interval::EMPTY;
        }
        if self.count == 0.0 {
            return Interval {
                lo: 0.0,
                hi: (margin / self.width) * (1.0 + PAD),
            };
        }
        // Outer interval containing every rate where the older start can win.
        // Subtract PAD *before* multiplying to protect cancellation near x=0.
        let u = margin / self.count;
        Interval {
            lo: self.rate * (1.0 - (2.0 * u).sqrt() - PAD).max(0.0),
            hi: self.rate * (1.0 + PAD) * (1.0 + u + (u * (u + 2.0)).sqrt()),
        }
    }
}

struct Start {
    index: usize,
    prefix: f64,
    best: f64,
    error: f64,
    possible: Interval,
    forbidden: Interval,
    curve: Curve,
}

impl Start {
    fn new(index: usize, prefix: f64, best: f64, error: f64, forbidden: Interval) -> Self {
        Self {
            index,
            prefix,
            best,
            error,
            forbidden,
            possible: Interval::ALL,
            curve: Curve {
                count: 0.0,
                width: 0.0,
                rate: 0.0,
                score: 0.0,
            },
        }
    }

    fn advance(&mut self, prefix: f64, width: f64, prior: f64) -> f64 {
        let count = prefix - self.prefix;
        let rate = count / width;
        let fitness = if count == 0.0 { 0.0 } else { count * rate.ln() };
        let score = (fitness - prior) + self.best;
        self.curve = Curve {
            count,
            width,
            rate,
            score,
        };
        // Error relative to the actual reference recurrence. Integer counts
        // and the binary64 subtraction/division inputs are identical. Allow
        // disagreement in log, multiply, prior subtraction and accumulation.
        self.error + EPS * (64.0 * (1.0 + count + fitness.abs() + prior) + 8.0 * self.best.abs())
    }
}

struct Partition {
    last: Vec<usize>,
    #[cfg(test)]
    evaluations: usize,
    #[cfg(test)]
    scores: Vec<f64>,
}

fn partition(lengths: &[f64], counts: &[f64], prior: f64) -> Option<Partition> {
    let n = counts.len();
    let min_width = lengths
        .windows(2)
        .map(|p| p[0] - p[1])
        .fold(f64::INFINITY, f64::min);
    if min_width < 1e-100 || n == 0 || prior == 0.0 {
        return None;
    }
    let total = counts.iter().sum::<f64>();
    let log_bound = lengths[0]
        .ln()
        .abs()
        .max((total.max(1.0) / min_width).ln().abs())
        + 2.0;
    // Covers the roundoff budget of two arbitrary future terminal blocks
    // and of the past block used in the comparison, on the admitted domain.
    let slack = 512.0 * EPS * (1.0 + total * log_bound + prior * (n as f64));
    let mut out = Partition {
        last: vec![0; n + 1],
        #[cfg(test)]
        evaluations: 0,
        #[cfg(test)]
        scores: vec![0.0; n + 1],
    };
    let mut active = vec![Start::new(0, 0.0, 0.0, 0.0, Interval::EMPTY)];
    let mut prefix = 0.0;
    for end in 1..=n {
        prefix += counts[end - 1];
        let mut top = f64::NEG_INFINITY;
        let mut other_upper = f64::NEG_INFINITY;
        let mut winner_error = 0.0;
        let mut winner = 0;
        #[cfg(test)]
        {
            out.evaluations += active.len();
        }
        for (k, start) in active.iter_mut().enumerate() {
            let error = start.advance(prefix, lengths[start.index] - lengths[end], prior);
            let score = start.curve.score;
            if score > top {
                other_upper = other_upper.max(top + winner_error);
                top = score;
                winner_error = error;
                winner = k;
            } else {
                other_upper = other_upper.max(score + error);
            }
        }
        let best_start = &active[winner];
        // Track the interval around the maximum, even when two start
        // intervals overlap. The maximizing *index* only matters on traceback.
        let error = winner_error.max(other_upper - top) + 8.0 * EPS * (1.0 + top.abs());
        out.last[end] = if top - winner_error <= other_upper {
            usize::MAX
        } else {
            best_start.index
        };
        #[cfg(test)]
        {
            out.scores[end] = top;
        }

        let mut forbidden = best_start
            .curve
            .inside(prior - (slack + best_start.error + error));
        active.retain_mut(|s| {
            let margin = (s.curve.score - top) + prior;
            let guard = slack + s.error + error;
            let outer = s.curve.outside(margin + guard);
            let inner = s.curve.inside(margin - guard);
            forbidden.join(inner);
            s.possible.lo = s.possible.lo.max(outer.lo);
            s.possible.hi = s.possible.hi.min(outer.hi);
            s.possible.lo <= s.possible.hi
                && !(s.possible.lo >= s.forbidden.lo && s.possible.hi <= s.forbidden.hi)
        });
        active.push(Start::new(end, prefix, top, error, forbidden));
    }
    Some(out)
}

pub(crate) fn solve(lengths: &[f64], counts: &[f64], prior: f64) -> Option<Vec<i64>> {
    let result = partition(lengths, counts, prior)?;
    let mut at = counts.len();
    let mut changes = vec![at as i64];
    while at > 0 {
        at = result.last[at];
        if at == usize::MAX || changes.len() >= counts.len() {
            // An ambiguous decision affects the public answer, or the full
            // split would exceed Astropy's N-element traceback buffer.
            return None;
        }
        changes.push(at as i64);
    }
    changes.reverse();
    Some(changes)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn check(lengths: &[f64], counts: &[f64], prior: f64) {
        let dp = partition(lengths, counts, prior).unwrap();
        let mut scores = vec![0.0; counts.len() + 1];
        for end in 1..=counts.len() {
            let mut top = f64::NEG_INFINITY;
            let mut winner = 0;
            let mut count = 0.0;
            for j in (0..end).rev() {
                count += counts[j];
                let w = lengths[j] - lengths[end];
                let f = if count == 0.0 {
                    0.0
                } else {
                    count * (count / w).ln()
                };
                let s = (f - prior) + scores[j];
                if s >= top {
                    top = s;
                    winner = j;
                }
            }
            scores[end] = top;
            assert_eq!(dp.scores[end], top);
            if dp.last[end] != usize::MAX {
                assert_eq!(dp.last[end], winner);
            }
        }
    }

    #[test]
    fn compare_every_prefix_with_unpruned_search() {
        let mut state = 91591u64;
        let mut draw = || {
            state = state.wrapping_mul(6364136223846793005).wrapping_add(1);
            state >> 32
        };
        for k in 0..120 {
            let mut lengths = vec![0.; 193];
            let mut counts = vec![0.; 192];
            for i in (0..192).rev() {
                counts[i] = match k % 5 {
                    0 => 1.,
                    1 => {
                        if i % 11 == 0 {
                            10000.
                        } else {
                            0.
                        }
                    }
                    2 => 0.,
                    _ => (draw() % 13) as f64,
                };
                let scale = [1e-60, 1e-7, 1., 1e46][k % 4];
                lengths[i] = lengths[i + 1] + scale * (1 + draw() % 100) as f64;
            }
            for prior in [1e-8, 0.1, 4.5, 50.0, 1000.] {
                check(&lengths, &counts, prior);
            }
        }
    }

    #[test]
    fn exhaustive_small_grids() {
        for pattern in 0..(1 << 12) {
            let mut lengths = vec![0.; 7];
            let mut counts = vec![0.; 6];
            for i in (0..6).rev() {
                counts[i] = ((pattern >> i) & 1) as f64;
                lengths[i] = lengths[i + 1] + 1.0 + ((pattern >> (i + 6)) & 1) as f64;
            }
            for prior in [0.25, 2f64.ln(), 3.0] {
                check(&lengths, &counts, prior);
            }
        }
    }

    #[test]
    fn disjoint_forbidden_intervals_do_not_bridge_the_gap() {
        let mut ban = Interval { lo: 1., hi: 5. };
        ban.join(Interval { lo: 6., hi: 9. });
        assert_eq!(ban.hi, 5.);
        ban.join(Interval { lo: 3., hi: 8. });
        assert_eq!(ban.hi, 8.);
    }

    #[test]
    fn constant_rate_prunes_and_ambiguous_trace_falls_back() {
        let n = 32768;
        let lengths: Vec<_> = (0..=n).rev().map(|x| x as f64).collect();
        let counts = vec![1.; n];
        let result = partition(&lengths, &counts, 7.).unwrap();
        assert!(result.evaluations < n * 5);
        assert_eq!(result.last[n], 0);
        assert_eq!(solve(&[2., 1., 0.], &[1., 0.], 2f64.ln()), None);
        assert_eq!(solve(&[2., 1., 0.], &[1., 1.], 0.), None);
    }
}
