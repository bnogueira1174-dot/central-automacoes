"""Regras R1 a R7 da atualização diária Edri, com planilha e dados fictícios."""
import io
from datetime import date, datetime

import openpyxl

import edri_diario as e

wb = openpyxl.Workbook()
ws = wb.active
ws.title = e.ABA
for col, dia in zip("BCDE", (9, 10, 11, 12)):
    ws[f"{col}10"] = datetime(2026, 11, dia)
for n, rotulo in enumerate(("Entradas", "Carimbados", "Cont. Abertas", "Conversão%", "Investimento", "CAC"), 12):
    ws[f"A{n}"] = rotulo
ws["C16"] = "=C12+539.11"
ws["D12"] = 7  # dia sem leads: mantém
b = io.BytesIO()
wb.save(b)

inbound = ("DATA,CNPJ,CARIMBADO\n"
           "2026-11-09T10:00:00-05:00,11111111000111,SIM\n"
           "2026-11-10T10:00:00-05:00,11111111000111,NÃO\n"
           "2026-11-09T11:00:00-05:00,22222222000122,SIM\n"
           ",99999999000199,SIM\n").encode()
pagina2 = ("DATA/HORA,CNPJ,Retorno P1,P2,GERAL\n"
           "2026-11-10T12:00:00-05:00,33333333000133,SIM,,\n"
           "2026-11-10T13:00:00-05:00,44444444000144,SIM,,MEI\n"
           "2026-11-12T09:00:00-05:00,55555555000155,,,SIM\n").encode()
contas = b"CNPJ,Data\n11111111000111,10/11/2026\n22222222000122,01/11/2026\n33333333000133,24/11/2026\n"

saida, mudancas, alertas = e.atualizar(b.getvalue(), [("in.csv", inbound), ("p2.csv", pagina2)],
                                       [("c.csv", contas)], gasto=lambda d: {9: 300.0, 10: 537.16}.get(d.day))
w = openpyxl.load_workbook(io.BytesIO(saida))[e.ABA]
assert [w[f"B{n}"].value for n in (12, 13, 14, 16)] == [1, 1, 0, "=B12+300.0"]
assert [w[f"C{n}"].value for n in (12, 13, 14, 16)] == [3, 1, 2, "=C12+539.11"]  # gasto preservado; MEI não conta
assert w["D12"].value == 7 and w["E13"].value == 1 and w["E16"].value is None
assert w["B12"].fill.fgColor.rgb.endswith("FFFF00")
texto = "\n".join(alertas)
for trecho in ("99999999000199 (carimbado)", "11/11: sem leads", "10/11: gasto na planilha 539.11",
               "12/11: sem gasto", "parcial"):
    assert trecho in texto, (trecho, texto)
assert e._gasto_da_formula("=254.48+E39") == 254.48
# rodar de novo sobre a saída não muda nada
assert e.atualizar(saida, [("in.csv", inbound), ("p2.csv", pagina2)], [("c.csv", contas)],
                   gasto=lambda d: {9: 300.0, 10: 537.16}.get(d.day))[1] == []
# proteções: exportação incompleta, contas que não cobrem o dia, conta nunca diminui
w2 = openpyxl.load_workbook(io.BytesIO(saida))
aba = w2[e.ABA]
aba["B12"], aba["C14"] = 50, 9
b2 = io.BytesIO()
w2.save(b2)
r, _, al = e.atualizar(b2.getvalue(), [("in.csv", inbound), ("p2.csv", pagina2)], [("c.csv", contas)], gasto=lambda d: None)
x = openpyxl.load_workbook(io.BytesIO(r))[e.ABA]
assert x["B12"].value == 50 and x["C14"].value == 9, al
r, _, al = e.atualizar(b.getvalue(), [("in.csv", inbound)], [("c.csv", b"CNPJ,Data\n11111111000111,01/12/2026\n")],
                       gasto=lambda d: None)
assert openpyxl.load_workbook(io.BytesIO(r))[e.ABA]["B14"].value is None and "NÃO foi mexida" in al[0]
print("ok")
