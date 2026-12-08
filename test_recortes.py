import tempfile
from pathlib import Path

import openpyxl

import gerar_recortes as g

tmp = Path(tempfile.mkdtemp())
g.SAIDA = tmp
entrada = tmp / "aba_lead.xlsx"
wb = openpyxl.Workbook()
wb.active.title = "outra"                      # primeira aba sem as colunas
ws = wb.create_sheet("dados")
ws.append(["X", "STATUS_ABERTURA_CONTA", "PENDENCIAS", "CNPJ_CLIENTE"])  # ordem diferente da real
ws.append([1, "  Aguardar atuação manual BKO ", None, 12345678000199])
ws.append([2, "DESACORDO COMERCIAL", "Contrato social", 1234567000189])  # 13 dígitos: mantido
ws.append([3, "-", "   ", 11111111000111])                               # pendência só espaço: ignora
ws.append([4, "desacordo comercial", None, 12345678000199])              # duplicado: mantém
wb.save(entrada)

assert g.main(entrada) == 0
p = openpyxl.load_workbook(tmp / "pendencias.xlsx").active
assert [list(r) for r in p.iter_rows(values_only=True)] == [["CNPJ", "Pendências"], [1234567000189, "Contrato social"]]
assert p["A2"].number_format == "0"
b = openpyxl.load_workbook(tmp / "bko.xlsx").active
assert [r[0] for r in b.iter_rows(values_only=True)] == ["CNPJ", 12345678000199]
r = openpyxl.load_workbook(tmp / "reprovados.xlsx").active
assert [x[0] for x in r.iter_rows(values_only=True)] == ["CNPJ", 1234567000189, 12345678000199]

# filtro vazio: alerta e não gera arquivo
(tmp / "bko.xlsx").unlink()
ws.delete_rows(2)
wb.save(entrada)
assert g.main(entrada) == 1 and not (tmp / "bko.xlsx").exists()

# tentativa de carimbo: terça 08/12 olha domingo 06 e segunda 07
from datetime import date, datetime
cab = ["CNPJ_CLIENTE", "NOME_CLIENTE", "CELULAR_RESPONSAVEL", "DT_CONTA_ABERTA", "STATUS_FINAL"]
idx = {n: i for i, n in enumerate(cab)}
F = "LEAD FORA DO PERIODO DE AVALIACAO"
linhas = [
    (1234567000189, None, "5511999990000", datetime(2026, 12, 7), F),      # entra, zero devolvido
    (1234567000189, None, "5511999990000", datetime(2026, 12, 6), F),      # repetido: uma vez só
    (22222222000122, "ACME", "5511", datetime(2026, 12, 7), F),            # tem nome: fora
    (33333333000133, "", "5521988887777", datetime(2026, 12, 6), F),      # nome vazio: entra
    (44444444000144, None, "x", datetime(2026, 12, 5), F),                 # 3 dias antes: fora
    (55555555000155, None, "x", datetime(2026, 12, 7), "LEAD APROVADO"),   # outro status: fora
    (66666666000166, None, "x", None, F),                                  # sem conta: fora
    (77777777000177, None),                                                # linha curta: fora, sem erro
]
assert g.dois_dias_antes(date(2026, 12, 8)) == {date(2026, 12, 6), date(2026, 12, 7)}  # domingo conta
assert g.tentativa_carimbo(linhas, idx, date(2026, 12, 8)) == [
    ["01234567000189", "5511999990000"], ["33333333000133", "5521988887777"]]
print("ok")
