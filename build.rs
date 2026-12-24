fn main() {
    println!("cargo:rustc-check-cfg=cfg(rastropy_avx512_intrinsics)");
    println!("cargo:rustc-check-cfg=cfg(rastropy_bls_wide_trial)");
    println!("cargo:rustc-check-cfg=cfg(rastropy_bls_dense_trial)");
    // AVX-512 intrinsics stabilized after our MSRV. Keep the AVX2 and
    // scalar implementations available on older compilers.
    if let Some(minor) = std::env::var_os("RUSTC")
        .and_then(|rustc| {
            std::process::Command::new(rustc)
                .arg("--version")
                .output()
                .ok()
        })
        .and_then(|out| String::from_utf8(out.stdout).ok())
        .and_then(|s| {
            s.strip_prefix("rustc 1.")?
                .split('.')
                .next()?
                .parse::<u32>()
                .ok()
        })
    {
        if minor >= 89 {
            println!("cargo:rustc-cfg=rastropy_avx512_intrinsics");
        }
    }
    for key in ["PROFILE", "OPT_LEVEL", "TARGET"] {
        let value = std::env::var(key).unwrap_or_else(|_| "unknown".to_string());
        println!("cargo:rustc-env=RASTROPY_{key}={value}");
    }
}
