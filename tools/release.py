"""Stage and assemble reviewed GitHub Release distributions and verify version tags."""

import argparse
import ast
import hashlib
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SDK = "coppertoys"
WORKFLOW = "coppertoys-cruncher"
THERMAL = "coppertoys-kitherm"
EM = "coppertoys-openems"
ADDONS = {THERMAL: "thermal", EM: "openems"}


def versions(root=ROOT):
    module = ast.parse((root / "src/py/coppertoys/_version.py").read_bytes())
    (sdk,) = [
        ast.literal_eval(n.value)
        for n in module.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "__version__" for t in n.targets)
    ]
    result = {SDK: sdk}
    for name in (WORKFLOW, *ADDONS):
        path = root / "packages" / name.replace("-", "_") / "pyproject.toml"
        project = tomllib.loads(path.read_text())["project"]
        if project["name"] != name:
            raise ValueError(f"Unexpected project at {path}")
        result[name] = project["version"]
    if result[SDK] != result[WORKFLOW]:
        raise ValueError("SDK and Cruncher versions must match")
    return result


def check_tag(tag, packages):
    """Permit only stable and release-candidate versions, including for optional packages."""
    if tag != "v" + packages[SDK] or packages[WORKFLOW] != packages[SDK]:
        raise ValueError("Tag must match both SDK and Cruncher versions")
    for version in packages.values():
        if not re.fullmatch(
            r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}(?:rc[1-9]\d*)?", version, re.ASCII
        ):
            raise ValueError(f"Expected a stable or RC version, got {version}")
        if ("rc" in tag) != ("rc" in version):
            raise ValueError("Stable and RC packages cannot share a release")


def filenames(name, version):
    stem = f"{name.replace('-', '_')}-{version}"
    return (stem + "-py3-none-any.whl", stem + ".tar.gz")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checksums(folder):
    return "".join(
        f"{sha256(f)}  {f.relative_to(folder).as_posix()}\n"
        for f in sorted(folder.rglob("*"))
        if f.is_file() and f.name != "SHA256SUMS"
    )


def stage(bundle, output):
    """Stage the four Python package artifacts for CI."""
    output.mkdir(parents=True)
    for name, version in versions().items():
        dest = output / name
        (dest / "dist").mkdir(parents=True)
        source = bundle / ADDONS.get(name, "")
        for filename in filenames(name, version):
            shutil.copyfile(source / filename, dest / "dist" / filename)
        (dest / "SHA256SUMS").write_text(checksums(dest))


def installer(output):
    """Build a self-contained installer and export the tested dependency constraints."""
    bootstrap = (ROOT / "tools/bootstrap.sh").read_text()
    manager = (ROOT / "src/py/coppertoys/_manage.py").read_text()
    label = versions()[SDK]
    if not re.fullmatch(r"[0-9a-z.]+", label):
        raise ValueError("Invalid installer version")
    (output / "install.sh").write_text(
        bootstrap
        + "\nwrite_manager() {\ncat <<'END_MANAGER'\n"
        + manager
        + "\nEND_MANAGER\n}\n\n"
        + f'if [ "$#" -eq 0 ]; then set -- --version {label}; fi\n'
        + 'main "$@"\n'
    )
    windows = (ROOT / "tools/bootstrap.ps1").read_text()
    (output / "install.ps1").write_text(
        windows.replace("__RELEASE__", label).replace("__MANAGER__", manager),
        encoding="ascii",
    )
    constraints = subprocess.check_output(
        [
            "uv",
            "export",
            "--locked",
            "--python",
            "3.12",
            "--all-packages",
            "--all-extras",
            "--no-dev",
            "--no-emit-workspace",
            "--no-hashes",
            "--no-header",
            "--no-annotate",
        ],
        cwd=ROOT,
    )
    (output / "constraints.txt").write_bytes(constraints)


def assemble(downloads, output):
    packages = versions()
    expected = {k: [f"dist/{f}" for f in filenames(k, v)] for k, v in packages.items()}
    output.mkdir()
    for name, files in expected.items():
        folder = downloads / name
        actual = {
            f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file()
        }
        if (
            actual != {*files, "SHA256SUMS"}
            or checksums(folder) != (folder / "SHA256SUMS").read_text()
        ):
            raise ValueError(f"Invalid files or digests for {name}")
        for file in files:
            shutil.copyfile(folder / file, output / Path(file).name)
    installer(output)
    (output / "SHA256SUMS").write_text(checksums(output))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check")
    check.add_argument("--tag")
    prepare = commands.add_parser("stage")
    prepare.add_argument("bundle", type=Path)
    prepare.add_argument("output", type=Path)
    collect = commands.add_parser("assemble")
    collect.add_argument("downloads", type=Path)
    collect.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "check":
        packages = versions()
        if args.tag is not None:
            check_tag(args.tag, packages)
        for name, version in packages.items():
            print(f"{name}=={version}")
    elif args.command == "stage":
        stage(args.bundle, args.output)
    elif args.command == "assemble":
        assemble(args.downloads, args.output)


if __name__ == "__main__":
    main()
