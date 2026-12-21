use super::*;

#[test]
fn arithmetic_boundary_follows_the_entire_integer_scan() {
    for order in [Order::Little, Order::Big] {
        for (tail, mask, accepted) in [
            (1.0, 0, true),
            (f64::NAN, 1, true),
            (f64::INFINITY, 0, false),
            (f64::INFINITY, 1, false),
            (1.0, 2, false),
        ] {
            let mut masks = vec![0; 130];
            masks[129] = mask;
            let mut f32s = vec![1_f32.to_bits(); 130];
            let mut f64s = vec![1_f64.to_bits(); 130];
            f32s[129] = (tail as f32).to_bits();
            f64s[129] = tail.to_bits();
            for words in [
                Words::F32(host_words32(&f32s, order)),
                Words::F64(host_words64(&f64s, order)),
            ] {
                let mut entered = false;
                let result =
                    prepare_guarded(words, vec![0, 3, 129], Some(masks.clone()), order, || {
                        entered = true;
                    })
                    .unwrap();
                assert_eq!(entered, accepted);
                assert_eq!(result.is_some(), accepted);
            }
        }
    }
}

fn bytes32(words: &[u32], order: Order) -> Vec<u8> {
    words
        .iter()
        .flat_map(|&word| match order {
            Order::Little => word.to_le_bytes(),
            Order::Big => word.to_be_bytes(),
        })
        .collect()
}

fn bytes64(words: &[u64], order: Order) -> Vec<u8> {
    words
        .iter()
        .flat_map(|&word| match order {
            Order::Little => word.to_le_bytes(),
            Order::Big => word.to_be_bytes(),
        })
        .collect()
}

fn run32(words: &[u32], starts: &[isize], mask: Option<&[u8]>, order: Order) -> Option<Prepared> {
    prepare_owned(
        bytes32(words, order),
        starts.to_vec(),
        mask.map(<[u8]>::to_vec),
        Format::F32,
        order,
    )
    .unwrap()
}

fn run64(words: &[u64], starts: &[isize], mask: Option<&[u8]>, order: Order) -> Option<Prepared> {
    prepare_owned(
        bytes64(words, order),
        starts.to_vec(),
        mask.map(<[u8]>::to_vec),
        Format::F64,
        order,
    )
    .unwrap()
}

fn sums32(result: &Prepared) -> Vec<u32> {
    match &result.sums {
        Sums::F32(sums) => sums.iter().map(|x| x.to_bits()).collect(),
        _ => panic!("f32 expected"),
    }
}

fn sums64(result: &Prepared) -> Vec<u64> {
    match &result.sums {
        Sums::F64(sums) => sums.iter().map(|x| x.to_bits()).collect(),
        _ => panic!("f64 expected"),
    }
}

#[test]
fn bounds_preflight_without_large_allocations() {
    for format in [Format::F32, Format::F64] {
        assert!(owned_bytes(1, 1, format, false).is_some());
        assert!(owned_bytes(MAX_ROWS, MAX_GROUPS, format, true).is_some());
        for (n, g) in [
            (0, 0),
            (1, 0),
            (1, 2),
            (MAX_ROWS + 1, 1),
            (MAX_ROWS, MAX_GROUPS + 1),
            (usize::MAX, usize::MAX),
        ] {
            assert!(owned_bytes(n, g, format, true).is_none());
        }
    }
    if std::mem::size_of::<isize>() == 8 {
        assert_eq!(
            owned_bytes(MAX_ROWS, MAX_GROUPS, Format::F64, true),
            Some(114_000_000)
        );
    }
    assert!(valid_starts(65536, &[0, 4097, 65535]));
    for (n, starts) in [
        (0, vec![]),
        (3, vec![]),
        (3, vec![1]),
        (3, vec![0, 0]),
        (3, vec![0, -1]),
        (3, vec![0, 3]),
        (3, vec![0, 2, 1]),
    ] {
        assert!(!valid_starts(n, &starts));
    }
}

