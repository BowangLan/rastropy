fn main() {
    for key in ["PROFILE", "OPT_LEVEL", "TARGET"] {
        let value = std::env::var(key).unwrap_or_else(|_| "unknown".to_string());
        println!("cargo:rustc-env=RASTROPY_{key}={value}");
    }
}
