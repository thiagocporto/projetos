"""CLI Unificado e Daemon de Automação de Conteúdo e Agendamento — Porto Inteligência Institucional.

Exemplos de uso:
  1. Planejar e renderizar uma semana inteira (0 tokens, Feed + Carrosséis + Stories):
     python porto_social.py gerar-semana --semana 3 --inicio 2026-11-30

  2. Ver status de toda a fila SQLite:
     python porto_social.py status --semana 3

  3. Agendar todos os Feeds/Carrosséis da semana nativamente no Facebook via Graph API:
     python porto_social.py agendar-fb-lote --semana 3

  4. Exportar lote JSON para o agendador Playwright (Meta Business Suite) e/ou CSV:
     python porto_social.py exportar --semana 3

  5. Rodar verificação de postagens vencidas + auto-responder comentários no Instagram:
     python porto_social.py run-once

  6. Iniciar daemon 24/7 (publica no horário programado + responde comentários a cada 10 min):
     python porto_social.py daemon
"""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from core.copy_engine import generate_week_deterministic, generate_week_llm_compact
from core.database import (
    DB_PATH,
    get_due_items,
    init_db,
    list_queue,
    update_item_media,
    update_item_publish_status,
    upsert_queue_item,
)
from core.publisher import (
    load_env,
    publish_instagram_graph,
    schedule_or_publish_facebook,
)
from core.renderer import render_batch
from meta_auto import responder_comentarios_ig

BASE_DIR = Path(__file__).resolve().parent


def cmd_gerar_semana(args: argparse.Namespace) -> None:
    semana = args.semana
    out_dir = BASE_DIR / f"Semana_{semana:02d}"
    print(f"[1/3] Gerando pauta e UX Copy da Semana {semana:02d} (início: {args.inicio}) | Modo: {args.modo}...")

    if args.modo == "deterministico":
        items = generate_week_deterministic(
            semana=semana,
            start_date_str=args.inicio,
            include_carousel=not args.sem_carrossel,
            include_reels=args.com_reels,
        )
    else:
        items = generate_week_llm_compact(
            semana=semana,
            start_date_str=args.inicio,
            provider=args.modo,
            model=args.modelo_llm,
        )

    for it in items:
        upsert_queue_item(it)

    pending = [x for x in list_queue(semana=semana) if x["status"] == "pending" or args.forcar_render]
    print(f"[2/3] Renderizando {len(pending)} peças visuais em {out_dir} via Playwright Headless...")
    rendered_map = render_batch(pending, out_dir)
    for item_id, paths in rendered_map.items():
        update_item_media(item_id, paths, status="rendered")

    print(f"[3/3] Exportando arquivos auxiliares (lote_agendamento.json e LEGENDAS_SEMANA_{semana:02d}.md)...")
    _export_week_files(semana, out_dir)
    print(f"\nConcluído! {len(rendered_map)} itens prontos e salvos na fila SQLite ({DB_PATH.name}).")


