"""Build the Linux x86-64 CPU wheels. No service credentials or models are needed."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import time
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen
import zipfile


HERE = Path(__file__).resolve().parent
SOURCES = {"antlr4-python3-runtime", "docopt", "fasttext", "wget"}
TOOLS = ("setuptools", "wheel", "pybind11", "packaging", "numpy", "pip")
ALLOWED = {
    "files.pythonhosted.org", "download.pytorch.org",
    "download-r2.pytorch.org", "raw.githubusercontent.com",
}
PUNKT = "e57f64187974277726a3417ca6f181ec5403676c717672eef6a748a7b20e0106"
RESOURCE = {
    "url": "https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/tokenizers/punkt_tab.zip",
    "name": "punkt_tab.zip",
    "sha256": PUNKT,
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def validate_url(url):
    parsed = urlsplit(url)
    require(parsed.scheme == "https" and parsed.netloc in ALLOWED, "package host")
    require(not parsed.query and not parsed.fragment, "expected direct URL")


def package_name(name):
    return re.sub(r"[-_.]+", "-", name.lower())


def load():
    require(sys.version_info[:2] == (3, 12) and platform.machine() == "x86_64", "Linux CPython 3.12 x86-64 required")
    require(sys.platform == "linux", "Linux required")
    packages = json.loads((HERE / "linux-amd64.json").read_text(encoding="utf-8"))
    seen = set()
    for name, row in packages.items():
        require(re.fullmatch(r"[a-z0-9][a-z0-9-]*", name), "package name")
        require(re.fullmatch(r"[\w.+-]+", row["version"]), "version")
        validate_url(row["url"])
        filename = row["name"]
        require(re.fullmatch(r"[\w.+-]+", filename) and ".." not in filename, "filename")
        require(filename == unquote(urlsplit(row["url"]).path.split("/")[-1]), "package URL")
        require(re.fullmatch(r"[0-9a-f]{64}", row["sha256"]), "hash")
        require((name in SOURCES) == (not filename.endswith(".whl")), "review source distribution")
        require(filename not in seen, "repeated filename")
        seen.add(filename)
    pins = {}
    for raw in (HERE.parent / "requirements-prod.txt").read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("#") or raw == "--extra-index-url https://download.pytorch.org/whl/cpu":
            continue
        match = re.fullmatch(r"([\w.-]+)==([\w.+-]+)", raw)
        require(match, "pin every direct dependency")
        name, version = match.groups()
        key = package_name(name)
        require(key not in pins, "repeated pin")
        require(packages[key]["version"] == version, "version mismatch for " + key)
        pins[key] = version
    require(all(n in pins for n in ("torch", "torchaudio", "nemo-toolkit", "fastapi", "numpy")), "incomplete input")
    return packages


def download(row):
    directory = Path("inputs")
    target = directory / row["name"]
    validate_url(row["url"])
    if not target.exists():
        part = target.with_suffix(target.suffix + ".part")
        for attempt in range(3):
            try:
                with urlopen(row["url"], timeout=180) as source, part.open("wb") as out:
                    validate_url(source.geturl())
                    shutil.copyfileobj(source, out, 1024 * 1024)
                require(sha(part) == row["sha256"], row["name"])
                part.replace(target)
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)
    require(sha(target) == row["sha256"], row["name"])


def fetch(packages):
    Path("inputs").mkdir(exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(download, [*packages.values(), RESOURCE]))


def unpack_punkt():
    archive = Path("inputs") / RESOURCE["name"]
    require(sha(archive) == PUNKT, "unexpected punkt_tab")
    dest = Path("nltk/tokenizers")
    with zipfile.ZipFile(archive) as source:
        for record in source.infolist():
            if record.is_dir():
                continue
            require(re.fullmatch(r"punkt_tab/(?:[a-z]+/[a-z_]+\.(?:txt|tab)|README)", record.filename), "unexpected token data")
            require(record.file_size < 8 * 1024 * 1024, "token data size")
            location = dest / record.filename
            location.parent.mkdir(parents=True, exist_ok=True)
            data = source.read(record)
            data.decode("utf-8")
            with location.open("xb") as target:
                target.write(data)
    require((dest / "punkt_tab/english/abbrev_types.txt").is_file(), "missing token data")


def build(packages):
    def run(*cmd):
        subprocess.run(cmd, check=True)

    inputs = {n: Path("inputs", r["name"]).resolve() for n, r in packages.items()}
    for name, path in inputs.items():
        require(sha(path) == packages[name]["sha256"], name)
    unpack_punkt()
    os.environ.update(PIP_NO_INDEX="1", PIP_DISABLE_PIP_VERSION_CHECK="1",
                      PIP_NO_CACHE_DIR="1", PYTHONHASHSEED="0", SOURCE_DATE_EPOCH="1735646400")
    env = Path("venv/bin/python").absolute()
    run(sys.executable, "-m", "venv", "--without-pip", "venv")
    run(sys.executable, "-m", "pip", "--python", env, "install", "--no-compile",
        "--no-deps", *(inputs[n] for n in TOOLS))
    out = Path("wheels")
    out.mkdir()
    for name in sorted(SOURCES):
        source = inputs[name]
        if name == "fasttext":
            # Make the extension portable across x86-64 build and production CPUs.
            with tarfile.open(source) as bundle:
                bundle.extractall(filter="data")
            source = Path("fasttext-" + packages[name]["version"]).resolve()
            setup = source / "setup.py"
            raw = setup.read_text(encoding="utf-8")
            require(raw.count("-march=native") == 2, "review fastText build flags")
            setup.write_text(raw.replace("-march=native", "-march=x86-64 -mtune=generic"), encoding="utf-8")
        run(env, "-m", "pip", "wheel", "--no-index", "--no-deps",
            "--no-build-isolation", "--wheel-dir", out, source)
    built = {package_name(p.name.split("-")[0]): p for p in out.glob("*.whl")}
    require(set(built) == SOURCES, "unexpected built wheel")
    lines = []
    for name, row in sorted(packages.items()):
        if name in SOURCES:
            digest = sha(built[name])
        else:
            shutil.copyfile(inputs[name], out / row["name"])
            digest = row["sha256"]
        lines.append(f"{name}=={row['version']} --hash=sha256:{digest}\n")
    (out / "requirements.lock").write_text("".join(lines), encoding="utf-8")


if __name__ == "__main__":
    commands = {"fetch": fetch, "build": build, "check": lambda rows: print(len(rows), "packages")}
    commands[sys.argv[1]](load())
