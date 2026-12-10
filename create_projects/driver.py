import os
import json
import shutil


def create_new_project(path, name, version, author, output_file=None, sdk_path=None):
    target_dir = os.path.abspath(os.path.join(path, name))

    if os.path.exists(target_dir):
        print(f"Hata: '{target_dir}' dizini zaten mevcut!")
        return False

    src_dir = os.path.join(target_dir, "src")
    class_dir = os.path.join(src_dir, "class")
    include_dir = os.path.join(target_dir, "include")
    vscode_dir = os.path.join(target_dir, ".vscode")

    os.makedirs(class_dir, exist_ok=True)
    os.makedirs(include_dir, exist_ok=True)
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

    resolved_sdk_path = sdk_path if (isinstance(sdk_path, str) and sdk_path.strip()) else default_sdk_path
    default_sdk_include = os.path.join(os.path.expanduser(resolved_sdk_path), "include")

    if editor_mode in ["vscode", "code"]:
        cc_path = (
            shutil.which("x86_64-elf-gcc")
            or shutil.which("gcc")
            or "/usr/bin/gcc"
        )
        c_cpp_properties_content = {
            "configurations": [
                {
                    "name": "KuvixOS-Driver-x86_64",
                    "includePath": [
                        "${workspaceFolder}/**",
                        "${workspaceFolder}/include/**",
                        f"{default_sdk_include}/**"
                    ],
                    "defines": [],
                    "compilerPath": cc_path,
                    "cStandard": "c17",
                    "cppStandard": "c++17",
                    "intelliSenseMode": "linux-gcc-x64"
                }
            ],
            "version": 4
        }
        with open(os.path.join(vscode_dir, "c_cpp_properties.json"), "w", encoding="utf-8") as f:
            json.dump(c_cpp_properties_content, f, indent=4, ensure_ascii=False)

    # 2. linker.ld (x86_64 KDF Sürücü Linker Betiği)
    linker_content = """OUTPUT_FORMAT("elf64-x86-64")
ENTRY(driver_init)

SECTIONS
{
    . = 0x00000000;

    .text : ALIGN(16) {
        *(.text._start)
        *(.text*)
    }

    .rodata : ALIGN(16) {
        *(.rodata*)
    }

    .data : ALIGN(16) {
        *(.data*)
    }

    .bss (NOLOAD) : ALIGN(16) {
        *(.bss*)
        *(COMMON)
    }
}
"""
    with open(os.path.join(target_dir, "linker.ld"), "w", encoding="utf-8") as f:
        f.write(linker_content)

    # 3. src/main.c (kernel/kdf.h üzerinden ortak struct yapılarını kullanır)
    main_c_code = """#include <stdint.h>
#include <kernel/kdf.h>

// Kernel servislerine referans
static KernelAPI* g_kapi = 0;

static int my_driver_read(void* buffer, uint32_t size) {
    (void)buffer;
    (void)size;
    return 0;
}

static int my_driver_write(const void* buffer, uint32_t size) {
    (void)buffer;
    (void)size;
    return 0;
}

static int my_driver_control(const char* command, void* arg, uint32_t arg_size) {
    (void)command;
    (void)arg;
    (void)arg_size;
    return 0;
}

// Sürücü Giriş Noktası
int driver_init(KernelAPI* kapi, KDF_Operations* ops) {
    g_kapi = kapi;

    if (g_kapi && g_kapi->printk) {
        g_kapi->printk("[KDF] Ornek surucu basariyla baslatildi!\\n");
    }

    if (ops) {
        ops->read = my_driver_read;
        ops->write = my_driver_write;
        ops->control = my_driver_control;
    }

    return 1; // Başarılı
}

// Sürücü Çıkış Noktası
void driver_exit(void) {
    if (g_kapi && g_kapi->printk) {
        g_kapi->printk("[KDF] Ornek surucu kaldiriliyor...\\n");
    }
}
"""
    with open(os.path.join(src_dir, "main.c"), "w", encoding="utf-8") as f:
        f.write(main_c_code)

    resolved_output = (
        output_file.strip()
        if isinstance(output_file, str) and output_file.strip()
        else name.strip().lower()
    )

    # 4. kvx.json Manifest
    kvx_json_data = {
        "name": name,
        "output_file": resolved_output,
        "type": "driver",
        "sub_type": "kdf",
        "version": version,
        "author": author,
        "includeDirs": [
            "include",
            default_sdk_include
        ],
        "compiler_flags": "-O2 -Wall -Wextra -m64 -mcmodel=kernel -mno-red-zone -ffreestanding -fno-pie -fno-stack-protector -nostdlib",
        "linker_flags": "-m elf_x86_64 -nostdlib -T linker.ld"
    }
    with open(os.path.join(target_dir, "kvx.json"), "w", encoding="utf-8") as f:
        json.dump(kvx_json_data, f, indent=4, ensure_ascii=False)

    print(f"Başarılı: '{name}' KDF sürücü projesi (x86_64) başarıyla oluşturuldu.")
    return True