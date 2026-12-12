import os
import json


def create_new_project(path, name, version, author, sdk_path=None, arch="x86_64"):
    target_dir = os.path.abspath(os.path.join(path, name))

    if os.path.exists(target_dir):
        print(f"Hata: '{target_dir}' dizini zaten mevcut!")
        return False

    arch_norm = str(arch).strip().lower()
    is_64bit = arch_norm not in ("i386", "x86", "32", "m32")

    src_dir = os.path.join(target_dir, "src")
    vscode_dir = os.path.join(target_dir, ".vscode")

    os.makedirs(src_dir, exist_ok=True)
    os.makedirs(vscode_dir, exist_ok=True)

    # 1. .vscode/c_cpp_properties.json
    config_path = os.path.expanduser("~/.kuvix/config.json")
    editor_mode = "none"
    default_sdk_path = os.path.expanduser("~/.kuvix/sdk")

    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                editor_mode = cfg.get("default_editor", "none")
                default_sdk_path = cfg.get("sdk_path", default_sdk_path)
        except Exception:
            pass

    if not sdk_path:
        sdk_path = default_sdk_path

    if editor_mode in ["vscode", "code"]:
        c_cpp_properties_content = {
            "configurations": [
                {
                    "name": "KuvixOS-Command",
                    "includePath": [
                        "${workspaceFolder}/**",
                        f"{sdk_path}/include/**"
                    ],
                    "defines": [],
                    "compilerPath": "/usr/bin/x86_64-elf-gcc" if is_64bit else "/usr/bin/i686-elf-gcc",
                    "cStandard": "c17",
                    "cppStandard": "c++17",
                    "intelliSenseMode": "linux-gcc-x64" if is_64bit else "linux-gcc-x86"
                }
            ],
            "version": 4
        }
        with open(os.path.join(vscode_dir, "c_cpp_properties.json"), "w", encoding="utf-8") as f:
            json.dump(c_cpp_properties_content, f, indent=4, ensure_ascii=False)

    # 2. linker.ld (Harici Komut / Binary Linker Betiği)
    if is_64bit:
        linker_content = """ENTRY(main)
SECTIONS
{
    . = 0x00800000;
    .text : { *(.text .text.*) } :text
    .rodata : { *(.rodata .rodata.*) } :rodata
    .data : { *(.data .data.*) } :data
    .bss : { *(COMMON) *(.bss .bss.*) } :bss
}

PHDRS
{
    text PT_LOAD FLAGS(5);    /* Read + Execute */
    rodata PT_LOAD FLAGS(4);  /* Read-only */
    data PT_LOAD FLAGS(6);    /* Read + Write */
    bss PT_LOAD FLAGS(6);     /* Read + Write */
}
"""
    else:
        linker_content = """ENTRY(main)
SECTIONS
{
    . = 0x00800000;
    .text : { *(.text) } :text
    .rodata : { *(.rodata) } :rodata
    .data : { *(.data) } :data
    .bss : { *(COMMON) *(.bss) } :bss
}

PHDRS
{
    text PT_LOAD FLAGS(5);    /* Read + Execute */
    rodata PT_LOAD FLAGS(4);  /* Read-only */
    data PT_LOAD FLAGS(6);    /* Read + Write */
    bss PT_LOAD FLAGS(6);     /* Read + Write */
}
"""
    with open(os.path.join(target_dir, "linker.ld"), "w", encoding="utf-8") as f:
        f.write(linker_content)

    # 3. src/main.c (Komut Şablonu)
    main_c_code = """#include <cmd_api.h>

void main(int argc, char** argv, CmdAPI* api) {
    if (!api) return;

    if (argc < 2) {
        api->print("Kullanim: cat <dosya_adi>\\n");
        return;
    }

    const char* filepath = argv[1];
    char buffer[1024];

    int bytes = api->read_file(filepath, buffer, sizeof(buffer) - 1);
    if (bytes < 0) {
        api->print("Hata: Dosya bulunamadi veya okunamadi!\\n");
        return;
    }

    if (bytes >= (int)sizeof(buffer)) {
        bytes = (int)sizeof(buffer) - 1;
    }
    buffer[bytes] = '\\0';

    api->print(buffer);

    // Eğer dosyanın son karakteri yeni satır (\\n) değilse otomatik ekle
    if (bytes > 0 && buffer[bytes - 1] != '\\n') {
        api->print("\\n");
    }
}
"""
    with open(os.path.join(src_dir, "main.c"), "w", encoding="utf-8") as f:
        f.write(main_c_code)

    # 4. kvx.json Manifest
    if is_64bit:
        kvx_json_data = {
            "name": name,
            "type": "command",
            "sub_type": "user_bin",
            "arch": "x86_64",
            "version": version,
            "author": author,
            "compiler_flags": "-m64 -ffreestanding -fno-pie -fno-stack-protector -mno-red-zone -Wall -Wextra",
            "linker_flags": "-Wl,-m,elf_x86_64 -nostdlib -no-pie -T linker.ld"
        }
    else:
        kvx_json_data = {
            "name": name,
            "type": "command",
            "sub_type": "user_bin",
            "arch": "i386",
            "version": version,
            "author": author,
            "compiler_flags": "-m32 -ffreestanding -fno-pie -fno-stack-protector -Wall -Wextra",
            "linker_flags": "-m32 -nostdlib -no-pie -T linker.ld"
        }

    with open(os.path.join(target_dir, "kvx.json"), "w", encoding="utf-8") as f:
        json.dump(kvx_json_data, f, indent=4, ensure_ascii=False)

    print(f"Başarılı: '{name}' harici komut projesi başarıyla oluşturuldu.")
    return True