#[test]
fn reduceat_first_plus_tail_is_distinct_from_whole_pairwise() {
    // Analytic IEEE/RNE witnesses from the pinned C-source review: first plus
    // rounded tail is +0, while sequential whole-group pairwise would be1.
    let a32 = (67_108_864.0_f32).to_bits(); //2**26
    let a64 = (36_028_797_018_963_968.0_f64).to_bits(); //2**55
    for order in [Order::Little, Order::Big] {
        let result = run32(
            &[a32, a32 | 0x8000_0000, 1.0_f32.to_bits()],
            &[0],
            None,
            order,
        )
        .unwrap();
        assert_eq!(sums32(&result), vec![0]);
        assert_eq!(result.counts, vec![3]);
        assert!(!result.any_missing);
        let result = run64(
            &[a64, a64 | 0x8000_0000_0000_0000, 1.0_f64.to_bits()],
            &[0],
            None,
            order,
        )
        .unwrap();
        assert_eq!(sums64(&result), vec![0]);
        assert_eq!(result.counts, vec![3]);
    }
}

#[test]
fn singleton_and_all_negative_zero_keep_their_sign() {
    for order in [Order::Little, Order::Big] {
        let result = run32(&[0x8000_0000; 25], &[0, 1, 9, 24], None, order).unwrap();
        assert_eq!(sums32(&result), vec![0x8000_0000; 4]);
        assert_eq!(result.counts, vec![1, 8, 15, 1]);
        let result = run64(
            &[0x8000_0000_0000_0000; 25],
            &[0, 1, 9, 24],
            Some(&[0; 25]),
            order,
        )
        .unwrap();
        assert_eq!(sums64(&result), vec![0x8000_0000_0000_0000; 4]);
        assert!(!result.any_missing);
    }
}

#[test]
fn quiet_nan_payloads_masks_and_all_missing_are_integer_mapped() {
    for order in [Order::Little, Order::Big] {
        let result = run32(
            &[
                0xffc0_0001,
                0x7fff_ffff,
                0x8000_0000,
                2.0_f32.to_bits(),
                3.0_f32.to_bits(),
            ],
            &[0, 2, 3],
            Some(&[0, 1, 0, 1, 0]),
            order,
        )
        .unwrap();
        assert_eq!(sums32(&result), vec![0, 0x8000_0000, 3.0_f32.to_bits()]);
        assert_eq!(result.counts, vec![0, 1, 1]);
        assert!(result.any_missing);
        let result = run64(
            &[
                0xfff8_0000_0000_0001,
                0x7fff_ffff_ffff_ffff,
                0x8000_0000_0000_0000,
                2.0_f64.to_bits(),
                3.0_f64.to_bits(),
            ],
            &[0, 2, 3],
            Some(&[0, 1, 0, 1, 0]),
            order,
        )
        .unwrap();
        assert_eq!(
            sums64(&result),
            vec![0, 0x8000_0000_0000_0000, 3.0_f64.to_bits()]
        );
        assert_eq!(result.counts, vec![0, 1, 1]);
    }
}

#[test]
fn zero_filled_nan_position_must_not_be_compacted() {
    // Zero-filled first gives +0 + PW([-A,+A,+1]) ==1. Compaction would
    // instead seed -A, then add PW([+A,+1]) ==+A, yielding0.
    let a = (67_108_864.0_f32).to_bits();
    let result = run32(
        &[0x7fc0_1234, a | 0x8000_0000, a, 1.0_f32.to_bits()],
        &[0],
        None,
        Order::Little,
    )
    .unwrap();
    assert_eq!(sums32(&result), vec![1.0_f32.to_bits()]);
    assert_eq!(result.counts, vec![3]);
    assert!(result.any_missing);
}

