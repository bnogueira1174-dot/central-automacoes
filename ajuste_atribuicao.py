"""Confere e corrige a atribuição de contas no dashboard CAC. Regras: rotinas/ajuste-atribuicao-dashboard.md.

Uso:
  .venv/bin/python ajuste_atribuicao.py --canal edri 11111111000111 22222222000122   # simula, não grava
  .venv/bin/python ajuste_atribuicao.py --canal rooster --arquivo lista.txt --publicar
  .venv/bin/python ajuste_atribuicao.py --canal edri --forcar 11111111000111 --publicar  # ordem explícita
  .venv/bin/python ajuste_atribuicao.py --publicar        # só termina uma publicação que ficou pendente
"""
import argparse
import csv
import fcntl
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).parent
DASH = Path.home() / "Desktop/Aliest/Dashboard CAC Aliest"
PENDENTE = AQUI / "logs/ajuste_pendente.json"
SAIDAS = AQUI / "rotinas/saidas"
EQUIPE = "fashion-gen-arq"
GERAL = "dashboard-aquisicao-aliest"
PARCEIROS = ("edri", "rooster", "hsg")
CANAIS = {"edri": "Inbound Edri", "rooster": "Inbound Rooster", "hsg": "HSG"}
LISTAS = {"edri": "contasEdri", "hsg": "contasHSG", "rooster": "contasRooster"}


class Erro(Exception):
    pass


def url(projeto, caminho=""):
    return f"https://{projeto}.vercel.app/{caminho}"


def baixar(endereco, espera=300):
    try:
        with urllib.request.urlopen(endereco, timeout=espera) as r:
            return r.read()
    except OSError as e:
        raise Erro(f"Não consegui abrir {endereco.split('?')[0]} ({e}). Confira a internet e rode de novo.")


def normalizar(textos):
    """CNPJs de um texto livre -> lista sem repetição, 14 dígitos. Para em item inválido."""
    saida, ruins = [], []
    for item in re.split(r"[\s,;]+", " ".join(textos)):
        if not item:
            continue
        d = re.sub(r"[.\-/]", "", item)
        if d.isdigit() and 8 <= len(d) <= 14:
            if d.zfill(14) not in saida:
                saida.append(d.zfill(14))
        else:
            ruins.append(item)
    if ruins:
        raise Erro(f"Isto não é CNPJ: {', '.join(ruins[:5])}. Corrija a lista; nada foi feito.")
    return saida


def iso(data):
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", str(data or "").strip())
    return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}" if m else ""


def br(data):
    return "/".join(reversed(data.split("-"))) if data else "-"


def constante(texto, nome):
    m = re.search(rf"^const {nome} = '([^']+)'", texto, re.M)
    if not m:
        raise Erro(f"Não achei {nome} em api/cac.js. O arquivo mudou: ajuste o script antes de usar.")
    return m[1]


def contas_da_planilha():
    """{cnpj: [datas iso]} de todas as contas abertas: JSON manual (fechados) + planilha ao vivo."""
    codigo = (DASH / "api/cac.js").read_text()
    ate, planilha = constante(codigo, "MANUAL_ATE"), constante(codigo, "SHEET_ID")
    vivo = baixar(f"https://docs.google.com/spreadsheets/d/{planilha}/gviz/tq?tqx=out:csv&headers=1"
                  "&sheet=CAC%20Di%C3%A1rio&tq=select%20A%2CB%2CC").decode("utf-8")
    linhas = list(csv.reader(io.StringIO(vivo)))[1:]
    if not any(iso(l[2]) for l in linhas if len(l) > 2):
        raise Erro("A planilha CAC Diário veio sem datas. Tente de novo em alguns minutos.")
    linhas = json.loads((DASH / "api/_cac-manual.json").read_text()) + [l for l in linhas if len(l) > 2 and iso(l[2]) > ate]
    contas = {}
    for a, b, data, *_ in linhas:
        d = re.sub(r"\D", "", str(b or a or "").removesuffix(".0"))
        if d and iso(data):
            contas.setdefault(d.zfill(14), []).append(iso(data))
    return contas


def ler_painel(marca=None):
    j = json.loads(baixar(url(GERAL, "api/cac" + (f"?v={marca}" if marca else ""))))
    if any(k not in j for k in LISTAS.values()):
        raise Erro("O /api/cac publicado veio sem as listas de contas. Confira o painel geral antes de seguir.")
    return j


def canais_de(painel, c):
    """[(canal, data iso, marca)] em que o CNPJ aparece no painel publicado."""
    return [(canal, iso(l[0]), l[2] if len(l) > 2 else "")
            for canal, chave in LISTAS.items() for l in painel[chave] if l[1] == c]


