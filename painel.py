"""Painel local das rotinas. Abrir: .venv/bin/python -m streamlit run painel.py"""
import fcntl
import io
import json
import os
import subprocess
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

import openpyxl
import streamlit as st

import ajuste_atribuicao
import atribuicao
import atualizar_financeiro
import coletar_cac as cac
import edri_diario
import gerar_recortes
import repesca

AQUI = Path(__file__).parent
DICAS = {  # trecho do erro -> o que fazer
    "aberta no Excel": "Feche a planilha no Excel e colete de novo.",
    "não encontrada em": "Confira a planilha do mês em ~/Desktop/Aliest.",
    "Keychain": "Atualize a senha no Keychain.",
    "Otima": "Refaça o login (a Otima pode pedir token ou reCAPTCHA).",
    "Rooster": "Se a sessão do Google expirou, refaça o login.",
    "rode --login": "Refaça o login.",
    "Executable": "O Chrome não abriu. Feche o Chrome da automação e tente de novo.",
}


def rodar(*args, limite=900):
    """Roda um script do projeto. O Enter em stdin libera o 'pressione Enter' do subir_crm."""
    # aberto pelo ícone, o Mac entrega um PATH mínimo; a CLI da Vercel precisa achar o node
    env = {**os.environ, "PATH": os.environ.get("PATH", "") + ":/usr/local/bin:/opt/homebrew/bin"}
    # a saída vai direto para arquivo: se a tela recarregar no meio, o resultado não se perde
    saida = log_de(*args)
    with st.spinner("Rodando..."):
        try:
            with open(saida, "w") as f:
                r = subprocess.run([sys.executable, *args], cwd=AQUI, input="\n", stdout=f,
                                   stderr=subprocess.STDOUT, text=True, timeout=limite, env=env,
                                   start_new_session=True)  # sinal para o grupo do filho não derruba o painel
        except subprocess.TimeoutExpired:
            return 1, f"Passou de {limite // 60} minutos e foi interrompido. Confira o resultado antes de repetir."
    return r.returncode, saida.read_text().strip()


def log_de(*args):
    return cac.LOGS / f"saida_{Path(args[0]).stem}{'_publicar' if '--publicar' in args else ''}.txt"


def publicando():
    """Trava dos scripts que publicam (ajuste e financeiro) ocupada = publicação em andamento."""
    cac.LOGS.mkdir(exist_ok=True)
    with open(cac.LOGS / "ajuste.lock", "a") as trava:
        try:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            return True


def ultima_publicacao(script, chave):
    """Sem resultado nesta tela: mostra a saída guardada da última publicação."""
    arquivo = log_de(script, "--publicar")
    if chave not in st.session_state and arquivo.exists():
        quando = datetime.fromtimestamp(arquivo.stat().st_mtime)
        with st.expander(f"Saída da última publicação ({quando:%d/%m %H:%M})"):
            st.code(arquivo.read_text().strip() or "(sem saída)")


def aviso_publicando():
    if publicando():
        st.info("Publicação em andamento. Espere terminar (alguns minutos) e atualize a página.")
        return True
    return False


def mostrar(chave):
    if chave in st.session_state:
        codigo, saida = st.session_state[chave]
        (st.success if codigo == 0 else st.error)("Concluído" if codigo == 0 else "Terminou com erro ou alerta")
        st.code(saida or "(sem saída)")


def avisos():
    arquivo = cac.LOGS / "ultima_rodada.json"
    if not arquivo.exists():
        return st.info("Nenhuma rodada de coleta registrada desde a criação do painel.")
    u = json.loads(arquivo.read_text())
    quando = datetime.fromisoformat(u["quando"])
    if not u["falhas"]:
        return st.success(f"Última coleta: {quando:%d/%m %H:%M}, sem falhas.")
    texto = "\n".join(f"- {f}" for f in u["falhas"])
    dicas = {d for trecho, d in DICAS.items() if any(trecho in f for f in u["falhas"])}
    st.error(f"Última coleta: {quando:%d/%m %H:%M}, com falhas\n\n{texto}\n\n" + " ".join(sorted(dicas)))
    st.caption("Para refazer logins, no Terminal:")
    st.code(f"cd {AQUI} && .venv/bin/python coletar_cac.py --login", language="bash")