#[test]
fn malformed_mask_and_late_bad_values_decline_the_whole_column() {
    for invalid in [
        1,
        0x007f_ffff,
        0x7f80_0000,
        0xff80_0000,
        0x7f80_0001,
        0xffbf_ffff,
        (1e-30_f32).to_bits() - 1,
        (1e30_f32).to_bits() + 1,
    ] {
        assert!(run32(
            &[1.0_f32.to_bits(), invalid],
            &[0, 1],
            Some(&[0, 1]),
            Order::Big
        )
        .is_none());
    }
    for invalid in [
        1,
        0x000f_ffff_ffff_ffff,
        0x7ff0_0000_0000_0000,
        0xfff0_0000_0000_0000,
        0x7ff0_0000_0000_0001,
        0xfff7_ffff_ffff_ffff,
        (1e-100_f64).to_bits() - 1,
        (1e100_f64).to_bits() + 1,
    ] {
        assert!(run64(
            &[1.0_f64.to_bits(), invalid],
            &[0, 1],
            Some(&[0, 1]),
            Order::Little
        )
        .is_none());
    }
    for byte in [2, 128, 255] {
        assert!(run32(&[1.0_f32.to_bits()], &[0], Some(&[byte]), Order::Little).is_none());
    }
    assert!(run64(&[1.0_f64.to_bits()], &[0], Some(&[]), Order::Big).is_none());
    assert!(
        prepare_owned(vec![0; 3], vec![0], None, Format::F32, Order::Little)
            .unwrap()
            .is_none()
    );
}

#[test]
fn full_magnitude_endpoints_and_signed_quiet_nans_are_admitted() {
    for format in [Format::F32, Format::F64] {
        let (minimum, maximum, sign, quiet, mantissa) = match format {
            Format::F32 => (
                (1e-30_f32).to_bits() as u64,
                (1e30_f32).to_bits() as u64,
                1 << 31,
                0x7fc0_0000,
                0x003f_ffff,
            ),
            Format::F64 => (
                (1e-100_f64).to_bits(),
                (1e100_f64).to_bits(),
                1 << 63,
                0x7ff8_0000_0000_0000,
                0x0007_ffff_ffff_ffff,
            ),
        };
        for word in [0, sign, minimum, minimum | sign, maximum, maximum | sign] {
            assert_eq!(format.classify(word), Some(false));
        }
        for word in [
            quiet,
            quiet | sign,
            quiet | mantissa,
            quiet | sign | mantissa,
        ] {
            assert_eq!(format.classify(word), Some(true));
        }
    }
}

#[test]
fn pairwise_recursion_edges_and_long_groups_have_no_4096_limit() {
    for len in [
        1, 2, 7, 8, 9, 127, 128, 129, 130, 256, 4097, 8193, 16384, 65536,
    ] {
        for order in [Order::Little, Order::Big] {
            let result = run32(&vec![1.0_f32.to_bits(); len], &[0], None, order).unwrap();
            assert_eq!(sums32(&result), vec![(len as f32).to_bits()]);
            assert_eq!(result.counts, vec![len as isize]);
            let result = run64(&vec![1.0_f64.to_bits(); len], &[0], None, order).unwrap();
            assert_eq!(sums64(&result), vec![(len as f64).to_bits()]);
        }
    }
}

#[test]
fn mixed_segments_equal_one_group_at_a_time_without_reordering() {
    let mut words = Vec::new();
    for index in 0..1027 {
        words.push(match index % 5 {
            0 => 1.0_f64.to_bits(),
            1 => (-2.0_f64).to_bits(),
            2 => 0x7ff8_0000_0000_0011,
            3 => 3.0_f64.to_bits(),
            _ => 0x8000_0000_0000_0000,
        });
    }
    let starts = [0, 1, 9, 138, 267, 1026];
    let result = run64(&words, &starts, None, Order::Big).unwrap();
    for (index, &start) in starts.iter().enumerate() {
        let stop = starts
            .get(index + 1)
            .copied()
            .unwrap_or(words.len() as isize);
        let one = run64(
            &words[start as usize..stop as usize],
            &[0],
            None,
            Order::Big,
        )
        .unwrap();
        assert_eq!(sums64(&result)[index], sums64(&one)[0]);
        assert_eq!(result.counts[index], one.counts[0]);
    }
}

// This model retains the pre-refactor raw-byte loader and explicit C addition
// graph. It is independent of the new typed view/normalization/counting, not
// an independent proof of NumPy behavior. Root also runs the genuine NumPy
// Python oracle corpus against the actual newly built private binding.
trait ByteModelFloat: Float {
    fn from_raw(bytes: &[u8], order: Order) -> Self;
}

impl ByteModelFloat for f32 {
    fn from_raw(bytes: &[u8], order: Order) -> Self {
        Self::from_bits(order.word(bytes, Format::F32) as u32)
    }
}

