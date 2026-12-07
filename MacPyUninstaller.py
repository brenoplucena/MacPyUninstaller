#!/usr/bin/env python3
"""
mac_uninstaller.py - Remove um app do macOS validando antes arquivos
relacionados (sobras) em outras localizacoes.

Fluxo:
  1. Le o Info.plist do app (bundle ID, nome).
  2. Verifica se o app esta em execucao.
  3. Varre as pastas de Library em busca de itens relacionados.
  4. Mostra um relatorio (dry-run) com nivel de confianca e tamanho.
  5. Pede confirmacao e move os itens para o Lixo (nada de rm).
  6. Grava um log JSON em ~/.mac_uninstaller_logs/.

Uso:
  python3 mac_uninstaller.py /Applications/Exemplo.app
  python3 mac_uninstaller.py Exemplo              # procura em /Applications
  python3 mac_uninstaller.py Exemplo --dry-run    # so relatorio
  python3 mac_uninstaller.py Exemplo --yes        # remove alta confianca sem perguntar

Recomendado: conceder "Acesso Total ao Disco" ao Terminal para ler
~/Library/Containers e outras pastas protegidas.
"""

from __future__ import annotations

import argparse
import json
import os
import plistlib
import shutil
import subprocess
import sys
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path

HOME = Path.home()
HIGH, LOW = "alta", "baixa"

# (pasta, descricao). Cada filho direto da pasta eh avaliado.
SEARCH_DIRS = [
    (HOME / "Library/Application Support", "Application Support"),
    (HOME / "Library/Caches", "Caches"),
    (HOME / "Library/Preferences", "Preferences"),
    (HOME / "Library/Preferences/ByHost", "Preferences/ByHost"),
    (HOME / "Library/Saved Application State", "Saved Application State"),
    (HOME / "Library/Logs", "Logs"),
    (HOME / "Library/Containers", "Containers"),
    (HOME / "Library/Group Containers", "Group Containers"),
    (HOME / "Library/Application Scripts", "Application Scripts"),
    (HOME / "Library/HTTPStorages", "HTTPStorages"),
    (HOME / "Library/WebKit", "WebKit"),
    (HOME / "Library/Cookies", "Cookies"),
    (HOME / "Library/LaunchAgents", "LaunchAgents (usuario)"),
    (HOME / "Library/Internet Plug-Ins", "Internet Plug-Ins"),
    (Path("/Library/Application Support"), "/Library Application Support"),
    (Path("/Library/Caches"), "/Library Caches"),
    (Path("/Library/Preferences"), "/Library Preferences"),
    (Path("/Library/LaunchAgents"), "/Library LaunchAgents"),
    (Path("/Library/LaunchDaemons"), "/Library LaunchDaemons"),
    (Path("/Library/PrivilegedHelperTools"), "PrivilegedHelperTools"),
    (Path("/Library/Internet Plug-Ins"), "/Library Internet Plug-Ins"),
]


@dataclass
class Item:
    path: str
    kind: str
    confidence: str
    size: int
    reason: str


# ----------------------------------------------------------------- utilitarios
def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} B"


def dir_size(path: Path) -> int:
    try:
        if path.is_symlink() or path.is_file():
            return path.lstat().st_size
        total = 0
        for root, _dirs, files in os.walk(path, onerror=lambda e: None):
            for f in files:
                try:
                    total += os.lstat(os.path.join(root, f)).st_size
                except OSError:
                    pass
        return total
    except OSError:
        return 0


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


# ------------------------------------------------------------ resolucao do app
def resolve_app(arg: str) -> Path:
    p = Path(arg).expanduser()
    if p.suffix == ".app" and p.exists():
        return p.resolve()
    for base in (Path("/Applications"), HOME / "Applications"):
        cand = base / (arg if arg.endswith(".app") else f"{arg}.app")
        if cand.exists():
            return cand.resolve()
    sys.exit(f"Erro: app '{arg}' nao encontrado.")


def read_app_info(app: Path) -> dict:
    plist = app / "Contents/Info.plist"
    if not plist.exists():
        sys.exit("Erro: Info.plist nao encontrado (nao parece um .app valido).")
    with open(plist, "rb") as f:
        info = plistlib.load(f)
    return {
        "bundle_id": info.get("CFBundleIdentifier", ""),
        "name": info.get("CFBundleName") or app.stem,
        "executable": info.get("CFBundleExecutable", ""),
    }


def is_running(app: Path) -> bool:
    return run(["pgrep", "-f", f"{app}/Contents/MacOS"]).returncode == 0


# -------------------------------------------------------------------- varredura
def classify(name: str, bundle_id: str, app_names: set[str]) -> tuple[str, str] | None:
    """Retorna (confianca, motivo) ou None se o item nao for relacionado."""
    low = name.lower()
    if bundle_id and bundle_id.lower() in low:
        return HIGH, f"contem o bundle ID {bundle_id}"
    stem = low.rsplit(".", 1)[0] if "." in low else low
    if low in app_names or stem in app_names:
        return LOW, "mesmo nome do app (confirmar manualmente)"
    return None


