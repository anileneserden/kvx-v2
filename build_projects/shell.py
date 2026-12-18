import json
import os
import shutil
import subprocess
import tempfile


def _load_kvx_json(target_dir):
    kvx_json_path = os.path.join(target_dir, "kvx.json")
    if not os.path.isfile(kvx_json_path):
        return None
    try:
        with open(kvx_json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception as e:
        print(f"Uyarı: kvx.json okunamadı ({e}).")
        return None


def resolve_project_name(target_dir, fallback_name):
    data = _load_kvx_json(target_dir)
    if data:
        json_name = data.get("name")
        if isinstance(json_name, str) and json_name.strip():
            return json_name.strip()
    return fallback_name.strip()


def resolve_output_name(target_dir, resolved_name):
    data = _load_kvx_json(target_dir)
    if data:
        json_output = data.get("output_file")
        if isinstance(json_output, str) and json_output.strip():
            return json_output.strip()
    return resolved_name


def _resolve_sdk_include_dir():
    config_path = os.path.expanduser("~/.kuvix/config.json")
    sdk_path = os.path.expanduser("~/.kuvix/sdk")
    if os.path.isfile(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                if isinstance(cfg, dict) and isinstance(cfg.get("sdk_path"), str) and cfg["sdk_path"].strip():
                    sdk_path = os.path.expanduser(cfg["sdk_path"].strip())
        except Exception:
            pass
    return os.path.join(sdk_path, "include")


def _is_x86_64_build(data, target_arch, custom_cflags, custom_ldflags):
    arch_str = (target_arch or "").lower()
    json_arch = ((data or {}).get("arch") or "").lower()
    json_cflags = (data or {}).get("compiler_flags", "") if data else ""
    json_ldflags = (data or {}).get("linker_flags", "") if data else ""
    combined = f"{arch_str} {json_arch} {json_cflags} {json_ldflags} {custom_cflags} {custom_ldflags}"
    return any(tok in combined for tok in ("x86_64", "x64", "-m64", "elf_x86_64"))


def _check_tools(tools):
    missing = [t for t in tools if shutil.which(t) is None]
    if missing:
        print(f"Hata: Eksik derleme araçları: {', '.join(missing)}")
        return False
    return True


def build_shell_project(project_path, name, target_arch="x86_64", custom_cflags="", custom_ldflags="", run_make=True):
    target_dir = os.path.abspath(project_path)

    if not os.path.exists(target_dir):
        print(f"Hata: '{target_dir}' dizini bulunamadı!")
        return False

    data = _load_kvx_json(target_dir)
    resolved_name = resolve_project_name(target_dir, name)
    output_name = resolve_output_name(target_dir, resolved_name)
    is_64 = _is_x86_64_build(data, target_arch, custom_cflags, custom_ldflags)
    sdk_inc = _resolve_sdk_include_dir()

    json_cflags = (data or {}).get("compiler_flags", "") if data else ""
    json_ldflags = (data or {}).get("linker_flags", "") if data else ""

    if is_64:
        as_cmd = "x86_64-elf-as" if shutil.which("x86_64-elf-as") else "as"
        cc_cmd = "x86_64-elf-gcc" if shutil.which("x86_64-elf-gcc") else "gcc"
        ld_cmd = "x86_64-elf-ld" if shutil.which("x86_64-elf-ld") else "ld"
        as_flags = "--64"
        base_cflags = (
            "-m64 -mno-red-zone -std=gnu11 -c -ffreestanding -fno-pic -fno-pie "
            "-fno-stack-protector -fno-builtin -fno-asynchronous-unwind-tables "
            "-Wall -Wextra -I$(KUVIX_SDK_INC)"
        )
        default_ldflags = "-m elf_x86_64 -T linker.ld -e _start"
    else:
        as_cmd = "i686-elf-as"
        cc_cmd = "i686-elf-gcc"
        ld_cmd = "i686-elf-ld"
        as_flags = "--32"
        base_cflags = (
            f"-m32 -Wa,--32 -march={target_arch} -std=gnu11 -c -ffreestanding -fno-pic -fno-pie "
            "-fno-stack-protector -fno-builtin -fno-asynchronous-unwind-tables "
            "-Wall -Wextra -I$(KUVIX_SDK_INC)"
        )
        default_ldflags = "-m elf_i386 -T linker.ld -e _start"

    extra_cflags = " ".join(p for p in (json_cflags, custom_cflags) if p).strip()
    ldflags = custom_ldflags.strip() or json_ldflags.strip() or default_ldflags

    if run_make and not _check_tools([as_cmd, cc_cmd, ld_cmd, "make"]):
        return False

    makefile_content = f"""TARGET = {output_name}
KUVIX_SDK_INC = {sdk_inc}
AS = {as_cmd}
CC = {cc_cmd}
LD = {ld_cmd}

CFLAGS = {base_cflags} {extra_cflags}

LDFLAGS = {ldflags}

C_SRCS = $(shell find src -type f -name '*.c' 2>/dev/null)
C_OBJS = $(patsubst src/%.c, build/%.o, $(C_SRCS))

ENTRY_OBJ = build/runtime/entry.o
OBJS = $(ENTRY_OBJ) $(filter-out $(ENTRY_OBJ), $(C_OBJS))

.PHONY: all clean

all: $(TARGET)

$(TARGET): $(OBJS)
\t@mkdir -p $(dir $(TARGET))
\t$(LD) $(LDFLAGS) $(OBJS) -o $(TARGET)

build/runtime/entry.o: src/runtime/entry.s
\t@mkdir -p $(dir $@)
\t$(AS) {as_flags} $< -o $@

build/%.o: src/%.c
\t@mkdir -p $(dir $@)
\t$(CC) $(CFLAGS) $< -o $@

clean:
\trm -rf build $(TARGET)
"""

    fd, makefile_path = tempfile.mkstemp(prefix=f"Makefile_{resolved_name}_", suffix=".mk", dir="/tmp")
    os.close(fd)

    try:
        with open(makefile_path, "w", encoding="utf-8") as f:
            f.write(makefile_content)

        print(f"Başarılı: '{resolved_name}' için geçici Makefile '/tmp' dizininde oluşturuldu ({makefile_path}).")

        if run_make:
            print(f"Derleme başlatılıyor ({resolved_name} -> {output_name})...")
            result = subprocess.run(["make", "-f", makefile_path], cwd=target_dir)
            if result.returncode != 0:
                print("Hata: Derleme başarısız oldu!")
                return False
            print(f"Başarılı: '{output_name}' başarıyla derlendi.")

        return True
    finally:
        if run_make and os.path.exists(makefile_path):
            os.remove(makefile_path)