impl ByteModelFloat for f64 {
    fn from_raw(bytes: &[u8], order: Order) -> Self {
        Self::from_bits(order.word(bytes, Format::F64))
    }
}

fn raw_model_pairwise<F: ByteModelFloat>(raw: &[u8], order: Order) -> F {
    let width = std::mem::size_of::<F>();
    let n = raw.len() / width;
    let at = |i| F::from_raw(&raw[i * width..(i + 1) * width], order);
    if n < 8 {
        let mut sum = F::NEG_ZERO;
        for i in 0..n {
            sum += at(i);
        }
        sum
    } else if n <= 128 {
        let mut r = [F::NEG_ZERO; 8];
        for (i, lane) in r.iter_mut().enumerate() {
            *lane = at(i);
        }
        for i in (8..n - n % 8).step_by(8) {
            for (j, lane) in r.iter_mut().enumerate() {
                *lane += at(i + j);
            }
        }
        let mut sum = ((r[0] + r[1]) + (r[2] + r[3])) + ((r[4] + r[5]) + (r[6] + r[7]));
        for i in n - n % 8..n {
            sum += at(i);
        }
        sum
    } else {
        let middle = (n / 2) - (n / 2) % 8;
        raw_model_pairwise::<F>(&raw[..middle * width], order)
            + raw_model_pairwise::<F>(&raw[middle * width..], order)
    }
}

fn raw_model_sums<F: ByteModelFloat>(raw: &[u8], starts: &[isize], order: Order) -> Vec<F> {
    let width = std::mem::size_of::<F>();
    let n = raw.len() / width;
    starts
        .iter()
        .enumerate()
        .map(|(group, &start)| {
            let start = start as usize;
            let stop = starts.get(group + 1).map_or(n, |&next| next as usize);
            let first = F::from_raw(&raw[start * width..(start + 1) * width], order);
            if stop - start == 1 {
                first
            } else {
                first + raw_model_pairwise::<F>(&raw[(start + 1) * width..stop * width], order)
            }
        })
        .collect()
}

fn host_words32(words: &[u32], order: Order) -> Vec<u32> {
    words
        .iter()
        .map(|word| match order {
            Order::Little => u32::from_ne_bytes(word.to_le_bytes()),
            Order::Big => u32::from_ne_bytes(word.to_be_bytes()),
        })
        .collect()
}

fn host_words64(words: &[u64], order: Order) -> Vec<u64> {
    words
        .iter()
        .map(|word| match order {
            Order::Little => u64::from_ne_bytes(word.to_le_bytes()),
            Order::Big => u64::from_ne_bytes(word.to_be_bytes()),
        })
        .collect()
}

