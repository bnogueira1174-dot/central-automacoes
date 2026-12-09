"""Automação #1 — preenche as células amarelas do dia anterior na aba "Diário".

Uso:
  .venv/bin/python coletar_cac.py --login          # 1a vez: abre os portais para você logar
  .venv/bin/python coletar_cac.py                  # coleta ontem e grava
  .venv/bin/python coletar_cac.py --dry-run        # coleta e só mostra, não grava
  .venv/bin/python coletar_cac.py --data 2026-10-08 --force
"""
import argparse
import calendar
import fcntl
import json
import re
import shutil
import socket
import subprocess
import sys
import time
import traceback
from datetime import date, datetime, timedelta
from copy import copy
from pathlib import Path

import openpyxl
from openpyxl.formula.translate import Translator
from playwright.sync_api import sync_playwright

PASTA_PLANILHA = Path.home() / "Desktop/Aliest"
# Chromium do Playwright, não o Google Chrome: o Chrome 159 sem janela se fecha sozinho após ~30 s.
# Perfil próprio porque o chrome-profile antigo já foi aberto por um Chrome mais novo.
PERFIL = Path.home() / ".aliest-automacao/chromium-profile"
LOGS = Path(__file__).parent / "logs"
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]

URL_ROOSTER = "https://portal.roostertech.com.br/portal-cliente"
URL_HSG = "https://app.reportei.com/dashboard/UwoBbuu8aIU15ipJkveLEe5efhBaoJms"
URL_EDRI = "https://www.creditonamira.online/admin/reports"
URL_RCS = "https://360.otima.digital/sms/dashboard.php"


def numero_br(texto):
    """'R$ 1.234,56' -> 1234.56 ; '1,234.56' -> 1234.56 ; '3.170' -> 3170."""
    s = re.sub(r"[^\d,.\-]", "", str(texto))
    if not re.search(r"\d", s):
        raise ValueError(f"sem número em {texto!r}")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):  # '3.170' é milhar em BR
        s = s.replace(".", "")
    return float(s)


# ---------- portais (mapeados em 09/10/2026) ----------

MES3 = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def credencial(servico):
    """(conta, senha) do Keychain do macOS. Cadastro: security add-generic-password -U -s <servico> -a <conta> -w"""
    r = subprocess.run(["security", "find-generic-password", "-s", servico, "-g"],
                       capture_output=True, text=True)
    conta = re.search(r'"acct"<blob>="(.*)"', r.stdout)
    senha = re.search(r'^password: "(.*)"$', r.stderr, re.M)
    if r.returncode or not conta or not senha:
        raise RuntimeError(f"credencial '{servico}' não encontrada no Keychain")
    return conta.group(1), senha.group(1)


def ontem():
    return date.today() - timedelta(days=1)


def coletar_rooster(page, alvo):
    """Tabela 'Métricas por Dia': uma linha por Data x Operação (Aliest / Aliest USD), valores já em R$."""
    if alvo == ontem():
        preset = "Ontem"
    elif (alvo.year, alvo.month) == (date.today().year, date.today().month):
        preset = "Este Mês"
    elif (alvo.replace(day=1) + timedelta(days=32)).replace(day=1) == date.today().replace(day=1):
        preset = "Mês Anterior"
    else:
        raise RuntimeError("data alvo fora do mês atual/anterior")
    page.goto(URL_ROOSTER, wait_until="domcontentloaded")
    aplicar = page.get_by_role("button", name="Aplicar Filtros")
    try:
        aplicar.wait_for(timeout=30000)
    except Exception:
        raise RuntimeError("portal não abriu (sessão expirada?) — rode --login")
    page.get_by_role("button", name=preset, exact=True).click()
    aplicar.click()
    dia = alvo.strftime("%d/%m/%Y")
    page.wait_for_function("d => [...document.querySelectorAll('table tbody tr td:first-child')]"
                           ".some(td => td.innerText.trim() === d)", arg=dia, timeout=30000)
    linhas = page.evaluate("""() => [...document.querySelectorAll('table')].flatMap(t => {
        const hs = [...t.querySelectorAll('thead th')].map(h => h.innerText.trim().split('\\n')[0]);
        return [...t.querySelectorAll('tbody tr')].map(tr =>
            Object.fromEntries([...tr.children].map((td, i) => [hs[i] ?? i, td.innerText.trim()])));
    })""")
    def linha(op):
        achadas = [l for l in linhas if l.get("Data") == dia and l.get("Operação") == op]
        if len(achadas) != 1:
            raise RuntimeError(f"linha {dia} '{op}' encontrada {len(achadas)}x")
        return achadas[0]
    br, usd = linha("Aliest"), linha("Aliest USD")
    return {
        "D": numero_br(br["Gasto + Imposto"]),
        "I": numero_br(usd["Gasto + Imposto"]),
        "L": (numero_br(br["Custo Rooster"]), numero_br(usd["Custo Rooster"])),
    }


