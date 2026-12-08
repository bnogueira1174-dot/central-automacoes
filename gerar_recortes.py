"""Automação #2 — gera pendencias.xlsx, bko.xlsx e reprovados.xlsx a partir da Aba Lead ("Analitico Leads").

Uso:
  .venv/bin/python gerar_recortes.py "~/Downloads/Analitico Leads - 2026-10-13T080618.062.xlsx"
Saída: sempre em ~/Downloads (sobrescreve os arquivos da rodada anterior).
"""
import sys
from datetime import timedelta
from pathlib import Path

import openpyxl

COL_CNPJ, COL_PEND, COL_STATUS = "CNPJ_CLIENTE", "PENDENCIAS", "STATUS_ABERTURA_CONTA"
STATUS_BKO = "aguardar atuação manual bko"
STATUS_REPROVADO = "desacordo comercial"
SAIDA = Path.home() / "Downloads"


def cnpj_numero(valor):
    """CNPJ como número inteiro, exatamente como veio (sem completar zeros — decisão do Bruno).
    Texto que não for só dígitos é mantido como texto para não perder dado."""
    if isinstance(valor, float) and valor.is_integer():
        return int(valor)
    if isinstance(valor, str) and valor.strip().isdigit():
        return int(valor.strip())
    return valor


def achar_aba(wb):
    """Primeira aba cujo cabeçalho (linha 1) tem as três colunas; devolve (aba, {nome: índice})."""
    for ws in wb.worksheets:
        cab = [str(c).strip() if c is not None else "" for c in next(ws.iter_rows(max_row=1, values_only=True), ())]
        if all(n in cab for n in (COL_CNPJ, COL_PEND, COL_STATUS)):
            return ws, {n: cab.index(n) for n in (COL_CNPJ, COL_PEND, COL_STATUS)}
    raise SystemExit(f"Nenhuma aba tem as colunas {COL_CNPJ}, {COL_PEND} e {COL_STATUS} na linha 1.")


def salvar(nome, cabecalho, linhas):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(cabecalho)
    for linha in linhas:
        ws.append(linha)
        ws.cell(ws.max_row, 1).number_format = "0"  # número sem casas decimais (CRM pede assim, sem ",00")
    wb.save(SAIDA / nome)


def main(entrada):
    wb = openpyxl.load_workbook(entrada, read_only=True)
    ws, idx = achar_aba(wb)

    pendencias, bko, reprovados = [], [], []
    for row in ws.iter_rows(min_row=2, values_only=True):  # ordem original, sem dedup
        cnpj = cnpj_numero(row[idx[COL_CNPJ]])
        pend = row[idx[COL_PEND]]
        status = str(row[idx[COL_STATUS]] or "").strip().lower()
        if pend is not None and str(pend).strip():
            pendencias.append([cnpj, pend])
        if status == STATUS_BKO:
            bko.append([cnpj])
        elif status == STATUS_REPROVADO:
            reprovados.append([cnpj])

    print(f"Origem: {Path(entrada).name} (aba '{ws.title}')\n")
    alertas = 0
    for nome, cab, linhas in (("pendencias.xlsx", ["CNPJ", "Pendências"], pendencias),
                              ("bko.xlsx", ["CNPJ"], bko),
                              ("reprovados.xlsx", ["CNPJ"], reprovados)):
        if not linhas:
            alertas += 1
            antigo = " — ATENÇÃO: existe um arquivo antigo com esse nome em Downloads, não use" \
                if (SAIDA / nome).exists() else ""
            print(f"ALERTA {nome}: 0 linhas, arquivo NÃO gerado (status renomeado na origem?){antigo}")
            continue
        salvar(nome, cab, linhas)
        curtos = sum(len(str(l[0])) != 14 for l in linhas)
        aviso = f"  ({curtos} CNPJ com menos de 14 dígitos — zero à esquerda perdido na origem)" if curtos else ""
        print(f"{nome}: {len(linhas)} linhas{aviso}")
    print(f"\nSalvo em: {SAIDA}")
    return alertas


# ---------- Tentativa de carimbo (lista para o Felipe; não muda os recortes acima) ----------
FORA_DO_PERIODO = "LEAD FORA DO PERIODO DE AVALIACAO"
COLS_CARIMBO = (COL_CNPJ, "STATUS_FINAL", "DT_CONTA_ABERTA", "NOME_CLIENTE", "CELULAR_RESPONSAVEL")


def dois_dias_antes(hoje):
    """Ontem e anteontem, dias corridos: conta também abre no fim de semana (conferido com a lista manual de 08/12)."""
    return {hoje - timedelta(days=1), hoje - timedelta(days=2)}


def tentativa_carimbo(linhas, idx, hoje):
    """Fora do período, conta aberta ontem ou anteontem e sem NOME_CLIENTE.
    Devolve [CNPJ com 14 dígitos (zero à esquerda devolvido), telefone], sem repetir CNPJ."""
    dias, vistos, saida = dois_dias_antes(hoje), set(), []
    for row in linhas:
        v = lambda col: row[idx[col]] if idx[col] < len(row) else None  # linha curta: célula vazia no fim
        aberta = v("DT_CONTA_ABERTA")
        if (str(v("STATUS_FINAL") or "").strip().upper() != FORA_DO_PERIODO
                or not hasattr(aberta, "date") or aberta.date() not in dias
                or str(v("NOME_CLIENTE") or "").strip()):
            continue
        cnpj = str(cnpj_numero(v(COL_CNPJ))).strip().zfill(14)
        if cnpj not in vistos:
            vistos.add(cnpj)
            saida.append([cnpj, str(v("CELULAR_RESPONSAVEL") or "").strip()])
    return saida


def carimbo_do_arquivo(arquivo, hoje):
    """Lê o Analítico (caminho ou arquivo aberto) e devolve a lista da tentativa de carimbo."""
    ws = openpyxl.load_workbook(arquivo, read_only=True).worksheets[0]
    linhas = ws.iter_rows(values_only=True)
    cab = [str(c).strip() if c is not None else "" for c in next(linhas, ())]
    faltam = [c for c in COLS_CARIMBO if c not in cab]
    if faltam:
        raise ValueError(f"O arquivo não tem as colunas {', '.join(faltam)} na linha 1.")
    return tentativa_carimbo(linhas, {c: cab.index(c) for c in COLS_CARIMBO}, hoje)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    sys.exit(1 if main(Path(sys.argv[1]).expanduser()) else 0)
