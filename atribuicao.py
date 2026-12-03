"""Atribuição de contas abertas por lead (EDRI e HSG). Regras: rotinas/atribuicao-contas-edri-hsg.md.

Só lê os CSVs enviados e devolve tabelas; não grava em planilha nenhuma.
Onde o documento diz [a confirmar]: EDRI e HSG são calculados separados (CNPJ nos dois gera alerta),
cópias divergentes são unidas e alertadas, dia sem leads é alerta.
"""
import csv
import io
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import openpyxl

SP = ZoneInfo("America/Sao_Paulo")
COLUNAS_DATA = ("DATA/HORA", "Data/Hora", "DATA")


def cnpj(valor):
    """14 dígitos com zeros à esquerda; None se vazio ou ilegível (ex.: notação científica)."""
    v = (valor or "").strip()
    digitos = re.sub(r"\D", "", v)
    if not digitos or len(digitos) > 14 or re.search(r"[eE]\+", v):
        return None
    return digitos.zfill(14)


def momento(valor):
    """Data/hora em São Paulo. Sem fuso já é São Paulo; só data vira meia-noite."""
    v = (valor or "").strip()
    try:
        d = datetime.fromisoformat(v)
    except ValueError:
        for formato in ("%d/%m/%Y", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M"):
            try:
                d = datetime.strptime(v, formato)
                break
            except ValueError:
                pass
        else:
            return None
    return d.astimezone(SP) if d.tzinfo else d.replace(tzinfo=SP)


def ler(nome, conteudo, colunas_data):
    """CSV -> ([(cnpj, momento)], {motivo do descarte: quantidade}, cabeçalho)."""
    texto = conteudo.decode("utf-8-sig", errors="replace")
    primeira = texto.split("\n", 1)[0]
    leitor = csv.reader(io.StringIO(texto), delimiter=max(",;\t", key=primeira.count))
    cab = [c.strip() for c in next(leitor, [])]
    col_data = next((cab.index(c) for c in colunas_data if c in cab), None)
    if col_data is None or "CNPJ" not in cab:
        raise ValueError(f"{nome}: faltam as colunas CNPJ e {' ou '.join(colunas_data)}. Achei: {', '.join(cab)}")
    col_cnpj = cab.index("CNPJ")
    linhas, descartes = [], defaultdict(int)
    for row in leitor:
        if not any(c.strip() for c in row):
            continue
        row += [""] * (len(cab) - len(row))
        c, m = cnpj(row[col_cnpj]), momento(row[col_data])
        if "carregando" in row[col_data].lower():
            descartes["ainda carregando"] += 1
        elif not m:
            descartes["sem data válida"] += 1
        elif not c:
            descartes["sem CNPJ válido"] += 1
        else:
            linhas.append((c, m))
    return linhas, dict(descartes), cab


def _base(nome):
    """Nome sem os sufixos de cópia, para achar versões do mesmo arquivo."""
    n = re.sub(r"\.csv$", "", nome, flags=re.I)
    n = re.sub(r"^(C_pia_de_|Cópia de )", "", n)
    return re.sub(r"(\s*\(\d+\)|-\d)+$", "", n)


def _divergencias(lidos):
    """Cópias do mesmo arquivo com contagem diferente no mesmo dia (o último dia de cada uma é parcial)."""
    grupos, alertas = defaultdict(list), []
    for nome, linhas in lidos:
        contagem = defaultdict(set)
        for c, m in linhas:
            contagem[m.date()].add((c, m))
        if contagem:
            grupos[_base(nome)].append((nome, {d: len(v) for d, v in contagem.items()}))
    for copias in grupos.values():
        for i, (a, ca) in enumerate(copias):
            for b, cb in copias[i + 1:]:
                for d in sorted(ca.keys() & cb.keys()):
                    if d < min(max(ca), max(cb)) and ca[d] != cb[d]:
                        alertas.append(f"Cópias divergentes em {d:%d/%m}: {a} tem {ca[d]}, {b} tem {cb[d]}")
    return alertas


def carregar(arquivos, colunas_data, rotulo):
    """[(nome, bytes)] -> (linhas sem duplicata, alertas, [(nome, linhas)])."""
    todas, alertas, lidos = set(), [], []
    for nome, conteudo in arquivos:
        linhas, descartes, _ = ler(nome, conteudo, colunas_data)
        for motivo, n in descartes.items():
            alertas.append(f"{rotulo}, {nome}: {n} linha(s) descartada(s), {motivo}")
        if not linhas:
            alertas.append(f"{rotulo}, {nome}: arquivo sem nenhuma linha válida")
        todas.update(linhas)
        lidos.append((nome, linhas))
    return todas, alertas, lidos


def contas_abertas(arquivos):
    """({cnpj: menor data de abertura}, alertas)"""
    linhas, alertas, _ = carregar(arquivos, ("Data",), "Contas")
    abertura = {}
    for c, m in linhas:
        abertura[c] = min(m.date(), abertura.get(c, m.date()))
    return abertura, alertas


def calcular(programa, arquivos, abertura, mes):
    """mes = primeiro dia do mês de referência. Devolve dict com diario, atribuidas, leads e alertas."""
    linhas, alertas, lidos = carregar(arquivos, COLUNAS_DATA, programa)
    alertas += _divergencias(lidos)
    outro = "HSG" if programa == "EDRI" else "EDRI"
    for nome, _ in lidos:
        if outro in nome.upper():
            alertas.append(f"{programa}: o arquivo {nome} tem '{outro}' no nome. Confira se está no campo certo.")

    entradas = defaultdict(list)
    for c, m in linhas:
        entradas[c].append(m)

    leads, atribuidas = [], []
    diario = defaultdict(lambda: {"leads": 0, "ja_tinham": 0, "conta_apos": 0})
    depois = 0
    for c, ms in sorted(entradas.items()):
        ultima = max(ms).date()
        if (ultima.year, ultima.month) != (mes.year, mes.month):  # R4 e R5
            depois += ultima > mes and any((m.year, m.month) == (mes.year, mes.month) for m in ms)
            continue
        aberta = abertura.get(c)
        if aberta is None:
            status = "Não abriu"
        elif aberta < ultima:
            status = "Abriu antes da entrada"
            diario[ultima]["ja_tinham"] += 1
        else:
            status = "Conta após entrada"
            diario[ultima]["conta_apos"] += 1
            atribuidas.append({"CNPJ": c, "Programa": programa, "Dia que conta": ultima,
                               "Abertura": aberta, "Dias até abrir": (aberta - ultima).days})
        diario[ultima]["leads"] += 1
        leads.append({"CNPJ": c, "Primeira entrada": min(ms).date(), "Última entrada": ultima,
                      "Entradas": len(ms), "Abertura": aberta, "Status": status})
    if depois:
        alertas.append(f"{programa}: {depois} CNPJ(s) reentraram depois de {mes:%m/%Y} e ficaram fora deste mês")

    # dias do mês cobertos pela exportação
    fim_mes = (mes.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    com_leads = {m.date() for _, m in linhas}
    ultimo = max(com_leads, default=None)
    tabela = []
    if ultimo and ultimo >= mes:
        fim = min(ultimo, fim_mes)
        for n in range((fim - mes).days + 1):
            d = mes + timedelta(days=n)
            nota = ""
            if d not in com_leads:
                nota = "SEM LEADS (conferir)"
                alertas.append(f"{programa}: nenhum lead em {d:%d/%m}. Pode ser falha de exportação.")
            elif d == ultimo:
                nota = "PARCIAL"
                alertas.append(f"{programa}: {d:%d/%m} é o último dia da exportação, trate como parcial")
            v = diario[d]
            tabela.append({"Dia": d, "Leads": v["leads"], "Já tinham conta": v["ja_tinham"],
                           "Conta após entrada": v["conta_apos"], "Observação": nota})
    else:
        alertas.append(f"{programa}: nenhum lead em {mes:%m/%Y}")
    return {"diario": tabela, "atribuidas": atribuidas, "leads": leads, "alertas": alertas}


def excel(resultados, alertas):
    """resultados = {programa: retorno de calcular}. Devolve o .xlsx em bytes."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    abas = [(f"Diário {p}", r["diario"]) for p, r in resultados.items()]
    abas += [("Contas atribuídas", [l for r in resultados.values() for l in r["atribuidas"]])]
    abas += [(f"Leads {p}", r["leads"]) for p, r in resultados.items()]
    abas += [("Exceções", [{"Alerta": a} for a in alertas])]
    for titulo, linhas in abas:
        ws = wb.create_sheet(titulo)
        if linhas:
            ws.append(list(linhas[0]))
            for linha in linhas:
                ws.append(list(linha.values()))
                for cel in ws[ws.max_row]:
                    if isinstance(cel.value, date):
                        cel.number_format = "dd/mm/yyyy"
            for coluna in ws.columns:
                ws.column_dimensions[coluna[0].column_letter].width = 90 if titulo == "Exceções" else 22
    saida = io.BytesIO()
    wb.save(saida)
    return saida.getvalue()
