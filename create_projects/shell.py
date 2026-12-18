import os
import json


def create_new_project(path, name, version, author, output_file=None):
    target_dir = os.path.abspath(os.path.join(path, name))

    if os.path.exists(target_dir):
        print(f"Hata: '{target_dir}' dizini zaten mevcut!")
        return False

    src_dir = os.path.join(target_dir, "src")
    runtime_dir = os.path.join(src_dir, "runtime")
    vscode_dir = os.path.join(target_dir, ".vscode")

    os.makedirs(runtime_dir, exist_ok=True)
    os.makedirs(vscode_dir, exist_ok=True)

    config_path = os.path.expanduser("~/.kuvix/config.json")
    editor_mode = "none"
    sdk_path = os.path.expanduser("~/.kuvix/sdk")

    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                editor_mode = cfg.get("default_editor", "none")
                if isinstance(cfg.get("sdk_path"), str) and cfg["sdk_path"].strip():
                    sdk_path = os.path.expanduser(cfg["sdk_path"].strip())
        except Exception:
            pass

    sdk_include = os.path.join(sdk_path, "include")

    if editor_mode in ["vscode", "code"]:
        c_cpp_properties_content = {
            "configurations": [
                {
                    "name": "KuvixOS",
                    "includePath": [
                        "${workspaceFolder}/**",
                        f"{sdk_include}/**"
                    ],
                    "defines": [],
                    "compilerPath": "/usr/bin/gcc",
                    "cStandard": "gnu11",
                    "intelliSenseMode": "linux-gcc-x64"
                }
            ],
            "version": 4
        }
        with open(os.path.join(vscode_dir, "c_cpp_properties.json"), "w", encoding="utf-8") as f:
            json.dump(c_cpp_properties_content, f, indent=4, ensure_ascii=False)

    linker_content = """OUTPUT_FORMAT("elf64-x86-64")
OUTPUT_ARCH(i386:x86-64)
ENTRY(_start)

SECTIONS
{
    . = 0x3000000;

    .text : ALIGN(4096) {
        *(.text._start)
        *(.text*)
    }

    .rodata : ALIGN(4096) {
        *(.rodata*)
    }

    .data : ALIGN(4096) {
        *(.data*)
    }

    .bss : ALIGN(4096) {
        *(.bss*)
        *(COMMON)
    }

    /DISCARD/ : {
        *(.eh_frame)
        *(.note.GNU-stack)
        *(.note.gnu.property)
        *(.note*)
        *(.comment)
    }
}
"""
    with open(os.path.join(target_dir, "linker.ld"), "w", encoding="utf-8") as f:
        f.write(linker_content)

    entry_s_code = """.global _start
.extern shell_main

.section .text._start
_start:
    xor %rbp, %rbp
    andq $-16, %rsp
    call shell_main

.loop:
    pause
    jmp .loop
"""
    with open(os.path.join(runtime_dir, "entry.s"), "w", encoding="utf-8") as f:
        f.write(entry_s_code)

    main_code = r"""#include <shell_api.h>

static int str_eq(const char* a, const char* b) {
    if (!a || !b) return 0;
    while (*a && *a == *b) {
        a++;
        b++;
    }
    return *a == *b;
}

static void print_prompt(shell_api_t* api) {
    if (!api || !api->write) return;
    const char* user = api->user ? api->user : "user";
    const char* host = api->hostname ? api->hostname : "kuvix";
    api->write(user);
    api->write("@");
    api->write(host);
    api->write("> ");
    if (api->flush) api->flush();
}

static void exec_line(shell_api_t* api, const char* line) {
    if (!line || line[0] == '\0') return;
    if (str_eq(line, "help")) {
        api->write("Komutlar: help, clear, exit\n");
    } else if (str_eq(line, "clear")) {
        if (api->clear) api->clear();
    } else if (str_eq(line, "exit")) {
        if (api->exit_shell) api->exit_shell(0);
    } else {
        api->write("Bilinmeyen komut: ");
        api->write(line);
        api->write("\n");
    }
    if (api->flush) api->flush();
}

void shell_main(shell_api_t* api) {
    if (!api || !api->write || !api->read_char) {
        return;
    }

    api->write("KuvixOS Shell hazir.\n");
    print_prompt(api);

    char line[256];
    size_t len = 0;

    for (;;) {
        char ch = 0;
        if (api->read_char(&ch) <= 0) {
            __asm__ __volatile__("pause");
            continue;
        }

        if (ch == '\n' || ch == '\r') {
            line[len] = '\0';
            api->write("\n");
            exec_line(api, line);
            len = 0;
            print_prompt(api);
        } else if (ch == '\b' || ch == 127) {
            if (len > 0) {
                len--;
                api->write("\b \b");
                if (api->flush) api->flush();
            }
        } else if (len + 1 < sizeof(line)) {
            line[len++] = ch;
            char out[2] = { ch, '\0' };
            api->write(out);
            if (api->flush) api->flush();
        }
    }
}
"""
    with open(os.path.join(src_dir, "main.c"), "w", encoding="utf-8") as f:
        f.write(main_code)

    resolved_output = (
        output_file.strip()
        if isinstance(output_file, str) and output_file.strip()
        else name.strip().lower()
    )

    kvx_json_data = {
        "name": name,
        "output_file": resolved_output,
        "type": "shell",
        "sub_type": "user",
        "version": version,
        "author": author,
        "arch": "x86_64",
        "abi_version": 1,
        "compiler_flags": f"-O2 -Wall -Wextra -m64 -ffreestanding -fno-pic -fno-pie -mno-red-zone -fno-stack-protector -I{sdk_include}",
        "linker_flags": "-m elf_x86_64 -N -e _start -T linker.ld"
    }
    with open(os.path.join(target_dir, "kvx.json"), "w", encoding="utf-8") as f:
        json.dump(kvx_json_data, f, indent=4, ensure_ascii=False)

    print(f"Başarılı: '{name}' shell projesi oluşturuldu.")
    return True