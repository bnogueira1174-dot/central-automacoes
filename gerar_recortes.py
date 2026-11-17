"""Automação #2 — gera pendencias.xlsx, bko.xlsx e reprovados.xlsx a partir da Aba Lead ("Analitico Leads").

Uso:
  .venv/bin/python gerar_recortes.py "~/Downloads/Analitico Leads - 2026-10-13T080618.062.xlsx"
Saída: sempre em ~/Downloads (sobrescreve os arquivos da rodada anterior).
"""
import sys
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


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    sys.exit(1 if main(Path(sys.argv[1]).expanduser()) else 0)