def classificar(cnpjs, canal, forcar, painel, contas, leads, congelado_ate):
    """Uma linha por CNPJ com acao: certo | mudar | sem conta | manual."""
    saida = []
    for c in cnpjs:
        achados = canais_de(painel, c)
        datas = sorted(set(contas.get(c, [])) | {d for _, d, _ in achados})
        lead = {p: leads[p].get(c) for p in ("edri", "hsg")}
        atual = sorted({k for k, _, _ in achados})
        vazio = any(m == "V" for _, _, m in achados)

        def linha(acao, motivo):
            saida.append({"cnpj": c, "pedido": canal, "atual": "+".join(atual) or "outro/nenhum",
                          "lead_edri": br(lead["edri"]), "lead_hsg": br(lead["hsg"]),
                          "conta": " ".join(map(br, datas)) or "-", "acao": acao, "motivo": motivo})

        if not datas:
            linha("sem conta", "não há conta aberta para este CNPJ")
        elif atual == [canal] and not vazio:
            linha("certo", "já está no canal pedido")
        elif datas[-1] <= congelado_ate:
            linha("manual", f"conta em período congelado (até {br(congelado_ate)})")
        elif canal == "hsg":
            linha("manual", "não existe ajuste manual para HSG")
        elif not atual:
            linha("manual", "conta está em outro canal (não é Edri, HSG nem Rooster)")
        elif vazio and not forcar:
            linha("manual", "F.P. vazia na planilha; use --forcar se tiver certeza")
        elif canal == "edri" and not forcar and not (lead["edri"] and lead["edri"] <= datas[0]):
            linha("manual", "sem lead do Edri até a abertura; use --forcar se a ordem for essa")
        else:
            linha("mudar", "ordem explícita" if forcar else "canal diferente do pedido")
    return saida


def fora_da_lista(cnpjs, canal, painel):
    """Contas do canal nas mesmas datas da lista, mas que não vieram nela (só informa)."""
    dias = {l[0] for l in painel[LISTAS[canal]] if l[1] in cnpjs}
    return sorted((l[0], l[1]) for l in painel[LISTAS[canal]]
                  if l[0] in dias and l[1] not in cnpjs and (len(l) < 3 or l[2] != "V"))


def foto_degradada(antes, depois, log=""):
    """Motivo para não publicar a foto, ou None."""
    if "indisponível" in log:
        return "o Google falhou durante a geração (log com 'indisponível')"
    if len(depois.get("dias", {})) < len(antes.get("dias", {})):
        return "a foto nova tem menos dias que a anterior"
    for dia, velho in antes.get("dias", {}).items():
        novo = depois["dias"].get(dia, {})
        for campo in ("novos", "uf"):
            if velho.get(campo) and not novo.get(campo):
                return f"'{campo}' zerou em {br(dia)}"
    return None


def leads_da_reserva():
    r = json.loads((DASH / "api/_inbound-reserva.json").read_text())
    edri = dict(r["EDRI"])
    for c, d in r["NOVA"].items():
        edri[c] = min(d, edri.get(c, d))
    return {"edri": edri, "hsg": r["HSG"]}, r.get("geradoEm", "?")


def rodar(args, cwd, espera=900):
    try:
        r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=espera, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise Erro(f"Não achei o programa '{args[0]}'. Instale o Node ou confira o PATH.")
    except subprocess.TimeoutExpired:
        return 1, f"passou de {espera} s e foi interrompido"
    return r.returncode, r.stdout + r.stderr


def node():
    achado = shutil.which("node") or next((p for p in ("/opt/homebrew/bin/node", "/usr/local/bin/node")
                                           if Path(p).exists()), None)
    if not achado:
        raise Erro("Não achei o Node. Instale o Node para publicar.")
    return achado


def vercel():
    achado = shutil.which("vercel") or next(map(str, Path.home().glob(".npm/_npx/*/node_modules/.bin/vercel")), None)
    if not achado:
        raise Erro("Não achei a CLI da Vercel. Rode: npx vercel --version")
    return achado


def publicar_pasta(projeto, arquivos):
    """arquivos = {caminho relativo: bytes}. Publica de uma pasta temporária, nunca da pasta oficial."""
    with tempfile.TemporaryDirectory() as tmp:
        for nome, conteudo in arquivos.items():
            destino = Path(tmp) / nome
            destino.parent.mkdir(exist_ok=True)
            destino.write_bytes(conteudo)
        for extra in (["link", "--yes", "--project", projeto], ["deploy", "--prod", "--yes"]):
            (Path(tmp) / ".env.local").unlink(missing_ok=True)
            codigo, saida = rodar([vercel(), *extra, "--scope", EQUIPE], tmp)
            if codigo:
                raise Erro(f"A Vercel recusou publicar {projeto}. Se pedir login, rode 'npx vercel login'.\n"
                           + saida[-600:])


