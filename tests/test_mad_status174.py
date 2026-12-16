"""MAD/mad_std integration with a source checkout or an explicitly pinned wheel."""

import gc
import hashlib
import os
import struct
import subprocess
import sys
import warnings
from pathlib import Path

import numpy as np
import pytest
from astropy import stats as reference

from rastropy import capture_dispatch, use_backend
from rastropy import stats as public
from rastropy.stats import _mad_status174 as candidate

HERE = Path(__file__).resolve().parent
EXPECTED_ROOT = os.environ.get("RASTROPY_EXPECT_PACKAGE_ROOT")
PACKAGE_ROOT = Path(EXPECTED_ROOT).resolve() if EXPECTED_ROOT else HERE.parent / "src/rastropy"
PACKAGE_PARENT = PACKAGE_ROOT.parent
MIN_BITS = (1023 - 128) << 52
MAX_BITS = (1023 + 128) << 52
SEEDS = (0, 1, 2, 4, 8, 16, 32, 63)


class ArraySubclass(np.ndarray):
    pass


KINDS = (
    "zero",
    "even_zero",
    "signed_zero",
    "fractions",
    "lower",
    "upper",
    "dynamic",
    "inexact_subtraction",
    "inexact_center",
    "inexact_final",
    "small_result",
)


def values(kind):
    if kind == "zero":
        return np.zeros(257)
    if kind == "even_zero":
        return np.zeros(256)
    if kind == "signed_zero":
        return np.resize(np.array([0, 1 << 63], dtype=np.uint64), 257).view(np.float64)
    if kind == "fractions":
        return np.resize(np.array([0.1, 0.2, -0.3, np.pi, -np.pi]), 257)
    if kind == "lower":
        return np.resize(np.array([0.0, 2.0**-128, -(2.0**-128)]), 257)
    if kind == "upper":
        return np.resize(np.array([2.0**128, -(2.0**128)]), 256)
    if kind == "dynamic":
        return np.resize(np.array([2.0**-128, 2.0**128, -1.0, 1.0]), 257)
    if kind == "inexact_subtraction":
        data = np.ones(257)
        data[0] = 2.0**-128
        return data
    next_one = np.array([0x3FF0000000000001], dtype=np.uint64).view(np.float64)[0]
    if kind == "inexact_center":
        return np.array([-1.0] * 127 + [1.0, next_one] + [2.0] * 127)
    if kind == "inexact_final":
        return np.array([-next_one] * 64 + [-1.0] * 64 + [1.0] * 64 + [next_one] * 64)
    if kind == "small_result":
        return np.array([MIN_BITS] * 128 + [MIN_BITS + 1] * 128, dtype=np.uint64).view(np.float64)
    raise AssertionError(kind)


def input_state(data):
    mask = vars(data).get("_mask") if isinstance(data, np.ma.MaskedArray) else None
    mask_state = (
        (
            type(mask),
            mask.shape,
            mask.strides,
            mask.tobytes(),
            tuple(bool(mask.flags[name]) for name in ["OWNDATA", "WRITEABLE", "ALIGNED"]),
            type(mask.base),
        )
        if isinstance(mask, np.ndarray)
        else (type(mask), mask)
    )
    return (
        type(data),
        data.dtype,
        repr(data.dtype.metadata),
        data.shape,
        data.strides,
        tuple(
            bool(data.flags[name])
            for name in ["C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED"]
        ),
        type(data.base),
        data.tobytes(),
        (data.data.tobytes() if isinstance(data, np.ma.MaskedArray) else None),
        mask_state,
        vars(data).get("_sharedmask") if isinstance(data, np.ma.MaskedArray) else None,
        (id(data.dtype), id(data.base), id(mask)),
    )


def encode(value):
    if type(value) is tuple and value and value[0] == "error":
        return value
    if isinstance(value, np.ndarray):
        return (
            type(value),
            value.dtype.str,
            value.shape,
            value.strides,
            value.tobytes(),
            repr(value.dtype.metadata),
        )
    return type(value), struct.pack("=d", float(value))