def scan(app: Path, info: dict) -> list[Item]:
    bid = info["bundle_id"]
    app_names = {info["name"].lower(), app.stem.lower()}
    items = [Item(str(app), "Aplicativo", HIGH, dir_size(app), "o proprio app")]
    seen = {str(app)}

    for base, label in SEARCH_DIRS:
        if not base.is_dir():
            continue
        try:
            children = list(base.iterdir())
        except PermissionError:
            print(f"  ! sem permissao para ler {base} (conceda Acesso Total ao Disco)")
            continue
        for child in children:
            res = classify(child.name, bid, app_names)
            if res and str(child) not in seen:
                seen.add(str(child))
                items.append(Item(str(child), label, res[0], dir_size(child), res[1]))

    # Recibos de instalacao (.pkg) - apenas informativo
    if bid:
        pk = run(["pkgutil", "--pkgs"])
        for pkg in pk.stdout.splitlines():
            if bid.lower() in pkg.lower():
                print(f"  i recibo de pacote encontrado: {pkg} "
                      f"(arquivos: pkgutil --files {pkg})")
    return items


# ---------------------------------------------------------------------- relatorio
def report(items: list[Item]) -> None:
    print(f"\n{'#':>3}  {'Conf.':<6} {'Tamanho':>10}  {'Local':<28} Caminho")
    print("-" * 110)
    for i, it in enumerate(items, 1):
        print(f"{i:>3}  {it.confidence:<6} {human(it.size):>10}  "
              f"{it.kind:<28} {it.path}")
        print(f"{'':>3}  {'':<6} {'':>10}  {'':<28} -> {it.reason}")
    total = sum(i.size for i in items)
    print("-" * 110)
    print(f"Total: {len(items)} itens, {human(total)}")


def choose(items: list[Item], assume_yes: bool) -> list[Item]:
    default = [i for i in items if i.confidence == HIGH]
    if assume_yes:
        return default
    ans = input(
        "\nO que remover? [Enter = so alta confianca | 'todos' | 'nenhum' | "
        "numeros separados por virgula]: "
    ).strip().lower()
    if ans == "":
        return default
    if ans in ("nenhum", "n", "q"):
        return []
    if ans == "todos":
        return items
    picked = []
    for tok in ans.split(","):
        tok = tok.strip()
        if tok.isdigit() and 1 <= int(tok) <= len(items):
            picked.append(items[int(tok) - 1])
    return picked


# ------------------------------------------------------------------ remocao/lixo
def unload_launch_item(path: Path) -> None:
    """Descarrega LaunchAgents antes de remover (daemons exigem sudo)."""
    if path.suffix != ".plist":
        return
    s = str(path)
    if "LaunchAgents" in s:
        run(["launchctl", "bootout", f"gui/{os.getuid()}", s])
    elif "LaunchDaemons" in s:
        print(f"  ! {path.name} eh um LaunchDaemon: rode "
              f"'sudo launchctl bootout system {s}' se ainda estiver ativo.")


def move_to_trash(path: Path) -> bool:
    """Usa o Finder (permite 'Voltar' / Put Back). Fallback: mover para ~/.Trash."""
    safe = str(path).replace("\\", "\\\\").replace('"', '\\"')
    script = f'tell application "Finder" to delete POSIX file "{safe}"'
    if run(["osascript", "-e", script]).returncode == 0:
        return True
    try:
        trash = HOME / ".Trash"
        dest = trash / path.name
        if dest.exists():
            dest = trash / f"{path.name}.{datetime.now():%H%M%S}"
        shutil.move(str(path), str(dest))
        return True
    except (OSError, shutil.Error) as e:
        print(f"  x falha ao mover {path}: {e}")
        return False


def write_log(app: Path, info: dict, removed: list[Item]) -> Path:
    log_dir = HOME / ".mac_uninstaller_logs"
    log_dir.mkdir(exist_ok=True)
    log = log_dir / f"{app.stem}_{datetime.now():%Y%m%d_%H%M%S}.json"
    log.write_text(json.dumps(
        {"app": str(app), "info": info, "removed": [asdict(i) for i in removed]},
        indent=2, ensure_ascii=False))
    return log


# ------------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description="Desinstala apps do macOS com validacao de sobras.")
    ap.add_argument("app", help="Caminho do .app ou nome do app")
    ap.add_argument("--dry-run", action="store_true", help="Apenas mostra o relatorio")
    ap.add_argument("--yes", action="store_true", help="Remove itens de alta confianca sem perguntar")
    args = ap.parse_args()

    if sys.platform != "darwin":
        print("Aviso: este script foi feito para macOS; a varredura nao fara sentido aqui.")

    app = resolve_app(args.app)
    info = read_app_info(app)

    if str(app).startswith("/System") or info["bundle_id"].startswith("com.apple."):
        sys.exit("Bloqueado: apps do sistema (Apple) nao podem ser removidos por este script.")

    print(f"App:       {app}")
    print(f"Bundle ID: {info['bundle_id'] or '(nao encontrado)'}")
    print("Varrendo localizacoes...")

    if not info["bundle_id"]:
        print("  ! sem bundle ID, so havera correspondencia de baixa confianca.")

    items = scan(app, info)
    report(items)

    if args.dry_run:
        print("\n(dry-run) Nada foi removido.")
        return

    if is_running(app):
        sys.exit(f"\n'{info['name']}' esta em execucao. Feche o app e rode novamente.")

    selected = choose(items, args.yes)
    if not selected:
        print("Nada selecionado. Encerrando.")
        return

    print(f"\nMovendo {len(selected)} itens para o Lixo...")
    removed = []
    for it in selected:
        p = Path(it.path)
        unload_launch_item(p)
        if move_to_trash(p):
            print(f"  ok {it.path}")
            removed.append(it)

    log = write_log(app, info, removed)
    freed = sum(i.size for i in removed)
    print(f"\nConcluido: {len(removed)}/{len(selected)} itens movidos ({human(freed)}).")
    print(f"Log: {log}")
    print("Esvazie o Lixo para liberar o espaco de fato.")


if __name__ == "__main__":
    main()