def conferir_publicado(projeto, arquivos):
    for tentativa in range(6):
        if all(baixar(url(projeto, f"{n}?r={time.time_ns()}")) == c for n, c in arquivos.items()):
            return print(f"  {projeto}: publicado e conferido")
        time.sleep(5)
    raise Erro(f"{projeto} foi publicado, mas o que está no ar difere do pacote. Abra o painel e confira.")


def index_igual_ao_publicado():
    if baixar(url(GERAL, f"index.html?r={time.time_ns()}")) != (DASH / "index.html").read_bytes():
        raise Erro("O index.html publicado é diferente do da pasta. Alguém publicou ou editou: "
                   "resolva isso antes (nada foi alterado).")


def publicar_geral():
    index = (DASH / "index.html").read_bytes()
    if b"PREVIEW LOCAL" in index:
        raise Erro("O index.html está com marca de PREVIEW LOCAL. Não publiquei.")
    nomes = ["index.html", "vercel.json", "package.json", "package-lock.json"]
    nomes += [f"api/{p.name}" for p in sorted((DASH / "api").iterdir()) if p.suffix in (".js", ".json")]
    codigo, saida = rodar([node(), "-e", "require('./api/cac.js');require('./api/c6.js')"], DASH)
    if codigo:
        raise Erro("api/cac.js ou c6.js não carrega. Não publiquei.\n" + saida[-600:])
    publicar_pasta(GERAL, {n: (DASH / n).read_bytes() for n in nomes})
    conferir_publicado(GERAL, {"index.html": index})


def conferir_geral(mudancas):
    for tentativa in range(5):
        painel = ler_painel(time.time_ns())
        erradas = [c for c, canal in mudancas.items() if sorted({k for k, _, _ in canais_de(painel, c)}) != [canal]]
        if not erradas:
            return print(f"  painel geral: {len(mudancas)} CNPJ(s) no canal certo")
        time.sleep(15)
    raise Erro(f"Publiquei, mas {', '.join(erradas)} não aparece(m) no canal pedido. Confira o painel geral.")


def publicar_fotos(parceiros, copia):
    for _ in range(2):  # aquece: os parceiros leem o geral sem parâmetro
        for api in ("api/c6", "api/cac"):
            baixar(url(GERAL, api))
    codigo, log = rodar([node(), "dev/gerar_fotos.js", *parceiros], DASH)
    print(log.strip())
    problema = "gerar_fotos.js falhou" if codigo else None
    for p in parceiros:
        problema = problema or foto_degradada(json.loads((copia / f"{p}_dados.json").read_text()),
                                              json.loads((DASH / p / "dados.json").read_text()), log)
    if problema:
        for p in parceiros:
            shutil.copy2(copia / f"{p}_dados.json", DASH / p / "dados.json")
        raise Erro(f"Foto não publicada: {problema}. Restaurei as fotos anteriores. O painel geral já está certo; "
                   "mais tarde rode: .venv/bin/python ajuste_atribuicao.py --publicar")
    for p in parceiros:
        projeto = f"dashboard-{p}-aliest"
        arquivos = {n: (DASH / p / n).read_bytes() for n in ("index.html", "dados.json")}
        publicar_pasta(projeto, {**arquivos, "vercel.json": b"{}"})
        conferir_publicado(projeto, arquivos)


def backup():
    pasta = DASH / "backups" / f"ajuste_{datetime.now():%Y-%m-%d_%H%M%S}"
    pasta.mkdir(parents=True)
    for nome in ("api/_reclassifica.json", "api/_inbound-reserva.json", *(f"{p}/dados.json" for p in PARCEIROS)):
        shutil.copy2(DASH / nome, pasta / nome.replace("api/", "").replace("/", "_"))
    print(f"Backup: {pasta}")
    return pasta


def gravar_json(caminho, dados):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, indent=1) + "\n")
    tmp.replace(caminho)


def mostrar(linhas, extras):
    for acao in ("mudar", "manual", "sem conta", "certo"):
        grupo = [l for l in linhas if l["acao"] == acao]
        if not grupo:
            continue
        titulo = {"mudar": "VÃO MUDAR", "manual": "PARA VOCÊ DECIDIR",
                  "sem conta": "SEM CONTA ABERTA", "certo": "JÁ CERTOS"}[acao]
        print(f"\n{titulo} ({len(grupo)})")
        for l in grupo:
            print(f"  {l['cnpj']}  hoje: {l['atual']}  conta: {l['conta']}  lead Edri: {l['lead_edri']}  "
                  f"lead HSG: {l['lead_hsg']}  | {l['motivo']}")
    if extras:
        print(f"\nNO PAINEL E FORA DA SUA LISTA, nas mesmas datas ({len(extras)}), nada foi mudado:")
        for data, c in extras:
            print(f"  {c}  conta: {data}")


