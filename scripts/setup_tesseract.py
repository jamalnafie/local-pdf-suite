"""Install a local copy of Tesseract OCR into backend/third_party/tesseract.

Downloads the conda-forge tesseract package (win-64) — free, redistributable
binaries — extracts tesseract.exe + tessdata. One-time internet use during
setup; runtime OCR works fully offline.
Run: scripts/setup_tesseract.ps1  (or python scripts/setup_tesseract.py)
Needs: pip install zstandard pefile (modern .conda packages are zstd-packed;
pefile verifies the DLL import closure after extraction)
"""
from __future__ import annotations
import io, json, os, re, subprocess, sys, tarfile, zipfile, urllib.request
from pathlib import Path

DEST = Path(__file__).resolve().parents[1] / "backend" / "third_party" / "tesseract"
SKIP = {"vc", "vc_runtime", "ca-bundle", "certifi", "python", "pip", "setuptools"}
# win-64 build numbers are shared across conda-forge packages within a
# generator snapshot; use one common build number per package so ABI names
# (libcrypto-3 vs libcrypto-4, leptonica-1.87 vs 1.90) stay consistent.
MIN_BUILD = 1000000
SYS_EXTRA_NAMES = {
    "api-ms-win-core-winrt-l1-1-0.dll",
    "api-ms-win-core-winrt-string-l1-1-0.dll",
    "api-ms-win-core-winrt-error-l1-1-0.dll",
    "api-ms-win-core-winrt-error-l1-1-1.dll",
    "winrt-ms-1.dll",
    "wa.dll",
}


def scan_missing(keep_only=False):
    """Return {file: [missing import names]} over exes/dlls in DEST using pefile."""
    import pefile
    have = {f.name.lower() for f in DEST.glob("*.dll")} | \
           {f.name.lower() for f in DEST.glob("*.exe")}
    system32 = Path("C:/WINDOWS/system32")
    sysnames = {p.name.lower() for p in system32.glob("*.dll")} | SYS_EXTRA_NAMES
    problems = {}
    for f in list(DEST.glob("*.exe")) + list(DEST.glob("*.dll")):
        try:
            pe = pefile.PE(str(f))
        except Exception:
            continue
        deps = [e.dll.decode(errors="ignore")
                for e in getattr(pe, "DIRECTORY_ENTRY_IMPORT", [])]
        missing = [d for d in deps if d.lower() not in have
                   and d.lower() not in sysnames]
        if missing:
            problems[f.name] = missing
    return problems


def api_files(pkg: str):
    url = f"https://api.anaconda.org/package/conda-forge/{pkg}/files"
    req = urllib.request.Request(url, headers={"User-Agent": "pageforge-setup"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def vtup(v: str):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:4]) or (0,)


def parse_spec(tok: str):
    """'leptonica >=1.87.0,<1.88.0a0' -> ('leptonica', [(op, ver), ...])"""
    parts = tok.split(None, 1)
    name = parts[0]
    bounds = []
    for c in (parts[1].split(",") if len(parts) > 1 else []):
        m = re.match(r"(>=|<=|==|>|<)?([0-9][0-9A-Za-z._]*)", c.strip())
        if m:
            bounds.append((m.group(1) or "", vtup(m.group(2))))
    return name, bounds


def satisfies(ver: str, bounds) -> bool:
    v = vtup(ver)
    for op, b in bounds:
        if op == ">=" and not v >= b:
            return False
        if op == "<" and not v < b:
            return False
        if op == "<=" and not v <= b:
            return False
        if op == ">" and not v > b:
            return False
        if op == "==" and not v == b:
            return False
    return True


def pick(pkg: str, spec: str = "", banned=frozenset()):
    cands = [f for f in api_files(pkg)
             if f.get("attrs", {}).get("subdir") == "win-64"
             and f.get("distribution_type") in ("conda", "conda2")]
    _, bounds = parse_spec(spec or pkg)
    key = lambda f: (pkg, f.get("version", ""), f.get("attrs", {}).get("build_number", 0))
    cands = [f for f in cands if satisfies(f.get("version", ""), bounds) and key(f) not in banned]
    if not cands:
        print(f"no win-64 build satisfying {spec or pkg}")
        return None
    # prefer builds from a common recent generator snapshot (build >= MIN_BUILD)
    good = [f for f in cands if f.get("attrs", {}).get("build_number", 0) >= MIN_BUILD]
    pool = good or cands
    pool.sort(key=lambda f: (vtup(f.get("version", "")),
                              f.get("attrs", {}).get("build_number", 0)), reverse=True)
    return pool[0]


