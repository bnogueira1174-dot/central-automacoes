"""Atualização diária Edri (planilha do sócio). Regras: rotinas/atualizacao-diaria-edri.md.

Não altera o arquivo enviado: devolve uma CÓPIA preenchida (células mudadas em amarelo) e a lista do que mudou.
"""
import csv
import io
import re
import unicodedata
from collections import defaultdict
from datetime import date, datetime

import openpyxl
from openpyxl.styles import PatternFill

import atribuicao
import coletar_cac as cac

ABA = "Atualização diária Edri"
ROTULOS = ("Entradas", "Carimbados", "Cont. Abertas")
AMARELO = PatternFill("solid", fgColor="FFFF00")


def ler_leads(arquivos):
    """[(nome, bytes)] -> ({(cnpj, momento): carimbado}, alertas)."""
    leads, alertas, tem_inbound = {}, [], False
    for nome, conteudo in arquivos:
        texto = conteudo.decode("utf-8-sig", errors="replace")
        leitor = csv.DictReader(io.StringIO(texto), delimiter=max(",;\t", key=texto.split("\n", 1)[0].count))
        cab = [c.strip() for c in leitor.fieldnames or []]
        leitor.fieldnames = cab
        col_data = next((c for c in atribuicao.COLUNAS_DATA if c in cab), None)
        if not col_data or "CNPJ" not in cab:
            raise ValueError(f"{nome}: faltam as colunas CNPJ e DATA ou DATA/HORA")
        tem_inbound |= "CARIMBADO" in cab
        if not {"CARIMBADO", "GERAL"} & set(cab):
            alertas.append(f"{nome}: sem coluna de carimbo (CARIMBADO ou GERAL), conta só como entrada")
        descartes, sem_data = defaultdict(int), []
        for row in leitor:
            v = {k: (x or "").strip() for k, x in row.items() if k}
            if not any(v.values()):
                continue
            c, m = atribuicao.cnpj(v["CNPJ"]), atribuicao.momento(v[col_data])
            sim = lambda col: v.get(col, "").upper() == "SIM"
            carimbo = sim("CARIMBADO") or sim("GERAL") or (not v.get("GERAL") and (sim("Retorno P1") or sim("P2")))
            if "carregando" in v[col_data].lower():
                descartes["ainda carregando"] += 1
            elif not m:
                if c and not v[col_data]:
                    sem_data.append(c + (" (carimbado)" if carimbo else ""))
                else:
                    descartes["sem data válida"] += 1
            elif not c:
                descartes["sem CNPJ válido"] += 1
            else:
                leads[c, m] = leads.get((c, m), False) or carimbo
        alertas += [f"{nome}: {n} linha(s) descartada(s), {motivo}" for motivo, n in descartes.items()]
        if sem_data:
            alertas.append(f"{nome}: CNPJ sem data, revisar à mão (não contados): {', '.join(sem_data)}")
    if not tem_inbound:
        alertas.insert(0, "Nenhum arquivo Inbound (coluna CARIMBADO) foi enviado: as entradas podem ficar MENORES")
    return leads, alertas


def contar(leads, abertura):
    """{dia: {Entradas, Carimbados, Cont. Abertas}}. Cada CNPJ conta no dia da última entrada do mês."""
    ultima = {}
    for c, m in leads:
        ultima[c] = max(m.date(), ultima.get(c, m.date()))
    carimbados = {c for (c, m), sim in leads.items() if sim and m.date() == ultima[c]}
    dias = defaultdict(lambda: dict.fromkeys(ROTULOS, 0))
    for c, d in ultima.items():
        dias[d]["Entradas"] += 1
        dias[d]["Carimbados"] += c in carimbados
        dias[d]["Cont. Abertas"] += c in abertura and abertura[c] >= d
    return dict(dias)


def gasto_bi(dia):
    """Gasto 'Inbound Edri' do dia na planilha BI do mês; None se não houver."""
    caminho = cac.achar_planilha(dia)
    if not caminho:
        return None
    ws = openpyxl.load_workbook(caminho, data_only=True)["Diário"]
    try:
        v = ws.cell(cac.achar_linha(ws, dia, "Inbound Edri"), 4).value
    except RuntimeError:
        return None
    return v if isinstance(v, (int, float)) else None


def _gasto_da_formula(valor):
    """'=F12+515.41' ou '=254.48+E39' -> 515.41 / 254.48; None se vazio ou outro formato."""
    m = re.fullmatch(r"=\s*(?:[A-Z]+\d+\s*\+\s*([\d.]+)|([\d.]+)\s*\+\s*[A-Z]+\d+)", str(valor or ""))
    return float(m[1] or m[2]) if m else None


def _colunas_de_data(ws):
    """(dia, célula) de cada bloco semanal: data com 'Entradas' duas linhas abaixo, na coluna A."""
    for linha in ws.iter_rows(min_col=2, max_col=8):
        for cel in linha:
            if isinstance(cel.value, datetime) and ws.cell(cel.row + 2, 1).value == "Entradas":
                yield cel.value.date(), cel


