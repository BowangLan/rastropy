//! The ARM64 admission check is local to the time-series kernels.
//! Other operations still require their own platform-specific validation.

use pyo3::prelude::*;

#[cfg(all(target_arch = "aarch64", any(target_os = "linux", target_os = "macos")))]
fn fpcr() -> u64 {
    let value: u64;
    // SAFETY: MRS FPCR only reads the calling thread's floating-point
    // control register. Do not mark this pure or read FPSR sticky flags.
    unsafe {
        std::arch::asm!("mrs {}, fpcr", out(reg) value, options(nostack, preserves_flags));
    }
    value
}

/// Fail closed on non-default rounding, traps, denormal handling and
/// alternate arithmetic modes, including control bits unknown to this build.
#[pyfunction]
pub(crate) fn arm_timeseries_fp_supported() -> bool {
    #[cfg(all(target_arch = "aarch64", any(target_os = "linux", target_os = "macos")))]
    {
        fpcr() == 0
    }
    #[cfg(not(all(target_arch = "aarch64", any(target_os = "linux", target_os = "macos"))))]
    {
        false
    }
}

#[inline]
pub(crate) fn supported() -> bool {
    crate::short_stack_mad::short_stack_fp_supported() || arm_timeseries_fp_supported()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[cfg(not(target_arch = "aarch64"))]
    #[test]
    fn other_targets_keep_existing_fp_checks() {
        assert!(!arm_timeseries_fp_supported());
        assert_eq!(
            supported(),
            crate::short_stack_mad::short_stack_fp_supported()
        );
    }

    #[cfg(all(target_arch = "aarch64", any(target_os = "linux", target_os = "macos")))]
    #[test]
    fn rejects_directed_rounding_and_flush_to_zero() {
        let initial = fpcr();
        assert_eq!(initial, 0);
        assert!(supported());
        for bit in [22, 23, 24] {
            let changed = 1_u64 << bit;
            // SAFETY: only adjust this test thread's rounding or FTZ bit.
            // No FP work, allocation or assertions until after restoration.
            let ok;
            let observed;
            unsafe {
                std::arch::asm!("msr fpcr, {}", in(reg) changed, options(nostack, preserves_flags));
                ok = arm_timeseries_fp_supported();
                observed = fpcr();
                std::arch::asm!("msr fpcr, {}", in(reg) initial, options(nostack, preserves_flags));
            }
            assert!(!ok);
            assert_eq!(observed, changed);
            assert!(supported());
        }
        assert!(!crate::short_stack_mad::short_stack_fp_supported());
    }
}
