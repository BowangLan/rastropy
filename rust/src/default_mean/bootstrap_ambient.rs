//! Ambient-state transaction for the extra NumPy/PyO3 bootstrap prefix only.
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

    /// Restore then consume the guard before the main arithmetic detach.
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
        // Declared first by the entry function: on prefix errors/early returns,
        // later prefix locals drop first. This runs last, before PyO3's final
        // return/error handoff. Such handoff and async effects remain assumptions.
        #[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
        if let Some(captured) = self.captured.take() {
            captured.restore();
        }
    }
}