def ready():
    assert PACKAGE_ROOT.name == "rastropy"
    assert Path(public.__file__).resolve() == PACKAGE_ROOT / "stats/__init__.py"
    path = Path(candidate._native.__file__)
    assert path.resolve().parent == PACKAGE_ROOT
    native_sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if EXPECTED_ROOT:
        assert native_sha == os.environ["RASTROPY_EXPECT_NATIVE_SHA"]
    libm = Path(candidate._LIBM_PATH)
    verified = libm.is_file() and (native_sha, candidate._sha(libm)) in {
        (
            "45d8a71c6fc8ba2a391b420c860cf791ad3f85ee9801e6860b42c3be2d37808b",
            "5dcc4d25466e29ca390ed6fabb371c69b65dff6fa4e91c34561057a020d6994a",
        ),
        (
            "ba52132a3b62187ce745d10fe830df986cda58732a7988554e1c952574c35617",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "c0670063ec9e2939208082bc3f35d44b8d4c38a211d25a064530f25ba0569f4d",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "42e9bab1f2783a46bbdaf1d7be62ebe66def6649f2c9f83ddc38d5a814f2f203",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "77841a16ade53fded1c520c513006b43083da9188661bddedf6a07e3f9ac916c",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "8fd761ec0c0fed082e1b756e49749e5e15527852cb7750fde24db30adca4ee3e",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "adfa6541c0dbb0d4a2595e17f9a0fdad379858661ba97c9ccd6f086c7856cd46",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "0c7f9dd46ea78d742f95a769a15699e9192ec1caac58035ecefe5d4d16247896",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "5617a9344f4df62c2e72834a02f9c1983502b1cffee9aa8bee2de8a6db3e1a9b",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "6a1e62474cacbc49ab16fa6f10287c1ef4c9dd4edec929c4bd3a24e06bf477cb",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "af742061b80da685f5a51857734749559a17b66715f01c15729d225124e7e04d",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "2fb1a05c304f119e46cccc0a5d1e8a4ffc1830c800a6310ac17c9e0831b2e509",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "0f4a237a27f989990b4f0e505b3aa11827028e5fe3bcfae235752c670d6edbf3",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "e984a63e13fe9f2774c1dc29296874329ffe831c3c2e3fff52a8add6b0825479",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "07f5ed42f2f7ebc3845dfadf3edcf4d47a59cfdc07769ff78f6ca80c3865e563",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "2841cd8f429a917ec44b04f9a7f21e61b98150a67ae52e7f0bb3a5b747bd8b8a",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "4cd3dfd78eee1535bd7ca556fb5982057c7689083e31a51aaf64d659e7ef7fc2",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "394d3193d31038065ed42851502689982fac7656d51e26905620d5bc6b7ce9b9",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "e19c71650957b88bd61f8bc03067db840da8e7221932e17dd12fce4d36a46736",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "b3b91f738a882a2f5a36739db66c77ec97e87448f690d6045e9f7439945a3ca0",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "57a489c37c680cca1cbcf96c7370c5d670f0a26f33af78006343a0d042145211",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "4461517c8474347727cd6fcf24f562de2b0b769843236f94e5b372946a1f4d0f",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "11553c1ba9d0f39310ed4bd96ecf68351e84dc7d306c44d2310d303f9d72ced2",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "8a5d4f06d4022d21e880090428a97afd03e50601dd86f7766f2165853284d17d",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "827e63816066ef34d783a8d2e242575fe0f6e171ec67f259195f6e679553b473",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "0bb4a0316cbedc657e507b64b9b9390d87a3bbf21f3036e49b45914435f8b6df",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "35ae7199a1b067be0cec2893a710d39e12c09c3a86ebef8f9a1d28e96064f935",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "f73aca9e25803b8fe93ad98fea63fb229ffe1426d379d7a23d9bcc940f541a13",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "13f5ef161ddd68e694ba2510dc4ab3f547f7cd82126b4211cc2f58f5c0a14bf1",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "0a565790ee54d0bb7f9fe61dcb60b5456a060e54705228dd5ae1dce4e26db561",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "cfe1aaa89b7073dde28536eedc472f797e30139d8554f6dcfdad7a7c6f805cde",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "d64c57dda707489e43325f1e978ed9ee4c21a155675546cde2ff1af4ec88eb73",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "6ce97cb5991dd73f65765ef47da19860403d328d75b51df034f86ea08e4804e7",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "74a960465fa2c49df5e573b02552b05b9902d0a8381b7d1ab9488b045b447eff",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "7c59ff620e3480808c06d78c796b9eedeee1ad8578cef181b323dd8f3f27fa0d",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "c04584a4eefd122651873d96b4f348cb51f18095701b0c6d822c1b13697b1cf5",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "0019096db697f95842537e35c32412aefabf208ec383edeed310c6a58bd2e29f",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "2be1b196a6fd8c7ab9893523e686c02befc521aad9a7386fb33a9f816030ba67",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "580d2e3cc7fa0740e9c6f65b7d228bf0251de5408b9c0c651eba9e5dc739c058",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "ec96b2bddee4ca2ef0a1f7d675dad479fdec229c4d918dd6f5f136f616c58bd6",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "b02a81d469665204846c31961ceaad55d06ada78587d8f5e0b38785874491d8c",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "ce159d33917d76b7dd9812adb53ab60ac1005eacb0f9f65aa57bbb30a513658f",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "5e70828f3bd8d12ecd595c901f4d63dd97a23eddf4910943473d54cc14527528",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "2b9975eb8b20356819d4d583c6592398b94c78248efe62280251c0745d2e8d87",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "7e7a08448099ad4544f94084a92368e56bef409464a27466b638a5027d285ea7",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "10ab51afa4b74985f54dc1013b988731b41e50e65cd57e47ee2f7e68ccae64c0",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "ce1c4e9bb7ac2b302f8a9f7312e9cf27f70447ac0c273af7a0cc394bd95eb177",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "0b45039b82d73a4a5bd30b938a40dc5fe4962bb07c7d6ed252a0d271f736109d",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "52d80366adee77260285a0e5aaf0420b3daa6d157ab9761d9946dc889ba4354b",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "1efe65957204befa9375d9d09efc2ce1ea4839cfcfd513fdf5a81ce0ea881f49",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "37942685ec21749da9dcdb84f9a63cdbfeb4176371cb3f33ebfb906e36dc5641",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "77b524f390e349d42e6fd0d3f90e787ecbd496166025df2803460ad919d23ce4",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "bce9f39687de65020f55f4de3d4b26410aa3922c41a3b4343f6c2b6fb32f782b",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "746f2f0af602b6d0c3723742a72b27fee624b4755fb9c862b3bcbb07fe42b77e",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "1a849e464b8f55a038d6ed1655db7c3f7cf38f8a0f346afe99062bb58dd8f718",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "a36c659087a4f5f15e7fa3ebd0fb9dd8820c030924728568aed10e4cf5197ae8",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "301317fc8f15db216bec56f38ac352d4d6ba3a37f19f9e70b78a16fb47cb5eb5",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "83094528be0bb362f7587f7fc287a059fb793416051a1fd672ec90bbaaad3632",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "72b4ccf78400f29de24ef128a8a5b01e89a443fc97242beda00941a9e721218d",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "ebf899f40855ad045fba9a18f764eea94cede78b7b783bd4bd7fdcbd0e20ae53",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "98ebff31e550cb2ac295daf094e69e3e2e4a2a63a51ce40107ce079a3c98fa25",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "cf98473a037c2a717ecf68df67b041d7424235e1e3b97d853721442cf9129e03",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "d95b94dea331299424364334ffad956c4e70345936531dc53ba3b2aad3ad10e9",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "b035cd7ba617423d162cac0461f44b3132861df9c0cfeee428847e3e39159b76",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "2c8fa542eab84a653156c0118d4f9dc9182186b0b8f8f2b64eee48c08db8ecc7",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "655eda4346bd62bebd53bd5a94ce3551e9099b2242ecc66df731bf7234798d8e",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "d815c1499e24572081e7b8f25c3803317f03b078a09eefda5407e4bdbe0c4e4f",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "b703665e1f4dfc3dcdc63769db82af9a12d8d595e6b8039208b0fc4c35c3fd47",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "abc275b3bb3be7a8e1e7bb7d44cac6b4f94e9beddf65d2f3e4bbc4986676f9ad",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "ee04d7908e41d33620ad66c8d5feed204cf9bf57c21fe88b0e33176673c9c29b",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "b44b14a7f080d3507511edfc641e440e967baf5ae7ba1e41317e14005cc4c4c9",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "c936b389739f772966a08889a7c76fcb8848c315dcba1d49cb9b7847dc990101",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "91530d48a80f2fcfb973c8ece19731c056152b20096637b973bde85c5126c5c1",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "5872bf3305d69e9f5b111a143743a30e2153d744d1df3f84d409abdc3c61107d",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "01c8496fd9fb160bdca7ed406018ddd5357bc3e7f554c59513d35175b936858c",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "e360c96a3a09232ae42ea1004f5bc945a0d0c1c31e4d4a5eaa750a6b50194514",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
        (
            "eb0e650b125679c66373bb7a851feb2fdfcbca6251486cc0da225d1978112400",
            "9f251faba7797b5ff70da47a84169d1d1d3f31516660f55cf301bb5647222416",
        ),
    }
    if not verified and not EXPECTED_ROOT:
        assert not candidate._SOURCE_READY and candidate._FP is None
        pytest.skip("FP register replay requires a qualified native and libm pair")
    assert verified
    assert candidate._SOURCE_READY, "qualified build unexpectedly declined"
    assert candidate._FP is not None


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("name", ["median_absolute_deviation", "mad_std"])
def test_global_route_and_result_on_every_build(kind, name):
    data = values(kind)
    before = input_state(data)
    expected = getattr(reference, name)(data.copy())
    with capture_dispatch() as log:
        actual = getattr(public, name)(data)
    assert encode(actual) == encode(expected)
    assert input_state(data) == before
    backend = (
        ("rust", "") if candidate._SOURCE_READY else ("astropy", "unsupported domain or disabled")
    )
    assert log == {("stats." + name, *backend): 1}
    if not candidate._SOURCE_READY:
        assert candidate.try_native_mad(data) is None


def seeded(raw, seed):
    data = bytearray(raw)
    status = (int.from_bytes(data[4:6], "little") & ~0x3F) | seed
    mxcsr = (int.from_bytes(data[28:32], "little") & ~0x3F) | seed
    data[4:6] = status.to_bytes(2, "little")
    data[28:32] = mxcsr.to_bytes(4, "little")
    return bytes(data)


def snapshot():
    raw = candidate._FP.capture()
    return (
        int.from_bytes(raw[:2], "little"),
        int.from_bytes(raw[4:6], "little"),
        int.from_bytes(raw[28:32], "little"),
    )


def observe(function, data, baseline, seed=0, keywords=None):
    # Same capture protocol for both roles. No route spy/counter/profile/timer
    # is active here. Policy is explicitly always-warning for comparable QA.
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        candidate._FP.restore(seeded(baseline, seed))
        prior = snapshot()
        try:
            result = function(data, **(keywords or {}))
        except Exception as error:
            result = ("error", type(error), str(error))
        after = snapshot()
        messages = [(w.category, str(w.message), w.filename, w.lineno) for w in caught]
    return encode(result), prior, after, messages


@pytest.fixture
def baseline():
    ready()
    # Controlled FP observations exclude interleaved external floating-point
    # callbacks (e.g. Hypothesis's persistent GC timing callback). This isolates
    # the declared arithmetic/status contract; it is not natural-GC equivalence.
    gc_was_enabled = gc.isenabled()
    original = None
    try:
        gc.disable()
        original = candidate._FP.capture()
        assert candidate._FP.standard(original)
        yield original
    finally:
        try:
            if original is not None:
                candidate._FP.restore(original)
        finally:
            (gc.enable if gc_was_enabled else gc.disable)()


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("public_name", ["median_absolute_deviation", "mad_std"])
def test_supported_first_and_repeat_status_values_and_inputs(kind, seed, baseline, public_name):
    a, b = values(kind), values(kind)
    before_a, before_b = input_state(a), input_state(b)
    for _ in range(2):
        expected = observe(getattr(reference, public_name), a, baseline, seed)
        actual = observe(getattr(public, public_name), b, baseline, seed)
        assert actual == expected
    assert input_state(a) == before_a
    assert input_state(b) == before_b


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("layout", ["plain", "readonly", "view"])
@pytest.mark.parametrize("public_name", ["median_absolute_deviation", "mad_std"])
def test_each_supported_case_really_invokes_main_native_separate_from_FP_capture(
    kind, layout, baseline, monkeypatch, public_name
):
    data = values(kind)
    if layout == "readonly":
        data.flags.writeable = False
    if layout == "view":
        owner = np.empty(data.size + 2)
        owner[1:-1] = data
        data = owner[1:-1]
    before = input_state(data)
    calls = []
    original = candidate._native_mad

    def tracked(array):
        assert array is data
        result = original(array)
        calls.append((type(result), float(result)))
        return result

    monkeypatch.setattr(candidate, "_native_mad", tracked)
    with capture_dispatch() as dispatch:
        actual = getattr(public, public_name)(data)
    expected = getattr(reference, public_name)(data)
    assert encode(actual) == encode(expected)
    assert len(calls) == 1 and calls[0][0] is float
    assert dispatch == {("stats." + public_name, "rust", ""): 1}
    assert input_state(data) == before


@pytest.mark.parametrize("kind", ["inexact_subtraction", "inexact_center", "inexact_final"])
def test_genuine_raw_native_inexact_survives_independently_of_metadata_replay(kind, baseline):
    # Warm only in this separate raw-native diagnostic. A repeated exact-zero
    # native control must itself stay clear before asserting the inexact cases.
    native = candidate._NATIVE_MAD
    zero = np.zeros(257)
    native(zero)
    clean = seeded(baseline, 0)
    candidate._FP.restore(clean)
    result_zero = native(zero)
    flags_zero = snapshot()
    assert result_zero == 0.0
    assert flags_zero[1] & 0x3F == 0 and flags_zero[2] & 0x3F == 0
    data = values(kind)
    candidate._FP.restore(clean)
    result = native(data)
    flags = snapshot()
    assert (flags[1] | flags[2]) & 0x20
    assert struct.pack("=d", result) == struct.pack(
        "=d", float(reference.median_absolute_deviation(data))
    )


def unsupported(kind):
    if kind == "small":
        return np.zeros(33), {}
    if kind == "float32":
        return np.zeros(257, dtype=np.float32), {}
    if kind == "integer":
        return np.zeros(257, dtype=np.int64), {}
    if kind == "byteorder":
        return np.zeros(257, dtype=">f8"), {}
    if kind == "strided":
        return np.zeros(514)[::2], {}
    if kind == "unaligned":
        storage = np.zeros(257 * 8 + 1, dtype=np.uint8)
        data = np.ndarray((257,), dtype=np.float64, buffer=storage, offset=1)
        assert data.flags.c_contiguous and not data.flags.aligned
        return data, {}
    if kind == "metadata":
        return np.zeros(257, dtype=np.dtype("f8", metadata={"tag": 1})), {}
    if kind == "low":
        return np.full(257, np.array([MIN_BITS - 1], dtype=np.uint64).view(np.float64)[0]), {}
    if kind == "high":
        return np.full(257, np.array([MAX_BITS + 1], dtype=np.uint64).view(np.float64)[0]), {}
    if kind == "subnormal":
        return np.full(257, np.array([1], dtype=np.uint64).view(np.float64)[0]), {}
    if kind == "nan":
        return np.full(257, np.nan), {}
    if kind == "infinity":
        return np.full(257, np.inf), {}
    if kind == "multidim":
        return np.zeros((16, 32)), {}
    if kind == "subclass":
        return np.zeros(257).view(ArraySubclass), {}
    if kind == "masked":
        return np.ma.array(np.zeros(257), mask=np.arange(257) % 2 == 0), {}
    if kind == "empty":
        return np.empty(0), {}
    if kind == "axis":
        return np.zeros(257), {"axis": 0}
    if kind == "invalid_axis":
        return np.zeros(257), {"axis": "wrong"}
    if kind == "nan_mode":
        return np.zeros(257), {"ignore_nan": True}
    if kind == "custom_func":
        return np.zeros(257), {"func": np.mean}
    if kind == "invalid_func":
        return np.zeros(257), {"func": object()}
    raise AssertionError(kind)


@pytest.mark.parametrize(
    "kind",
    [
        "small",
        "float32",
        "integer",
        "byteorder",
        "strided",
        "unaligned",
        "metadata",
        "low",
        "high",
        "subnormal",
        "nan",
        "infinity",
        "multidim",
        "subclass",
        "masked",
        "empty",
        "nan_mode",
        "custom_func",
        "invalid_func",
    ],
)
@pytest.mark.parametrize("public_name", ["median_absolute_deviation", "mad_std"])
def test_unsupported_whole_reference_including_failures(kind, baseline, monkeypatch, public_name):
    a, keywords = unsupported(kind)
    b, _ = unsupported(kind)
    before_a, before_b = input_state(a), input_state(b)

    def forbidden(*args):
        raise AssertionError("unsupported input reached native")

    # ND183 explicitly expands this historical C2D route. All numerical,
    # warning, FP-status and input-state assertions below remain unchanged.
    if kind != "multidim":
        monkeypatch.setattr(candidate, "_native_mad", forbidden)
    expected = observe(getattr(reference, public_name), a, baseline, 0, keywords)
    actual = observe(getattr(public, public_name), b, baseline, 0, keywords)
    assert actual == expected
    # Compare actual reference transitions on independent equivalent inputs.
    after_a, after_b = input_state(a), input_state(b)
    assert before_a[:-1] == before_b[:-1]
    assert after_a[:-1] == after_b[:-1]
    # Identity preservation is measured per caller, never by equating IDs of
    # independent reference/candidate arrays or metadata descriptors.
    assert tuple(x == y for x, y in zip(before_a[-1], after_a[-1])) == tuple(
        x == y for x, y in zip(before_b[-1], after_b[-1])
    )


@pytest.mark.parametrize("control", ["downward", "towardzero", "FTZ", "DAZ", "x87_precision"])
@pytest.mark.parametrize("public_name", ["median_absolute_deviation", "mad_std"])
def test_nondefault_hardware_controls_whole_fallback(control, baseline, monkeypatch, public_name):
    raw = bytearray(seeded(baseline, 0))
    cw = int.from_bytes(raw[:2], "little")
    mx = int.from_bytes(raw[28:32], "little")
    if control in ["downward", "towardzero"]:
        mode = 0x0400 if control == "downward" else 0x0C00
        cw = (cw & ~0x0C00) | mode
        mx = (mx & ~0x6000) | (mode << 3)
    if control == "FTZ":
        mx |= 0x8000
    if control == "DAZ":
        mx |= 0x0040
    if control == "x87_precision":
        cw &= ~0x0300
    raw[:2] = cw.to_bytes(2, "little")
    raw[28:32] = mx.to_bytes(4, "little")
    changed = bytes(raw)
    assert not candidate._FP.standard(changed)
    monkeypatch.setattr(
        candidate, "_native_mad", lambda *args: pytest.fail("native under controls")
    )
    assert observe(getattr(public, public_name), np.zeros(257), changed) == observe(
        getattr(reference, public_name), np.zeros(257), changed
    )


@pytest.mark.parametrize("which", ["policy", "callback", "buffer", "backend", "disable"])
@pytest.mark.parametrize("public_name", ["median_absolute_deviation", "mad_std"])
def test_runtime_and_backend_controls_fallback(which, baseline, monkeypatch, public_name):
    old_errors, old_callback, old_buffer = np.geterr(), np.geterrcall(), np.getbufsize()

    def forbidden(*args):
        raise AssertionError("native under nondefault runtime")

    monkeypatch.setattr(candidate, "_native_mad", forbidden)
    try:
        if which == "policy":
            np.seterr(over="raise")
        if which == "callback":
            np.seterrcall(lambda *args: None)
        if which == "buffer":
            np.setbufsize(16384)
        if which == "disable":
            monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        with use_backend("astropy" if which == "backend" else "auto"):
            with capture_dispatch() as dispatch:
                actual = getattr(public, public_name)(np.zeros(257))
        assert encode(actual) == encode(getattr(reference, public_name)(np.zeros(257)))
        assert dispatch == {
            ("stats." + public_name, "astropy", "unsupported domain or disabled"): 1
        }
    finally:
        np.seterr(**old_errors)
        np.seterrcall(old_callback)
        np.setbufsize(old_buffer)


def test_results_below_input_lower_bound_remain_valid(baseline):
    value = public.median_absolute_deviation(values("small_result"))
    assert type(value) is np.float64
    assert value == 2.0**-181


def test_internal_decline_never_dispatches_or_calls_reference(baseline, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("internal helper must not dispatch/fallback")

    monkeypatch.setattr(reference, "median_absolute_deviation", forbidden)
    monkeypatch.setattr(candidate._config, "record_dispatch", forbidden)
    assert candidate.try_native_mad(np.zeros(257)) is None


@pytest.mark.parametrize(
    "role", ["mean_code", "reference_code", "reference_std_code", "native_binding", "bit_ufunc"]
)
@pytest.mark.parametrize("public_name", ["median_absolute_deviation", "mad_std"])
def test_live_role_drift_declines_to_current_reference(role, baseline, monkeypatch, public_name):
    def wrong_mean(a, axis=None, dtype=None, out=None, keepdims=np._NoValue, *, where=np._NoValue):
        return 7.0

    def wrong_mad(data, axis=None, func=None, ignore_nan=False):
        return 7.0

    if role == "mean_code":
        monkeypatch.setattr(candidate._MEAN_WRAPPED, "__code__", wrong_mean.__code__)
    if role == "reference_code":
        monkeypatch.setattr(reference.median_absolute_deviation, "__code__", wrong_mad.__code__)
    if role == "reference_std_code":
        monkeypatch.setattr(reference.mad_std, "__code__", wrong_mad.__code__)
    if role == "native_binding":
        monkeypatch.setattr(candidate._native, "median_absolute_deviation", wrong_mad)
    if role == "bit_ufunc":
        monkeypatch.setattr(np, "bitwise_and", np.logical_or)
    monkeypatch.setattr(candidate, "_native_mad", lambda *args: pytest.fail("native after drift"))
    expected = getattr(reference, public_name)(np.zeros(257))
    actual = getattr(public, public_name)(np.zeros(257))
    assert encode(actual) == encode(expected)


@pytest.mark.parametrize("role", ["mean_lambda", "mean_defaults", "native_python"])
def test_preimport_foreign_role_is_passive_not_a_hidden_native_success(role, baseline):
    code = r"""
import sys
sys.path.insert(0, sys.argv[1])
import numpy as np
from astropy import stats as reference
from rastropy import _native
if sys.argv[2] == 'mean_lambda':
    np.mean = lambda *a, **k: 9.0
elif sys.argv[2] == 'mean_defaults':
    np.mean.__wrapped__.__defaults__=(None,np.float32,None,np._NoValue)
else:
    _native.median_absolute_deviation = lambda *a, **k: 9.0
from rastropy.stats import _mad_status174 as c
from rastropy import stats as public
assert not c._SOURCE_READY
x=np.zeros(257)
a=reference.median_absolute_deviation(x)
b=public.median_absolute_deviation(x)
assert type(a) is type(b) and a == b
"""
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, str(PACKAGE_PARENT), role],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("public_name", ["median_absolute_deviation", "mad_std"])
def test_source_or_platform_gate_false_remains_whole_reference(baseline, monkeypatch, public_name):
    monkeypatch.setattr(candidate, "_SOURCE_READY", False)
    monkeypatch.setattr(candidate, "_native_mad", lambda *args: pytest.fail("native despite gate"))
    assert observe(getattr(public, public_name), np.zeros(257), baseline, 63) == observe(
        getattr(reference, public_name), np.zeros(257), baseline, 63
    )


@pytest.mark.parametrize("seed", [0, 63])
@pytest.mark.parametrize("public_name", ["median_absolute_deviation", "mad_std"])
def test_fresh_process_first_and_repeat_words_without_route_spy(seed, baseline, public_name):
    code = r"""
import sys,struct
sys.path.insert(0,sys.argv[1])
import numpy as np
from numpy._core import multiarray
from astropy import stats as reference
from rastropy.stats import _mad_status174 as c
from rastropy import stats as public
assert c._SOURCE_READY and c._FP is not None
assert vars(multiarray).get('_RUST_NUMPY_BORROW_CHECKING_API') is None
x=np.zeros(257)
raw=bytearray(c._FP.capture());seed=int(sys.argv[2])
raw[4:6]=((int.from_bytes(raw[4:6],'little') & ~63)|seed).to_bytes(2,'little')
raw[28:32]=((int.from_bytes(raw[28:32],'little') & ~63)|seed).to_bytes(4,'little')
base=bytes(raw)
def sample(fn):
    c._FP.restore(base)
    value=fn(x)
    after=c._FP.capture()
    words=(int.from_bytes(after[:2],'little'),int.from_bytes(after[4:6],'little'),
           int.from_bytes(after[28:32],'little'))
    return type(value),struct.pack('=d',float(value)),words
name=sys.argv[3]
ref=getattr(reference,name); actual=getattr(public,name)
r1=sample(ref)
rw=sample(ref)
a1=sample(actual)
assert vars(multiarray).get('_RUST_NUMPY_BORROW_CHECKING_API') is not None
rw_after=sample(ref)
a2=sample(actual)
assert a1==rw and a2==rw_after
assert a1[1]==struct.pack('=d',0.0)
"""
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, str(PACKAGE_PARENT), str(seed), public_name],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("public_name", ["median_absolute_deviation", "mad_std"])
def test_unsupported_array_protocol_is_invoked_only_by_whole_reference(
    baseline, monkeypatch, public_name
):
    class Input:
        def __init__(self):
            self.calls = []

        def __array__(self, dtype=None, copy=None):
            self.calls.append((dtype, copy))
            return np.zeros(257, dtype=dtype)

    a, b = Input(), Input()
    monkeypatch.setattr(candidate, "_native_mad", lambda *args: pytest.fail("native protocol"))
    expected = getattr(reference, public_name)(a)
    actual = getattr(public, public_name)(b)
    assert encode(actual) == encode(expected)
    assert a.calls == b.calls and len(a.calls) == 1


