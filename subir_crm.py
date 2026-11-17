"""Automação #2, Parte B — sobe pendencias.xlsx, reprovados.xlsx e bko.xlsx no CRM interno.

Uso:
  .venv/bin/python subir_crm.py --login        # 1a vez: abre o CRM para você logar, Enter para salvar a sessão
  .venv/bin/python subir_crm.py --verificar    # percorre os menus e confere os botões, SEM importar
  .venv/bin/python subir_crm.py                # importa (1a execução: só pendências, depois para)
  .venv/bin/python subir_crm.py --validado     # marca que você conferiu a Listagem; libera os três
  .venv/bin/python subir_crm.py --aba-lead "~/Downloads/Analitico Leads - ....xlsx"
                                               # fluxo completo: gera os três arquivos e sobe no CRM
"""
import argparse
import sys
from datetime import date, datetime
from pathlib import Path

import openpyxl
from playwright.sync_api import sync_playwright

URL_CRM = "https://crmaliest.up.railway.app/kanban"
URL_EVIDENCIAS = "https://crmaliest.up.railway.app/evidencias"
PERFIL = Path.home() / ".aliest-automacao/crm-profile"  # separado do perfil da coleta CAC (evita lock)
DOWNLOADS = Path.home() / "Downloads"
LOGS = Path(__file__).parent / "logs"
VALIDADO = PERFIL.parent / "crm_validado"  # existe = Bruno já conferiu a 1a importação

# arquivo -> (item do submenu CADASTRO, data-tab do item, id do campo de arquivo, id do botão), na ordem de envio
# (os textos aparecem em MAIÚSCULAS só por CSS; os ids são estáveis)
DESTINOS = {
    "pendencias.xlsx": ("CADASTRAR PENDÊNCIAS", "pendencias", "evPendingFile", "evImportPendingBtn"),
    "reprovados.xlsx": ("CADASTRAR REPROVADOS", "reprovados", "evReprovadosFile", "evImportReprovadosBtn"),
    "bko.xlsx": ("CADASTRAR BKO", "bko", "evBkoFile", "evImportBkoBtn"),
}


def pre_checagem(arquivos):
    """Todos existem em Downloads e foram gerados hoje; devolve {arquivo: nº de linhas sem cabeçalho}."""
    linhas, problemas = {}, []
    for nome in arquivos:
        p = DOWNLOADS / nome
        if not p.exists():
            problemas.append(f"{nome}: não existe em Downloads")
            continue
        gerado = datetime.fromtimestamp(p.stat().st_mtime)
        if gerado.date() != date.today():
            problemas.append(f"{nome}: gerado em {gerado:%d/%m %H:%M}, não hoje — rode gerar_recortes.py antes")
            continue
        linhas[nome] = openpyxl.load_workbook(p, read_only=True).active.max_row - 1
    if problemas:
        raise SystemExit("Nada foi enviado:\n  " + "\n  ".join(problemas))
    return linhas


def ir(page, url):
    """goto com 1 nova tentativa: o CRM às vezes derruba a conexão (ERR_CONNECTION_RESET)."""
    try:
        page.goto(url, wait_until="domcontentloaded")
    except Exception:
        page.wait_for_timeout(5000)
        page.goto(url, wait_until="domcontentloaded")


def abrir_tela(page, aba):
    """Evidências (/evidencias) -> menu CADASTRO -> item do submenu. Se cair no login, entra com o Keychain."""
    ir(page, URL_EVIDENCIAS)
    gatilho = page.locator("#evCadastroMenuTrigger")
    login = page.get_by_text("Bem-vindo de volta")
    try:
        gatilho.or_(login).first.wait_for(timeout=30000)
    except Exception:
        raise RuntimeError("menu CADASTRO não encontrado em Evidências")
    if login.count():
        from coletar_cac import credencial
        conta, senha = credencial("aliest-crm")
        page.get_by_placeholder("seu.email@aliest.com.br").fill(conta)
        page.get_by_placeholder("Digite sua senha").fill(senha)
        page.get_by_role("button", name="Entrar").click()
        # uma tentativa só: repetir senha errada pode bloquear a conta
        try:
            login.wait_for(state="detached", timeout=20000)
        except Exception:
            raise RuntimeError("login no CRM recusado — confira a senha no Keychain (aliest-crm)")
        ir(page, URL_EVIDENCIAS)
        gatilho.wait_for(timeout=30000)
    gatilho.click()
    page.locator(f"#evCadastroMenu [data-tab='{aba}']").click()


