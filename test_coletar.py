import os, shutil, tempfile, time
from datetime import date, datetime
from pathlib import Path
import openpyxl
import coletar_cac
from coletar_cac import (numero_br, gravar, pendencias, achar_linha, criar_planilha_seguinte,
                         fechar_mes, filtrar_dias, feriados, limpar_logs, planilha_do_mes)

assert numero_br("R$ 1.234,56") == 1234.56
assert numero_br("1,234.56") == 1234.56
assert numero_br("3.170") == 3170
assert numero_br("855") == 855
assert numero_br("US$ 10.717,55") == 10717.55

# usa uma cópia da planilha real mais recente; tudo é gravado só na pasta temporária
orig = max((Path.home() / "Desktop/Aliest").glob("BI_Aquisicao_Diario_*.xlsx"), key=os.path.getmtime)
pasta = Path(tempfile.mkdtemp())
coletar_cac.LOGS = pasta / "logs"
coletar_cac.PASTA_PLANILHA = pasta
atual = pasta / orig.name
shutil.copy(orig, atual)

# espelho: mês seguinte, e de novo (cobre mês mais longo e mais curto)
for _ in range(3):
    novo = criar_planilha_seguinte(atual)
    wb = openpyxl.load_workbook(novo)
    d, r, res = wb["Diário"], wb["Repesca Diária"], wb["Resumo"]
    ini, fim = d["A4"].value, d.cell(d.max_row, 1).value
    assert ini.day == 1 and (fim - ini).days + 1 == r.max_row - 3 == (d.max_row - 3) / 4
    assert all(d[f"{c}{n}"].value is None for n in range(4, d.max_row + 1) for c in "DIL")
    assert all(r[f"B{n}"].value is None for n in range(4, r.max_row + 1))
    n = d.max_row
    assert d[f"F{n}"].value == f'=IF(D{n}="","",D{n}*E{n})' and d[f"E{n}"].value == 0.081
    assert f"$M$4:$M${n}," in res["B4"].value and f"$D${r.max_row})" in res["B10"].value
    assert f"{coletar_cac.MESES[ini.month - 1]}/{ini.year}" in d["A1"].value
    atual = novo

# gravação
ultimo = fim.date()
resultado = {"Rooster": {"D": 100.5, "I": 50.25, "L": (11508, 7689)}, "HSG": {"D": 95.95},
             "RCS": {"D": 1200}, "Inbound Edri": "FALHOU — teste"}
gravar(atual, {ultimo: resultado}, force=False)
assert pendencias(atual, ultimo)[ultimo] == ["Inbound Edri"]
ws = openpyxl.load_workbook(atual)["Diário"]
ro, hs = achar_linha(ws, ultimo, "Rooster"), achar_linha(ws, ultimo, "HSG")
assert (ws[f"D{ro}"].value, ws[f"I{ro}"].value, ws[f"L{ro}"].value) == (100.5, 50.25, "=11508+7689")
assert gravar(atual, {ultimo: {"HSG": {"D": 1.0}}}, force=False)  # não sobrescreve sem --force
assert openpyxl.load_workbook(atual)["Diário"][f"D{hs}"].value == 95.95

# fim de mês: só cria quando o último dia está completo; o fallback cria se faltar o arquivo
quantas = lambda: len(list(pasta.glob("BI_*.xlsx")))
antes = quantas()
fechar_mes(atual, ultimo)
assert quantas() == antes
gravar(atual, {ultimo: {"Inbound Edri": {"D": 1.0}}}, force=False)
fechar_mes(atual, ultimo)
assert quantas() == antes + 1
seguinte = max(pasta.glob("BI_*.xlsx"), key=os.path.getmtime)
inicio = openpyxl.load_workbook(seguinte)["Diário"]["A4"].value.date()
seguinte.unlink()
assert planilha_do_mes(inicio, criar=True) == seguinte and seguinte.exists()

# D-1, salvo segunda e pós-feriado
falta = {date(2026, 12, n): ["HSG"] for n in range(1, 31)}
dias = lambda hoje: sorted(d.day for d in filtrar_dias({d: c for d, c in falta.items() if d < hoje}, hoje))
assert dias(date(2026, 12, 3)) == [2]                # quinta comum
assert dias(date(2026, 12, 7)) == [1, 2, 3, 4, 5, 6]  # segunda
assert len(dias(date(2026, 12, 26))) == 25           # dia seguinte ao Natal
assert date(2027, 3, 26) in feriados(2027)           # Sexta-feira Santa

# limpeza de 30 dias
logs = coletar_cac.LOGS
logs.mkdir(exist_ok=True)
for nome, idade in (("velho.png", 31), ("novo.png", 29), ("agendamento.log", 90)):
    (logs / nome).write_text("x")
    t = time.time() - idade * 86400
    os.utime(logs / nome, (t, t))
limpar_logs()
assert not (logs / "velho.png").exists() and (logs / "novo.png").exists() and (logs / "agendamento.log").exists()
shutil.rmtree(pasta)
print("ok")