def atualizar(planilha, arquivos_leads, arquivos_contas, gasto=gasto_bi):
    """Devolve (bytes da cópia preenchida, mudanças, alertas)."""
    leads, alertas = ler_leads(arquivos_leads)
    abertura, al_contas = atribuicao.contas_abertas(arquivos_contas)
    alertas += al_contas
    wb = openpyxl.load_workbook(io.BytesIO(planilha))
    # o Mac e o Google exportam acentos de formas diferentes: compara normalizado
    nfc = lambda t: unicodedata.normalize("NFC", t).strip()
    ws = next((w for w in wb if nfc(w.title) == nfc(ABA)), None)
    if ws is None:
        raise ValueError(f"A planilha não tem a aba '{ABA}'")

    por_mes = {}  # coorte: última entrada dentro do mês da coluna, e não reentrou depois
    ultima = {}
    for c, m in leads:
        ultima[c] = max(m.date(), ultima.get(c, m.date()))
    for c, d in ultima.items():
        por_mes.setdefault((d.year, d.month), set()).add(c)
    contagem = {}
    for cnpjs in por_mes.values():
        contagem.update(contar({k: v for k, v in leads.items() if k[0] in cnpjs}, abertura))

    com_dados = {m.date() for _, m in leads}
    fim = max(com_dados, default=None)
    mudancas, sem_contas = [], []

    def gravar(cel, novo, dia, campo, origem=""):
        if cel.value == novo:
            return
        mudancas.append({"Dia": dia, "Campo": campo, "Célula": cel.coordinate,
                         "Antes": "" if cel.value is None else str(cel.value), "Depois": str(novo), "Origem": origem})
        cel.value = novo
        cel.fill = AMARELO

    colunas = list(_colunas_de_data(ws))
    if not colunas:
        raise ValueError("Não achei os blocos semanais (data com 'Entradas' duas linhas abaixo)")
    for dia, topo in colunas:
        celulas = {ws.cell(topo.row + n, 1).value: ws.cell(topo.row + n, topo.column) for n in range(2, 8)}
        if fim is None or dia > fim:
            continue
        antes = celulas["Entradas"].value
        valores = contagem.get(dia, dict.fromkeys(ROTULOS, 0))
        if dia not in com_dados:
            alertas.append(f"{dia:%d/%m}: sem leads nas exportações, valores da planilha mantidos")
        # ponytail: "menos da metade" = exportação incompleta; ajustar se barrar queda legítima
        elif isinstance(antes, int) and valores["Entradas"] < antes / 2:
            alertas.insert(0, f"{dia:%d/%m}: exportação cobre só {valores['Entradas']} de {antes} entradas, dia mantido")
        else:
            if isinstance(antes, int) and valores["Entradas"] < antes:
                alertas.insert(0, f"{dia:%d/%m}: Entradas DIMINUI de {antes} para {valores['Entradas']}. Confira")
            gravar(celulas["Entradas"], valores["Entradas"], dia, "Entradas")
            gravar(celulas["Carimbados"], valores["Carimbados"], dia, "Carimbados")
            contas_antes = celulas["Cont. Abertas"].value
            if not abertura or min(abertura.values()) > dia:
                sem_contas.append(dia)
            elif isinstance(contas_antes, int) and valores["Cont. Abertas"] < contas_antes:
                alertas.append(f"{dia:%d/%m}: cruzamento achou {valores['Cont. Abertas']} conta(s), "
                               f"a planilha tem {contas_antes}. Mantida a da planilha")
            else:
                gravar(celulas["Cont. Abertas"], valores["Cont. Abertas"], dia, "Cont. Abertas")
        invest, do_bi = celulas["Investimento"], gasto(dia)
        atual = _gasto_da_formula(invest.value)
        if invest.value not in (None, ""):
            if atual is None:
                alertas.append(f"{dia:%d/%m}: Investimento em formato inesperado ({invest.value}), mantido")
            elif do_bi is not None and abs(atual - do_bi) >= 0.005:
                alertas.append(f"{dia:%d/%m}: gasto na planilha {atual:.2f}, no BI {do_bi:.2f}. Mantido o da planilha")
        elif celulas["Entradas"].value is not None:
            if do_bi is None:
                alertas.append(f"{dia:%d/%m}: sem gasto no BI, Investimento fica vazio")
            else:
                gravar(invest, f"={celulas['Entradas'].coordinate}+{round(float(do_bi), 2)}", dia,
                       "Investimento", "BI")

    if sem_contas:
        inicio = f"começa em {min(abertura.values()):%d/%m}" if abertura else "está vazio"
        alertas.insert(0, f"O arquivo de contas {inicio}: Cont. Abertas NÃO foi mexida em {len(sem_contas)} dia(s) "
                          f"anteriores. Envie também as contas desse período")
    sem_coluna = sorted(d for d in com_dados if d > max(c[0] for c in colunas))
    if sem_coluna:
        alertas.append(f"Há leads depois da última data da planilha ({len(sem_coluna)} dia(s), "
                       f"desde {sem_coluna[0]:%d/%m}): não foram lançados")
    if fim:
        alertas.append(f"{fim:%d/%m} é o último dia dos leads: parcial")
    if abertura:
        alertas.append(f"Contas abertas vão até {max(abertura.values()):%d/%m}: dias recentes ainda podem subir")
    saida = io.BytesIO()
    wb.save(saida)
    return saida.getvalue(), mudancas, alertas
