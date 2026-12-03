"""Painel local das rotinas. Abrir: .venv/bin/python -m streamlit run painel.py"""
import json
import subprocess
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

import openpyxl
import streamlit as st

import coletar_cac as cac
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


def rodar(*args):
    """Roda um script do projeto. O Enter em stdin libera o 'pressione Enter' do subir_crm."""
    with st.spinner("Rodando..."):
        try:
            r = subprocess.run([sys.executable, *args], cwd=AQUI, input="\n",
                               capture_output=True, text=True, timeout=900)
        except subprocess.TimeoutExpired:
            return 1, "Passou de 15 minutos e foi interrompido. Confira o resultado antes de repetir."
    return r.returncode, (r.stdout + r.stderr).strip()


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


st.set_page_config(page_title="Painel Aliest", layout="wide")
st.title(f"Painel Aliest · {date.today():%d/%m}")
avisos()
esquerda, direita = st.columns(2)
with esquerda:
    with st.container(border=True):
        card_coleta()
    with st.container(border=True):
        card_repesca()
with direita:
    with st.container(border=True):
        card_lead()
