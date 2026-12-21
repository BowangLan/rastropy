"""Check the public wheel evidence offline, including the initial macOS rejection."""

import json

import pytest

from docs.benchmarks.release_replay import public

INITIAL_HASHES = {
    "apple": "2c91996c104a5805f14acf82fc0b871478ca15d299fcec34099a976a7fe8b10e",
    "arm": "070ee3f2775ac44b00d66916ec51db5eb7d480c41add11709e1cf0452fbb4d0c",
    "x86": "0bf91ad7caab5e06f4948d9c9818ec8ca412a24d82a796ab97d997c620fc5995",
}


def initial(host="apple"):
    path = public.HERE / f"{host}-initial.json"
    assert public.sha(path) == INITIAL_HASHES[host]
    doc = json.loads(path.read_bytes())
    assert doc["revision"] == "296bdb62754944318c494a8fe43e0ff307a2a934"
    assert (doc["verifier"], doc["run"], doc["attempt"]) == (public.INITIAL, "50706369251", "1")
    return doc


@pytest.mark.parametrize("host", INITIAL_HASHES)
def test_public_replay_initial(host):
    answer = initial(host)
    public.check(answer)
    names = [r["platform"] for r in answer["installs"]]
    if host == "apple":
        # The original all-strings-identical check failed on the third interpreter.
        assert names[0] == names[1] and names[2] == names[1] + "-Mach-O"
    else:
        assert len(set(names)) == 1
    fields = answer["original"]["science"]["sha256"]
    reference = initial("x86")["original"]["science"]["sha256"]
    diff = {k for k in reference if reference[k] != fields[k]}
    assert diff == (set() if host == "x86" else {"transit_time"})


def current():
    data = initial()
    data["verifier"] = public.sha(public.HERE / "public.py")
    for row in data["installs"]:
        row["kernel"] = ["darwin", "Darwin", "24.6.0", "arm64"]
    public.check(data)
    return data


@pytest.mark.parametrize(
    ("path", "mutant", "message"),
    [
        (("installs", 0, "platform"), "macOS-15.8.2-arm64-arm-64bit", "mixed environments"),
        (("installs", 0, "platform"), "macOS-15.8.3-arm64-arm-64bit-ELF", "macOS platform"),
        (("installs", 2, "kernel", 2), "25.0.0", "mixed environments"),
        (("installs", 1, "kernel", 3), "x86_64", "wheel platform"),
        (("installs", 2, "build", "target"), "aarch64-unknown-linux-gnu", "Rust target"),
        (("installs", 1, "sha256"), "a" * 64, "artifact"),
        (("installs", 1, "installed"), 174, "wheel contents"),
        (("installs", 0, "python"), "3.13.17", "Python ABI"),
        (("installs", 2, "boundaries"), "b" * 64, "ZTF boundaries"),
        (("installs", 0, "calls", 0, "calls"), 1, "ZTF dispatch"),
        (("installs", 1, "calls", 1, "operation"), "power", "ZTF dispatch"),
        (("scoped", "route", 3), False, "dispatch"),
        (("scoped", "route"), [0, 1, 0, True], "dispatch"),
        (("original", "native"), "c" * 64, "stock import"),
        (("original", "bls"), "d" * 64, "same reference"),
        (("scoped", "native"), "e" * 64, "native binary"),
        (("scoped", "science", "winner"), 974221, "same-host agreement"),
        (("scoped", "science", "sha256", "transit_time"), "f" * 64, "same-host agreement"),
        (("scoped", "science", "state"), "0" * 64, "same-host agreement"),
    ],
)
def test_public_check_rejects_changed_evidence(path, mutant, message):
    data = current()
    target = data
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = mutant
    with pytest.raises(ValueError, match=message):
        public.check(data)


def test_matching_change_does_not_override_original_peak():
    data = current()
    for arm in ("original", "scoped"):
        data[arm]["science"]["winner"] += 1
    with pytest.raises(ValueError, match="first maximum"):
        public.check(data)


HOSTED = {
    "x86": ("c7dc11ccd9a307fbf761fa8d4d45202f8309147cf6e7fea46994bff69acaf27c", 156472609030),
    "arm": ("7543e03afa83cd3e3a3d20608fd3b7275fd54dc64f927c50ae3d0cbe4bf56ff3", 156472609246),
    "apple": ("1c83edb1e8be44242c33e47ca1c7d9099d530dd4dd80b4794ab7e8b2e236c211", 156472609268),
}


def test_nine_public_downloads_and_three_complete_grids():
    report = (public.HERE / "README.md").read_text()
    read = {}
    downloads = set()
    for name, (sha, job) in HOSTED.items():
        f = public.HERE / (name + ".json")
        assert public.sha(f) == sha
        d = json.loads(f.read_bytes())
        public.check(d)
        assert d["verifier"] == public.sha(public.HERE / "public.py")
        assert d["revision"] == "e749431ebfd49f17a4be9a79538d13bc8648f7ac"
        assert (d["run"], d["attempt"]) == ("50708239263", "1")
        assert f"/actions/runs/50708239263/job/{job}" in report and f"({name}.json)" in report
        assert ", ".join(r["python"] for r in d["installs"]) in report
        earlier = initial(name)
        assert (d["original"], d["scoped"]) == (earlier["original"], earlier["scoped"])
        downloads.update(r["sha256"] for r in d["installs"])
        for a, b in zip(d["installs"], earlier["installs"], strict=True):
            for k in (
                "astropy",
                "numpy",
                "native",
                "bls",
                "wheel",
                "calls",
                "boundaries",
                "sha256",
                "installed",
            ):
                assert a[k] == b[k]
        read[name] = d["original"]["science"]
    assert len(downloads) == 9
    assert read["arm"] == read["apple"]
    assert {k for k in read["arm"] if read["arm"][k] != read["x86"][k]} == {"sha256"}
    a, b = read["arm"]["sha256"], read["x86"]["sha256"]
    assert {k for k in a if a[k] != b[k]} == {"transit_time"}


def test_linux_platform_and_kernel_must_agree():
    d = json.loads((public.HERE / "x86.json").read_bytes())
    for row in d["installs"]:
        row["kernel"][2] = "other-release"
    with pytest.raises(ValueError, match="kernel release"):
        public.check(d)
