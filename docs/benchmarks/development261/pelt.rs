//! Standalone full-grid cross-check for positive counts in the four LAT series.
//! No package dependencies, no functional bounds, no input from the fast fit.
use std::io::Read;

#[derive(Clone, Copy)]
struct Candidate {
    index: usize,
    time: f64,
    cumulative: f64,
    best: f64,
    score: f64,
}

fn search(data: &[f64], penalty: f64, prune: bool) -> (Vec<usize>, u64) {
    let mut active: Vec<Candidate> = vec![];
    let mut previous = vec![];
    let mut evaluated = 0;
    for (j, pair) in data.chunks_exact(2).enumerate() {
        let time = pair[0];
        let cumulative = pair[1];
        let mut best = if j == 0 { 0.0 } else { f64::NEG_INFINITY };
        let mut parent = 0;
        evaluated += active.len() as u64;
        for start in &mut active {
            let n = cumulative - start.cumulative;
            let width = start.time - time;
            start.score = n * (n / width).ln() - penalty + start.best;
            if start.score > best {
                best = start.score;
                parent = start.index;
            }
        }
        assert!(best.is_finite());
        previous.push(parent);
        if prune {
            // Keep near ties. A split at j can only increase unpenalized fitness.
            // A loss larger than one penalty can never be recovered later.
            active.retain(|s| s.score + penalty >= best - 1e-5);
        }
        active.push(Candidate {
            index: j,
            time,
            cumulative,
            best,
            score: 0.0,
        });
        if j > 0 && j % 100000 == 0 {
            eprintln!("{j} endpoints, {evaluated} transitions");
        }
    }
    (previous, evaluated)
}

fn main() {
    // Little-endian binary64. Penalty then (block length, cumulative count) pairs.
    let mut bytes = vec![];
    std::io::stdin().read_to_end(&mut bytes).unwrap();
    assert!(bytes.len() >= 40 && bytes.len() % 16 == 8);
    let values: Vec<_> = bytes
        .chunks_exact(8)
        .map(|x| f64::from_le_bytes(x.try_into().unwrap()))
        .collect();
    assert!(values.iter().all(|x| x.is_finite()) && values[0] > 0.);
    let data = &values[1..];
    assert!(data[1] == 0. && data[data.len() - 2] == 0.);
    assert!(data
        .windows(4)
        .step_by(2)
        .all(|p| p[0] > p[2] && p[1] < p[3]));
    let (last, steps) = search(data, values[0], true);
    let mut index = last.len() - 1;
    let mut path = vec![index];
    while index > 0 {
        index = last[index];
        path.push(index);
    }
    path.reverse();
    println!("{{\"indices\":{path:?},\"transitions\":{steps}}}");
}

#[test]
fn compare_every_predecessor() {
    let mut saw_pruning = false;
    for seed in 1..=60 {
        let mut state = seed;
        let mut time = 1024.0;
        let mut count = 0.;
        let mut series = vec![time, count];
        for _ in 0..400 {
            state = (state * 16807_u64) % 2147483647;
            time -= 0.003 + (state % 1000) as f64 / 1000.;
            count += 1. + ((state >> 12) % 8) as f64;
            series.extend([time, count]);
        }
        for p in [0.05, 1., 4., 10., 30.] {
            let (all, total) = search(&series, p, false);
            let (last, evaluated) = search(&series, p, true);
            assert_eq!(last, all);
            saw_pruning |= evaluated < total;
        }
    }
    assert!(saw_pruning);
}
