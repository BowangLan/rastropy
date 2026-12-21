//! Ambient-state transaction for binding and integer-only preflight.
//!
//! Stack-only; no Python object/token, user bytes, allocation or public API.
//! This never spans scientific floating arithmetic or output construction.
//! Qualification requires the same independently probed glibc x86_64 GNU ABI
//! as existing opaque state helpers, and successful genuine libc operations.
//! Unsupported targets and capture failure are no-ops, without a state claim.

#[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
use std::ffi::c_int;

// Opaque glibc fenv_t: retain all 32 bytes, not just exception/control bits.
// Only fegetenv writes this private image. No bytes constructor is exposed.
#[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
#[repr(C, align(4))]
struct FenvImage {
    bytes: [u8; 32],
}

#[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
const _: [(); 32] = [(); std::mem::size_of::<FenvImage>()];
#[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
const _: [(); 4] = [(); std::mem::align_of::<FenvImage>()];

#[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
#[link(name = "m")]
extern "C" {
    fn fegetenv(environment: *mut FenvImage) -> c_int;
    fn fesetenv(environment: *const FenvImage) -> c_int;
}

#[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
#[link(name = "c")]
extern "C" {
    fn __errno_location() -> *mut c_int;
}

#[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
struct Captured {
    environment: FenvImage,
    errno: c_int,
}

#[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
impl Captured {
    fn restore(&self) {
        // SAFETY: this is only an unmodified image written by successful
        // genuine fegetenv on this thread. No arbitrary MXCSR/image is accepted.
        // Restore the actual TLS errno after the libc call, even on failure.
        unsafe {
            let _ = fesetenv(&self.environment);
            *__errno_location() = self.errno;
        }
    }
}

pub(super) struct BootstrapAmbient {
    #[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
    captured: Option<Captured>,
}

impl BootstrapAmbient {
    #[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
    pub(super) fn new() -> Self {
        // SAFETY: qualified glibc supplies this thread's real errno pointer.
        // Save errno FIRST. Zero initialization avoids uninitialized reserved
        // ABI bytes. fegetenv itself must be synchronous state preserving.
        let captured = unsafe {
            let errno = *__errno_location();
            let mut environment = FenvImage { bytes: [0; 32] };
            let success = fegetenv(&mut environment) == 0;
            *__errno_location() = errno;
            if success {
                Some(Captured { environment, errno })
            } else {
                None
            }
        };
        Self { captured }
    }

    #[cfg(not(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu")))]
    pub(super) fn new() -> Self {
        Self {}
    }

    /// Restore and disarm on the same OS thread immediately before arithmetic.
    /// Taking the image disarms Drop before returning to the caller.
    #[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
    pub(super) fn finish(mut self) {
        if let Some(captured) = self.captured.take() {
            captured.restore();
        }
    }

    #[cfg(not(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu")))]
    pub(super) fn finish(self) {}
}

impl Drop for BootstrapAmbient {
    fn drop(&mut self) {
        // Binding failures drop the original guard. After transfer into
        // the same-thread detached closure, a declined integer scan drops
        // the uncalled pre-sum callback. PyO3's reattachment and final
        // handoff, as well as asynchronous effects, are outside this window.
        #[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
        if let Some(captured) = self.captured.take() {
            captured.restore();
        }
    }
}

#[cfg(all(test, target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
#[test]
fn injected_preflight_effects_end_at_decline_or_arithmetic() {
    use super::{prepare_guarded, Order, Words};

    const FE_DIVBYZERO: c_int = 0x04;
    const FE_INEXACT: c_int = 0x20;
    const FE_ALL_EXCEPT: c_int = 0x3d;
    #[link(name = "m")]
    extern "C" {
        fn feclearexcept(excepts: c_int) -> c_int;
        fn feraiseexcept(excepts: c_int) -> c_int;
        fn fetestexcept(excepts: c_int) -> c_int;
    }

    // SAFETY: this test uses glibc's x86-64 constants, normal masked
    // exceptions and the calling thread's TLS. Restore the harness state
    // on return or unwinding. No Python interpreter is involved.
    let _harness = BootstrapAmbient::new();
    unsafe {
        let errno = __errno_location();
        for reject in [true, false] {
            let mut words = vec![1_f64.to_bits(); 130];
            if reject {
                words[129] = f64::INFINITY.to_bits();
            }
            assert_eq!(feclearexcept(FE_ALL_EXCEPT), 0);
            assert_eq!(feraiseexcept(FE_DIVBYZERO), 0);
            *errno = 33;
            let guard = BootstrapAmbient::new();
            // A deliberate disturbance after capture must be removed even
            // when classification fails in the very last group.
            assert_eq!(feraiseexcept(FE_INEXACT), 0);
            *errno = 34;
            let prepared = prepare_guarded(
                Words::F64(words),
                vec![0, 3, 129],
                None,
                Order::native(),
                move || {
                    guard.finish();
                    assert_eq!(*errno, 33);
                    assert_eq!(fetestexcept(FE_ALL_EXCEPT), FE_DIVBYZERO);
                    // Effects on the arithmetic side must survive Drop.
                    assert_eq!(feraiseexcept(FE_INEXACT), 0);
                    *errno = 35;
                },
            )
            .unwrap();
            assert_eq!(*errno, if reject { 33 } else { 35 });
            assert_eq!(prepared.is_none(), reject);
            assert_eq!(
                fetestexcept(FE_ALL_EXCEPT),
                FE_DIVBYZERO | if reject { 0 } else { FE_INEXACT }
            );
        }
    }
}
