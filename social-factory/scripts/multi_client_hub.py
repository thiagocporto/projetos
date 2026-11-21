#!/usr/bin/env python3
r"""
Orquestrador Multi-Tenant Token-Zero (VS Code CLI + n8n / Docker / VPS Worker).
Lê `D:\PROJETOS\social-factory\configs\clients\<client_id>.json` e executa geração determinística,
renderização em lote (Feed + Carrossel + Story + Reel 9:16 + SVG), exportação para
Baserow/Postiz/Meta Graph API ou despacho opcional para worker remoto ComfyUI.

Uso:
  python social-factory/scripts/multi_client_hub.py list-clients
  python social-factory/scripts/multi_client_hub.py render-week --client dn_planos --semana 1 --inicio 2026-11-23 --com-reels
  python social-factory/scripts/multi_client_hub.py render-week --client porto_ii --semana 3 --inicio 2026-11-30 --com-reels
  python social-factory/scripts/multi_client_hub.py status --client dn_planos --semana 1
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

WORKSPACE_ROOT = Path(r"D:\PROJETOS")
HUB_ROOT = WORKSPACE_ROOT / "social-factory"
CLIENTS_DIR = HUB_ROOT / "configs" / "clients"
PYTHON_EXE = Path(r"D:\Python\python.exe")

ALIAS_MAP: dict[str, str] = {
    "portoii": "porto_ii",
    "portoii_oficial": "porto_ii",
    "porto_ii": "porto_ii",
    "dnplanos": "dn_planos",
    "dnplanos_oficial": "dn_planos",
    "dn_planos": "dn_planos",
}


def resolve_project_root(data: dict[str, Any]) -> str | None:
    return (
        data.get("visual_and_media", {}).get("assets", {}).get("project_root")
        or data.get("assets", {}).get("project_root")
    )


def resolve_sqlite_db(data: dict[str, Any]) -> str | None:
    return (
        data.get("distribution", {}).get("sqlite_db")
        or data.get("publishing", {}).get("sqlite_db")
    )


def load_client_config(client_id: str) -> dict[str, Any]:
    canonical = ALIAS_MAP.get(client_id, client_id)
    cfg_path = CLIENTS_DIR / f"{canonical}.json"
    if not cfg_path.exists():
        raise FileNotFoundError(f"Configuração do cliente '{client_id}' (resolvido: '{canonical}') não encontrada em {CLIENTS_DIR}")
    return json.loads(cfg_path.read_text(encoding="utf-8"))


def cmd_list_clients() -> None:
    CLIENTS_DIR.mkdir(parents=True, exist_ok=True)
    clients = []
    for f in sorted(CLIENTS_DIR.glob("*.json")):
        if f.name.startswith("_"):
            continue
        data = json.loads(f.read_text(encoding="utf-8"))
        identity = data.get("identity", {})
        visual = data.get("visual_and_media", {})
        clients.append(
            {
                "client_id": data.get("client_id"),
                "brand_name": identity.get("brand_name") or data.get("brand_name"),
                "active": identity.get("active", data.get("active", True)),
                "mode": visual.get("mode") or data.get("mode"),
                "project_root": resolve_project_root(data),
                "sqlite_db": resolve_sqlite_db(data),
            }
        )
    print(json.dumps({"clients": clients}, indent=2, ensure_ascii=False))


def get_cli_script(cfg: dict[str, Any]) -> tuple[Path, Path]:
    proj_root_str = resolve_project_root(cfg)
    if not proj_root_str:
        raise ValueError(f"project_root não definido no schema de {cfg.get('client_id')}")
    proj_root = Path(proj_root_str)
    cid = str(cfg.get("client_id", "")).lower()
    cli_script = proj_root / ("dn_social.py" if "dn" in cid else "porto_social.py")
    return proj_root, cli_script


def cmd_render_week(args: argparse.Namespace) -> None:
    cfg = load_client_config(args.client)
    proj_root, cli_script = get_cli_script(cfg)

    cmd = [
        str(PYTHON_EXE),
        str(cli_script),
        "gerar-semana",
        "--semana",
        str(args.semana),
        "--inicio",
        args.inicio,
        "--modo",
        args.modo,
        "--forcar-render",
    ]
    if args.com_reels:
        cmd.append("--com-reels")

    subprocess.run(cmd, cwd=str(proj_root), check=True)


def cmd_status(args: argparse.Namespace) -> None:
    cfg = load_client_config(args.client)
    proj_root, cli_script = get_cli_script(cfg)

    cmd = [str(PYTHON_EXE), str(cli_script), "status", "--semana", str(args.semana)]
    subprocess.run(cmd, cwd=str(proj_root), check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Multi-Client Open-Source Growth & Social Media Hub")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list-clients", help="Lista todos os clientes configurados em configs/clients/")

    p_render = sub.add_parser("render-week", help="Renderiza uma semana completa (0 tokens) para um client_id")
    p_render.add_argument("--client", required=True, help="client_id (ex: porto_ii, dn_planos)")
    p_render.add_argument("--semana", type=int, required=True, help="Número da semana")
    p_render.add_argument("--inicio", required=True, help="Data de início YYYY-MM-DD")
    p_render.add_argument("--modo", default="deterministico", choices=["deterministico", "ollama", "groq"])
    p_render.add_argument("--com-reels", action="store_true", help="Incluir geração de Reels 9:16 MP4 via FFmpeg")

    p_status = sub.add_parser("status", help="Consulta status da fila SQLite do cliente")
    p_status.add_argument("--client", required=True, help="client_id (ex: porto_ii, dn_planos)")
    p_status.add_argument("--semana", type=int, required=True, help="Número da semana")

    args = parser.parse_args()
    if args.command == "list-clients":
        cmd_list_clients()
    elif args.command == "render-week":
        cmd_render_week(args)
    elif args.command == "status":
        cmd_status(args)


if __name__ == "__main__":
    main()