@pytest.mark.parametrize("public_name", ["median_absolute_deviation", "mad_std"])
@pytest.mark.parametrize(
    "kind", ["small", "byteorder", "strided", "metadata", "multidim", "nan_mode"]
)
def test_global_decline_precedes_generic_eligibility_and_old_raw_call(
    public_name, kind, baseline, monkeypatch
):
    data, kwargs = unsupported(kind)

    def forbidden(*args, **kwargs):
        raise AssertionError("global call entered old generic/raw route")

    monkeypatch.setattr(public, "_eligible", forbidden)
    if kind != "multidim":
        monkeypatch.setattr(candidate, "_native_mad", forbidden)
    with capture_dispatch() as dispatch:
        actual = getattr(public, public_name)(data, **kwargs)
    expected = getattr(reference, public_name)(data, **kwargs)
    assert encode(actual) == encode(expected)
    # The original C2D fixture is unchanged; only its supported route expands.
    expected_route = (
        ("stats." + public_name, "rust", "")
        if kind == "multidim"
        else ("stats." + public_name, "astropy", "unsupported domain or disabled")
    )
    assert dispatch == {expected_route: 1}


@pytest.mark.parametrize("public_name", ["median_absolute_deviation", "mad_std"])
@pytest.mark.parametrize("kind", ["axis", "short_stack"])
def test_existing_axis_and_short_stack_routes_do_not_enter_global_helper(
    public_name, kind, baseline, monkeypatch
):
    def forbidden(*args, **kwargs):
        raise AssertionError("non-global call entered new global helper")

    monkeypatch.setattr(public, "_try_native_mad_status174", forbidden)
    data = np.arange(1024.0) if kind == "axis" else np.arange(42.0).reshape(3, 2, 7)
    before = input_state(data)
    expected = getattr(reference, public_name)(data, axis=0)
    with capture_dispatch() as dispatch:
        actual = getattr(public, public_name)(data, axis=0)
    assert encode(actual) == encode(expected)
    assert dispatch == {("stats." + public_name, "rust", ""): 1}
    assert input_state(data) == before


