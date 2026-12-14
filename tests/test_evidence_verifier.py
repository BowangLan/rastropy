"""Evidence corruption/inventory failures; no scientific imports required."""

import hashlib
import importlib.util
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[1] / "benchmarks" / "verify_evidence.py"
_SPEC = importlib.util.spec_from_file_location("_evidence_verifier_under_test", _SCRIPT)
_VERIFIER = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_VERIFIER)


class EvidenceVerifierTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def fixture(self, members, inventory):
        archive = self.root / "evidence.tar.gz"
        with tarfile.open(archive, "w:gz") as output:
            for name, contents in members:
                info = tarfile.TarInfo(name)
                info.size = len(contents)
                output.addfile(info, io.BytesIO(contents))
        index = self.root / "source-index.json"
        index.write_text(json.dumps({"members": inventory}))
        return (
            hashlib.sha256(archive.read_bytes()).hexdigest(),
            hashlib.sha256(index.read_bytes()).hexdigest(),
        )

    @staticmethod
    def row(name, contents):
        return {
            "path": name,
            "bytes": len(contents),
            "sha256": hashlib.sha256(contents).hexdigest(),
        }

    def test_portable_check_requires_no_original_build_paths(self):
        payload = b"retained numerical report\n"
        pins = self.fixture([("run/report.json", payload)], [self.row("run/report.json", payload)])
        proof = _VERIFIER.verify(self.root, *pins)
        self.assertEqual(proof["verified_members"], 1)
        self.assertEqual(proof["decoded_payload_bytes"], len(payload))
        self.assertFalse(proof["current_origins_checked"])

    def test_trusted_archive_digest_detects_modified_container(self):
        pins = self.fixture([("report", b"ok")], [self.row("report", b"ok")])
        with (self.root / "evidence.tar.gz").open("ab") as stream:
            stream.write(b"unexpected trailing bytes")
        with self.assertRaisesRegex(ValueError, "archive digest differs"):
            _VERIFIER.verify(self.root, *pins)

    def test_wrong_indexed_payload_is_rejected_even_with_correct_container_pins(self):
        pins = self.fixture([("report", b"bad")], [self.row("report", b"old")])
        with self.assertRaisesRegex(ValueError, "member digest differs"):
            _VERIFIER.verify(self.root, *pins)

    def test_missing_extra_and_duplicate_members_are_rejected(self):
        cases = [
            ([], [self.row("missing", b"x")], "indexed members missing"),
            ([("extra", b"x")], [], "unindexed archive member"),
            ([("same", b"x"), ("same", b"x")], [self.row("same", b"x")], "duplicate archive"),
            ([("one", b"x")], [self.row("one", b"x")] * 2, "duplicate index"),
        ]
        for members, inventory, message in cases:
            with self.subTest(message=message):
                pins = self.fixture(members, inventory)
                with self.assertRaisesRegex(ValueError, message):
                    _VERIFIER.verify(self.root, *pins)

    def test_declared_payload_limit_is_enforced_before_tar_read(self):
        pins = self.fixture([("report", b"xx")], [self.row("report", b"xx")])
        with self.assertRaisesRegex(ValueError, "decoded-byte limit"):
            _VERIFIER.verify(self.root, *pins, max_decoded_bytes=1)

    def test_optional_origin_check_detects_source_drift(self):
        origin = self.root / "original-report"
        origin.write_bytes(b"ok")
        row = {**self.row("report", b"ok"), "origin": str(origin)}
        pins = self.fixture([("report", b"ok")], [row])
        self.assertTrue(
            _VERIFIER.verify(self.root, *pins, check_origins=True)["current_origins_checked"]
        )
        origin.write_bytes(b"no")
        with self.assertRaisesRegex(ValueError, "origin digest differs"):
            _VERIFIER.verify(self.root, *pins, check_origins=True)

    def test_origin_check_requires_every_original_file(self):
        row = {**self.row("report", b"ok"), "origin": str(self.root / "missing-original")}
        pins = self.fixture([("report", b"ok")], [row])
        with self.assertRaisesRegex(ValueError, "regular file required"):
            _VERIFIER.verify(self.root, *pins, check_origins=True)

    def test_noncanonical_index_path_and_wrong_size_are_rejected(self):
        cases = [
            ([self.row("../outside", b"x")], "noncanonical member path"),
            ([{**self.row("report", b"x"), "bytes": 2}], "member size differs"),
        ]
        for inventory, message in cases:
            with self.subTest(message=message):
                pins = self.fixture([("report", b"x")], inventory)
                with self.assertRaisesRegex(ValueError, message):
                    _VERIFIER.verify(self.root, *pins)

    def test_nonregular_tar_members_are_rejected_without_extraction(self):
        pins = self.fixture([], [self.row("link", b"")])
        archive = self.root / "evidence.tar.gz"
        with tarfile.open(archive, "w:gz") as output:
            link = tarfile.TarInfo("link")
            link.type = tarfile.SYMTYPE
            link.linkname = "outside"
            output.addfile(link)
        pins = (hashlib.sha256(archive.read_bytes()).hexdigest(), pins[1])
        with self.assertRaisesRegex(ValueError, "nonregular archive member"):
            _VERIFIER.verify(self.root, *pins)


if __name__ == "__main__":
    unittest.main()