def importar(page, nome, aba, campo, botao):
    abrir_tela(page, aba)
    page.locator(f"#{campo}").set_input_files(str(DOWNLOADS / nome))
    # captura a requisição de envio disparada pelo clique (POST/PUT para o próprio CRM)
    try:
        with page.expect_response(lambda r: r.request.method in ("POST", "PUT")
                                  and "crmaliest" in r.url, timeout=120000) as resp_info:
            page.locator(f"#{botao}").click()
        resp = resp_info.value
    except Exception:
        raise RuntimeError("sem resposta do CRM em 2 min — NÃO reimporte; confira na Listagem")
    # o CRM mostra o resultado num modal próprio
    modal = page.locator("#evImportResultModal")
    try:
        modal.wait_for(state="visible", timeout=30000)
        titulo = page.locator("#evImportResultTitle").inner_text().strip()
        corpo = " ".join(page.locator("#evImportResultBody").inner_text().split())[:300]
        page.locator("#evImportResultCloseBtn").click()
    except Exception:
        titulo, corpo = "", "(modal de resultado não apareceu)"
    if resp.status >= 400:
        raise RuntimeError(f"CRM respondeu {resp.status}: {titulo} {corpo or resp.text()[:200]}")
    return f"HTTP {resp.status} — {titulo}: {corpo}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", action="store_true")
    ap.add_argument("--abrir", action="store_true",
                    help="abre Evidências no navegador do script e espera Enter (para conferir a Listagem)")
    ap.add_argument("--verificar", action="store_true", help="só confere os menus e botões, não importa")
    ap.add_argument("--validado", action="store_true", help="registra que a 1a importação foi conferida")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--aba-lead", type=Path, help="gera os recortes a partir deste arquivo antes de subir")
    args = ap.parse_args()

    if args.aba_lead:
        import gerar_recortes
        print("=== Etapa 1: gerar recortes ===")
        if gerar_recortes.main(args.aba_lead.expanduser()):
            raise SystemExit("\nAlgum recorte deu 0 linhas — nada foi enviado ao CRM. Confira a Aba Lead.")
        print("\n=== Etapa 2: subir no CRM ===")

    if args.validado:
        VALIDADO.parent.mkdir(parents=True, exist_ok=True)
        VALIDADO.write_text(f"validado em {datetime.now():%d/%m/%Y %H:%M}\n")
        print("Importação validada: as próximas execuções sobem os três arquivos.")
        return

    arquivos = list(DESTINOS)
    if args.abrir:
        args.login = True  # mesmo fluxo: janela visível, espera Enter
    if not args.login and not args.verificar and not VALIDADO.exists():
        arquivos = ["pendencias.xlsx"]  # regra B.5.1: primeira vez só pendências
    LOGS.mkdir(exist_ok=True)
    # registro do dia: arquivo já enviado (ou em dúvida) não sobe de novo — regra B.5.3, evita duplicar
    registro = LOGS / f"crm_enviados_{date.today()}.txt"
    ja = dict(l.split("\t", 1) for l in registro.read_text().splitlines()) if registro.exists() else {}
    if not args.login and not args.verificar:
        for nome in [a for a in arquivos if a in ja]:
            print(f"{nome}: já tratado hoje ({ja[nome]}) — pulando")
        arquivos = [a for a in arquivos if a not in ja]
        if not arquivos:
            print("Nada a enviar hoje.")
            return
    LOGS.mkdir(exist_ok=True)
    linhas = {} if args.login or args.verificar else pre_checagem(arquivos)

    PERFIL.mkdir(parents=True, exist_ok=True)
    resultados = {}
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(PERFIL), channel="chrome", headless=args.headless and not args.login,
            locale="pt-BR", viewport={"width": 1440, "height": 900},
            ignore_default_args=["--enable-automation"],
            slow_mo=0 if args.headless else 700)  # com janela visível, devagar para dar para acompanhar
        page = ctx.new_page()
        page.set_default_timeout(30000)
        if args.login:
            page.goto(URL_EVIDENCIAS if args.abrir else URL_CRM)
            input("Confira no navegador aberto e pressione Enter aqui para fechar..." if args.abrir
                  else "Faça login no CRM na janela aberta e pressione Enter aqui...")
            ctx.close()
            return
        for nome in arquivos:
            _, aba, campo, botao = DESTINOS[nome]
            try:
                if args.verificar:
                    abrir_tela(page, aba)
                    page.locator(f"#{campo}").wait_for(state="attached", timeout=10000)
                    page.locator(f"#{botao}").wait_for(state="visible", timeout=10000)
                    resultados[nome] = "tela, campo e botão encontrados (nada importado)"
                else:
                    resultados[nome] = importar(page, nome, aba, campo, botao)
                    with registro.open("a") as f:
                        f.write(f"{nome}\tOK {datetime.now():%H:%M}\n")
            except Exception as e:
                resultados[nome] = f"FALHOU — {str(e).splitlines()[0][:200]}"
                if not args.verificar and "NÃO reimporte" in str(e):
                    with registro.open("a") as f:
                        f.write(f"{nome}\tDÚVIDA {datetime.now():%H:%M} — conferir na Listagem\n")
                base = LOGS / f"crm_{date.today()}_{nome.removesuffix('.xlsx')}"
                try:
                    page.screenshot(path=f"{base}.png", full_page=True)
                    Path(f"{base}.html").write_text(page.content())
                except Exception:
                    pass
                break  # regra B.5.2: para no primeiro erro
        if not args.headless:
            input("\nTerminado. Confira no navegador e pressione Enter aqui para fechar...")
        ctx.close()

    print(f"\n=== CRM — {'verificação' if args.verificar else 'importação'} {datetime.now():%d/%m/%Y %H:%M} ===")
    for nome in arquivos:
        item = DESTINOS[nome][0]
        qtd = f"{linhas[nome]} linhas" if nome in linhas else ""
        print(f"{nome:16} -> {item:22} {qtd:>12}  {resultados.get(nome, 'não executado (parou antes)')}")
    falhou = any(v.startswith("FALHOU") for v in resultados.values())
    if not args.verificar and not falhou and not VALIDADO.exists():
        print("\nPrimeira importação: confira na aba Listagem do CRM se as pendências entraram certo.\n"
              "Se estiver ok, rode:  .venv/bin/python subir_crm.py --validado  e depois rode de novo para os outros dois.")
    sys.exit(1 if falhou else 0)


if __name__ == "__main__":
    main()
