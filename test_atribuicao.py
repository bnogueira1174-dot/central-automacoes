"""Regras R1 a R6 e exceções, com os exemplos de rotinas/atribuicao-contas-edri-hsg.md (dados fictícios)."""
import io
from datetime import date

import openpyxl

import atribuicao as a

edri = ("DATA/HORA,CNPJ\n"
        "2026-11-01T10:00:00-05:00,11111111000111\n"
        "2026-11-09T10:00:00-05:00,22.222.222/0001-22\n"
        "2026-11-22T10:00:00-05:00,33333333000133\n"
        "2026-09-15T10:00:00-05:00,44444444000144\n"
        "2026-11-13T10:00:00-05:00,44444444000144\n"
        "2026-09-24T10:00:00-05:00,55555555000155\n"
        "2026-11-23T23:30:00-05:00,6666666000166\n"  # vira 24/11 em SP; CNPJ sem o zero
        "Carregando…,77777777000177\n").encode()
contas = ("CNPJ,Data\n11111111000111,03/11/2026\n22222222000122,06/11/2026\n33333333000133,22/11/2026\n"
          "44444444000144,14/11/2026\n55555555000155,24/09/2026\n11111111000111,20/11/2026\n,05/11/2026\n").encode()

abertura, al_contas = a.contas_abertas([("contas.csv", contas)])
r = a.calcular("EDRI", [("edri.csv", edri), ("edri-2.csv", edri)], abertura, date(2026, 11, 1))
status = {l["CNPJ"]: (l["Status"], l["Última entrada"].day) for l in r["leads"]}
assert status == {
    "11111111000111": ("Conta após entrada", 1),
    "22222222000122": ("Abriu antes da entrada", 9),
    "33333333000133": ("Conta após entrada", 22),
    "44444444000144": ("Conta após entrada", 13),
    "06666666000166": ("Não abriu", 24),
}, status
assert [x["Dias até abrir"] for x in r["atribuidas"]] == [2, 0, 1]  # duplicata entre cópias não soma
dia = {l["Dia"].day: l for l in r["diario"]}
assert dia[9]["Já tinham conta"] == 1 and dia[1]["Conta após entrada"] == 1
assert dia[4]["Observação"].startswith("SEM LEADS") and dia[24]["Observação"] == "PARCIAL"
assert any("carregando" in x for x in r["alertas"]) and any("descartada" in x for x in al_contas)

# HSG sem fuso, separado por ';', e cópia divergente num dia que não é o último
h1 = "Data/Hora;CNPJ\n2026-11-15 23:30:00;11111111000111\n2026-11-16 08:00:00;22222222000122\n"
h2 = h1 + "2026-11-15 09:00:00;33333333000133\n"
h = a.calcular("HSG", [("hsg.csv", h1.encode()), ("C_pia_de_hsg.csv", h2.encode())], abertura, date(2026, 11, 1))
assert any("divergentes em 15/11" in x for x in h["alertas"]), h["alertas"]

try:
    a.contas_abertas([("errado.csv", b"x,y\n1,2\n")])
    raise AssertionError("aceitou arquivo sem as colunas")
except ValueError:
    pass

wb = openpyxl.load_workbook(io.BytesIO(a.excel({"EDRI": r, "HSG": h}, r["alertas"])))
assert "Contas atribuídas" in wb.sheetnames and wb["Diário EDRI"].max_row == 25
print("ok")