def coletar_hsg(page, alvo):
    """Reportei: seletor de período no topo -> 'Ontem' (ou dia no calendário) -> 'Aplicar período' -> card."""
    page.goto(URL_HSG, wait_until="domcontentloaded")
    page.get_by_text(re.compile("COMPARAÇÃO", re.I)).first.click()
    # sempre pelo calendário: o Reportei salva o período, e clicar no preset "Ontem" já salvo não recarrega.
    # Pikaday reage a mousedown (clique real); data-pika-month é 0-based; mês anterior = seta .pika-prev
    dia = page.locator(f"button.pika-day[data-pika-year='{alvo.year}']"
                       f"[data-pika-month='{alvo.month - 1}'][data-pika-day='{alvo.day}']").first
    for _ in range(4):
        if dia.count():
            break
        # mês exibido = 1º dia do mês corrente do calendário; vai para trás ou para frente conforme o alvo
        vis = page.evaluate("(() => { const b = document.querySelector('button.pika-day:not(.is-outside-current-month)');"
                            " return b ? [+b.dataset.pikaYear, +b.dataset.pikaMonth] : null })()")
        depois = vis is not None and (alvo.year, alvo.month - 1) > tuple(vis)
        page.locator(".pika-next" if depois else ".pika-prev").first.click()
    dia.click()
    dia.click()
    # botão fica fora da tela em janelas baixas; clique via DOM
    page.evaluate("[...document.querySelectorAll('button')].find(b => b.innerText.trim() === 'Aplicar período').click()")
    rotulo = f"{alvo.day:02d} {MES3[alvo.month - 1]} - {alvo.day:02d} {MES3[alvo.month - 1]}"
    page.get_by_text(rotulo).first.wait_for(timeout=20000)
    page.wait_for_function("() => !document.body.innerText.includes('Carregando métricas')"
                           " && [...document.querySelectorAll('.widget-content')]"
                           ".some(w => /^Valor investido\\n/.test(w.innerText))", timeout=60000)
    texto = page.evaluate("[...document.querySelectorAll('.widget-content')]"
                          ".find(w => /^Valor investido\\n/.test(w.innerText)).innerText")
    return {"D": numero_br(texto.split("\n")[1])}


def login_edri(page):
    """Login em 2 passos: e-mail -> Continuar -> senha. Uma tentativa só (senha errada pode bloquear)."""
    page.goto("https://www.creditonamira.online/login", wait_until="domcontentloaded")
    conta, senha = credencial("aliest-edri")
    page.locator("input[type=email]").fill(conta)
    page.get_by_role("button", name="Continuar").click()
    campo = page.locator("input[type=password]")
    campo.wait_for(timeout=15000)
    campo.fill(senha)
    campo.press("Enter")
    try:
        page.wait_for_url(lambda u: "/login" not in u, timeout=20000)
    except Exception:
        raise RuntimeError("login no Edri recusado — confira a senha no Keychain (aliest-edri)")


def coletar_edri(page, alvo):
    """API do próprio painel: /api/meta/insights -> insights.meta.spend (BRL)."""
    page.goto(URL_EDRI, wait_until="domcontentloaded")
    # o redirecionamento para /login às vezes vem depois do carregamento: a API (401) é quem decide
    if page.request.get("https://www.creditonamira.online/api/meta/insights?preset=yesterday").status == 401:
        login_edri(page)
    iso = alvo.isoformat()
    url = f"https://www.creditonamira.online/api/meta/insights?preset=custom&startDate={iso}&endDate={iso}"
    def buscar():
        r = page.request.get(url)
        if not r.ok or "json" not in r.headers.get("content-type", ""):
            raise RuntimeError(f"API respondeu {r.status} (sessão expirada?) — rode --login")
        ins = r.json()["insights"]
        if ins["period"] != {"start": iso, "end": iso}:
            raise RuntimeError(f"período devolvido {ins['period']}")
        return ins
    ins = buscar()
    # o painel guarda uma cópia da Meta; se a última sincronização foi antes do dia fechar, pede atualização
    fim_do_dia_utc = datetime.combine(alvo + timedelta(days=1), datetime.min.time()) + timedelta(hours=3)
    if datetime.fromisoformat(ins["lastSyncAt"].replace("Z", "")) < fim_do_dia_utc:
        page.goto("https://www.creditonamira.online/admin/meta-ads", wait_until="domcontentloaded")
        page.get_by_role("button", name=re.compile("Atualizar dados da Meta")).click()
        for _ in range(24):  # até 2 min
            page.wait_for_timeout(5000)
            ins = buscar()
            if datetime.fromisoformat(ins["lastSyncAt"].replace("Z", "")) >= fim_do_dia_utc:
                break
        if datetime.fromisoformat(ins["lastSyncAt"].replace("Z", "")) < fim_do_dia_utc:
            raise RuntimeError(f"dados da Meta não sincronizados após o fim do dia (última: {ins['lastSyncAt']})")
    return {"D": float(ins["meta"]["spend"])}


