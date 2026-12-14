"""Build and sign DailyFocus_Mobile.apk using standard Android SDK build-tools (aapt2 + javac + d8 + zipalign + apksigner)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _resolve_sdk_and_jdk() -> tuple[Path, Path]:
    jdk_env = os.environ.get("JAVA_HOME")
    sdk_env = os.environ.get("ANDROID_SDK_ROOT") or os.environ.get("ANDROID_HOME")
    jdk_dir = Path(jdk_env) if jdk_env else Path("jdk")
    sdk_dir = Path(sdk_env) if sdk_env else Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk"
    return jdk_dir, sdk_dir


def run(cmd: list[str], env: dict[str, str]) -> None:
    print(">>", " ".join(str(x) for x in cmd))
    res = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        print("STDOUT:", res.stdout)
        print("STDERR:", res.stderr)
        raise SystemExit(f"Build step failed with exit code {res.returncode}")
    if res.stdout.strip():
        print(res.stdout.strip())


def main() -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_mobile_assets.py")], check=True)

    jdk_dir, sdk_dir = _resolve_sdk_and_jdk()
    bt_root = sdk_dir / "build-tools"
    bt_versions = sorted([p for p in bt_root.iterdir() if p.is_dir()]) if bt_root.exists() else []
    if not bt_versions:
        raise SystemExit("Android SDK build-tools not found. Set ANDROID_SDK_ROOT and JAVA_HOME.")
    build_tools = bt_versions[-1]

    plat_root = sdk_dir / "platforms"
    plat_versions = sorted([p for p in plat_root.iterdir() if (p / "android.jar").exists()])
    if not plat_versions:
        raise SystemExit("Android SDK platform android.jar not found.")
    android_jar = plat_versions[-1] / "android.jar"

    ext_bat = ".bat" if os.name == "nt" else ""
    ext_exe = ".exe" if os.name == "nt" else ""
    javac = jdk_dir / "bin" / f"javac{ext_exe}"
    keytool = jdk_dir / "bin" / f"keytool{ext_exe}"
    aapt2 = build_tools / f"aapt2{ext_exe}"
    d8 = build_tools / f"d8{ext_bat}"
    zipalign = build_tools / f"zipalign{ext_exe}"
    apksigner = build_tools / f"apksigner{ext_bat}"

    env = os.environ.copy()
    env["JAVA_HOME"] = str(jdk_dir)
    env["PATH"] = f"{jdk_dir / 'bin'}{os.pathsep}{build_tools}{os.pathsep}{env.get('PATH', '')}"

    app_dir = ROOT / "android_app"
    ic_dst = app_dir / "res" / "drawable" / "ic_launcher.png"
    ic_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "assets" / "app.png", ic_dst)

    work = ROOT / "build" / "android_apk"
    if work.exists():
        shutil.rmtree(work)
    (work / "gen").mkdir(parents=True, exist_ok=True)
    (work / "classes").mkdir(parents=True, exist_ok=True)
    (work / "dex").mkdir(parents=True, exist_ok=True)

    res_zip = work / "res.zip"
    unaligned_apk = work / "unaligned.apk"
    run([str(aapt2), "compile", "--dir", str(app_dir / "res"), "-o", str(res_zip)], env=env)
    run(
        [
            str(aapt2),
            "link",
            "-o",
            str(unaligned_apk),
            "-I",
            str(android_jar),
            "--manifest",
            str(app_dir / "AndroidManifest.xml"),
            "-A",
            str(app_dir / "assets"),
            "--java",
            str(work / "gen"),
            "--auto-add-overlay",
            str(res_zip),
        ],
        env=env,
    )

    java_files = [str(p) for p in (app_dir / "java").rglob("*.java")] + [
        str(p) for p in (work / "gen").rglob("*.java")
    ]
    run(
        [
            str(javac),
            "-encoding",
            "UTF-8",
            "--release",
            "11",
            "-cp",
            str(android_jar),
            "-d",
            str(work / "classes"),
            *java_files,
        ],
        env=env,
    )

    class_files = [str(p) for p in (work / "classes").rglob("*.class")]
    run(
        [
            str(d8),
            "--lib",
            str(android_jar),
            "--min-api",
            "26",
            "--output",
            str(work / "dex"),
            *class_files,
        ],
        env=env,
    )

    with zipfile.ZipFile(unaligned_apk, "a") as zf:
        zf.write(work / "dex" / "classes.dex", "classes.dex", compress_type=zipfile.ZIP_DEFLATED)

    aligned_apk = work / "aligned.apk"
    run([str(zipalign), "-f", "-p", "4", str(unaligned_apk), str(aligned_apk)], env=env)

    ks_path = work / "opensource_signing.jks"
    run(
        [
            str(keytool),
            "-genkeypair",
            "-v",
            "-keystore",
            str(ks_path),
            "-alias",
            "dailyfocus",
            "-keyalg",
            "RSA",
            "-keysize",
            "2048",
            "-validity",
            "10000",
            "-storepass",
            "dailyfocus_open",
            "-keypass",
            "dailyfocus_open",
            "-dname",
            "CN=DailyFocus Open Source, OU=Productivity, O=DailyFocus, C=CN",
        ],
        env=env,
    )

    rel_dir = ROOT / "releases"
    rel_dir.mkdir(parents=True, exist_ok=True)
    final_apk = rel_dir / "DailyFocus_Mobile.apk"
    run(
        [
            str(apksigner),
            "sign",
            "--ks",
            str(ks_path),
            "--ks-key-alias",
            "dailyfocus",
            "--ks-pass",
            "pass:dailyfocus_open",
            "--key-pass",
            "pass:dailyfocus_open",
            "--out",
            str(final_apk),
            str(aligned_apk),
        ],
        env=env,
    )
    run([str(apksigner), "verify", "--verbose", str(final_apk)], env=env)
    print(f"\nSUCCESS: Signed APK ready at {final_apk} ({final_apk.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
