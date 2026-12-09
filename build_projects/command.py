import os
import subprocess
import tempfile


def build_command_project(project_path, name, target_arch="i686", custom_cflags="", custom_ldflags="", run_make=True):
    target_dir = os.path.abspath(project_path)
    (void_arch := target_arch)

    if not os.path.exists(target_dir):
        print(f"Hata: '{target_dir}' dizini bulunamadı!")
        return False

    cflags = custom_cflags if custom_cflags else "-Wall -Wextra"
    ldflags = custom_ldflags if custom_ldflags else "-m32 -nostdlib -no-pie -T linker.ld"

    linker_path = os.path.join(target_dir, "linker.ld")
    src_path = os.path.join(target_dir, "src", "main.c")
    out_path = os.path.join(target_dir, name)

    makefile_content = f"""CC = i686-elf-gcc
CFLAGS = -m32 -ffreestanding -fno-pie -fno-stack-protector -I$(HOME)/.kuvix/sdk/include {cflags}
LDFLAGS = {ldflags}

TARGET = {out_path}
SRC = {src_path}
LDSCRIPT = {linker_path}

all: $(TARGET)

$(TARGET): $(SRC) $(LDSCRIPT)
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