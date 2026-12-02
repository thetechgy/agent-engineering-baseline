"""Acquire the reviewed PowerShell runtime for disposable GitHub-hosted CI jobs."""

import argparse
import hashlib
import os
from pathlib import Path
import platform
import shutil
import stat
import subprocess
import tarfile
import tempfile
from urllib.request import Request, urlopen
import zipfile


RELEASE_BASE = "https://github.com/PowerShell/PowerShell/releases/download/"
POWERSHELL_VERSION = "7.7.0"
REVIEWED_ARCHIVES = {
    "Linux": (
        "powershell-7.7.0-linux-x64.tar.gz",
        "c89d9c682d2c403dfe726f3df948e359675235a5bd6fab535776de69729ca0cb",
    ),
    "Windows": (
        "PowerShell-7.7.0-win-x64.zip",
        "7c74e03b20a75b59715847439d046a6214b1863ee79b187872980f139bb4a05f",
    ),
}


def download(url, destination):
    request = Request(url, headers={"User-Agent": "baseline-powershell-ci"})
    with urlopen(request, timeout=60) as response:
        if not response.url.startswith("https://"):
            raise ValueError("PowerShell downloads must use HTTPS")
        with destination.open("xb") as output:
            shutil.copyfileobj(response, output)


def select_archive(system):
    try:
        name, digest = REVIEWED_ARCHIVES[system]
    except KeyError as error:
        raise ValueError(f"Unsupported CI operating system: {system}") from error
    url = f"{RELEASE_BASE}v{POWERSHELL_VERSION}/{name}"
    return POWERSHELL_VERSION, name, url, digest


def verify_archive(archive, expected_digest):
    with archive.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    if digest != expected_digest:
        raise ValueError("PowerShell archive does not match its reviewed SHA256 digest")


def extract_archive(archive, destination, system):
    if system == "Windows":
        with zipfile.ZipFile(archive) as bundle:
            seen = set()
            for entry in bundle.infolist():
                name = entry.filename.replace("\\", "/")
                parts = name.rstrip("/").split("/")
                if (not name or name.startswith("/") or ":" in name
                        or any(part in ("", ".", "..") for part in parts)
                        or name.casefold() in seen
                        or stat.S_ISLNK(entry.external_attr >> 16)):
                    raise ValueError("Unsafe PowerShell ZIP member")
                seen.add(name.casefold())
            bundle.extractall(destination)
    else:
        with tarfile.open(archive, "r:gz") as bundle:
            bundle.extractall(destination, filter="data")


def install(destination, system):
    if platform.machine().lower() not in ("x86_64", "amd64"):
        raise ValueError("PowerShell CI acquisition requires an x64 runner")
    destination = destination.absolute()
    if os.path.lexists(destination):
        raise ValueError("PowerShell CI destination must not already exist")
    with tempfile.TemporaryDirectory(prefix="ci-powershell-", dir=destination.parent) as temporary:
        staging = Path(temporary)
        version, name, url, expected_digest = select_archive(system)
        archive = staging / name
        download(url, archive)
        verify_archive(archive, expected_digest)
        extracted = staging / "runtime"
        extracted.mkdir()
        extract_archive(archive, extracted, system)
        executable = extracted / ("pwsh.exe" if system == "Windows" else "pwsh")
        if executable.is_symlink() or not executable.is_file():
            raise ValueError("PowerShell archive has no regular runtime executable")
        if system == "Linux":
            executable.chmod(executable.stat().st_mode | stat.S_IXUSR)
        result = subprocess.run(
            [str(executable), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command",
             "$PSVersionTable.PSVersion.ToString()"],
            capture_output=True, text=True, check=True, timeout=30,
        )
        if result.stdout.strip() != version:
            raise ValueError("PowerShell executable version does not match the stable release")
        extracted.rename(destination)
    return destination / executable.name, version


def install_frozen_pester(destination):
    # Reuse the campaign's reviewed, hash-verified acquisition and version checks.
    from codex_pilot_contract import runtime_installer_bytes
    import types
    installer = types.ModuleType('frozen_pester_runtime')
    destination = destination.absolute()
    source = runtime_installer_bytes().decode()
    # The existing installer accepts destination parameters, but its original
    # final import check names the container path. Bind that check to the same
    # selected manifest; PowerShell single-quote escaping keeps paths as data.
    original = 'Import-Module /opt/pester/Modules/Pester/6.2.0/Pester.psd1'
    manifest = str(destination / 'Modules/Pester/6.2.0/Pester.psd1').replace("'", "''")
    if source.count(original) != 1:
        raise ValueError('Frozen installer validation contract changed')
    source = source.replace(original, "Import-Module '" + manifest + "'")
    exec(compile(source, 'frozen_pester_runtime', 'exec'), installer.__dict__)
    if os.path.lexists(destination):
        raise ValueError('Frozen runtime destination must not exist')
    destination.mkdir()
    installer.main(runtime=destination / 'powershell', module=destination / 'Modules/Pester/6.2.0')
    return destination / 'powershell/pwsh', destination / 'Modules/Pester/6.2.0/Pester.psd1'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", required=True, type=Path)
    parser.add_argument("--github-env", required=True, type=Path)
    parser.add_argument('--runtime', choices=('latest', 'frozen-pester'), default='latest')
    args = parser.parse_args()
    if any(character in str(args.destination) for character in "\r\n"):
        parser.error("Destination must fit on one environment-file line")
    if args.runtime == 'frozen-pester':
        if platform.system() != 'Linux':
            parser.error('Frozen Pester runtime requires Linux')
        executable, manifest = install_frozen_pester(args.destination)
        with args.github_env.open('a', encoding='utf-8') as output:
            output.write(f'FROZEN_PWSH={executable}\nFROZEN_PESTER_MANIFEST={manifest}\n')
        print('Verified frozen grader runtime: PowerShell 7.6.9, Pester 6.2.0')
        return
    executable, version = install(args.destination, platform.system())
    with args.github_env.open("a", encoding="utf-8") as output:
        output.write(f"CI_PWSH={executable}\n")
    print(f"CI host: {platform.system()} {platform.release()} {platform.machine()}")
    print(f"Verified reviewed PowerShell {version}: {executable}")


if __name__ == "__main__":
    main()
