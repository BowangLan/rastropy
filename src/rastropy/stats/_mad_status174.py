"""Private bounded global MAD status operations; decline without fallback or dispatch."""

import ctypes
import hashlib
import importlib
import sys
import types
from pathlib import Path

import numpy as np
from astropy import stats as reference

from rastropy import _config, _native

__all__ = []

# Resolve each installed package from its actual module; only the known, tested
# native and dependency payloads admit acceleration. Different builds decline.
_MODULE_SHA256 = {
    "rastropy._config": "f7b62f8aee4e53ce9d64e57b3dcf35917fe5dacf12aea0113b99a24786045fb8",
    "numpy._core._multiarray_umath": (
        "1650f5b6a42b0022f9821b475725469237dbc77595f1d5c7ae7bbc0288002095"
    ),
    "numpy._core.fromnumeric": "09b04d56271fa78c43f6aca66ec06c802b0b22b026ae2fa6153575459b6dab53",
    "numpy._core._methods": "724facf7e63c5b8fcc2fac14bf31a02cb048d9e28f516d86502ba5077a425476",
    "numpy._core._ufunc_config": "0e938bb63600619bfe9028e8f285f9ddcd925b62d0220690ec4a650a48ac45a5",
    "astropy.stats.funcs": "afc605c04e535ffad810240cd75ad7cb6c7ea30ac52d9e18da8ffbb9d9875350",
}
_LIBM_PATH = "/usr/lib/x86_64-linux-gnu/libm.so.6"
# Each validated extension is paired with its tested glibc math library.
_AUDITED_BINARIES = frozenset(
    {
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
)
_DEFAULT_ERRORS = dict(divide="warn", over="warn", under="ignore", invalid="warn")
_NDARRAY, _F64, _INTP = np.ndarray, np.float64, np.intp
_D64, _U64 = np.dtype(np.float64), np.dtype(np.uint64)
_DTYPE_CLASS = type(_D64)
_MIN_BITS = (1023 - 128) << 52
_MAX_BITS = (1023 + 128) << 52
_ABS_BITS = (1 << 63) - 1
_NATIVE_MAD = _native.median_absolute_deviation
_ARRAY, _MEAN = np.array, np.mean
_SORT, _VIEW, _ALL = np.ndarray.sort, np.ndarray.view, np.ndarray.all
_RESHAPE = np.ndarray.reshape
_AND, _OR = np.logical_and, np.logical_or
_BITS, _EQ, _GE, _LE = np.bitwise_and, np.equal, np.greater_equal, np.less_equal
_METHODS = importlib.import_module("numpy._core._methods")
_NUMERIC = importlib.import_module("numpy._core.fromnumeric")
_UCONFIG = importlib.import_module("numpy._core._ufunc_config")
_FUNCS = importlib.import_module("astropy.stats.funcs")
_REFERENCE_MAD = reference.median_absolute_deviation
_NOVALUE = importlib.import_module("numpy._globals")._NoValue


def _sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _codes(code):
    yield code
    for value in code.co_consts:
        if type(value) is types.CodeType:
            yield from _codes(value)


def _python_role(function, owner, qualname):
    if type(function) is not types.FunctionType or function.__globals__ is not vars(owner):
        return False
    expected = {
        c.co_qualname: c
        for c in _codes(compile(Path(owner.__file__).read_bytes(), str(owner.__file__), "exec"))
    }
    return function.__code__ == expected.get(qualname)


def _initial_defaults(function, defaults, keywords=None):
    if type(function) is not types.FunctionType:
        return False
    current = function.__defaults__
    if defaults is None:
        valid = current is None
    else:
        valid = (
            type(current) is tuple
            and len(current) == len(defaults)
            and all(a is b for a, b in zip(current, defaults))
        )
    actual = function.__kwdefaults__
    if keywords is None:
        return valid and actual is None
    return (
        valid
        and type(actual) is dict
        and all(type(key) is str for key in actual)
        and set(actual) == set(keywords)
        and all(actual[key] is value for key, value in keywords.items())
    )


def _canonical_ufuncs():
    return all(
        type(value) is np.ufunc and value.__name__ == name
        for value, name in [
            (_BITS, "bitwise_and"),
            (_EQ, "equal"),
            (_GE, "greater_equal"),
            (_LE, "less_equal"),
            (_AND, "logical_and"),
            (_OR, "logical_or"),
            (np.add, "add"),
        ]
    )


def _audit_sources():
    try:
        return (
            sys.version_info[:3] == (3, 12, 16)
            and sys.platform == "linux"
            and np.__version__ == "2.5.5"
            and importlib.import_module("astropy").__version__ == "7.2.4"
            and importlib.import_module("rastropy").__version__ == "0.13.0"
            and sys.byteorder == "little"
            and _canonical_ufuncs()
            and _F64.__name__ == "float64"
            and np.uint64.__name__ == "uint64"
            and np.dtype(_INTP).kind == "i"
            and np.dtype(_INTP).itemsize == 8
            and all(
                _sha(importlib.import_module(name).__file__) == expected
                for name, expected in _MODULE_SHA256.items()
            )
            and (_sha(_native.__file__), _sha(_LIBM_PATH)) in _AUDITED_BINARIES
            and _FUNCS.median_absolute_deviation is _REFERENCE_MAD
            and type(_NATIVE_MAD) is types.BuiltinFunctionType
            and _NATIVE_MAD.__name__ == "median_absolute_deviation"
            and _NATIVE_MAD.__module__ in {"rastropy._native", "_native"}
            and _python_role(
                reference.median_absolute_deviation,
                importlib.import_module("astropy.stats.funcs"),
                "median_absolute_deviation",
            )
            and _python_role(
                reference.mad_std, importlib.import_module("astropy.stats.funcs"), "mad_std"
            )
            and _python_role(_config.acceleration_enabled, _config, "acceleration_enabled")
            and _python_role(_config.record_dispatch, _config, "record_dispatch")
            and _python_role(np.geterr, _UCONFIG, "geterr")
            and _python_role(np.geterrcall, _UCONFIG, "geterrcall")
            and _python_role(np.getbufsize, _UCONFIG, "getbufsize")
            and type(_MEAN)
            is getattr(
                importlib.import_module("numpy._core._multiarray_umath"),
                "_ArrayFunctionDispatcher",
                None,
            )
            and _python_role(_MEAN.__wrapped__, _NUMERIC, "mean")
            and _python_role(_METHODS._mean, _METHODS, "_mean")
            and _NUMERIC._methods is _METHODS
            and _METHODS.um is importlib.import_module("numpy._core.umath")
            and np._NoValue is _NOVALUE
            and _initial_defaults(reference.median_absolute_deviation, (None, None, False))
            and _initial_defaults(reference.mad_std, (None, None, False))
            and _initial_defaults(_config.acceleration_enabled, None)
            and _initial_defaults(_config.record_dispatch, ("",))
            and all(_initial_defaults(fn, None) for fn in [np.geterr, np.geterrcall, np.getbufsize])
            and _initial_defaults(
                _MEAN.__wrapped__, (None, None, None, _NOVALUE), {"where": _NOVALUE}
            )
            and _initial_defaults(_METHODS._mean, (None, None, None, False), {"where": True})
            and type(_METHODS.umr_sum) is types.BuiltinFunctionType
            and _METHODS.umr_sum.__name__ == "reduce"
            and _METHODS.umr_sum.__self__ is np.add
            and type(_METHODS.asanyarray) is types.BuiltinFunctionType
            and _METHODS.asanyarray.__name__ == "asanyarray"
            and type(_METHODS.um.true_divide) is np.ufunc
            and _METHODS.um.true_divide.__name__ == "divide"
            and type(_ARRAY) is types.BuiltinFunctionType
            and _ARRAY.__name__ == "array"
            and type(_SORT) is types.MethodDescriptorType
            and _SORT.__name__ == "sort"
            and _SORT.__objclass__ is _NDARRAY
        )
    except (AttributeError, ImportError, KeyError, OSError, TypeError, ValueError):
        return False


class _Environment:
    """Pinned32-byte glibc x86_64 environment; guard work only, never MAD math."""

    def __init__(self):
        path = _LIBM_PATH
        self.library = ctypes.CDLL(path)
        self.get = self.library.fegetenv
        self.get.argtypes, self.get.restype = (ctypes.c_void_p,), ctypes.c_int
        self.set = self.library.fesetenv
        self.set.argtypes, self.set.restype = (ctypes.c_void_p,), ctypes.c_int
        self.storage_type = ctypes.c_longdouble * 2
        if ctypes.sizeof(self.storage_type) != 32 or ctypes.alignment(self.storage_type) < 16:
            raise RuntimeError("unsupported glibc environment storage")

    def capture(self):
        storage = self.storage_type()
        if self.get(ctypes.byref(storage)) != 0:
            raise RuntimeError("cannot capture guard FP environment")
        return ctypes.string_at(ctypes.addressof(storage), 32)

    def restore(self, raw):
        if type(raw) is not bytes or len(raw) != 32:
            raise TypeError("exact 32-byte saved environment required")
        storage = self.storage_type()
        ctypes.memmove(ctypes.addressof(storage), raw, 32)
        if self.set(ctypes.byref(storage)) != 0:
            raise RuntimeError("cannot restore guard FP environment")

    @staticmethod
    def standard(raw):
        control = int.from_bytes(raw[:2], "little")
        mxcsr = int.from_bytes(raw[28:32], "little")
        return control == 0x037F and mxcsr & ~0x3F == 0x1F80


_SOURCE_READY = _audit_sources()
try:
    _FP = _Environment() if _SOURCE_READY else None
except (OSError, RuntimeError):
    _FP = None

# These are live-role checks, not a claim to audit every transitive Python global.
_ROLES = (
    (np, "array", _ARRAY),
    (np, "mean", _MEAN),
    (np, "geterr", np.geterr),
    (np, "geterrcall", np.geterrcall),
    (np, "getbufsize", np.getbufsize),
    (np.ndarray, "sort", _SORT),
    (np.ndarray, "view", _VIEW),
    (np.ndarray, "all", _ALL),
    (np, "float64", _F64),
    (np, "intp", _INTP),
    (np, "ndarray", _NDARRAY),
    (np, "bitwise_and", _BITS),
    (np, "equal", _EQ),
    (np, "greater_equal", _GE),
    (np, "less_equal", _LE),
    (np, "logical_and", _AND),
    (np, "logical_or", _OR),
    (_native, "median_absolute_deviation", _NATIVE_MAD),
    (_FUNCS, "median_absolute_deviation", _REFERENCE_MAD),
    (_NUMERIC, "mean", _MEAN),
    (_NUMERIC, "_methods", _METHODS),
    (_METHODS, "um", _METHODS.um),
    (_METHODS, "nt", _METHODS.nt),
    (_METHODS, "umr_sum", _METHODS.umr_sum),
    (_METHODS, "asanyarray", _METHODS.asanyarray),
    (_METHODS.um, "true_divide", _METHODS.um.true_divide),
    (np, "add", np.add),
    (np, "_NoValue", _NOVALUE),
)


def _capture_python_roles():
    roles = []
    for owner, name in [
        (reference, "median_absolute_deviation"),
        (_FUNCS, "median_absolute_deviation"),
        (reference, "mad_std"),
        (_config, "acceleration_enabled"),
        (_config, "record_dispatch"),
        (_UCONFIG, "geterr"),
        (_UCONFIG, "geterrcall"),
        (_UCONFIG, "getbufsize"),
        (_METHODS, "_mean"),
    ]:
        function = getattr(owner, name, None)
        if type(function) is not types.FunctionType:
            return None
        roles.append(
            (
                owner,
                name,
                function,
                function.__code__,
                function.__defaults__,
                dict(function.__kwdefaults__ or {}),
            )
        )
    return tuple(roles)


_PY_ROLES = _capture_python_roles()
_ERR, _ERRCALL, _BUFSIZE = np.geterr, np.geterrcall, np.getbufsize
_ENABLED = _config.acceleration_enabled
_MEAN_WRAPPED = (
    _MEAN.__wrapped__
    if type(_MEAN)
    is getattr(
        importlib.import_module("numpy._core._multiarray_umath"), "_ArrayFunctionDispatcher", None
    )
    else None
)
if type(_MEAN_WRAPPED) is not types.FunctionType:
    _MEAN_WRAPPED = None
_MEAN_CODE = getattr(_MEAN_WRAPPED, "__code__", None)
_MEAN_DEFAULTS = getattr(_MEAN_WRAPPED, "__defaults__", None)
_MEAN_KEYWORDS = dict(getattr(_MEAN_WRAPPED, "__kwdefaults__", None) or {})


def _same_keywords(actual, expected):
    if actual is None:
        return not expected
    return (
        type(actual) is dict
        and all(type(key) is str for key in actual)
        and set(actual) == set(expected)
        and all(actual[key] is value for key, value in expected.items())
    )


def _roles_live():
    if _PY_ROLES is None:
        return False
    if not all(getattr(owner, name, None) is value for owner, name, value in _ROLES):
        return False
    if (
        getattr(_MEAN, "__wrapped__", None) is not _MEAN_WRAPPED
        or _MEAN_WRAPPED.__code__ is not _MEAN_CODE
        or _MEAN_WRAPPED.__defaults__ is not _MEAN_DEFAULTS
        or not _same_keywords(_MEAN_WRAPPED.__kwdefaults__, _MEAN_KEYWORDS)
    ):
        return False
    for owner, name, function, code, defaults, keywords in _PY_ROLES:
        current = getattr(owner, name, None)
        if (
            current is not function
            or current.__code__ is not code
            or current.__defaults__ is not defaults
            or not _same_keywords(current.__kwdefaults__, keywords)
        ):
            return False
    return True


def _admit(data, axis, func, ignore_nan):
    if not _SOURCE_READY or _FP is None:
        return False
    saved = _FP.capture()
    try:
        if not (_roles_live() and _ENABLED() and _FP.standard(saved)):
            return False
        if not (
            axis is None
            and func is None
            and ignore_nan is False
            and type(data) is _NDARRAY
            and data.ndim == 1
            and data.size >= 256
        ):
            return False
        dtype = data.dtype
        if not (
            type(dtype) is _DTYPE_CLASS
            and dtype.isnative
            and dtype.kind == "f"
            and dtype.itemsize == 8
            and dtype.metadata is None
            and data.flags.c_contiguous
            and data.flags.aligned
        ):
            return False
        if not (_ERR() == _DEFAULT_ERRORS and _ERRCALL() is None and _BUFSIZE() == 8192):
            return False
        # Integer representation tests only. Incidental admission/API status is
        # restored below before either reference fallback or mathematical work.
        words = _VIEW(data, dtype=_U64)
        absolute = _BITS(words, _ABS_BITS)
        valid = _OR(_EQ(absolute, 0), _AND(_GE(absolute, _MIN_BITS), _LE(absolute, _MAX_BITS)))
        return bool(_ALL(valid))
    finally:
        _FP.restore(saved)


def _prepare_native_values(data, axis, func, ignore_nan):
    """Keep the old 1D object; admit only bounded ordinary C-order ND views."""
    if _admit(data, axis, func, ignore_nan):
        return data
    if not _SOURCE_READY or _FP is None:
        return None
    saved = _FP.capture()
    try:
        # Every ND observation/allocation is non-mathematical admission work.
        # Restore its incidental FP environment before native math or fallback.
        if not (
            _roles_live()
            and _ENABLED()
            and _FP.standard(saved)
            and axis is None
            and func is None
            and ignore_nan is False
            and type(data) is _NDARRAY
            and 2 <= data.ndim <= 4
            and data.size >= 256
        ):
            return None
        dtype = data.dtype
        if not (
            type(dtype) is _DTYPE_CLASS
            and dtype.isnative
            and dtype.kind == "f"
            and dtype.itemsize == 8
            and dtype.metadata is None
            and data.flags.c_contiguous
            and data.flags.aligned
            and _ERR() == _DEFAULT_ERRORS
            and _ERRCALL() is None
            and _BUFSIZE() == 8192
            and type(_RESHAPE) is types.MethodDescriptorType
            and _RESHAPE.__name__ == "reshape"
            and _RESHAPE.__objclass__ is _NDARRAY
            and _NDARRAY.reshape is _RESHAPE
        ):
            return None
        # Canonical ndarray.reshape on this nonempty C array is a no-copy view.
        # Both-C-and-F degenerate shapes use the same explicitly C order.
        flat = _RESHAPE(data, (data.size,), order="C")
        if not (
            type(flat) is _NDARRAY
            and flat.dtype is dtype
            and flat.shape == (data.size,)
            and flat.strides == (8,)
            and flat.flags.c_contiguous
            and flat.flags.aligned
            and not flat.flags.owndata
            and flat.flags.writeable == data.flags.writeable
        ):
            return None
        # Reuse the literal old 1D integer-bit bounds and policy admission.
        return flat if _admit(flat, axis, func, ignore_nan) else None
    finally:
        _FP.restore(saved)


def _tiny_kth_sort(n):
    middle = n // 2
    indexes = (middle, n - 1) if n % 2 else (middle - 1, middle, n - 1)
    metadata = _ARRAY(indexes, dtype=_INTP)
    _SORT(metadata, kind="quicksort")


def _native_mad(data):
    """Thin dependency adapter; QA may observe it separately from FP captures."""
    return _NATIVE_MAD(data)


def try_native_mad(data, axis=None, func=None, ignore_nan=False):
    """Return a NumPy scalar on supported input, else None; never dispatch/fallback."""
    values = _prepare_native_values(data, axis, func, ignore_nan)
    if values is None:
        return None
    _tiny_kth_sort(data.size)
    # First reference-median status phase: actual singleton mean, never a
    # hardcoded FP-status operation. Bounded math ordering remains an obligation.
    _MEAN(_ARRAY([0.0], dtype=_F64))
    value = _native_mad(values)
    _tiny_kth_sort(data.size)
    # Actual NumPy operation, not a hardcoded hardware flag change. No capture/
    # restoration/clearing encloses the native math or this final mean.
    result = _MEAN(_ARRAY([value], dtype=_F64))
    return result