def executar(a):
    cnpjs = normalizar(a.cnpjs + ([a.arquivo.read_text()] if a.arquivo else []))
    pendente = json.loads(PENDENTE.read_text()) if PENDENTE.exists() else {"cnpjs": {}, "parceiros": []}
    if cnpjs and not a.canal:
        raise Erro("Informe o canal: --canal edri, rooster ou hsg.")
    if not cnpjs and not (a.publicar and pendente["cnpjs"]):
        raise Erro("Nenhum CNPJ informado e nada pendente para publicar.")
    if not (DASH / "api/_reclassifica.json").exists():
        raise Erro(f"Não achei api/_reclassifica.json em {DASH}.")

    copia = None
    if a.publicar:
        index_igual_ao_publicado()
        copia = backup()
        codigo, saida = rodar([node(), "dev/gerar_reserva.js"], DASH)
        print("Reserva de leads: " + (saida.strip() if not codigo else "não atualizou, uso a cópia anterior"))

    mudancas = dict(pendente["cnpjs"])
    parceiros = set(pendente["parceiros"])
    if cnpjs:
        painel = ler_painel()
        leads, quando = leads_da_reserva()
        congelado = constante((DASH / "api/cac.js").read_text(), "FROZEN_UNTIL")
        linhas = classificar(cnpjs, a.canal, a.forcar, painel, contas_da_planilha(), leads, congelado)
        # na Rooster seriam centenas por dia: o aviso só faz sentido em lista fechada de parceiro
        extras = [] if a.canal == "rooster" else fora_da_lista(cnpjs, a.canal, painel)
        print(f"Leads conforme a cópia de {quando}")
        mostrar(linhas, extras)
        for l in linhas:
            if l["acao"] == "mudar":
                mudancas[l["cnpj"]] = a.canal
                parceiros |= {a.canal, *l["atual"].split("+")}
        if a.publicar:
            SAIDAS.mkdir(parents=True, exist_ok=True)
            relatorio = SAIDAS / f"ajuste_{datetime.now():%Y-%m-%d_%H%M%S}.csv"
            with relatorio.open("w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, linhas[0].keys(), delimiter=";")
                w.writeheader()
                w.writerows(linhas)
            print(f"\nRelatório: {relatorio}")
    parceiros = sorted(parceiros & set(PARCEIROS))

    if not mudancas:
        return print("\nNada a mudar. Nada foi publicado.")
    if not a.publicar:
        return print(f"\nSIMULAÇÃO: nada gravado. Com --publicar: {len(mudancas)} CNPJ(s) ajustado(s); "
                     f"publica o geral e: {', '.join(parceiros)}.")

    gravar_json(PENDENTE, {"cnpjs": mudancas, "parceiros": parceiros})
    arquivo = DASH / "api/_reclassifica.json"
    gravar_json(arquivo, {**json.loads(arquivo.read_text()), **{c: CANAIS[k] for c, k in mudancas.items()}})
    print("\nPublicando o painel geral...")
    publicar_geral()
    conferir_geral(mudancas)
    print("Gerando e publicando as fotos...")
    publicar_fotos(parceiros, copia)
    PENDENTE.unlink()
    print("\nConcluído. Contas de dias ainda sem custo lançado só aparecem nos parceiros após o lançamento.")


def main():
    p = argparse.ArgumentParser(description="Confere e corrige a atribuição de contas no dashboard CAC.")
    p.add_argument("cnpjs", nargs="*")
    p.add_argument("--canal", choices=CANAIS)
    p.add_argument("--arquivo", type=Path, help="arquivo de texto com os CNPJs")
    p.add_argument("--forcar", action="store_true", help="ordem explícita: ajusta mesmo sem lead")
    p.add_argument("--publicar", action="store_true", help="grava e publica (sem isto, só simula)")
    a = p.parse_args()
    (AQUI / "logs").mkdir(exist_ok=True)
    with open(AQUI / "logs/ajuste.lock", "w") as trava:
        try:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
            executar(a)
        except BlockingIOError:
            sys.exit("ERRO: já existe um ajuste rodando. Espere terminar.")
        except Erro as e:
            sys.exit(f"ERRO: {e}")
        except FileNotFoundError as e:
            sys.exit(f"ERRO: arquivo não encontrado: {e.filename}. Confira a pasta do dashboard.")


if __name__ == "__main__":
    main()
