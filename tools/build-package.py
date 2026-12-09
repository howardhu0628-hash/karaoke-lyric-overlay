# 打包安裝包：dist/YTLyricSub-v<版本>/（安裝.cmd、install.ps1、解除安裝、說明、app/）＋同名 .zip
# 用法：python tools/build-package.py [輸出 zip 要另外複製到的資料夾]
# app/ 只放執行要用的檔案：擴充功能本體、兩個本機服務的程式。不放開發測試（dev/、tools/）、快取、暫存。
import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))["version"]
NAME = "YTLyricSub-v" + VERSION
OUT = ROOT / "dist" / NAME

APP_FILES = ["manifest.json", "background.js", "content.js", "hook.js", "offscreen.html", "offscreen.js", "popup.html", "popup.js", "overlay.css", "README.md"]
APP_DIRS = ["icons", "_locales", "lib", "vendor", "native-host", "ocr-server", "listen-server"]
SKIP_DIRS = {"cache", "tmp", "__pycache__", "node_modules"}
SKIP_FILES = {"ytlyricsub.host.json", "com.claude.ytls.json"}  # 安裝時依筆電上的擴充功能 ID 重新產生
SKIP_SUFFIXES = {".pyc", ".pyo", ".log"}


def copy_file(src, dst):
    """照原樣複製，只有 .cmd／.bat 一律寫成 CRLF、UTF-8 無 BOM。cmd.exe 讀只有 LF 換行的批次檔，碰到中文會把指令拆錯
    （Write 工具存檔是 LF）；開頭有 BOM 的話第一行會壞掉，所以直接報錯、不打包。"""
    if src.suffix.lower() not in (".cmd", ".bat"):
        shutil.copy2(src, dst)
        return
    data = src.read_bytes()
    if data.startswith(b"\xef\xbb\xbf"):
        sys.exit(f"{src}：開頭有 BOM，cmd 會把第一行讀壞；請存成 UTF-8 無 BOM，不打包")
    dst.write_bytes(data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    shutil.copystat(src, dst)


def copy_tree(src, dst):
    for p in src.rglob("*"):
        rel = p.relative_to(src)
        if any(part in SKIP_DIRS for part in rel.parts) or p.name in SKIP_FILES or p.suffix in SKIP_SUFFIXES:
            continue
        if p.is_file():
            (dst / rel).parent.mkdir(parents=True, exist_ok=True)
            copy_file(p, dst / rel)


def to_zhcn(text):
    """繁體 → 簡體（大陸用語），跟 lib/zhcn.js 同一份表、同一個做法（每輪最長的詞優先）。
    檔名照實際的寫法：說明裡的「安裝.cmd」變成「安装.cmd」的話，照著找會找不到檔案。"""
    import re
    rounds = json.loads((ROOT / "lib" / "zhcn.json").read_text(encoding="utf-8"))["rounds"]
    # 跟 lib/zhcn.js 的 FILE_RE 同一條規則
    text = re.sub(r"「[^」\n]*\.(?:cmd|txt|ps1|log)」|[^\s「」（）()，。、：:；;]+\.(?:cmd|txt|ps1|log)\b",
                  lambda m: "" + m.group(0) + "", text)
    out = []
    for seg in re.split(r"([^]*)", text):
        if seg.startswith(""):
            out.append(seg[1:-1])
            continue
        for table in rounds:
            maxlen = max(map(len, table))
            res, i = [], 0
            while i < len(seg):
                for n in range(min(maxlen, len(seg) - i), 0, -1):
                    v = table.get(seg[i:i + n])
                    if v is not None:
                        res.append(v)
                        i += n
                        break
                else:
                    res.append(seg[i])
                    i += 1
            seg = "".join(res)
        out.append(seg)
    return "".join(out)


def main():
    # 先確認 Edge 載入得了（v1.0.66、v1.0.67 漏了 default_locale，Edge「無法加載擴展」，兩版安裝包都裝不起來）
    import subprocess
    node = shutil.which("node") or r"F:\tools\nodejs\node.exe"
    r = subprocess.run([node, str(ROOT / "tools" / "check-manifest.js"), str(ROOT)], capture_output=True, text=True, encoding="utf-8")
    print((r.stdout or r.stderr).strip())
    if r.returncode != 0:
        sys.exit("manifest 檢查沒過，不打包")
    if OUT.exists():
        shutil.rmtree(OUT)
    app = OUT / "app"
    app.mkdir(parents=True)
    for f in APP_FILES:
        copy_file(ROOT / f, app / f)
    for d in APP_DIRS:
        copy_tree(ROOT / d, app / d)
    for f in (ROOT / "installer").iterdir():
        copy_file(f, OUT / f.name)
    # 簡體中文的說明書（跟原本一樣 BOM＋CRLF，舊記事本才不會亂碼）
    # 「简体中文说明：请看…」那行是給繁體版用的（本來就是簡體，再轉一次會把「文件夹」轉歪），簡體版拿掉
    readme = (ROOT / "installer" / "先看我.txt").read_bytes().decode("utf-8-sig")
    readme = "".join(l for l in readme.splitlines(keepends=True) if "先看我-简体中文.txt" not in l)
    (OUT / "先看我-简体中文.txt").write_bytes(b"\xef\xbb\xbf" + to_zhcn(readme).encode("utf-8"))
    zpath = OUT.parent / (NAME + ".zip")  # 不能用 with_suffix：版本號 1.0 的「.0」會被當成副檔名
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(OUT.rglob("*")):
            if p.is_file():
                z.write(p, Path(NAME) / p.relative_to(OUT))
    n = sum(1 for p in OUT.rglob("*") if p.is_file())
    print("安裝包：%s（%d 個檔案，zip %.1f MB）" % (zpath, n, zpath.stat().st_size / 1048576))
    if len(sys.argv) > 1:
        dest = Path(sys.argv[1])
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(zpath, dest / zpath.name)
        print("已複製到", dest / zpath.name)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