def test_per_install_source_and_native_hashes_decline_unverified_build(baseline, monkeypatch):
    original = candidate._sha
    native_path = Path(candidate._native.__file__).resolve()

    def changed(path):
        return "0" * 64 if Path(path).resolve() == native_path else original(path)

    monkeypatch.setattr(candidate, "_sha", changed)
    assert not candidate._audit_sources()
    monkeypatch.setattr(candidate, "_SOURCE_READY", candidate._audit_sources())
    monkeypatch.setattr(candidate, "_native_mad", lambda *args: pytest.fail("unverified native"))
    assert candidate.try_native_mad(np.zeros(257)) is None


def test_unvalidated_mix_of_known_binaries_declines(baseline, monkeypatch):
    original = candidate._sha
    current = original(candidate._native.__file__)
    other_math = next(
        m for _, m in candidate._AUDITED_BINARIES if (current, m) not in candidate._AUDITED_BINARIES
    )

    def changed(path):
        return other_math if path == candidate._LIBM_PATH else original(path)

    monkeypatch.setattr(candidate, "_sha", changed)
    assert not candidate._audit_sources()


@pytest.mark.parametrize("public_name", ["median_absolute_deviation", "mad_std"])
def test_funcs_only_reducer_rebind_declines_to_current_reference(
    public_name, baseline, monkeypatch
):
    original_export = reference.median_absolute_deviation

    def changed(data, axis=None, func=None, ignore_nan=False):
        return np.float64(7.0)

    monkeypatch.setattr(candidate._FUNCS, "median_absolute_deviation", changed)
    assert reference.median_absolute_deviation is original_export
    assert candidate._FUNCS.median_absolute_deviation is not original_export
    monkeypatch.setattr(
        candidate, "_native_mad", lambda *args: pytest.fail("native after deep drift")
    )
    data = np.zeros(257)
    assert observe(getattr(public, public_name), data, baseline, 63) == observe(
        getattr(reference, public_name), data, baseline, 63
    )
    with capture_dispatch() as dispatch:
        actual = getattr(public, public_name)(data)
    expected = getattr(reference, public_name)(data)
    assert encode(actual) == encode(expected)
    assert dispatch == {("stats." + public_name, "astropy", "unsupported domain or disabled"): 1}