def card_coleta():
    st.subheader("Coleta CAC")
    ref = cac.ontem()
    caminho = cac.achar_planilha(ref)
    if not caminho:
        st.warning(f"Sem planilha de {cac.MESES[ref.month - 1]}/{ref.year}.")
    else:
        ws = openpyxl.load_workbook(caminho)["Diário"]
        status = {}
        for canal, cols in cac.CAMPOS.items():
            try:
                r = cac.achar_linha(ws, ref, canal)
            except RuntimeError:
                continue
            status[canal] = all(ws[f"{c}{r}"].value not in (None, "") for c in cols)
        st.caption(f"Ontem, {ref:%d/%m}")
        for coluna, (canal, ok) in zip(st.columns(len(cac.CAMPOS)), status.items()):
            coluna.metric(canal, "✅" if ok else "pendente")
        falta = cac.pendencias(caminho, ref)
        if falta:
            st.warning("Células vazias: " + "; ".join(f"{d:%d/%m} {', '.join(c)}" for d, c in sorted(falta.items())))
    a, b = st.columns(2)
    if a.button("Simular", help="coleta e mostra, não grava"):
        st.session_state.coleta = rodar("coletar_cac.py", "--headless", "--dry-run")
    if b.button("Coletar", type="primary"):
        st.session_state.coleta = rodar("coletar_cac.py", "--headless")
        st.rerun()
    mostrar("coleta")


def card_lead():
    st.subheader("Aba Lead")
    arquivo = st.file_uploader("Analítico Leads (.xlsx)", type="xlsx")
    ident = arquivo and arquivo.file_id
    if st.session_state.get("lead_id") != ident:  # arquivo trocado: resultado antigo não vale
        for k in ("recortes", "crm"):
            st.session_state.pop(k, None)
        st.session_state.lead_id = ident
    if arquivo and st.button("Gerar recortes", type="primary"):
        with tempfile.TemporaryDirectory() as pasta:
            entrada = Path(pasta) / Path(arquivo.name).name
            entrada.write_bytes(arquivo.getvalue())
            st.session_state.recortes = rodar("gerar_recortes.py", str(entrada))
        st.session_state.pop("crm", None)
    mostrar("recortes")
    st.divider()
    gerado = st.session_state.get("recortes", (None,))[0] == 0
    confirmo = st.checkbox("Conferi as contagens e quero enviar ao CRM", disabled=not gerado)
    a, b = st.columns(2)
    if a.button("Verificar CRM", help="confere menus e botões, não importa"):
        st.session_state.crm = rodar("subir_crm.py", "--verificar")
    if b.button("Enviar ao CRM", disabled=not (gerado and confirmo)):
        st.session_state.crm = rodar("subir_crm.py")
    mostrar("crm")


def card_repesca():
    st.subheader("Repesca")
    dia = st.date_input("Dia", date.today(), format="DD/MM/YYYY")
    if repesca.util(dia):
        st.code(repesca.mensagem(dia), language=None)  # o bloco tem botão de copiar
    else:
        st.info(f"{dia:%d/%m} é fim de semana ou feriado: não há repesca.")



@st.cache_data(show_spinner="Lendo o Analítico (o arquivo é grande, leva até um minuto)...")
def ler_carimbo(conteudo, hoje):
    return gerar_recortes.carimbo_do_arquivo(io.BytesIO(conteudo), hoje)


