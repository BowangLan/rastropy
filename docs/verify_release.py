"""Independently verify published benchmark/source and optional release archives.

This checks recorded bytes and metadata, not numerical equivalence or timing
representativeness. It never extracts archives or imports the measured library.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import tarfile
import tomllib
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def digest(mapping):
    return sha(json.dumps(mapping, sort_keys=True).encode())


def source_members(path):
    with tarfile.open(path) as archive:
        files = {}
        for member in archive.getmembers():
            name = PurePosixPath(member.name)
            if name.is_absolute() or '..' in name.parts:
                raise ValueError('unsafe source archive path')
            if member.isdir():
                continue
            if not member.isfile() or member.name in files:
                raise ValueError('non-regular or repeated source archive member')
            files[member.name] = archive.extractfile(member).read()
    return files


def verify(directory, wheel=None, sdist=None):
    if not __debug__:
        raise RuntimeError('verification requires assertions; do not use python -O')
    directory = Path(directory)
    revisions = json.loads((directory / 'source-index.json').read_text())['revisions']
    expected_reports = {}
    identities = set()
    natives = set()
    latest_source_bytes = {}
    for revision in revisions:
        path = directory / revision['archive']
        assert sha(path.read_bytes()) == revision['archive_sha256'], path
        assert digest(revision['source_files_sha256']) == revision['source_sha256'], path
        members = source_members(path)
        latest_source_bytes = {}
        for name, expected in revision['source_files_sha256'].items():
            matches = [value for key, value in members.items() if key.endswith('/' + name)]
            assert len(matches) == 1 and sha(matches[0]) == expected, (path, name)
            latest_source_bytes[name] = matches[0]
        for name in revision['reports']:
            assert name not in expected_reports, name
            expected_reports[name] = revision
    actual_reports = {}
    for path in directory.glob('*.json'):
        payload = json.loads(path.read_text())
        if 'metadata' in payload and 'results' in payload:
            actual_reports[path.name] = payload
    assert set(actual_reports) == set(expected_reports), 'unindexed or missing reports'
    counts = Counter()
    controls = 0
    for name, report in actual_reports.items():
        revision = expected_reports[name]
        metadata = report['metadata']
        options = metadata['benchmark_options']
        assert [row['case'] for row in report['results']] == options['cases'], name
        assert all(row['tier'] == options['tier'] for row in report['results']), name
        assert metadata['source_sha256'] == revision['source_sha256'], name
        assert metadata['source_files_sha256'] == revision['source_files_sha256'], name
        assert metadata['runtime_identity'] == revision['runtime_identity'], name
        assert metadata['versions'] == metadata['runtime_identity']['versions'], name
        runtime = digest(metadata['runtime_identity'])
        assert metadata['runtime_sha256'] == runtime, name
        native = metadata['runtime_identity']['native_binary_sha256']
        assert metadata['native_binary_sha256'] == native, name
        version = tuple(int(part) for part in metadata['versions']['rastropy'].split('.')[:2])
        check_inputs = version >= (0, 6) or 'inputs_sha256' in metadata
        if check_inputs:
            assert metadata['inputs_sha256'] == digest(metadata['sources']), name
        identities.add(runtime)
        natives.add(native)
        for row in report['results']:
            counts[row['status']] += 1
            assert row['status'] in {'passed', 'skipped'}, (name, row)
            if row['status'] == 'skipped':
                assert row['reason'] and 'speedup' not in row, (name, row)
                continue
            assert row['parity']['status'] == 'passed_on_benchmark_input', name
            assert row['source_sha256'] == metadata['source_sha256'], name
            assert row['runtime_sha256'] == runtime, name
            if check_inputs:
                assert row['inputs_sha256'] == metadata['inputs_sha256'], name
            for timing in row['timings'].values():
                values = timing['seconds']
                assert len(values) == metadata['repeats'], name
                assert all(math.isfinite(v) and v > 0 for v in values), name
                assert statistics.median(values) == timing['median_seconds'], name
            reference = row['timings']['astropy']['median_seconds']
            candidate = row['timings']['rastropy']['median_seconds']
            aa_control = row['timings']['astropy_control']['median_seconds']
            assert row['speedup'] == reference / candidate, name
            assert row['aa_ratio'] == reference / aa_control, name
            low, high = row['speedup_bootstrap_95_interval']
            assert 0 < low <= high and math.isfinite(high), name
            speedup, aa = row['speedup'], row['aa_ratio']
            enough = (metadata['repeats'] >= 5 and abs(aa - 1) <= 0.05
                      and abs(speedup - 1) > max(0.05, 2 * abs(aa - 1)))
            verdict = ('faster' if enough and low > 1 and speedup > 1 else
                       'slower' if enough and high < 1 and speedup < 1 else 'inconclusive')
            assert row['performance_verdict'] == verdict, name
            for control in row.get('algorithm_controls', {}).values():
                controls += 1
                assert control['parity']['status'] == 'passed_on_benchmark_input', name
                assert control['parity']['warnings'] == row['parity']['warnings'], name
                assert control['timing_key'] in row['timings'], name
                seconds = row['timings'][control['timing_key']]['median_seconds']
                assert control['speedup_vs_astropy'] == reference / seconds, name
                assert control['rastropy_speedup_vs_control'] == seconds / candidate, name
            assert ('memory' in row) == metadata['benchmark_options']['memory_requested'], name
            if 'memory' in row:
                assert set(row['memory']) == {'astropy', 'rastropy'}, name
                for memory in row['memory'].values():
                    assert memory['source_sha256'] == metadata['source_sha256'], name
                    assert memory['runtime_sha256'] == runtime, name
                    if check_inputs:
                        assert memory['inputs_sha256'] == metadata['inputs_sha256'], name
    latest = revisions[-1]
    if wheel:
        assert len(natives) == 1, 'wheel matching requires one measured native binary'
        with zipfile.ZipFile(wheel) as archive:
            for name, expected in latest['source_files_sha256'].items():
                if name.startswith('src/') and name.endswith('.py'):
                    assert sha(archive.read(name.removeprefix('src/'))) == expected, name
            extensions = [p for p in archive.namelist() if p.endswith('.so')]
            assert len(extensions) == 1
            assert sha(archive.read(extensions[0])) == next(iter(natives))
    normalized_metadata = {}
    if sdist:
        members = source_members(sdist)
        forbidden = {'dist', 'target', 'benchmark-results', '.git', '.venv', '__pycache__',
                     '.pytest_cache', '.hypothesis', '.ruff_cache'}
        assert all(not (set(PurePosixPath(p).parts) & forbidden) for p in members)
        for name, expected in latest['source_files_sha256'].items():
            matches = [value for key, value in members.items() if key.endswith('/' + name)]
            assert len(matches) == 1, name
            if sha(matches[0]) != expected and name == 'Cargo.toml':
                # Maturin's sdist builder explicitly adds its discovered readme.
                # Compare the entire parsed manifest, allowing only that field;
                # all code, compiler flags and dependency declarations must match.
                original = tomllib.loads(latest_source_bytes[name].decode())
                packaged = tomllib.loads(matches[0].decode())
                assert 'readme' not in original['package'], name
                assert packaged['package'].pop('readme', None) == 'README.md', name
                assert packaged == original, name
                normalized_metadata[name] = 'Maturin adds package.readme=README.md only'
            else:
                assert sha(matches[0]) == expected, name
    return {'reports': len(actual_reports), 'source_revisions': len(revisions),
            'source_files_per_revision': [len(r['source_files_sha256']) for r in revisions],
            'results': dict(counts), 'named_algorithm_controls': controls,
            'runtime_identities': len(identities), 'native_binaries': len(natives),
            'wheel_verified': bool(wheel), 'sdist_verified': bool(sdist),
            'sdist_metadata_normalizations': normalized_metadata}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--wheel', type=Path)
    parser.add_argument('--sdist', type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.directory, args.wheel, args.sdist), indent=2))
