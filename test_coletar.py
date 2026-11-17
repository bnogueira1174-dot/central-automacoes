import shutil, tempfile
from datetime import date
from pathlib import Path
import openpyxl
import coletar_cac
from coletar_cac import numero_br, gravar, pendencias, achar_linha

assert numero_br("R$ 1.234,56") == 1234.56
assert numero_br("1,234.56") == 1234.56
assert numero_br("3.170") == 3170
assert numero_br("855") == 855
assert numero_br("US$ 10.717,55") == 10717.55

orig = Path.home() / "Desktop/Aliest/BI_Aquisicao_Diario_outubro_2026.xlsx"
tmp = Path(tempfile.mkdtemp()) / orig.name
coletar_cac.LOGS = tmp.parent / "logs"  # cópia de segurança do teste fica na pasta temporária, nunca em logs/
shutil.copy2(orig, tmp)
alvo = date(2026, 10, 31)  # último dia do mês: sempre vazio enquanto o mês corre
res = {"Rooster": {"D": 100.5, "I": 50.25, "L": (11508, 7689)}, "HSG": {"D": 95.95},
       "RCS": {"D": 1200}, "Inbound Edri": "FALHOU — teste"}
falta = pendencias(tmp, alvo)
assert alvo in falta and date(2026, 10, 5) not in falta  # lacunas antigas (antes do último dia completo) ignoradas
gravar(tmp, {alvo: res}, force=False)
assert pendencias(tmp, alvo)[alvo] == ["Inbound Edri"]
ws = openpyxl.load_workbook(tmp)["Diário"]
ro, ed, hs, rc = (achar_linha(ws, alvo, c) for c in ("Rooster", "Inbound Edri", "HSG", "RCS"))
assert (ws[f"D{ro}"].value, ws[f"I{ro}"].value, ws[f"L{ro}"].value) == (100.5, 50.25, "=11508+7689")
assert ws[f"D{ed}"].value is None         # Edri falhou: em branco
assert ws[f"D{hs}"].value == 95.95 and ws[f"D{rc}"].value == 1200
assert ws[f"F{ro}"].value == f'=IF(D{ro}="","",D{ro}*E{ro})'   # fórmula intacta
assert ws["D46"].value == 17033.31        # outro dia intacto
# não sobrescreve sem --force
avisos = gravar(tmp, {alvo: {"HSG": {"D": 1.0}}}, force=False)
assert openpyxl.load_workbook(tmp)["Diário"][f"D{hs}"].value == 95.95 and avisos
print("ok")
