#!/usr/bin/env python3
"""Build the backend wheel with only stdlib and reproducible source inputs."""

import base64
import csv
import hashlib
import io
from pathlib import Path
import sys
import zipfile


def package_files(*, candidate_next=False, release_startup=False, benchmark_candidate=False, benchmark_current=False, benchmark_1720=False, benchmark_1730=False, benchmark_140=False):
    root = Path(__file__).resolve().parent
    files = {p.name: p.read_bytes() for p in sorted((root / "aeb_gh_fixture").glob("*.py"))}
    benchmark = benchmark_candidate or benchmark_current or benchmark_1720 or benchmark_1730 or benchmark_140
    if candidate_next or release_startup or benchmark:
        backend = files["backend.py"].decode()
        start = backend.index("def require_runtime():")
        end = backend.index("\n\nclass TrustedGhEnvironment", start)
        owner = "candidate-101" if release_startup or benchmark else "candidate-090"
        predicate = (root / owner / "require_runtime.py").read_text()
        if benchmark_current or benchmark_1720 or benchmark_1730 or benchmark_140:
            assert predicate.count('("1.0.1", "0.25.0")') == 1
            runtime = '("1.4.0", "0.27.0")' if benchmark_140 else '("1.2.1", "0.25.0")'
            predicate = predicate.replace('("1.0.1", "0.25.0")', runtime)
        files["backend.py"] = (backend[:start] + predicate + backend[end:]).encode()
        assert files["__init__.py"].count(b'VERSION = "1.0.0"') == 1
        version = backend_version(candidate_next, release_startup, benchmark_candidate, benchmark_current, benchmark_1720, benchmark_1730, benchmark_140).encode()
        files["__init__.py"] = files["__init__.py"].replace(b'VERSION = "1.0.0"', b'VERSION = "' + version + b'"')
    if benchmark:
        codex = (root / "candidate-101/benchmark_codex.py").read_bytes()
        if benchmark_1720 or benchmark_1730 or benchmark_140:
            previous = b'CODEX_VERSION = "0.171.0"'
            assert codex.count(previous) == 1
            version = '0.173.0' if benchmark_1730 or benchmark_140 else '0.172.0'
            codex = codex.replace(previous, f'CODEX_VERSION = "{version}"'.encode())
        if benchmark_140:
            files["benchmark_codex_legacy.py"] = codex
            codex = (root / "candidate-140/benchmark_codex.py").read_bytes()
        files["benchmark_codex.py"] = codex
        catalog = root / "candidate-101/codex-catalog"
        for name in ("models.json", "LICENSE", "NOTICE"):
            files["codex-catalog/" + name] = (catalog / name).read_bytes()
        files["__init__.py"] = files["__init__.py"].replace(
            b'agent_import_paths=DOCKER_AGENT_IMPORT_PATHS,',
            b'agent_import_paths={**DOCKER_AGENT_IMPORT_PATHS,\n'
            b'                            "codex": "aeb_gh_fixture.benchmark_codex:BenchmarkCodex"},')
    return files


def backend_version(candidate_next, release_startup, benchmark_candidate, benchmark_current, benchmark_1720=False, benchmark_1730=False, benchmark_140=False):
    if benchmark_140:
        return "1.7.0"
    if benchmark_1730:
        return "1.6.0"
    if benchmark_1720:
        return "1.5.0"
    if benchmark_current:
        return "1.4.0"
    if benchmark_candidate:
        return "1.3.2"
    if release_startup:
        return "1.2.0"
    return "1.1.0" if candidate_next else "1.0.0"


def build(destination, *, candidate_next=False, release_startup=False, benchmark_candidate=False, benchmark_current=False, benchmark_1720=False, benchmark_1730=False, benchmark_140=False):
    if sum((candidate_next, release_startup, benchmark_candidate, benchmark_current, benchmark_1720, benchmark_1730, benchmark_140)) > 1:
        raise ValueError("Select one backend runtime")
    version = backend_version(candidate_next, release_startup, benchmark_candidate, benchmark_current, benchmark_1720, benchmark_1730, benchmark_140)
    metadata = f"aeb_gh_fixture-{version}.dist-info"
    files = package_files(candidate_next=candidate_next, release_startup=release_startup,
                          benchmark_candidate=benchmark_candidate, benchmark_current=benchmark_current, benchmark_1720=benchmark_1720,
                          benchmark_1730=benchmark_1730, benchmark_140=benchmark_140)
    contents = {"aeb_gh_fixture/" + name: raw for name, raw in files.items()}
    contents.update({
        metadata + "/METADATA": (f"Metadata-Version: 2.1\nName: aeb-gh-fixture\nVersion: {version}\nRequires-Python: >=3.13,<3.15\n").encode(),
        metadata + "/WHEEL": b"Wheel-Version: 1.0\nGenerator: aeb-stdlib-1\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        metadata + "/entry_points.txt": b"[skillevaluator.env_modes]\naeb-gh-fixture = aeb_gh_fixture:backend_spec\n",
    })
    if benchmark_candidate or benchmark_current or benchmark_1720 or benchmark_1730 or benchmark_140:
        contents[metadata + "/entry_points.txt"] += b"aeb-benchmark-docker = aeb_gh_fixture.benchmark_codex:backend_spec\n"
    record = io.StringIO(newline="")
    writer = csv.writer(record, lineterminator="\n")
    for name, raw in sorted(contents.items()):
        writer.writerow([name, "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("="), len(raw)])
    writer.writerow([metadata + "/RECORD", "", ""])
    contents[metadata + "/RECORD"] = record.getvalue().encode()
    destination.mkdir(parents=True, exist_ok=True)
    wheel = destination / f"aeb_gh_fixture-{version}-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "x", compression=zipfile.ZIP_STORED) as bundle:
        for name, raw in sorted(contents.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, raw)
    requirements = destination / "requirements.txt"
    requirements.write_text(wheel.absolute().as_uri() + " --hash=sha256:" + hashlib.sha256(wheel.read_bytes()).hexdigest() + "\n")
    return wheel


if __name__ == "__main__":
    variants = ('--candidate-next', '--release-startup', '--benchmark-candidate', '--benchmark-current', '--benchmark-1720', '--benchmark-1730', '--benchmark-140')
    if len(sys.argv) not in (2, 3) or len(sys.argv) == 3 and sys.argv[2] not in variants:
        raise SystemExit('usage: build_wheel.py DESTINATION [--candidate-next|--release-startup|--benchmark-candidate|--benchmark-current|--benchmark-1720|--benchmark-1730|--benchmark-140]')
    print(build(Path(sys.argv[1]), candidate_next='--candidate-next' in sys.argv[2:],
                release_startup='--release-startup' in sys.argv[2:],
                benchmark_candidate='--benchmark-candidate' in sys.argv[2:],
                benchmark_current='--benchmark-current' in sys.argv[2:],
                benchmark_1720='--benchmark-1720' in sys.argv[2:],
                benchmark_1730='--benchmark-1730' in sys.argv[2:],
                benchmark_140='--benchmark-140' in sys.argv[2:]))