def _export_week_files(semana: int, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = list_queue(semana=semana)

    # 1. JSON compatível com agendar_suite_playwright.py
    suite_items = []
    md_lines = [f"# Calendário & Legendas — Semana {semana:02d} (Porto Inteligência Institucional)\n"]
    for r in rows:
        dt = datetime.strptime(r["scheduled_at"], "%Y-%m-%d %H:%M")
        if r["media_paths"]:
            suite_items.append(
                {
                    "id": r["id"],
                    "formato": r["formato"],
                    "vertical": r["vertical"],
                    "imagem": r["media_paths"][0],
                    "todas_imagens": r["media_paths"],
                    "data": dt.strftime("%d/%m/%Y"),
                    "hora": dt.strftime("%H:%M"),
                    "legenda": r["caption"],
                }
            )
        if r["formato"] in ("feed", "carousel"):
            arquivos = ", ".join(f"`{Path(p).name}`" for p in r["media_paths"])
            md_lines.append(
                f"## [{r['scheduled_at']}] {r['tag']} ({r['formato'].upper()})\n"
                f"**Arquivos:** {arquivos}\n\n"
                f"{r['caption']}\n\n---\n"
            )

    (out_dir / "lote_agendamento.json").write_text(
        json.dumps(suite_items, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out_dir / f"LEGENDAS_SEMANA_{semana:02d}.md").write_text("\n".join(md_lines), encoding="utf-8")


def cmd_status(args: argparse.Namespace) -> None:
    rows = list_queue(semana=args.semana)
    if not rows:
        print("Nenhum item encontrado na fila SQLite.")
        return
    print(f"{'ID':<4} | {'SEM':<3} | {'AGENDADO PARA':<16} | {'VERT':<8} | {'FORMATO':<9} | {'STATUS':<13} | {'ARQUIVOS'}")
    print("-" * 95)
    for r in rows:
        files_str = ", ".join(Path(p).name for p in r["media_paths"])
        print(
            f"{r['id']:<4} | {r['semana']:<3} | {r['scheduled_at']:<16} | "
            f"{r['vertical']:<8} | {r['formato']:<9} | {r['status']:<13} | {files_str}"
        )


def cmd_agendar_fb_lote(args: argparse.Namespace) -> None:
    cfg = load_env()
    if not cfg["token"] or not cfg["page_id"]:
        raise SystemExit("META_ACCESS_TOKEN ou META_PAGE_ID ausentes no arquivo .env")

    rows = [
        r for r in list_queue(semana=args.semana)
        if r["formato"] in ("feed", "carousel") and r["status"] == "rendered"
    ]
    if not rows:
        print("Nenhum Feed/Carrossel pendente de agendamento para esta semana.")
        return

    for r in rows:
        try:
            fb_id = schedule_or_publish_facebook(
                page_id=cfg["page_id"],
                token=cfg["token"],
                media_paths=r["media_paths"],
                caption=r["caption"],
                scheduled_at=r["scheduled_at"],
            )
            update_item_publish_status(r["id"], status="scheduled_fb", fb_post_id=fb_id)
            print(f"[FB AGENDADO] ID={r['id']} ({r['scheduled_at']}) -> fb_post_id={fb_id}")
        except Exception as exc:
            update_item_publish_status(r["id"], status="failed", error=str(exc))
            print(f"[ERRO FB] ID={r['id']} -> {exc}")


def _ensure_future_week_on_autopilot() -> None:
    """
    Auto-Piloto 24/7: se restarem menos de 3 itens futuros na fila SQLite,
    gera e renderiza automaticamente a próxima semana (0 tokens) e agenda no Facebook!
    """
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    all_rows = list_queue()
    future_rows = [r for r in all_rows if r["scheduled_at"] > now_str and r["status"] in ("rendered", "scheduled_fb")]
    if len(future_rows) >= 3:
        return

    max_sem = max((r["semana"] for r in all_rows), default=0)
    next_sem = max_sem + 1
    # Descobre a próxima segunda-feira após a última data agendada
    if all_rows:
        last_dt = max(datetime.strptime(r["scheduled_at"], "%Y-%m-%d %H:%M") for r in all_rows)
        days_until_monday = (7 - last_dt.weekday()) % 7 or 7
        next_monday = (last_dt.replace(hour=0, minute=0) + __import__("datetime").timedelta(days=days_until_monday)).strftime("%Y-%m-%d")
    else:
        next_monday = datetime.now().strftime("%Y-%m-%d")

    print(f"[AUTO-PILOTO] Fila futura baixa ({len(future_rows)} itens). Gerando automaticamente Semana {next_sem:02d} (início {next_monday})...")
    items = generate_week_deterministic(semana=next_sem, start_date_str=next_monday)
    for it in items:
        upsert_queue_item(it)
    out_dir = BASE_DIR / f"Semana_{next_sem:02d}"
    pending = [x for x in list_queue(semana=next_sem) if x["status"] == "pending"]
    rendered_map = render_batch(pending, out_dir)
    for item_id, paths in rendered_map.items():
        update_item_media(item_id, paths, status="rendered")
    _export_week_files(next_sem, out_dir)


def run_cycle(responder_ig: bool = True) -> None:
    try:
        _ensure_future_week_on_autopilot()
    except Exception as exc:
        print(f"[AVISO AUTO-PILOTO] {exc}")
    cfg = load_env()
    due = get_due_items()
    if due:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Processando {len(due)} publicações no horário...")
    for item in due:
        item_id = item["id"]
        try:
            fb_id = item.get("fb_post_id", "")
            ig_id = item.get("ig_media_id", "")

            # 1. Publica no Facebook se ainda não foi agendado nativamente (ex: Stories ou item atrasado)
            if not fb_id and item["plataforma"] in ("fb", "both") and item["formato"] in ("feed", "carousel"):
                fb_id = schedule_or_publish_facebook(
                    page_id=cfg["page_id"],
                    token=cfg["token"],
                    media_paths=item["media_paths"],
                    caption=item["caption"],
                    scheduled_at=item["scheduled_at"],
                )

            # 2. Publica no Instagram via Graph API
            if not ig_id and item["plataforma"] in ("ig", "both") and cfg["ig_id"]:
                ig_id = publish_instagram_graph(
                    ig_user_id=cfg["ig_id"],
                    token=cfg["token"],
                    media_paths=item["media_paths"],
                    caption=item["caption"],
                    formato=item["formato"],
                    base_media_url=cfg["base_media_url"],
                )

            update_item_publish_status(item_id, status="published", fb_post_id=fb_id, ig_media_id=ig_id)
            print(f"[PUBLICADO] ID={item_id} ({item['formato']}) -> FB:{fb_id} | IG:{ig_id}")
        except Exception as exc:
            update_item_publish_status(item_id, status="failed", error=str(exc))
            print(f"[FALHA] ID={item_id}: {exc}")

    if responder_ig and cfg["token"] and cfg["ig_id"]:
        try:
            responder_comentarios_ig(cfg["ig_id"], cfg["page_id"], cfg["token"], cfg["whatsapp"])
        except Exception as exc:
            print(f"[AVISO] Varredura de comentários IG falhou: {exc}")


def cmd_publicar_dia(args: argparse.Namespace) -> None:
    cfg = load_env()
    if not cfg["token"]:
        raise SystemExit("META_ACCESS_TOKEN ausente no arquivo .env")

    rows = [
        r for r in list_queue()
        if r["scheduled_at"].startswith(args.data) and r["status"] in ("rendered", "scheduled_fb", "failed")
    ]
    if not rows:
        print(f"Nenhum item pendente para a data {args.data}.")
        return

    print(f"Processando {len(rows)} publicações de {args.data}...")
    for item in rows:
        item_id = item["id"]
        fb_id = item.get("fb_post_id", "")
        ig_id = item.get("ig_media_id", "")
        errors = []

        # 1. Facebook (Feed / Carrossel)
        if not fb_id and item["plataforma"] in ("fb", "both") and item["formato"] in ("feed", "carousel"):
            try:
                fb_id = schedule_or_publish_facebook(
                    page_id=cfg["page_id"],
                    token=cfg["token"],
                    media_paths=item["media_paths"],
                    caption=item["caption"],
                    scheduled_at=item["scheduled_at"],
                )
                print(f"  [FB OK] ID={item_id} ({item['scheduled_at']} - {item['formato']}) -> {fb_id}")
            except Exception as exc:
                errors.append(f"FB: {exc}")
                print(f"  [FB ERRO] ID={item_id}: {exc}")

        # 2. Instagram (Publicação imediata ou quando forçado com --publicar-ig-agora)
        dt = datetime.strptime(item["scheduled_at"], "%Y-%m-%d %H:%M")
        is_due = dt <= datetime.now() or args.publicar_ig_agora
        if not ig_id and is_due and item["plataforma"] in ("ig", "both") and cfg["ig_id"]:
            try:
                ig_id = publish_instagram_graph(
                    ig_user_id=cfg["ig_id"],
                    token=cfg["token"],
                    media_paths=item["media_paths"],
                    caption=item["caption"],
                    formato=item["formato"],
                    base_media_url=cfg["base_media_url"],
                )
                print(f"  [IG OK] ID={item_id} ({item['scheduled_at']} - {item['formato']}) -> {ig_id}")
            except Exception as exc:
                errors.append(f"IG: {exc}")
                print(f"  [IG ERRO] ID={item_id}: {exc}")

        if errors:
            update_item_publish_status(item_id, status="failed", fb_post_id=fb_id, ig_media_id=ig_id, error="; ".join(errors))
        else:
            new_status = "published" if (ig_id or item["formato"] == "story") else "scheduled_fb"
            if fb_id and ig_id:
                new_status = "published"
            update_item_publish_status(item_id, status=new_status, fb_post_id=fb_id, ig_media_id=ig_id)


def cmd_instalar_agendador_windows(args: argparse.Namespace) -> None:
    """Registra uma tarefa nativa no Windows Task Scheduler para rodar a cada 15 minutos em background."""
    python_exe = sys.executable
    script_path = Path(__file__).resolve()
    task_name = "PortoII_Social_AutoPublisher"
    cmd = [
        "schtasks", "/Create", "/F",
        "/SC", "MINUTE", "/MO", str(args.intervalo),
        "/TN", task_name,
        "/TR", f'"{python_exe}" "{script_path}" run-once',
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode == 0:
        print(f"Tarefa '{task_name}' instalada no Windows Task Scheduler (a cada {args.intervalo} min).")
    else:
        print(f"Não foi possível registrar automaticamente ({res.stderr.strip()}).")
        print(f"Comando manual: {' '.join(cmd)}")


def main() -> None:
    init_db()
    parser = argparse.ArgumentParser(description="Orquestrador Open-Source PortoII (Criação + Agendamento FB/IG)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_gen = sub.add_parser("gerar-semana", help="Cria pauta, copy, imagens/carrosséis e popula a fila SQLite")
    p_gen.add_argument("--semana", type=int, required=True, help="Número da semana (ex: 3)")
    p_gen.add_argument("--inicio", required=True, help="Data da segunda-feira YYYY-MM-DD (ex: 2026-11-30)")
    p_gen.add_argument(
        "--modo",
        choices=["deterministico", "ollama", "gemini"],
        default="deterministico",
        help="deterministico = 0 tokens (padrão); ollama = IA local 0 custo; gemini = 1 chamada compacta",
    )
    p_gen.add_argument("--modelo-llm", default="qwen2.5:7b", help="Modelo caso use --modo ollama")
    p_gen.add_argument("--sem-carrossel", action="store_true", help="Gera apenas imagem única em vez de carrossel")
    p_gen.add_argument("--com-reels", action="store_true", help="Renderiza também Reels MP4 de 8s")
    p_gen.add_argument("--forcar-render", action="store_true", help="Re-renderiza imagens mesmo se já existirem")

    p_st = sub.add_parser("status", help="Exibe a fila de agendamento no banco SQLite")
    p_st.add_argument("--semana", type=int, default=None)

    p_fb = sub.add_parser("agendar-fb-lote", help="Agenda todos os Feeds/Carrosséis da semana nativamente no Facebook")
    p_fb.add_argument("--semana", type=int, required=True)

    p_exp = sub.add_parser("exportar", help="Exporta lote JSON (Playwright Suite) e Markdown de legendas")
    p_exp.add_argument("--semana", type=int, required=True)

    p_dia = sub.add_parser("publicar-dia", help="Executa/agenda todos os envios de uma data YYYY-MM-DD")
    p_dia.add_argument("--data", default=datetime.now().strftime("%Y-%m-%d"), help="Data YYYY-MM-DD (padrão: hoje)")
    p_dia.add_argument("--publicar-ig-agora", action="store_true", help="Publica no Instagram imediatamente mesmo os itens de mais tarde hoje")

    sub.add_parser("run-once", help="Dispara publicações agendadas vencidas + responde comentários no Instagram")

    p_dm = sub.add_parser("daemon", help="Roda em loop contínuo publicando nos horários agendados")
    p_dm.add_argument("--intervalo", type=int, default=300, help="Segundos entre verificações (padrão: 300s / 5min)")

    p_win = sub.add_parser("instalar-task-windows", help="Instala execução automática no Agendador de Tarefas do Windows")
    p_win.add_argument("--intervalo", type=int, default=15, help="Intervalo em minutos (padrão: 15)")

    args = parser.parse_args()
    if args.cmd == "gerar-semana":
        cmd_gerar_semana(args)
    elif args.cmd == "status":
        cmd_status(args)
    elif args.cmd == "agendar-fb-lote":
        cmd_agendar_fb_lote(args)
    elif args.cmd == "exportar":
        _export_week_files(args.semana, BASE_DIR / f"Semana_{args.semana:02d}")
        print(f"Arquivos exportados em Semana_{args.semana:02d}/")
    elif args.cmd == "publicar-dia":
        cmd_publicar_dia(args)
    elif args.cmd == "run-once":
        run_cycle(responder_ig=True)
    elif args.cmd == "daemon":
        print(f"Daemon PortoII iniciado (verificando fila a cada {args.intervalo}s). Pressione Ctrl+C para parar.")
        while True:
            run_cycle(responder_ig=True)
            time.sleep(args.intervalo)
    elif args.cmd == "instalar-task-windows":
        cmd_instalar_agendador_windows(args)


if __name__ == "__main__":
    main()