def coletar_rcs(page, alvo):
    """Otima 360: mesma chamada AJAX que alimenta os cards do dashboard RCS.
    Valor = só o card "Disparado" (card_total_entregue_lido); "Não Entregues" fica de fora."""
    page.goto(URL_RCS, wait_until="domcontentloaded")
    if page.locator("input[type=password]").count():
        conta, senha = credencial("aliest-otima")
        page.get_by_placeholder("Informe seu e-mail").fill(conta)
        page.get_by_placeholder("Senha").fill(senha)
        page.get_by_role("button", name="Entrar").click()
        # uma tentativa só: repetir senha errada pode bloquear a conta
        try:
            page.locator("input[type=password]").wait_for(state="detached", timeout=20000)
        except Exception:
            raise RuntimeError("login na Otima recusado — confira a senha no Keychain (aliest-otima)")
        page.goto(URL_RCS, wait_until="domcontentloaded")
    page.wait_for_function("() => window.jQuery && window.convert_to_format_datatable", timeout=30000)
    j = page.evaluate("""async d => {
        // #id_empresa_rcs só lista centros com campanha no dia exibido; #centro_custo_avulso lista todos
        const comercial = [...document.querySelectorAll('#centro_custo_avulso option, #id_empresa_rcs option')]
            .find(o => o.text.trim() === 'Comercial');
        if (!comercial) throw new Error("centro de custo 'Comercial' não encontrado");
        const dt = convert_to_format_datatable(d);
        return await jQuery.ajax({url: '/rcs/ajax/dados-campanha-lote-rcs.php', type: 'post', dataType: 'json',
            data: [{name: 'id_empresa', value: [comercial.value]}, {name: 'id_setor', value: []},
                   {name: 'tp_retorno', value: 'T'}, {name: 'st_campanha', value: []},
                   {name: 'dt_inicio', value: dt}, {name: 'dt_fim', value: dt}, {name: 'origem', value: 'dashboard'}]});
    }""", alvo.strftime("%d/%m/%Y"))
    if "card_total_entregue_lido" not in j:
        if j.get("campanhas") == []:
            return {}  # sem disparo no dia: célula fica em branco, como no histórico (fins de semana)
        raise RuntimeError(f"resposta inesperada da Otima: chaves {sorted(j)[:10]}")
    return {"D": int(numero_br(j["card_total_entregue_lido"]))}


PORTAIS = {
    "Rooster": coletar_rooster,
    "Inbound Edri": coletar_edri,
    "HSG": coletar_hsg,
    "RCS": coletar_rcs,
}


# ---------- planilha ----------

def achar_linha(ws, alvo, canal):
    for r in range(4, ws.max_row + 1):
        a = ws.cell(r, 1).value
        if isinstance(a, datetime) and a.date() == alvo and ws.cell(r, 2).value == canal:
            return r
    raise RuntimeError(f"linha {alvo} / {canal} não existe na planilha")


CAMPOS = {"Rooster": "DIL", "Inbound Edri": "D", "HSG": "D", "RCS": "D"}


def achar_planilha(d):
    return next(PASTA_PLANILHA.glob(f"BI_Aquisicao_Diario_{MESES[d.month - 1][:3]}*_{d.year}.xlsx"), None)


