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
print("ok")