def download(f):
    url = f["download_url"]
    if url.startswith("//"):
        url = "https:" + url
    req = urllib.request.Request(url, headers={"User-Agent": "pageforge-setup"})
    return io.BytesIO(urllib.request.urlopen(req, timeout=600).read())


def extract_inner(blob, want):
    """want(rel_path) -> relative target inside DEST (or None to skip).
    Returns the set of target names written."""
    names = set()
    with zipfile.ZipFile(blob) as zf:
        for name in zf.namelist():
            if name.startswith("info-") or name == "metadata.json":
                continue
            if not name.endswith((".tar", ".tar.bz2", ".tar.zst")):
                continue
            inner = zf.read(name)
            if name.endswith(".bz2"):
                import bz2
                inner = bz2.decompress(inner)
            elif name.endswith(".tar.zst"):
                import zstandard
                buf = io.BytesIO()
                zstandard.ZstdDecompressor().copy_stream(io.BytesIO(inner), buf)
                inner = buf.getvalue()
            with tarfile.open(fileobj=io.BytesIO(inner)) as tf:
                for m in tf:
                    if not m.isfile():
                        continue
                    rel = m.name.replace("\\", "/")
                    tgt = want(rel)
                    if tgt is None:
                        continue
                    out = DEST / tgt
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with tf.extractfile(m) as fh, open(out, "wb") as w:
                        w.write(fh.read())
                    names.add(tgt)
    return names


def want_tesseract(rel: str):
    parts = rel.split("/")
    if parts[-1] == "tesseract.exe":
        return "tesseract.exe"
    if parts[-1].endswith(".dll") and "bin" in parts:
        return parts[-1]
    if "tessdata" in parts and parts[-1].endswith((".traineddata", ".txt")):
        return "tessdata/" + parts[-1]
    return None


def want_dlls(rel: str):
    parts = rel.split("/")
    if parts[-1].endswith(".dll") and "bin" in parts:
        return parts[-1]
    return None


def main() -> int:
    if (DEST / "tesseract.exe").exists():
        print("already installed:", DEST / "tesseract.exe")
        return 0
    DEST.mkdir(parents=True, exist_ok=True)
    banned = set()
    for attempt in range(10):
        picks = {}
        queue = [("tesseract", "")]
        seen = {"tesseract"}
        while queue:
            pkg, spec = queue.pop(0)
            f = pick(pkg, spec, frozenset(banned))
            if f is None:
                if pkg == "tesseract":
                    return 1
                continue
            picks[pkg] = f
            for dep in f.get("attrs", {}).get("depends", []):
                dname = dep.split()[0]
                if dname in seen or dname in SKIP or dname.startswith("__"):
                    continue
                seen.add(dname)
                queue.append((dname, dep))
        # wipe previously extracted DLLs so ABI generations never mix
        for old in DEST.glob("*.dll"):
            old.unlink()
        extracted = {}
        for pkg, f in picks.items():
            print(f"fetching {pkg} {f.get('version')} "
                  f"b{f.get('attrs', {}).get('build_number', 0)} ...")
            blob = download(f)
            extracted.update(dict.fromkeys(
                extract_inner(blob, want_tesseract if pkg == "tesseract" else want_dlls),
                pkg))
            blob.close()
        missing = scan_missing()
        if not missing:
            break
        print("ABI mismatch:", {k: v for k, v in missing.items()})
        for name in missing:
            pkg = extracted.get(name)
            if pkg is not None and pkg in picks:
                f = picks[pkg]
                banned.add((pkg, f.get("version", ""),
                            f.get("attrs", {}).get("build_number", 0)))
    else:
        print("could not resolve a consistent build snapshot")
        return 1

    exe = DEST / "tesseract.exe"
    if not exe.exists():
        print("downloaded but tesseract.exe missing — manual check needed")
        return 1
    # smoke test: the exe must actually run with the DLLs we copied
    try:
        r = subprocess.run([str(exe), "--version"], capture_output=True,
                           text=True, timeout=30, cwd=str(DEST))
        if r.returncode != 0:
            print("installed but tesseract.exe failed to run:")
            print((r.stderr or r.stdout).strip()[:500])
            return 1
        print(r.stdout.strip().splitlines()[0])
    except Exception as e:
        print("installed but smoke test failed:", e)
        return 1
    print("installed tesseract at", exe)
    return 0


if __name__ == "__main__":
    sys.exit(main())