def criar_planilha_seguinte(origem):
    """Espelho da planilha `origem` para o mês seguinte: datas novas, células de entrada vazias.
    Vazio e não 0: a coleta entende célula vazia como pendente. Nunca sobrescreve um arquivo."""
    wb = openpyxl.load_workbook(origem)
    diario, repesca = wb["Diário"], wb["Repesca Diária"]
    ultima = diario.cell(diario.max_row, 1).value
    if not isinstance(ultima, datetime):
        raise RuntimeError(f"{origem.name}: última linha da aba Diário não é uma data")
    velho = ultima.date().replace(day=1)
    novo = (velho + timedelta(days=32)).replace(day=1)
    destino = origem.with_name(f"BI_Aquisicao_Diario_{MESES[novo.month - 1]}_{novo.year}.xlsx")
    if destino.exists():
        return destino
    dias = calendar.monthrange(novo.year, novo.month)[1]
    fins = {}
    for ws, entradas in ((diario, "DIL"), (repesca, "B")):
        por_dia, resto = divmod(ws.max_row - 3, ultima.day)
        if resto or not por_dia:
            raise RuntimeError(f"{origem.name}: aba {ws.title} fora do padrão (linhas por dia)")
        antes, fim = ws.max_row, 3 + dias * por_dia
        for r in range(antes + 1, fim + 1):  # mês mais longo: repete o bloco do último dia
            for cel in ws[r - por_dia]:
                nova = ws.cell(r, cel.column)
                nova._style = copy(cel._style)
                nova.comment = copy(cel.comment)
                v = cel.value
                if isinstance(v, str) and v.startswith("="):
                    v = Translator(v, origin=cel.coordinate).translate_formula(nova.coordinate)
                nova.value = v
        if fim < antes:
            ws.delete_rows(fim + 1, antes - fim)
        for r in range(4, fim + 1):
            ws.cell(r, 1).value = datetime(novo.year, novo.month, (r - 4) // por_dia + 1)
            for c in entradas:
                ws[f"{c}{r}"].value = None
        fins[antes] = fim
    for linha in wb["Resumo"].iter_rows():
        for cel in linha:
            if isinstance(cel.value, (int, float)):  # leads/contas digitados à mão
                cel.value = None
            elif isinstance(cel.value, str) and cel.value.startswith("="):  # intervalos $4:$127
                cel.value = re.sub(r"\$(\d+)\b", lambda m: f"${fins.get(int(m[1]), int(m[1]))}", cel.value)
    nome_velho, nome_novo = MESES[velho.month - 1], MESES[novo.month - 1]
    for ws in wb:  # títulos e instruções
        for linha in ws.iter_rows():
            for cel in linha:
                if isinstance(cel.value, str) and not cel.value.startswith("="):
                    cel.value = (cel.value.replace(f"{nome_velho}/{velho.year}", f"{nome_novo}/{novo.year}")
                                 .replace(nome_velho, nome_novo))
    wb.save(destino)
    print(f"Planilha do mês seguinte criada: {destino}")
    return destino


def fechar_mes(caminho, ref):
    """Se `ref` é o último dia do mês e já está todo preenchido, cria a planilha seguinte."""
    if (ref + timedelta(days=1)).day == 1 and ref not in pendencias(caminho, ref):
        criar_planilha_seguinte(caminho)


def planilha_do_mes(d, criar=False):
    caminho = achar_planilha(d)
    if not caminho and criar:
        # último dia do mês anterior ficou incompleto: cria assim mesmo para a coleta não parar
        anterior = achar_planilha(d.replace(day=1) - timedelta(days=1))
        if anterior:
            caminho = criar_planilha_seguinte(anterior)
    if not caminho:
        raise SystemExit(f"Planilha de {MESES[d.month - 1]}/{d.year} não encontrada em {PASTA_PLANILHA}")
    return caminho


def pendencias(caminho, ate):
    """{dia: [canais com célula amarela vazia]} entre o último dia completo e `ate`.
    Lacunas antes do último dia completo são consideradas intencionais e ignoradas."""
    ws = openpyxl.load_workbook(caminho)["Diário"]
    falta, dias = {}, set()
    for r in range(4, ws.max_row + 1):
        a, canal = ws.cell(r, 1).value, ws.cell(r, 2).value
        if isinstance(a, datetime) and a.date() <= ate and canal in CAMPOS:
            dias.add(a.date())
            if any(ws[f"{c}{r}"].value in (None, "") for c in CAMPOS[canal]):
                falta.setdefault(a.date(), []).append(canal)
    completos = sorted(dias - falta.keys())
    corte = completos[-1] if completos else date.min
    return {d: cs for d, cs in falta.items() if d > corte}


def feriados(ano):
    """Feriados nacionais (com Sexta-feira Santa) + Carnaval e Corpus Christi. Local/estadual: acrescentar aqui."""
    a, b, c = ano % 19, ano // 100, ano % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    l = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * l) // 451
    pascoa = date(ano, (h + l - 7 * m + 114) // 31, (h + l - 7 * m + 114) % 31 + 1)
    fixos = [(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25)]
    return ({date(ano, mes, dia) for mes, dia in fixos}
            | {pascoa + timedelta(days=n) for n in (-48, -47, -2, 60)})


def filtrar_dias(falta, hoje):
    """Normalmente só o dia anterior. Segunda ou dia seguinte a feriado: tudo desde o último dia completo."""
    vespera = hoje - timedelta(days=1)
    if hoje.weekday() == 0 or vespera in feriados(vespera.year):
        return falta
    return {d: cs for d, cs in falta.items() if d == vespera}


def gravar(caminho, por_dia, force):
    """por_dia = {dia: {canal: {col: valor} | 'FALHOU ...'}}"""
    lock = caminho.with_name("~$" + caminho.name)
    if lock.exists():
        raise SystemExit(f"Planilha aberta no Excel ({lock.name}). Feche e rode de novo.")
    wb = openpyxl.load_workbook(caminho)
    ws = wb["Diário"]
    avisos, mudou = [], False
    for alvo, resultados in por_dia.items():
      for canal, valores in resultados.items():
        if isinstance(valores, str):  # falhou: célula fica em branco
            continue
        r = achar_linha(ws, alvo, canal)
        for col, v in valores.items():
            cel = ws[f"{col}{r}"]
            if cel.value not in (None, "") and not force:
                avisos.append(f"{alvo:%d/%m} {canal} {cel.coordinate} já tem {cel.value!r} — mantido (use --force)")
                continue
            # L = soma das duas linhas; grava como fórmula para manter o rastro (mesmo padrão manual)
            cel.value = f"={v[0]:g}+{v[1]:g}" if isinstance(v, tuple) else v
            mudou = True
    if not mudou:
        return avisos + ["nada novo para gravar — arquivo não alterado"]
    LOGS.mkdir(exist_ok=True)
    shutil.copy(caminho, LOGS / f"{caminho.stem}_antes_{datetime.now():%Y%m%d_%H%M%S}.xlsx")
    wb.save(caminho)
    return avisos


# ---------- main ----------

def abrir_contexto(p, headless):
    PERFIL.mkdir(parents=True, exist_ok=True)
    return p.chromium.launch_persistent_context(
        str(PERFIL), headless=headless, locale="pt-BR",
        ignore_default_args=["--enable-automation"],  # sem isso o Google recusa o login do Rooster
        viewport={"width": 1440, "height": 900})


def esperar_internet(limite=120):
    """Espera até `limite` s a rede voltar (Mac acordando às 06:00 ainda conecta o Wi-Fi)."""
    for _ in range(limite // 5):
        try:
            socket.create_connection(("portal.roostertech.com.br", 443), timeout=5).close()
            return
        except OSError:
            time.sleep(5)


def limpar_logs(dias=30):
    """Apaga cópias de planilha, prints e erros em logs/ com mais de `dias` dias."""
    limite = time.time() - dias * 86400
    for f in LOGS.glob("*"):
        if f.is_file() and f.name != "agendamento.log" and f.stat().st_mtime < limite:
            f.unlink()


def notificar(msg):
    subprocess.run(["osascript", "-e", "on run argv", "-e",
                    'display notification (item 1 of argv) with title "CAC Aliest"', "-e", "end run", msg])


def registrar(falhas):
    """Resultado da última rodada real, lido pelo painel. Simulação e login não contam."""
    if "--dry-run" in sys.argv or "--login" in sys.argv:
        return
    LOGS.mkdir(exist_ok=True)
    (LOGS / "ultima_rodada.json").write_text(json.dumps(
        {"quando": datetime.now().isoformat(timespec="minutes"), "falhas": falhas}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=date.fromisoformat,
                    help="um dia específico; sem isso preenche ontem (segunda/pós-feriado: desde o último dia completo)")
    ap.add_argument("--planilha", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="sobrescreve células já preenchidas")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--login", action="store_true", help="abre os portais para logar manualmente")
    ap.add_argument("--so", choices=PORTAIS, action="append", help="roda só este(s) portal(is)")
    args = ap.parse_args()

    # duas coletas no mesmo perfil do Chrome derrubam uma à outra ("browser has been closed")
    trava = open(PERFIL.parent / "coleta.lock", "a")
    try:
        fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("Já tem uma coleta rodando (agendada ou pelo painel). Espere ela terminar e rode de novo.")

    if not args.dry_run:
        limpar_logs()
    ref = args.data or ontem()
    caminho = args.planilha or planilha_do_mes(ref, criar=not (args.data or args.dry_run))
    if args.data:
        dias = {args.data: list(PORTAIS)}
    else:
        dias = filtrar_dias(pendencias(caminho, ref), date.today())
    dias = {d: [c for c in cs if not args.so or c in args.so] for d, cs in sorted(dias.items())}
    dias = {d: cs for d, cs in dias.items() if cs}
    if not dias and not args.login:
        print(f"Nada pendente até {ref:%d/%m/%Y}.")
        if not args.dry_run:
            fechar_mes(caminho, ref)
            notificar(f"Planilha já em dia até {ref:%d/%m}.")
        registrar([])
        return

    por_dia = {}
    with sync_playwright() as p:
        ctx = abrir_contexto(p, headless=args.headless and not args.login)
        if args.login:
            for url in (URL_ROOSTER, URL_HSG, URL_EDRI, URL_RCS):
                try:  # um portal lento não pode derrubar o login dos outros
                    ctx.new_page().goto(url, wait_until="domcontentloaded")
                except Exception:
                    print(f"AVISO: {url} demorou a abrir — recarregue a aba se precisar")
            input("Faça login nos portais na janela aberta e pressione Enter aqui...")
            ctx.close()
            return

        LOGS.mkdir(exist_ok=True)
        esperar_internet()

        def coletar(dia, canal):
            page = ctx.new_page()
            page.set_default_timeout(30000)
            try:
                por_dia[dia][canal] = PORTAIS[canal](page, dia)
            except Exception as e:
                por_dia[dia][canal] = f"FALHOU — {type(e).__name__}: {str(e).splitlines()[0][:150]}"
                base = LOGS / f"{dia}_{canal.replace(' ', '_')}"
                try:
                    page.screenshot(path=f"{base}.png", full_page=True)
                    Path(f"{base}.html").write_text(page.content())
                    Path(f"{base}.txt").write_text(traceback.format_exc())
                except Exception:
                    pass
            finally:
                page.close()

        for dia, canais in dias.items():
            por_dia[dia] = {}
            for canal in canais:
                coletar(dia, canal)
        # Mac recém-acordado troca de rede no meio da rodada (ERR_NETWORK_CHANGED): uma nova tentativa no fim
        rede = [(d, c) for d, r in por_dia.items() for c, v in r.items()
                if isinstance(v, str) and "net::ERR_" in v]
        if rede:
            esperar_internet()
            time.sleep(30)
            for dia, canal in rede:
                coletar(dia, canal)
        ctx.close()

    print(f"\n=== Resumo ({datetime.now():%d/%m/%Y %H:%M}) ===")
    for dia, resultados in por_dia.items():
        for canal, v in resultados.items():
            print(f"{dia:%d/%m} {canal:13} {v or 'sem dados no dia (célula fica em branco)'}")
    erros = [f"{d:%d/%m} {c}: {v}" for d, r in por_dia.items() for c, v in r.items() if isinstance(v, str)]
    falhas = [f"{d:%d/%m} {c}" for d, r in por_dia.items() for c, v in r.items() if isinstance(v, str)]

    if args.dry_run:
        print("\n(dry-run: planilha não alterada)")
        return
    for aviso in gravar(caminho, por_dia, args.force):
        print("AVISO:", aviso)
    print(f"\nPlanilha salva: {caminho}")
    fechar_mes(caminho, ref)
    registrar(erros)
    dias_txt = ", ".join(f"{d:%d/%m}" for d in por_dia)
    notificar(f"Preenchido: {dias_txt}." + (f" Falhou: {'; '.join(falhas)}" if falhas else " Tudo OK."))
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    try:
        main()
    except (Exception, SystemExit) as e:
        # erro fatal (planilha aberta/não encontrada, Chrome não abre): avisa em vez de morrer calado
        if isinstance(e, SystemExit) and not isinstance(e.code, str):
            raise
        motivo = (str(e).splitlines() or [type(e).__name__])[0][:200]
        registrar([motivo])
        notificar(f"Coleta parou: {motivo}")
        raise
