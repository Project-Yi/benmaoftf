"""打包为「笨猫面试助手」（Windows，PySide6 + faster-whisper）。

用法：
    py build.py            # 自己用：连配置、知识库、语音模型一起拷进去
    py build.py --share    # 分享给别人：配置清空 Key，不带知识库和模型，
                           # 对方启动后点「一键初始化」自己下载

产物：dist/笨猫面试助手/笨猫面试助手.exe
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from app.config import DEFAULT_CONFIG

ROOT = Path(__file__).resolve().parent
NAME = "笨猫面试助手"


def _build_env() -> dict[str, str]:
    """Ensure PyInstaller resolves DLLs from the target Python/Conda env first."""
    env = os.environ.copy()
    prefix = Path(sys.prefix).resolve()
    candidates = [
        prefix,
        prefix / "Library" / "mingw-w64" / "bin",
        prefix / "Library" / "usr" / "bin",
        prefix / "Library" / "bin",
        prefix / "Scripts",
        prefix / "DLLs",
    ]
    prepend = [str(p) for p in candidates if p.is_dir()]
    existing = env.get("PATH", "")
    env["PATH"] = os.pathsep.join(prepend + ([existing] if existing else []))
    env["CONDA_PREFIX"] = str(prefix)
    return env


def _verify_ssl(dist: Path) -> None:
    """Verify packaged _ssl.pyd loads with only _internal and System32 on PATH."""
    internal = dist / "_internal"
    ssl_pyd = internal / "_ssl.pyd"
    if not ssl_pyd.is_file():
        return
    sys32 = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32")
    isolated_env = os.environ.copy()
    isolated_env["PATH"] = os.pathsep.join([str(internal), sys32])
    code = (
        "import importlib.util, os;"
        f"internal = {str(internal)!r};"
        "os.add_dll_directory(internal);"
        "spec = importlib.util.spec_from_file_location('_ssl', os.path.join(internal, '_ssl.pyd'));"
        "mod = importlib.util.module_from_spec(spec);"
        "spec.loader.exec_module(mod)"
    )
    res = subprocess.run(
        [sys.executable, "-c", code],
        env=isolated_env,
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(
            f"打包产物 _ssl.pyd 校验失败（OpenSSL DLL 可能版本不匹配）：\n{res.stderr}"
        )


def main() -> int:
    share = "--share" in sys.argv[1:]
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--additional-hooks-dir",
        "hooks",
        "--windowed",
        "--name",
        NAME,
        "--add-data",
        "app/mobile.html;app",
        "--collect-all",
        "faster_whisper",
        "--collect-all",
        "ctranslate2",
        "--collect-all",
        "tokenizers",
        "--collect-all",
        "av",
        "--collect-all",
        "sherpa_onnx",
        "--hidden-import",
        "soundcard",
        "--hidden-import",
        "soundcard.mediafoundation",
        "--hidden-import",
        "mss",
        "--hidden-import",
        "qrcode",
        "--hidden-import",
        "_cffi_backend",
        "main.py",
    ]
    result = subprocess.run(cmd, cwd=ROOT, env=_build_env())
    if result.returncode != 0:
        print("PyInstaller 打包失败")
        return result.returncode

    dist = ROOT / "dist" / NAME
    _verify_ssl(dist)
    if share:
        # 分享版：Key 留空，知识库和模型都不带，由对方在程序里自己下载
        payload = json.loads(json.dumps(DEFAULT_CONFIG))
        payload["text_api"]["api_key"] = ""
        payload["vision_api"]["api_key"] = ""
        (dist / "config.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    else:
        config = ROOT / "config.json"
        if config.is_file():
            shutil.copy2(config, dist / "config.json")

        knowledge = ROOT / "knowledge"
        if knowledge.is_dir():
            shutil.copytree(knowledge, dist / "knowledge", dirs_exist_ok=True)

        models = ROOT / "models"
        if models.is_dir():
            shutil.copytree(
                models,
                dist / "models",
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("_dl"),
            )

    print()
    print(f"已生成：{dist / (NAME + '.exe')}")
    if share:
        print("分享版：Key 已清空，未包含知识库和语音模型；对方启动后点「一键初始化」即可。")
    else:
        print("配置文件、知识库和本地语音模型已放在同一目录，可直接拷走使用。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