#[test]
fn typed_segments_match_raw_model_at_every_tail_boundary_and_endian() {
    let lengths = [
        1, 2, 7, 8, 9, 100, 127, 128, 129, 130, 256, 257, 4097, 8193, 16384, 65536,
    ];
    let mut starts = Vec::new();
    let mut n = 0;
    for len in lengths {
        starts.push(n as isize);
        n += len;
    }
    let pattern32 = [
        0x4c80_0000,
        0xcc80_0000,
        0x3f80_0000,
        0xbf80_0000,
        0x3eaa_aaab,
        0xbeaa_aaab,
        0x0000_0000,
        0x8000_0000,
        0x7fc0_0123,
        0xffc0_0456,
    ];
    let pattern64 = [
        0x4360_0000_0000_0000,
        0xc360_0000_0000_0000,
        0x3ff0_0000_0000_0000,
        0xbff0_0000_0000_0000,
        0x3fd5_5555_5555_5555,
        0xbfd5_5555_5555_5555,
        0x0000_0000_0000_0000,
        0x8000_0000_0000_0000,
        0x7ff8_0000_0000_0123,
        0xfff8_0000_0000_0456,
    ];
    let words32: Vec<u32> = (0..n).map(|i| pattern32[i % pattern32.len()]).collect();
    let words64: Vec<u64> = (0..n).map(|i| pattern64[i % pattern64.len()]).collect();
    for policy in 0..4 {
        let mask: Option<Vec<u8>> = (policy != 0).then(|| {
            (0..n)
                .map(|i| u8::from(policy == 3 || (policy == 2 && i % 11 == 0)))
                .collect()
        });
        // Independent integer mapping for this corpus: all exponent-all-ones
        // entries above are deliberately known qNaNs, with no invalid values.
        let missing: Vec<bool> = (0..n)
            .map(|i| (i % pattern32.len() >= 8) || mask.as_ref().is_some_and(|m| m[i] != 0))
            .collect();
        let mapped32: Vec<u32> = words32
            .iter()
            .zip(&missing)
            .map(|(&word, &absent)| if absent { 0 } else { word })
            .collect();
        let mapped64: Vec<u64> = words64
            .iter()
            .zip(&missing)
            .map(|(&word, &absent)| if absent { 0 } else { word })
            .collect();
        let expected_counts: Vec<isize> = starts
            .iter()
            .enumerate()
            .map(|(group, &start)| {
                let stop = starts.get(group + 1).map_or(n, |&next| next as usize);
                missing[start as usize..stop]
                    .iter()
                    .filter(|&&absent| !absent)
                    .count() as isize
            })
            .collect();
        for order in [Order::Little, Order::Big] {
            let expected32: Vec<u32> =
                raw_model_sums::<f32>(&bytes32(&mapped32, order), &starts, order)
                    .iter()
                    .map(|value| value.to_bits())
                    .collect();
            let expected64: Vec<u64> =
                raw_model_sums::<f64>(&bytes64(&mapped64, order), &starts, order)
                    .iter()
                    .map(|value| value.to_bits())
                    .collect();
            let actual32 = prepare_words(
                Words::F32(host_words32(&words32, order)),
                starts.clone(),
                mask.clone(),
                order,
            )
            .unwrap()
            .unwrap();
            let actual64 = prepare_words(
                Words::F64(host_words64(&words64, order)),
                starts.clone(),
                mask.clone(),
                order,
            )
            .unwrap()
            .unwrap();
            assert_eq!(
                sums32(&actual32),
                expected32,
                "f32 {order:?} mask policy{policy}"
            );
            assert_eq!(
                sums64(&actual64),
                expected64,
                "f64 {order:?} mask policy{policy}"
            );
            assert_eq!(actual32.counts, expected_counts);
            assert_eq!(actual64.counts, expected_counts);
            assert_eq!(actual32.any_missing, missing.iter().any(|&value| value));
            assert_eq!(actual64.any_missing, actual32.any_missing);
        }
    }
}

#[test]
fn typed_mapping_normalizes_in_place_counts_once_and_keeps_signed_zero() {
    for order in [Order::Little, Order::Big] {
        let input = [0x8000_0000, 0x7fc0_1234, 0x3f80_0000, 0x8000_0000];
        let mut words = host_words32(&input, order);
        let original_allocation = words.as_ptr();
        let mut counts = Vec::with_capacity(3);
        let missing = if order == Order::native() {
            map_segments::<u32, false, true>(&mut words, &[0, 1, 3], &[0, 0, 1, 0], &mut counts)
        } else {
            map_segments::<u32, true, true>(&mut words, &[0, 1, 3], &[0, 0, 1, 0], &mut counts)
        };
        assert_eq!(missing, Some(true));
        assert_eq!(counts, [1, 0, 1]);
        assert_eq!(words, [0x8000_0000, 0, 0, 0x8000_0000]);
        assert_eq!(words.as_ptr(), original_allocation);
        let view = float_slice(&words);
        assert_eq!(view.as_ptr().cast::<u8>(), words.as_ptr().cast::<u8>());
        assert_eq!(
            view.iter().map(|value| value.to_bits()).collect::<Vec<_>>(),
            words
        );
    }
}

