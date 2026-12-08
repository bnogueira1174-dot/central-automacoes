"""Testa o painel numa HOME falsa: planilha copiada, nada real é alterado, nada vai ao CRM."""
import os
import shutil
import tempfile
from datetime import date
from pathlib import Path

orig = max((Path.home() / "Desktop/Aliest").glob("BI_Aquisicao_Diario_*.xlsx"), key=os.path.getmtime)
casa = Path(tempfile.mkdtemp())
(casa / "Desktop/Aliest").mkdir(parents=True)
shutil.copy(orig, casa / "Desktop/Aliest")
os.environ["HOME"] = str(casa)

from streamlit.testing.v1 import AppTest

import repesca

# exemplo do Bruno (com D3) e os dois exemplos resolvidos da IT (que não têm D3)
assert repesca.mensagem(date(2026, 12, 3)) == """Repesca - 03/12

D2 - 01/12
D3 - 30/11 e 29/11
D4 - 27/11 e 28/11
D6 - 25/11
D9 - 19/11"""
for d0, esperado in ((25, ["23 22", "18", "16 15", "11"]), (26, ["24", "19", "17", "12"])):
    r = repesca.datas(date(2026, 11, d0))
    assert [" ".join(str(d.day) for d in r[n]) for n in (2, 4, 6, 9)] == esperado, (d0, r)
assert not repesca.util(date(2026, 11, 20)) and not repesca.util(date(2027, 3, 26))  # inclui Sexta-feira Santa
assert not repesca.util(date(2027, 2, 9)) and not repesca.util(date(2027, 5, 27))  # Carnaval, Corpus Christi
assert not repesca.util(date(2027, 4, 21))

app = AppTest.from_file("painel.py", default_timeout=60).run()
assert not app.exception, app.exception
assert app.header[0].value == "Visão geral"
if repesca.util(date.today()):
    assert repesca.mensagem(date.today()) in [c.value for c in app.code]  # widget da visão geral (com falha na coleta, o 1º bloco é o comando de login)


def tela(nome):
    app.button(key=f"menu_{nome}").click().run()
    assert not app.exception, (nome, app.exception)


titulos = {"Coleta CAC": "Coleta CAC", "Repesca": "Repesca", "Aba Lead": "Aba Lead",
           "Atualizações de Edri e HSG": "Atualizações de Edri e HSG", "Edri diária": "Atualização diária Edri", "Tentativa de carimbo": "Tentativa de carimbo",
           "Atualizar F.P.": "Atualizar F.P.", "Dados financeiros": "Dados financeiros"}
for nome, titulo in titulos.items():
    tela(nome)
    assert [s.value for s in app.subheader] == [titulo]
tela("Aba Lead")
assert next(b for b in app.button if b.label == "Enviar ao CRM").disabled
for nome in ("Atualizar F.P.", "Dados financeiros"):
    tela(nome)
    assert next(b for b in app.button if b.label == "Publicar").disabled
print("ok")
