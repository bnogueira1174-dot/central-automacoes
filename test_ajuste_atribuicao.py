"""Casos de rotinas/ajuste-atribuicao-dashboard.md (dados fictícios). Não acessa rede nem a pasta do dashboard."""
import ajuste_atribuicao as a

A, B, C, D, E, F = (str(n) * 8 + "000" + str(n) * 3 for n in range(1, 7))
VELHA, HSGP, OUTRO = "77777777000777", "88888888000888", "99999999000999"
painel = {
    "contasEdri": [["03/12/2026", B], ["03/12/2026", C]],
    "contasHSG": [["30/11/2026", F], ["30/11/2026", HSGP]],
    "contasRooster": [["01/12/2026", A, "R"], ["01/12/2026", E, "R"], ["20/10/2026", VELHA, "R"]],
}
contas = {A: ["2026-12-01"], B: ["2026-12-03"], C: ["2026-12-03"], E: ["2026-12-01"], F: ["2026-11-30"],
          VELHA: ["2026-10-20"], HSGP: ["2026-11-30"], OUTRO: ["2026-12-01"]}
leads = {"edri": {A: "2026-11-25", C: "2026-10-18", OUTRO: "2026-11-01", VELHA: "2026-10-01"}, "hsg": {}}


def acoes(cnpjs, canal, forcar=False):
    return [l["acao"] for l in a.classificar(cnpjs, canal, forcar, painel, contas, leads, "2026-10-31")]


assert acoes([A], "edri") == ["mudar"]          # caso A
assert acoes([B], "rooster") == ["mudar"]       # caso B
assert acoes([C], "rooster") == ["mudar"]       # caso C: pedido vence o lead
assert acoes([C], "edri") == ["certo"]          # R3
assert acoes([D], "edri") == ["sem conta"]      # caso D
assert acoes([E], "edri") == ["manual"]         # caso E: sem lead
assert acoes([E], "edri", True) == ["mudar"]    # R4
assert acoes([VELHA], "edri", True) == ["manual"]   # R6: congelado
assert acoes([A], "hsg", True) == ["manual"]        # R7
assert acoes([OUTRO], "edri") == ["manual"]         # outro canal

assert a.fora_da_lista([F], "hsg", painel) == [("30/11/2026", HSGP)]  # caso F

assert a.normalizar(["11.111.111/0001-11, 1111111000111", "11111111000111"]) == ["11111111000111", "01111111000111"]
for ruim in ("abc", "1,23E+13"):
    try:
        a.normalizar([ruim])
        raise AssertionError(ruim)
    except a.Erro:
        pass

foto = {"dias": {"2026-12-01": {"novos": 10, "uf": {"SP": [1, 0, 0]}, "contas": 2}}}
assert a.foto_degradada(foto, foto) is None
assert a.foto_degradada(foto, foto, "[edri] aba EDRI indisponível")                      # E2
assert "novos" in a.foto_degradada(foto, {"dias": {"2026-12-01": {"novos": 0, "uf": {}}}})
assert a.foto_degradada(foto, {"dias": {}})

# fluxo completo numa pasta de mentira: simular não grava; falha mantém pendência; repetir não republica
import argparse, contextlib, io, json, tempfile
from pathlib import Path

tmp = Path(tempfile.mkdtemp())
a.AQUI, a.DASH = tmp, tmp / "dash"
a.PENDENTE, a.SAIDAS = tmp / "logs/pendente.json", tmp / "saidas"
(a.DASH / "api").mkdir(parents=True)
(a.DASH / "api/cac.js").write_text("const FROZEN_UNTIL = '2026-10-31';\n")
ajustes = a.DASH / "api/_reclassifica.json"
ajustes.write_text("{}")
publicados = []
a.ler_painel = lambda marca=None: painel
a.contas_da_planilha = lambda: contas
a.leads_da_reserva = lambda: (leads, "teste")
a.index_igual_ao_publicado = lambda: None
a.backup = lambda: tmp
a.node = lambda: "node"
a.rodar = lambda *args, **k: (0, "ok")
a.publicar_geral = lambda: publicados.append("geral")
a.conferir_geral = lambda m: None


def falha(parceiros, copia):
    raise a.Erro("foto ruim")


def roda(cnpjs, publicar):
    with contextlib.redirect_stdout(io.StringIO()):
        a.executar(argparse.Namespace(cnpjs=cnpjs, arquivo=None, canal="edri" if cnpjs else None,
                                      forcar=False, publicar=publicar))


roda([A], False)
assert ajustes.read_text() == "{}" and not publicados and not a.PENDENTE.exists() and not a.SAIDAS.exists()
a.publicar_fotos = falha
try:
    roda([A], True)
    raise AssertionError("não falhou")
except a.Erro:
    pass
assert json.loads(ajustes.read_text()) == {A: "Inbound Edri"}
assert json.loads(a.PENDENTE.read_text())["parceiros"] == ["edri", "rooster"]
a.publicar_fotos = lambda p, c: publicados.extend(p)
roda([], True)
assert publicados == ["geral", "geral", "edri", "rooster"] and not a.PENDENTE.exists()
roda([C], True)  # já certo: não publica de novo
assert publicados == ["geral", "geral", "edri", "rooster"]
print("ok")