#[test]
fn typed_late_hidden_bad_words_and_noncanonical_masks_decline_in_both_orders() {
    for order in [Order::Little, Order::Big] {
        for invalid in [1, 0x7f80_0000, 0x7f80_0001, (1e30_f32).to_bits() + 1] {
            let mut values = vec![1.0_f32.to_bits(); 130];
            values[129] = invalid;
            assert!(prepare_words(
                Words::F32(host_words32(&values, order)),
                vec![0, 1, 129],
                Some(vec![1; 130]),
                order
            )
            .unwrap()
            .is_none());
        }
        for invalid in [
            1,
            0x7ff0_0000_0000_0000,
            0x7ff0_0000_0000_0001,
            (1e100_f64).to_bits() + 1,
        ] {
            let mut values = vec![1.0_f64.to_bits(); 130];
            values[129] = invalid;
            assert!(prepare_words(
                Words::F64(host_words64(&values, order)),
                vec![0, 1, 129],
                Some(vec![1; 130]),
                order
            )
            .unwrap()
            .is_none());
        }
        for invalid_mask in [2, 128, 255] {
            let mut mask = vec![0; 130];
            mask[129] = invalid_mask;
            assert!(prepare_words(
                Words::F64(host_words64(&[0x8000_0000_0000_0000; 130], order)),
                vec![0, 1, 129],
                Some(mask),
                order
            )
            .unwrap()
            .is_none());
        }
    }
}

#[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
fn compare_scalar_avx2<
    W: Word + std::fmt::Debug + PartialEq,
    const SWAP: bool,
    const MASKED: bool,
>(
    input: Vec<W>,
    starts: &[isize],
    mask: &[u8],
    valid: bool,
) {
    assert!(std::is_x86_feature_detected!("avx2"));
    let mut scalar = input.clone();
    let mut simd = input;
    let mut scalar_counts = Vec::new();
    let mut simd_counts = Vec::new();
    let expected =
        map_segments_scalar::<W, SWAP, MASKED>(&mut scalar, starts, mask, &mut scalar_counts);
    // SAFETY: actual runtime CPU+OS AVX2 detection is asserted above. Callers
    // provide canonical full masks and strict partitions; safe slices inside
    // the SIMD implementation additionally bound all raw memory operations.
    let actual = unsafe { W::map_avx2::<SWAP, MASKED>(&mut simd, starts, mask, &mut simd_counts) };
    assert_eq!(actual, expected);
    assert_eq!(actual.is_some(), valid);
    assert_eq!(simd_counts, scalar_counts);
    if valid {
        assert_eq!(simd, scalar);
    }
    // On decline, owned partial mapping is not observable/published and may
    // differ within the failed vector block. No float view/sum follows None.
}

#[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
fn compare_mapping_policy<W: Word + std::fmt::Debug + PartialEq>(
    input: Vec<W>,
    starts: &[isize],
    mask: Option<&[u8]>,
    order: Order,
    valid: bool,
) {
    match (order != Order::native(), mask) {
        (false, None) => compare_scalar_avx2::<W, false, false>(input, starts, &[], valid),
        (true, None) => compare_scalar_avx2::<W, true, false>(input, starts, &[], valid),
        (false, Some(mask)) => compare_scalar_avx2::<W, false, true>(input, starts, mask, valid),
        (true, Some(mask)) => compare_scalar_avx2::<W, true, true>(input, starts, mask, valid),
    }
}

#[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
#[test]
fn avx2_matches_scalar_for_all_partial_vector_segment_lengths_and_endians() {
    if !std::is_x86_feature_detected!("avx2") {
        eprintln!("AVX2 mapping comparison not executed: CPU/OS feature unavailable");
        return;
    }
    let mut starts = Vec::new();
    let mut n = 0;
    // Every remainder modulo4/8, including segments shorter than a vector,
    // arbitrary starting offsets, and longer segments with many vector blocks.
    for length in (1..=65).chain([100, 127, 128, 129, 130, 257, 4097]) {
        starts.push(n as isize);
        n += length;
    }
    let p32 = [
        0,
        0x8000_0000,
        (1e-30_f32).to_bits(),
        (1e30_f32).to_bits(),
        (1e-30_f32).to_bits() | 0x8000_0000,
        (1e30_f32).to_bits() | 0x8000_0000,
        0x7fc0_0000,
        0xffff_ffff,
        0x7fff_ffff,
        0xffc0_0123,
        0x3f80_0000,
    ];
    let p64 = [
        0,
        0x8000_0000_0000_0000,
        (1e-100_f64).to_bits(),
        (1e100_f64).to_bits(),
        (1e-100_f64).to_bits() | 0x8000_0000_0000_0000,
        (1e100_f64).to_bits() | 0x8000_0000_0000_0000,
        0x7ff8_0000_0000_0000,
        0xffff_ffff_ffff_ffff,
        0x7fff_ffff_ffff_ffff,
        0xfff8_0000_0000_0123,
        0x3ff0_0000_0000_0000,
    ];
    for clean in [false, true] {
        let words32: Vec<u32> = (0..n)
            .map(|i| p32[i % if clean { 6 } else { p32.len() }])
            .collect();
        let words64: Vec<u64> = (0..n)
            .map(|i| p64[i % if clean { 6 } else { p64.len() }])
            .collect();
        for policy in 0..4 {
            let mask: Option<Vec<u8>> = (policy != 0).then(|| {
                (0..n)
                    .map(|i| u8::from(policy == 3 || (policy == 2 && i % 7 == 0)))
                    .collect()
            });
            for order in [Order::Little, Order::Big] {
                compare_mapping_policy(
                    host_words32(&words32, order),
                    &starts,
                    mask.as_deref(),
                    order,
                    true,
                );
                compare_mapping_policy(
                    host_words64(&words64, order),
                    &starts,
                    mask.as_deref(),
                    order,
                    true,
                );
            }
        }
    }
}

