"""Casos de rotinas/atualizacao-dados-financeiros.md. Não acessa rede nem a pasta do dashboard."""
import tempfile
from datetime import datetime
from pathlib import Path

import openpyxl

import atualizar_financeiro as f

HTML = """<div class="nav"></div>
<script>
const CUSTO_MANUAL={
// 30/11: comentário
 '2026-11-30':{Rooster:{custo:100.00,base:0,det:{
    br :{campanha:40.00},usd:{campanha:30.00},remun:30.00}},
  'Inbound Edri':{custo:110.00,base:0,det:{plataforma:100.00,leads:10,carimbados:2}}},
};
</script>
</body>
"""
SEM_LEADS = {"edri": None, "carimb": None, "hsg": None}
LEADS = {"edri": {"2026-12-02": 103}, "carimb": {"2026-12-02": 18}, "hsg": {"2026-12-02": 4}}

# planilha: soma em fórmula, canal em branco, Repesca
wb = openpyxl.Workbook()
d = wb.active
d.title = "Diário"
for _ in range(3):
    d.append(["cabeçalho"])
dia = datetime(2026, 12, 2)
d.append([dia, "Rooster", "", 13124.25, 1, None, None, None, 10193.65, 1, None, "=11757+12543"])
d.append([dia, "Inbound Edri", "", 415, 1])
d.append([dia, "HSG", "", 313.05, 1])
d.append([dia, "RCS", "", 8163, 0.081])
r = wb.create_sheet("Repesca Diária")
for _ in range(3):
    r.append(["cabeçalho"])
r.append([dia, None, 0.35])
with tempfile.TemporaryDirectory() as tmp:
    caminho = Path(tmp) / "bi.xlsx"
    wb.save(caminho)
    planilha = f.ler_planilha(caminho)
    d["L4"] = "=SOMA(A1)"
    wb.save(caminho)
    try:
        f.ler_planilha(caminho)
        raise AssertionError("fórmula sem valor virou zero")
    except f.Erro:
        pass
p = planilha["2026-12-02"]
assert p["Rooster"]["custo"] == 47617.90 and p["RCS"] == {"custo": 661.20, "base": 8163}   # R1, R5
assert "Repesca" not in p                                                                  # R7

# dia novo: Edri soma R$ 1 por lead, entra depois do anterior e não duplica ao repetir
html, rel = f.aplicar(HTML, planilha, LEADS, "2026-11-30", "2026-12-02")
itens = f.lancados(html, "2026-12-02")
assert itens["Inbound Edri"]["custo"] == 518 and itens["HSG"]["carimbados"] == 4            # R3, R4
assert rel["faltando"] == {"Repesca": ["02/12"]} and not rel["divergencias"]
assert html.index("2026-11-30'") < html.index("2026-12-02'") and "// 30/11" in html
html2, rel2 = f.aplicar(html, planilha, LEADS, "2026-11-30", "2026-12-02")
assert html2 == html and not rel2["mudancas"]

# divergência aplicada e avisada; canal que sumiu da planilha não é apagado
mudou = {"2026-12-02": {**p, "HSG": {"custo": 400.0}}}
del mudou["2026-12-02"]["RCS"]
html3, rel3 = f.aplicar(html, mudou, LEADS, "2026-11-30", "2026-12-02")
assert f.lancados(html3, "2026-12-02")["HSG"]["custo"] == 400 and len(rel3["divergencias"]) == 1
assert f.lancados(html3, "2026-12-02")["RCS"]["custo"] == 661.20 and rel3["decidir"]

# sem Rooster: os outros canais sobem; Google fora: só o custo
sem = {"2026-12-02": {k: v for k, v in p.items() if k != "Rooster"}}
html4, rel4 = f.aplicar(HTML, sem, SEM_LEADS, "2026-11-30", "2026-12-02")
itens = f.lancados(html4, "2026-12-02")
assert "Rooster" not in itens and itens["HSG"]["custo"] == 313.05 and "Rooster" in rel4["faltando"]
assert itens["Inbound Edri"]["custo"] == 415 and itens["Inbound Edri"]["leads"] == 0
# lead já publicado não é perdido quando o Google cai
html5, _ = f.aplicar(html, planilha, SEM_LEADS, "2026-11-30", "2026-12-02")
assert html5 == html

# mês fechado: só avisa
fechada = {"2026-11-30": {"Rooster": {"custo": 999.0, "br": 999.0, "usd": 0, "remun": 0}}}
html6, rel6 = f.aplicar(HTML, fechada, LEADS, "2026-11-30", "2026-12-02")
assert html6 == HTML and rel6["fechado"]
assert f.fechado_ate("2026-11-30") == "2026-11-30" and f.fechado_ate("2026-11-05") == "2026-10-31"

# aviso: um bloco só, divergência dura 7 dias e depois sai
a1 = f.avisos(html3, rel3, "2026-12-03")
a2 = f.avisos(a1, rel3, "2026-12-03")
assert a1 == a2 and a1.count(f.INICIO) == 1
vazio = {"divergencias": [], "faltando": {}}
assert "para R$ 400,00" in f.avisos(a1, vazio, "2026-12-05")
assert f.avisos(a1, vazio, "2026-12-20") == html3

# foto degradada: custo novo, leads e UF antigos
antes = {"dias": {"d1": {"custo": 1, "leads": 5, "uf": {"SP": 1}, "contas": 1}}}
depois = {"dias": {"d1": {"custo": 2, "leads": 0, "uf": {}, "contas": 3}, "d2": {"custo": 4}}}
junta = f.juntar_foto(antes, depois)["dias"]
assert junta["d1"] == {"custo": 2, "leads": 5, "uf": {"SP": 1}, "contas": 3} and junta["d2"] == {"custo": 4}

# dia passado totalmente vazio: avisa e não cria entrada só com leads
html7, rel7 = f.aplicar(HTML, {"2026-12-02": {}}, LEADS, "2026-11-30", "2026-12-02")
assert html7 == HTML and rel7["faltando"] == {"Todos os canais": ["02/12"]}

print("ok")
