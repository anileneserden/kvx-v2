import json
import os
import shutil
import subprocess
import tempfile


def _pick_tool(cross_name, host_name):
    return cross_name if shutil.which(cross_name) else host_name


def _resolve_sdk_include(default_inc):
    config_path = os.path.expanduser("~/.kuvix/config.json")
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                sdk_path = cfg.get("sdk_path")
                if sdk_path:
                    return os.path.join(os.path.expanduser(sdk_path), "include")
        except Exception:
            pass
    return default_inc


def build_command_project(
    project_path,
    name,
    target_arch="x86_64",
    custom_cflags="",
    custom_ldflags="",
    run_make=True,
):
    target_dir = os.path.abspath(project_path)

    if not os.path.exists(target_dir):
        print(f"Hata: '{target_dir}' dizini bulunamadı!")
        return False

    kvx_path = os.path.join(target_dir, "kvx.json")
    kvx_data = {}
    if os.path.exists(kvx_path):
        try:
            with open(kvx_path, "r", encoding="utf-8") as f:
                kvx_data = json.load(f) or {}
        except Exception:
            kvx_data = {}

    json_arch = str(kvx_data.get("arch", "")).strip().lower()
    json_cflags = str(kvx_data.get("compiler_flags", "")).strip()
    json_ldflags = str(kvx_data.get("linker_flags", "")).strip()
    arch_norm = str(target_arch).strip().lower()

    extra_cflags = " ".join(p for p in [json_cflags, str(custom_cflags).strip()] if p)
    extra_ldflags = " ".join(p for p in [json_ldflags, str(custom_ldflags).strip()] if p)

    is_64bit = (
        arch_norm in ("x86_64", "amd64", "64", "x64")
        or json_arch in ("x86_64", "amd64", "64", "x64")
        or ("-m64" in extra_cflags)
        or ("elf_x86_64" in extra_ldflags)
    )

    linker_path = os.path.join(target_dir, "linker.ld")
    has_linker_script = os.path.exists(linker_path) and ("-T" in extra_ldflags or not extra_ldflags)

    src_path = os.path.join(target_dir, "src", "main.c")
    out_path = os.path.join(target_dir, name)
    sdk_inc = _resolve_sdk_include(os.path.expanduser("~/.kuvix/sdk/include"))

    if is_64bit:
        cc_cmd = _pick_tool("x86_64-elf-gcc", "gcc")
        base_cflags = "-m64 -ffreestanding -fPIE -fno-stack-protector -mno-red-zone -Wall -Wextra"
        default_ldflags = "-nostdlib -pie -Wl,-e,main"
    else:
        cc_cmd = _pick_tool("i686-elf-gcc", "gcc")
        base_cflags = "-m32 -ffreestanding -fno-stack-protector -Wall -Wextra"
        default_ldflags = "-m32 -nostdlib -Wl,-e,main"

    if extra_ldflags:
        ldflags = extra_ldflags
    elif has_linker_script:
        ldflags = (
            "-nostdlib -no-pie -Wl,-m,elf_x86_64 -T linker.ld"
            if is_64bit
            else "-m32 -nostdlib -no-pie -T linker.ld"
        )
    else:
        ldflags = default_ldflags

    deps = "$(SRC)" + (" $(LDSCRIPT)" if has_linker_script else "")
    ldscript_line = f"LDSCRIPT = {linker_path}\n" if has_linker_script else ""

    makefile_content = f"""CC = {cc_cmd}
CFLAGS = {base_cflags} -I{sdk_inc} {extra_cflags}
LDFLAGS = {ldflags}

TARGET = {out_path}
SRC = {src_path}
{ldscript_line}
all: $(TARGET)

$(TARGET): {deps}
\t$(CC) $(CFLAGS) $(SRC) $(LDFLAGS) -o $(TARGET)
"""

    tmp_dir = tempfile.mkdtemp(prefix=f"kvx_{name}_")
    makefile_path = os.path.join(tmp_dir, "Makefile")

    try:
        with open(makefile_path, "w", encoding="utf-8") as f:
            f.write(makefile_content)

        if run_make:
            print(f"Derleme başlatılıyor ({name})...")
            result = subprocess.run(["make", "-f", makefile_path], cwd=target_dir)
            if result.returncode != 0:
                print("Hata: Derleme başarısız oldu!")
                return False
            if not os.path.exists(out_path):
                print(f"Hata: Hedef dosya '{out_path}' oluşturulamadı!")
                return False
            print(f"Başarılı: '{name}' başarıyla derlendi.")

        return True
    finally:
        if os.path.exists(makefile_path):
            try:
                os.remove(makefile_path)
            except OSError:
                pass
        if os.path.exists(tmp_dir):
            try:
                os.rmdir(tmp_dir)
            except OSError:
                pass