def test_preimport_funcs_only_reducer_is_passive_no_native(baseline):
    code = r"""
import sys, struct
sys.path.insert(0, sys.argv[1])
import numpy as np
from astropy import stats as reference
import astropy.stats.funcs as funcs
original_export=reference.median_absolute_deviation
def changed(data,axis=None,func=None,ignore_nan=False):
    return np.float64(7.0)
funcs.median_absolute_deviation=changed
assert reference.median_absolute_deviation is original_export
from rastropy import stats as public
from rastropy.stats import _mad_status174 as c
assert not c._SOURCE_READY
# The negative source guard is the tested reason for decline; any accidental
# re-entry to the dependency adapter must fail, rather than hide as parity.
def forbidden(*args):
    raise AssertionError('native after preimport funcs drift')
c._native_mad=forbidden
# Use the verified same glibc status reader from the normally pinned parent
# module's class. Source-false skips production creation, not these QA readings.
fp=c._Environment()
x=np.zeros(257)
base=bytearray(fp.capture())
base[4:6]=((int.from_bytes(base[4:6],'little') & ~63)|63).to_bytes(2,'little')
base[28:32]=((int.from_bytes(base[28:32],'little') & ~63)|63).to_bytes(4,'little')
base=bytes(base)
def sample(fn):
    fp.restore(base)
    value=fn(x)
    raw=fp.capture()
    words=(int.from_bytes(raw[:2],'little'),int.from_bytes(raw[4:6],'little'),
           int.from_bytes(raw[28:32],'little'))
    return type(value),struct.pack('=d',float(value)),words
for name in ('median_absolute_deviation','mad_std'):
    assert sample(getattr(public,name))==sample(getattr(reference,name))
"""
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, str(PACKAGE_PARENT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