#[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
#[test]
fn avx2_rejects_every_invalid_class_and_lane_even_when_hidden_by_mask() {
    if !std::is_x86_feature_detected!("avx2") {
        eprintln!("AVX2 invalid-word comparison not executed: CPU/OS feature unavailable");
        return;
    }
    let invalid32 = [
        1,
        0x007f_ffff,
        0x0080_0000,
        0x7f80_0000,
        0x7f80_0001,
        0x7fbf_ffff,
        (1e-30_f32).to_bits() - 1,
        (1e30_f32).to_bits() + 1,
    ];
    let invalid64 = [
        1,
        0x000f_ffff_ffff_ffff,
        0x0010_0000_0000_0000,
        0x7ff0_0000_0000_0000,
        0x7ff0_0000_0000_0001,
        0x7ff7_ffff_ffff_ffff,
        (1e-100_f64).to_bits() - 1,
        (1e100_f64).to_bits() + 1,
    ];
    for order in [Order::Little, Order::Big] {
        for masked in [false, true] {
            let mask = [1_u8; 33];
            let mask = masked.then_some(mask.as_slice());
            for position in 0..33 {
                for sign in [0, 0x8000_0000] {
                    for &bad in &invalid32 {
                        let mut words = [0x3f80_0000; 33];
                        words[position] = bad | sign;
                        compare_mapping_policy(
                            host_words32(&words, order),
                            &[0],
                            mask,
                            order,
                            false,
                        );
                    }
                }
                for sign in [0, 0x8000_0000_0000_0000] {
                    for &bad in &invalid64 {
                        let mut words = [0x3ff0_0000_0000_0000; 33];
                        words[position] = bad | sign;
                        compare_mapping_policy(
                            host_words64(&words, order),
                            &[0],
                            mask,
                            order,
                            false,
                        );
                    }
                }
            }
            // Unsupported word in the final singleton after several complete
            // vectorized groups must decline before any whole-column FP phase.
            let mut words = [0x3ff0_0000_0000_0000; 33];
            words[32] = 0x7ff0_0000_0000_0001;
            compare_mapping_policy(
                host_words64(&words, order),
                &[0, 1, 16, 32],
                mask,
                order,
                false,
            );
        }
    }
}

#[test]
fn simd_dispatch_retains_whole_request_noncanonical_mask_preflight() {
    for byte in [2, 128, 255] {
        for position in [0, 7, 8, 31, 32] {
            let mut mask = vec![0; 33];
            mask[position] = byte;
            assert!(prepare_words(
                Words::F32(vec![0x3f80_0000; 33]),
                vec![0, 1, 32],
                Some(mask.clone()),
                Order::native()
            )
            .unwrap()
            .is_none());
            assert!(prepare_words(
                Words::F64(vec![0x3ff0_0000_0000_0000; 33]),
                vec![0, 1, 32],
                Some(mask),
                Order::native()
            )
            .unwrap()
            .is_none());
        }
    }
}
