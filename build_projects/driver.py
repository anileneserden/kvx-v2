import os
import subprocess
import glob
import json
import shlex


def _pick_tool(candidates):
    for cmd in candidates:
        if os.path.isabs(cmd) and os.path.exists(cmd):
            return cmd
        for p in os.environ.get("PATH", "").split(os.pathsep):
            full = os.path.join(p, cmd)
            if os.path.isfile(full) and os.access(full, os.X_OK):
                return full
    return candidates[0]


def build_driver_project(path, *args, **kwargs):
    abs_path = os.path.abspath(path)
    project_name = os.path.basename(abs_path)
    output_file = None
    ext = kwargs.get("ext", "")
    include_dirs = []
    compiler_flags = None
    linker_flags = None
    kvx_json_path = os.path.join(path, "kvx.json")

    default_local_inc = os.path.join(abs_path, "include")
    if os.path.isdir(default_local_inc):
        include_dirs.append(os.path.normpath(default_local_inc))

    if os.path.exists(kvx_json_path):
        try:
            with open(kvx_json_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                if isinstance(cfg, dict):
                    if isinstance(cfg.get("name"), str) and cfg["name"].strip():
                        project_name = cfg["name"].strip()
                    if isinstance(cfg.get("output_file"), str) and cfg["output_file"].strip():
                        output_file = cfg["output_file"].strip()
                    if "ext" not in kwargs and isinstance(cfg.get("extension"), str):
                        ext = cfg["extension"].strip()
                    if isinstance(cfg.get("compiler_flags"), str) and cfg["compiler_flags"].strip():
                        compiler_flags = shlex.split(cfg["compiler_flags"].strip())
                    elif isinstance(cfg.get("compiler_flags"), list):
                        compiler_flags = [str(x) for x in cfg["compiler_flags"] if str(x).strip()]
                    if isinstance(cfg.get("linker_flags"), str) and cfg["linker_flags"].strip():
                        linker_flags = shlex.split(cfg["linker_flags"].strip())
                    elif isinstance(cfg.get("linker_flags"), list):
                        linker_flags = [str(x) for x in cfg["linker_flags"] if str(x).strip()]
                    if isinstance(cfg.get("includeDirs"), list):
                        for inc in cfg["includeDirs"]:
                            if isinstance(inc, str) and inc.strip():
                                inc_str = inc.strip()
                                resolved_inc = (
                                    inc_str if os.path.isabs(inc_str) else os.path.join(abs_path, inc_str)
                                )
                                norm_inc = os.path.normpath(resolved_inc)
                                if norm_inc not in include_dirs:
                                    include_dirs.append(norm_inc)
        except Exception:
            pass

    if ext and not ext.startswith("."):
        ext = f".{ext}"

    if output_file:
        resolved_output = output_file
    else:
        resolved_output = f"{project_name.lower()}{ext}"

    print(f"Derleme başlatılıyor ({project_name} - Sürücü [x86_64])...")

    src_dir = os.path.join(path, "src")
    build_dir = os.path.join(path, "build")
    os.makedirs(build_dir, exist_ok=True)

    c_files = sorted(set(
        glob.glob(os.path.join(src_dir, "*.c")) +
        glob.glob(os.path.join(src_dir, "**/*.c"), recursive=True)
    ))
    if not c_files:
        print("Hata: Derlenecek .c dosyası bulunamadı!")
        return False

    sdk_inc = os.path.expanduser("~/.kuvix/sdk/include")
    inc_flags = [f"-I{sdk_inc}"] + [f"-I{d}" for d in include_dirs]
    obj_files = []

    cc = _pick_tool(["x86_64-elf-gcc", "gcc"])
    ld = _pick_tool(["x86_64-elf-ld", "ld"])

    default_cc_flags = [
        "-m64", "-mcmodel=kernel", "-mno-red-zone",
        "-ffreestanding", "-fno-pic", "-fno-pie",
        "-mno-sse", "-mno-mmx", "-mno-80387",
        "-fno-stack-protector", "-fno-builtin",
        "-fno-asynchronous-unwind-tables",
        "-ffunction-sections", "-fdata-sections",
        "-O2", "-Wall", "-Wextra", "-nostdlib"
    ]
    active_cc_flags = compiler_flags if compiler_flags is not None else default_cc_flags

    # 1. Her bir .c dosyasını .o nesne dosyasına derle
    for c_file in c_files:
        rel_path = os.path.relpath(c_file, src_dir)
        obj_file = os.path.join(build_dir, rel_path.replace(".c", ".o"))
        os.makedirs(os.path.dirname(obj_file), exist_ok=True)

        gcc_cmd = [
            cc,
            "-c",
            *active_cc_flags,
            *inc_flags,
            c_file, "-o", obj_file
        ]

        res = subprocess.run(gcc_cmd)
        if res.returncode != 0:
            print(f"Hata: '{c_file}' derlenirken başarısız oldu!")
            return False

        obj_files.append(obj_file)

    # 2. Linker ile çıktı dosyasını oluştur
    ld_script = os.path.join(path, "linker.ld")
    if not os.path.exists(ld_script):
        print(f"Hata: Linker betiği bulunamadı -> {ld_script}")
        return False

    target = (
        resolved_output
        if os.path.isabs(resolved_output)
        else os.path.join(path, resolved_output)
    )
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)

    default_ld_flags = [
        "-m", "elf_x86_64",
        "-nostdlib",
        "-T", ld_script
    ]
    active_ld_flags = linker_flags if linker_flags is not None else default_ld_flags

    ld_cmd = [
        ld,
        *active_ld_flags,
        "-o", target
    ] + obj_files

    res = subprocess.run(ld_cmd)
    if res.returncode != 0:
        print("Hata: Sürücü linkleme (bağlama) başarısız oldu!")
        return False

    print(f"Başarılı: Sürücü başarıyla derlendi -> {target}")
    return True