def card_carimbo():
    st.subheader("Tentativa de carimbo")
    hoje = date.today()
    dias = " e ".join(f"{d:%d/%m}" for d in sorted(gerar_recortes.dois_dias_antes(hoje)))
    st.caption(f"Fora do período de avaliação, conta aberta em {dias} e sem nome do cliente.")
    arquivo = st.file_uploader("Analítico Leads (.xlsx)", type="xlsx", key="carimbo_arquivo")
    if not arquivo:
        return
    try:
        lista = ler_carimbo(arquivo.getvalue(), hoje)
    except ValueError as e:
        return st.error(str(e))
    if not lista:
        return st.info(f"Nenhum CNPJ com conta aberta em {dias}.")
    st.success(f"{len(lista)} CNPJ(s) para o Felipe. Copie pelo ícone no canto de cada bloco.")
    st.markdown("**CNPJ e telefone** (cola em duas colunas no Excel)")
    st.code("\n".join(f"{c}\t{t}" for c, t in lista), language=None)
    a, b = st.columns(2)
    with a:
        st.markdown("**Só CNPJ**")
        st.code("\n".join(c for c, _ in lista), language=None)
    with b:
        st.markdown("**Só telefone**")
        st.code("\n".join(t for _, t in lista), language=None)

def card_atribuicao():
    st.subheader("Atualizações de Edri e HSG")
    colunas = st.columns(3)
    enviados = {rotulo: coluna.file_uploader(rotulo, type="csv", accept_multiple_files=True)
                for coluna, rotulo in zip(colunas, ("Leads EDRI", "Leads HSG", "Contas abertas"))}
    hoje = date.today()
    meses = [date(hoje.year + (hoje.month - 1 - i) // 12, (hoje.month - 1 - i) % 12 + 1, 1) for i in range(6)]
    mes = st.selectbox("Mês de referência", meses, format_func=lambda d: f"{cac.MESES[d.month - 1]}/{d.year}")
    contas = enviados["Contas abertas"]
    programas = [p for p in ("EDRI", "HSG") if enviados[f"Leads {p}"]]
    if not (contas and programas):
        return st.caption("Envie as contas abertas e os leads de pelo menos um programa. Nada é gravado em planilha.")
    lidos = lambda lista: [(a.name, a.getvalue()) for a in lista]
    try:
        abertura, alertas = atribuicao.contas_abertas(lidos(contas))
        resultados = {p: atribuicao.calcular(p, lidos(enviados[f"Leads {p}"]), abertura, mes) for p in programas}
    except ValueError as e:
        return st.error(str(e))
    for r in resultados.values():
        alertas += r["alertas"]
    if len(resultados) == 2:
        comuns = set.intersection(*({l["CNPJ"] for l in r["leads"]} for r in resultados.values()))
        if comuns:
            alertas.append(f"{len(comuns)} CNPJ(s) aparecem no EDRI e no HSG e contam nos dois")
    if alertas:
        with st.expander(f"⚠️ {len(alertas)} alerta(s) para conferir", expanded=True):
            st.markdown("\n".join(f"- {a}" for a in alertas))
    for aba, (p, r) in zip(st.tabs(list(resultados)), resultados.items()):
        with aba:
            m = st.columns(3)
            m[0].metric("Leads", len(r["leads"]))
            m[1].metric("Já tinham conta", sum(l["Status"] == "Abriu antes da entrada" for l in r["leads"]))
            m[2].metric("Contas após entrada", len(r["atribuidas"]))
            st.dataframe(r["diario"], hide_index=True, column_config={"Dia": st.column_config.DateColumn(format="DD/MM")})
            st.dataframe(r["atribuidas"], hide_index=True)
    st.download_button("Baixar Excel", atribuicao.excel(resultados, alertas),
                       f"atribuicao_{mes:%Y-%m}_{hoje:%d-%m}.xlsx")


def card_edri():
    st.subheader("Atualização diária Edri")
    a, b, c = st.columns(3)
    planilha = a.file_uploader("Planilha do sócio", type="xlsx")
    leads = b.file_uploader("Leads (Inbound, Página2, Página1)", type="csv", accept_multiple_files=True)
    contas = c.file_uploader("Contas abertas (Edri)", type="csv", accept_multiple_files=True)
    if not (planilha and leads and contas):
        return st.caption("Envie os três. O arquivo original não é alterado: você baixa uma cópia preenchida.")
    lidos = lambda lista: [(f.name, f.getvalue()) for f in lista]
    try:
        saida, mudancas, alertas = edri_diario.atualizar(planilha.getvalue(), lidos(leads), lidos(contas))
    except ValueError as e:
        return st.error(str(e))
    if alertas:
        with st.expander(f"⚠️ {len(alertas)} alerta(s) para conferir antes de baixar", expanded=True):
            st.markdown("\n".join(f"- {x}" for x in alertas))
    if not mudancas:
        return st.success("Nada a mudar na planilha.")
    st.caption(f"{len(mudancas)} célula(s) vão mudar")
    st.dataframe(mudancas, hide_index=True, column_config={"Dia": st.column_config.DateColumn(format="DD/MM")})
    st.download_button("Baixar planilha atualizada", saida,
                       f"Atualizacao_diaria_Edri_{date.today():%d-%m}.xlsx", type="primary")


def rodar_ajuste(texto, canal, forcar, publicar):
    # a lista vai por arquivo: nada digitado na caixa vira opção do comando
    with tempfile.TemporaryDirectory() as pasta:
        args = ["ajuste_atribuicao.py"]
        if texto.strip():
            lista = Path(pasta) / "lista.txt"
            lista.write_text(texto)
            args += ["--canal", canal, "--arquivo", str(lista)] + (["--forcar"] if forcar else [])
        return rodar(*args, *(["--publicar"] if publicar else []), limite=2400)


def card_ajuste():
    st.subheader("Atualizar F.P.")
    canal = st.radio("Contar para", list(ajuste_atribuicao.CANAIS), horizontal=True,
                     format_func=ajuste_atribuicao.CANAIS.get)
    texto = st.text_area("CNPJs (um por linha ou separados por vírgula)")
    forcar = st.checkbox("Forçar: ordem explícita, ajusta mesmo sem lead")
    pedido = (texto, canal, forcar)
    if st.button("Simular", key="ajuste_simular", disabled=not texto.strip()):
        st.session_state.ajuste = rodar_ajuste(*pedido, publicar=False)
        st.session_state.ajuste_pedido = pedido
    simulado = st.session_state.get("ajuste_pedido") == pedido and st.session_state.ajuste[0] == 0
    mostrar("ajuste")
    ultima_publicacao("ajuste_atribuicao.py", "ajuste")
    ocupado = aviso_publicando()
    pendente = ajuste_atribuicao.PENDENTE.exists()
    if pendente:
        st.warning("Há uma publicação que não terminou.")
    confirmo = st.checkbox("Conferi a simulação e quero PUBLICAR nos painéis (geral e parceiros)",
                           disabled=ocupado or not (simulado or pendente))
    a, b = st.columns(2)
    if a.button("Publicar", disabled=not (simulado and confirmo)):
        st.session_state.ajuste = rodar_ajuste(*pedido, publicar=True)
        st.session_state.pop("ajuste_pedido", None)  # publicar de novo exige nova simulação
        st.rerun()
    if pendente and b.button("Terminar publicação pendente", disabled=not confirmo):
        st.session_state.ajuste = rodar_ajuste("", canal, False, publicar=True)
        st.rerun()


def card_financeiro():
    st.subheader("Dados financeiros")
    # planilha salva de novo depois da simulação: a simulação deixa de valer
    pedido = tuple(sorted((p.name, p.stat().st_mtime) for p in cac.PASTA_PLANILHA.glob("BI_Aquisicao_Diario_*.xlsx")))
    if st.button("Simular", key="financeiro_simular", help="lê a planilha BI e mostra o que muda, não grava"):
        with tempfile.TemporaryDirectory() as pasta:
            previa = Path(pasta) / "previa.html"
            st.session_state.financeiro = rodar("atualizar_financeiro.py", "--previa", str(previa), limite=2400)
            st.session_state.financeiro_previa = previa.read_bytes() if previa.exists() else None
        st.session_state.financeiro_pedido = pedido
    simulado = st.session_state.get("financeiro_pedido") == pedido and st.session_state.financeiro[0] == 0
    mostrar("financeiro")
    if simulado and st.session_state.financeiro_previa:
        st.download_button("Baixar prévia do painel geral (confira o aviso antes de publicar)",
                           st.session_state.financeiro_previa, "previa_painel_geral.html", "text/html")
    ultima_publicacao("atualizar_financeiro.py", "financeiro")
    ocupado = aviso_publicando()
    pendente = atualizar_financeiro.PENDENTE.exists()
    if pendente:
        st.warning("Há uma publicação que não terminou. Terminar também leva o que mudou na planilha desde então.")
    republicar = st.checkbox("Publicar mesmo sem custo novo")
    confirmo = st.checkbox("Conferi a simulação e a prévia e quero PUBLICAR nos painéis (geral e parceiros)",
                           key="financeiro_confirmo", disabled=ocupado or not (simulado or pendente))
    publicar = ["atualizar_financeiro.py", "--publicar"] + (["--republicar"] if republicar else [])
    a, b = st.columns(2)
    clicou = a.button("Publicar", key="financeiro_publicar", disabled=not (simulado and confirmo))
    if pendente:
        clicou |= b.button("Terminar publicação pendente", key="financeiro_pendente", disabled=not confirmo)
    if clicou:
        st.session_state.financeiro = rodar(*publicar, limite=2400)
        st.session_state.pop("financeiro_pedido", None)  # publicar de novo exige nova simulação
        st.rerun()


def status_coleta():
    ref = cac.ontem()
    caminho = cac.achar_planilha(ref)
    if not caminho:
        return "red", "Sem planilha"
    arquivo = cac.LOGS / "ultima_rodada.json"
    if arquivo.exists() and json.loads(arquivo.read_text())["falhas"]:
        return "red", "Com falhas"
    return ("orange", "Pendente") if cac.pendencias(caminho, ref) else ("green", "Em dia")


def publicacao(modulo):
    return ("red", "Publicação pendente") if modulo.PENDENTE.exists() else ("gray", "Sob demanda")


# grupo, nome, ícone, descrição, tela, status
TELAS = [
    ("Principal", "Coleta CAC", "sync", "Preenche a planilha BI com o dia anterior", card_coleta, status_coleta),
    ("Leads", "Aba Lead", "group_add", "Gera os recortes e envia ao CRM", card_lead, None),
    ("Leads", "Tentativa de carimbo", "verified", "CNPJ e telefone para o Felipe", card_carimbo, None),
    ("Leads", "Repesca", "event_repeat", "Texto da repesca de qualquer dia", card_repesca, None),
    ("Atualizações", "Atualizações de Edri e HSG", "account_balance", "Contas abertas por lead de EDRI e HSG",
     card_atribuicao, None),
    ("Atualizações", "Edri diária", "table_view", "Preenche a planilha do sócio", card_edri, None),
    ("Atualizações", "Atualizar F.P.", "swap_horiz", "Move CNPJs entre canais no dashboard", card_ajuste,
     lambda: publicacao(ajuste_atribuicao)),
    ("Financeiro", "Dados financeiros", "payments", "Leva o custo para os dashboards", card_financeiro,
     lambda: publicacao(atualizar_financeiro)),
]
GERAL = "Visão geral"
ICONE_STATUS = {"green": "check_circle", "orange": "schedule", "red": "error", "gray": "radio_button_unchecked"}


def abrir(nome):
    st.session_state.pagina = nome


def menu(nome, icone):
    st.sidebar.button(nome, key=f"menu_{nome}", icon=f":material/{icone}:", on_click=abrir, args=(nome,),
                      width="stretch", type="primary" if st.session_state.pagina == nome else "tertiary")


def widget_repesca():
    hoje = date.today()  # data do computador: abriu o painel, a repesca do dia está pronta
    with st.container(border=True, key="widget_repesca"):
        st.markdown(f"#### :material/event_repeat: Repesca de hoje")
        st.caption(f"{hoje:%d/%m/%Y} · copie pelo ícone no canto do bloco")
        if repesca.util(hoje):
            st.code(repesca.mensagem(hoje), language=None)
        else:
            st.info("Hoje é fim de semana ou feriado: não há repesca.")


def card(i, nome, icone, descricao, status):
    with st.container(border=True, key=f"card_{i}"):
        a, b = st.columns([5, 1], vertical_alignment="center")
        a.markdown(f"**:material/{icone}: {nome}**")
        b.button("", key=f"abrir_{nome}", icon=":material/chevron_right:", on_click=abrir, args=(nome,),
                 type="tertiary", help="Abrir")
        st.caption(descricao)
        cor, texto = status() if status else ("gray", "Sob demanda")
        st.badge(texto, color=cor, icon=f":material/{ICONE_STATUS[cor]}:")


def visao_geral():
    avisos()
    esquerda, direita = st.columns([2, 3], gap="medium")
    with esquerda:
        widget_repesca()
    cards = [(n, i, d, s) for _, n, i, d, _, s in TELAS if n != "Repesca"]
    colunas = direita.columns(2)
    for i, c in enumerate(cards):
        with colunas[i % 2]:
            card(i, *c)


st.set_page_config(page_title="Painel Aliest", page_icon=":material/dashboard:", layout="wide")
st.markdown("""<style>
.block-container {padding-top: 2rem; max-width: 1280px}
h2 {font-weight: 700; letter-spacing: -0.02em}
[class*="st-key-card_"], .st-key-widget_repesca, .st-key-tela {
  background: #FFFFFF; box-shadow: 0 1px 2px rgba(0,0,0,.04); transition: border-color .15s, box-shadow .15s}
[class*="st-key-card_"]:hover {border-color: #F2C21A; box-shadow: 0 6px 18px rgba(0,0,0,.06)}
[class*="st-key-card_"] p {margin-bottom: 0}
[class*="st-key-card_"] {min-height: 140px; justify-content: space-between}
.st-key-widget_repesca {border-left: 4px solid #F2C21A}
.st-key-widget_repesca pre {font-size: 15px; line-height: 1.7}
[class*="st-key-abrir_"] button {float: right}
[data-testid="stSidebar"] button, [data-testid="stSidebar"] button > div {justify-content: flex-start}
[data-testid="stSidebar"] button[data-testid="stBaseButton-tertiary"] {color: #CFCFCF; padding: .45rem .75rem}
[data-testid="stSidebar"] button[data-testid="stBaseButton-tertiary"]:hover {color: #FFFFFF; background: #1E1E1E}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {letter-spacing: .12em; font-size: 11px;
  margin-top: .9rem; color: #7A7A7A}
button[data-testid="stBaseButton-primary"] {color: #1A1A1A; font-weight: 600}
.marca {font-size: 1.6rem; font-weight: 800; color: #FFFFFF; letter-spacing: -0.02em}
.marca span {color: #F2C21A}
.data {text-align: right; color: #8A8A8A; font-size: 14px}
</style>""", unsafe_allow_html=True)
st.session_state.setdefault("pagina", GERAL)
st.sidebar.markdown('<div class="marca">Aliest<span>.</span></div>', unsafe_allow_html=True)
st.sidebar.caption("Painel de rotinas")
menu(GERAL, "dashboard")
anterior = None
for grupo, nome, icone, *_ in TELAS:
    if grupo != anterior:
        st.sidebar.caption(grupo.upper())
        anterior = grupo
    menu(nome, icone)

pagina = st.session_state.pagina
titulo, data = st.columns([3, 1], vertical_alignment="bottom")
titulo.header(pagina if pagina == GERAL else "")
data.markdown(f'<div class="data">{date.today():%d/%m/%Y}</div>', unsafe_allow_html=True)
if pagina == GERAL:
    visao_geral()
else:
    with st.container(border=True, key="tela"):
        next(tela for _, nome, _, _, tela, _ in TELAS if nome == pagina)()
