"""Leva o custo da planilha BI para o painel geral e os painéis de parceiros.
Regras: rotinas/atualizacao-dados-financeiros.md.

Uso:
  .venv/bin/python atualizar_financeiro.py                      # simula: mostra o que muda, não grava
  .venv/bin/python atualizar_financeiro.py --previa p.html      # simula e salva o index.html resultante
  .venv/bin/python atualizar_financeiro.py --publicar           # grava e publica
  .venv/bin/python atualizar_financeiro.py --publicar --republicar   # publica mesmo sem custo novo
"""
import argparse
import ast
import calendar
import fcntl
import hashlib
import json
import operator
import re
import shutil
import sys
import time
from datetime import date, datetime, timedelta

import openpyxl

import ajuste_atribuicao as aj
import coletar_cac as cac

Erro = aj.Erro
PENDENTE = aj.AQUI / "logs/financeiro_pendente.json"
CANAIS = ("Rooster", "Inbound Edri", "HSG", "RCS", "Repesca")
DIAS_DO_AVISO = 7  # ponytail: quanto tempo uma divergência fica visível no painel
INICIO, FIM = "<!--AVISOS-FINANCEIROS-->", "<!--/AVISOS-FINANCEIROS-->"
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def br(dia):
    return f"{dia[8:10]}/{dia[5:7]}"


def reais(v):
    return f"R$ {v:,.2f}".translate(str.maketrans(",.", ".,"))


# ---------- planilha ----------

def conta(no):
    if isinstance(no, ast.Constant) and isinstance(no.value, (int, float)):
        return no.value
    if isinstance(no, ast.BinOp) and type(no.op) in OPS:
        return OPS[type(no.op)](conta(no.left), conta(no.right))
    raise ValueError


def numero(valores, formulas, ref):
    """Número da célula; 0 se vazia. Fórmula sem valor salvo só é resolvida se for conta simples."""
    v, f = valores[ref].value, formulas[ref].value
    if isinstance(v, (int, float)):
        return float(v)
    if f in (None, ""):
        return 0.0
    try:
        return float(conta(ast.parse(str(f).lstrip("="), mode="eval").body))
    except (ValueError, SyntaxError):
        raise Erro(f"Célula {valores.title}!{ref} não tem número ({f}). Abra a planilha no Excel, salve e rode de novo.")


def ler_planilha(caminho):
    """{dia: {canal: valores}}. Canal em branco fica de fora."""
    if caminho.with_name("~$" + caminho.name).exists():
        raise Erro(f"A planilha {caminho.name} está aberta no Excel. Salve, feche e rode de novo.")
    wv, wf = openpyxl.load_workbook(caminho, data_only=True), openpyxl.load_workbook(caminho)
    dias = {}
    ws, fs = wv["Diário"], wf["Diário"]
    for r in range(4, ws.max_row + 1):
        data, canal = ws.cell(r, 1).value, ws.cell(r, 2).value
        if not isinstance(data, datetime) or canal not in CANAIS:
            continue
        dia = dias.setdefault(data.strftime("%Y-%m-%d"), {})
        n = lambda col: numero(ws, fs, f"{col}{r}")
        total = lambda base, unit: round(n(base) * (n(unit) if n(base) else 0), 2)
        if canal == "Rooster":
            v = {"br": total("D", "E"), "usd": total("I", "J"), "remun": round(n("L"), 2)}
            if any(v.values()):
                dia[canal] = {"custo": round(sum(v.values()), 2), **v}
        elif total("D", "E"):
            dia[canal] = {"custo": total("D", "E"), **({"base": int(n("D"))} if canal == "RCS" else {})}
    ws, fs = wv["Repesca Diária"], wf["Repesca Diária"]
    for r in range(4, ws.max_row + 1):
        data = ws.cell(r, 1).value
        if isinstance(data, datetime) and numero(ws, fs, f"B{r}"):
            custo = round(numero(ws, fs, f"B{r}") * numero(ws, fs, f"C{r}"), 2)
            dias.setdefault(data.strftime("%Y-%m-%d"), {})["Repesca"] = {"custo": custo}
    return dias


# ---------- bloco CUSTO_MANUAL do index.html ----------

def fecha(texto, abre):
    """Posição logo depois da chave que fecha a aberta em `abre`."""
    nivel = 0
    for i in range(abre, len(texto)):
        nivel += {"{": 1, "}": -1}.get(texto[i], 0)
        if not nivel:
            return i + 1
    raise Erro("O CUSTO_MANUAL do index.html está com chaves desbalanceadas.")


def bloco(html):
    i = html.find("const CUSTO_MANUAL={")
    if i < 0:
        raise Erro("Não achei o CUSTO_MANUAL no index.html.")
    return i, fecha(html, html.index("{", i))


def trecho_do_dia(html, dia):
    i, f = bloco(html)
    m = re.compile(rf"\n '{dia}':\{{").search(html, i, f)
    return (m.start(), fecha(html, m.end() - 1)) if m else None


def trecho_do_canal(texto, canal):
    m = re.search(rf"(?:'{re.escape(canal)}'|(?<![\w']){re.escape(canal)}):\{{", texto)
    return (m.start(), fecha(texto, m.end() - 1)) if m else None


def ler_item(texto):
    def n(rx):
        m = re.search(rx, texto)
        return float(m[1]) if m else 0.0
    return {"custo": n(r"custo:([\d.]+)"), "br": n(r"br ?:\{campanha:([\d.]+)"),
            "usd": n(r"usd ?:\{campanha:([\d.]+)"), "remun": n(r"remun:([\d.]+)"), "base": int(n(r"base:(\d+)")),
            "plataforma": n(r"plataforma:([\d.]+)"), "leads": int(n(r"leads:(\d+)")),
            "carimbados": int(n(r"carimbados:(\d+)"))}


def lancados(html, dia):
    t = trecho_do_dia(html, dia)
    if not t:
        return {}
    texto, itens = html[t[0]:t[1]], {}
    for canal in CANAIS:
        c = trecho_do_canal(texto, canal)
        if c:
            itens[canal] = ler_item(texto[c[0]:c[1]])
    return itens


def escrever_item(canal, v):
    if canal == "Rooster":
        return (f"Rooster:{{custo:{v['custo']:.2f},base:0,det:{{\n    br :{{campanha:{v['br']:.2f}}},"
                f"usd:{{campanha:{v['usd']:.2f}}},remun:{v['remun']:.2f}}}}}")
    if canal == "Inbound Edri":
        return (f"'Inbound Edri':{{custo:{v['custo']:.2f},base:0,det:{{plataforma:{v['plataforma']:.2f},"
                f"leads:{v['leads']},carimbados:{v['carimbados']}}}}}")
    if canal == "HSG":
        return f"HSG:{{custo:{v['custo']:.2f},base:0,det:{{carimbados:{v['carimbados']}}}}}"
    if canal == "RCS":
        return f"RCS:{{custo:{v['custo']:.2f},base:{v['base']}}}"
    return f"Repesca:{{custo:{v['custo']:.2f}}}"


def gravar_item(html, dia, canal, v):
    """Troca só o item do canal no dia (nunca duplica); cria o dia na ordem se não existir."""
    novo = escrever_item(canal, v)
    t = trecho_do_dia(html, dia)
    if t:
        texto = html[t[0]:t[1]]
        c = trecho_do_canal(texto, canal)
        if c:
            texto = texto[:c[0]] + novo + texto[c[1]:]
        else:
            corpo = texto[:-1].rstrip().rstrip(",")
            texto = corpo + ("" if corpo.endswith("{") else ",\n  ") + novo + "}"
        return html[:t[0]] + texto + html[t[1]:]
    i, f = bloco(html)
    depois = next((m for m in re.compile(r"\n '(\d{4}-\d\d-\d\d)':\{").finditer(html, i, f) if m[1] > dia), None)
    entrada = f"\n '{dia}':{{{novo}}},"
    if depois:
        # comentários logo acima do dia seguinte continuam com ele
        pos = depois.start()
        while html[html.rfind("\n", 0, pos) + 1:pos].startswith("//"):
            pos = html.rfind("\n", 0, pos)
        return html[:pos] + entrada + html[pos:]
    antes = html[:f - 1].rstrip()
    return antes + ("" if antes.endswith((",", "{")) else ",") + entrada + "\n" + html[f - 1:]


# ---------- regras ----------

def fechado_ate(manual_ate):
    """Último mês inteiro coberto pelo MANUAL_ATE do cac.js é mês fechado."""
    d = date.fromisoformat(manual_ate)
    if d.day != calendar.monthrange(d.year, d.month)[1]:
        d = d.replace(day=1) - timedelta(days=1)
    return d.isoformat()


def aplicar(html, planilha, leads, fechado, ontem):
    """leads = {"edri": {dia: n} | None, "carimb": ..., "hsg": ...}; None = fonte fora do ar.
    Devolve (html novo, relatório)."""
    rel = {"mudancas": [], "divergencias": [], "faltando": {}, "fechado": [], "decidir": []}
    for dia in sorted(d for d in planilha if d <= ontem):
        da_planilha, no_painel = planilha[dia], lancados(html, dia)
        if not da_planilha and not no_painel:
            if dia > fechado:
                rel["faltando"].setdefault("Todos os canais", []).append(br(dia))
            continue
        if dia <= fechado:
            for canal, v in da_planilha.items():
                antigo = no_painel.get(canal, {})
                valor = antigo.get("plataforma" if canal == "Inbound Edri" else "custo", 0)
                if abs(valor - v["custo"]) > 0.01:
                    rel["fechado"].append(f"{br(dia)} {canal}: planilha {reais(v['custo'])}, painel {reais(valor)}")
            continue
        for canal in CANAIS:
            v, antigo = da_planilha.get(canal), no_painel.get(canal)
            if not v:
                rel["faltando"].setdefault(canal, []).append(br(dia))
                if antigo and (canal != "Inbound Edri" or antigo["plataforma"]):
                    rel["decidir"].append(f"{br(dia)} {canal}: está no painel e vazio na planilha. Mantive o do painel.")
            if canal == "Rooster" and v:
                partes = [n for n in ("br", "usd", "remun") if not v[n]]
                if partes:
                    nomes = {"br": "BR", "usd": "USD", "remun": "remuneração"}
                    rel["faltando"].setdefault("Rooster " + "/".join(nomes[p] for p in partes), []).append(br(dia))
                # parte que sumiu da planilha não apaga o que já está no painel
                if antigo:
                    v = {**v, **{p: antigo[p] for p in partes}}
                    v["custo"] = round(v["br"] + v["usd"] + v["remun"], 2)
            if canal == "Inbound Edri":
                base = antigo or {"plataforma": 0.0, "leads": 0, "carimbados": 0, "custo": 0.0}
                novo = {"plataforma": v["custo"] if v else base["plataforma"]}
                for chave, fonte in (("leads", "edri"), ("carimbados", "carimb")):
                    achado = leads[fonte].get(dia, 0) if leads[fonte] is not None else None
                    if achado is None or (not achado and base[chave]):
                        rel["decidir"].append(f"{br(dia)} Edri: sem {chave} na planilha de leads. Fica {base[chave]}.")
                        achado = base[chave]
                    novo[chave] = achado
                novo["custo"] = round(novo["plataforma"] + novo["leads"], 2)  # R$ 1 por lead
                if not antigo and not novo["custo"]:
                    continue
                v = novo
            elif canal == "HSG":
                if not v and not antigo:
                    continue
                if leads["hsg"] is not None:
                    carimbados = leads["hsg"].get(dia, 0) or (antigo or {}).get("carimbados", 0)
                else:
                    carimbados = (antigo or {}).get("carimbados", 0)
                    rel["decidir"].append(f"{br(dia)} HSG: carimbados não lidos. Fica {carimbados}.")
                v = {"custo": v["custo"] if v else antigo["custo"], "carimbados": carimbados}
            if not v:
                continue
            if antigo and escrever_item(canal, antigo) == escrever_item(canal, v):
                continue
            html = gravar_item(html, dia, canal, v)
            rel["mudancas"].append(f"{br(dia)} {canal}: {reais(antigo['custo']) if antigo else 'novo'}"
                                   f" -> {reais(v['custo'])}")
            # divergência = valor DA PLANILHA diferente do publicado (lead que entrou depois não conta)
            campos = {"Rooster": ("br", "usd", "remun"), "Inbound Edri": ("plataforma",)}.get(canal, ("custo",))
            if antigo and any(antigo[c] and abs(antigo[c] - v[c]) > 0.01 for c in campos):
                rel["divergencias"].append(f"{br(dia)} {canal}: de {reais(antigo['custo'])} para {reais(v['custo'])}")
    return html, rel


def avisos(html, rel, hoje):
    """Grava o aviso visível no painel geral. Sem nada a avisar, o bloco sai."""
    i, f = html.find(INICIO), html.find(FIM)
    guardadas = []
    if i >= 0:
        m = re.search(r"const A=(\{.*?\});\n", html[i:f])
        guardadas = json.loads(m[1])["divergencias"] if m else []
        html = html[:i] + html[f + len(FIM) + 1:]
    limite = (date.fromisoformat(hoje) - timedelta(days=DIAS_DO_AVISO)).isoformat()
    divergencias = [d for d in guardadas if d[0] > limite]
    divergencias += [[hoje, t] for t in rel["divergencias"] if [hoje, t] not in divergencias]
    faltando = [f"{c} sem custo: {', '.join(d)}" for c, d in rel["faltando"].items()]
    if not divergencias and not faltando:
        return html
    dados = json.dumps({"divergencias": divergencias, "faltando": faltando}, ensure_ascii=False).replace("<", "\\u003c")
    js = f"""{INICIO}
<script>
(()=>{{
const A={dados};
const el=document.createElement('div');
el.style.cssText='margin:12px 0;padding:10px 14px;border:1px solid var(--warn);border-radius:8px;background:var(--panel);color:var(--hi);font-size:13px;line-height:1.6';
const linhas=[...A.divergencias.map(d=>'Valor corrigido em '+d[0].slice(8)+'/'+d[0].slice(5,7)+': '+d[1]),...A.faltando];
const d=document.createElement('details'),s=document.createElement('summary');
s.textContent='Avisos de custo ('+linhas.length+')';s.style.cssText='cursor:pointer;color:var(--warn)';d.appendChild(s);
for(const t of linhas){{const p=document.createElement('div');p.textContent=t;d.appendChild(p);}}
el.appendChild(d);
document.querySelector('.nav').insertAdjacentElement('afterend',el);
}})();
</script>
{FIM}
"""
    corpo = html.rindex("</body>")
    return html[:corpo] + js + html[corpo:]


# ---------- fontes ----------

def ler_fontes_de_leads():
    """Cada fonte é independente: se uma cair, as outras valem."""
    sys.path.insert(0, str(aj.DASH))
    import edri_custo as e
    saida = {"edri": None, "carimb": None, "hsg": None}
    try:
        leads, carimb = e.nova_por_dia()
        if not leads:
            raise ValueError("veio vazia")
        leads.update(e.ENTRADAS_CONF)
        saida.update(edri=leads, carimb=carimb)
    except (Exception, SystemExit) as erro:
        print(f"AVISO: planilha de leads do Edri não respondeu ({erro}). Publico só o custo.")
    try:
        saida["hsg"] = e.carimbados_hsg() or None
    except (Exception, SystemExit) as erro:
        print(f"AVISO: aba HSG não respondeu ({erro}). Publico só o custo.")
    return saida


def ler_planilhas(fechado, ontem):
    """Último mês fechado (só para avisar) e todos os abertos até ontem."""
    mes, dias = date.fromisoformat(fechado).replace(day=1), {}
    while mes <= ontem:
        caminho = cac.achar_planilha(mes)
        if caminho:
            dias.update(ler_planilha(caminho))
            print(f"Planilha lida: {caminho.name}")
        elif mes.isoformat() > fechado:
            raise Erro(f"Não achei a planilha de {cac.MESES[mes.month - 1]}/{mes.year} em {cac.PASTA_PLANILHA}.")
        mes = (mes + timedelta(days=32)).replace(day=1)
    return dias


# ---------- publicação ----------

def conferir_javascript(caminho):
    codigo = ("const s=require('fs').readFileSync(process.argv[1],'utf8');"
              "for(const m of s.matchAll(/<script(?![^>]*(src=|json))[^>]*>([\\s\\S]*?)<\\/script>/g))new Function(m[2])")
    ruim, saida = aj.rodar([aj.node(), "-e", codigo, str(caminho)], aj.DASH)
    if ruim:
        raise Erro("O index.html ficaria com erro de JavaScript.\n" + saida[-600:])


def juntar_foto(antes, depois):
    """Foto nova degradada: mantém leads/UF antigos e atualiza só custo, contas e detalhe."""
    dias = dict(depois["dias"])
    for dia, velho in antes["dias"].items():
        novo = depois["dias"].get(dia, {})
        dias[dia] = {**velho, **{k: novo[k] for k in ("custo", "contas", "det") if k in novo}}
    return {**depois, "dias": dict(sorted(dias.items()))}


def publicar_fotos(copia):
    """Devolve a lista do que ficou pendente."""
    for _ in range(2):  # aquece o cache: a 1ª chamada depois do deploy vem velha
        for api in ("api/c6", "api/cac"):
            aj.baixar(aj.url(aj.GERAL, api))
    _, log = aj.rodar([aj.node(), "dev/gerar_fotos.js"], aj.DASH)
    print(log.strip())
    pendencias = []
    for p in aj.PARCEIROS:
        destino = aj.DASH / p / "dados.json"
        if not re.search(rf"^{p}: OK", log, re.M):
            shutil.copy2(copia / f"{p}_dados.json", destino)
            pendencias.append(f"{p}: a foto falhou, não publiquei")
            continue
        antes, depois = json.loads((copia / f"{p}_dados.json").read_text()), json.loads(destino.read_text())
        motivo = aj.foto_degradada(antes, depois, log)
        if motivo:
            destino.write_text(json.dumps(juntar_foto(antes, depois), ensure_ascii=False, separators=(",", ":")))
            pendencias.append(f"{p}: {motivo}; publiquei o custo novo e mantive leads/UF anteriores")
        arquivos = {n: (aj.DASH / p / n).read_bytes() for n in ("index.html", "dados.json")}
        projeto = f"dashboard-{p}-aliest"
        aj.publicar_pasta(projeto, {**arquivos, "vercel.json": b"{}"})
        aj.conferir_publicado(projeto, arquivos)
    return pendencias


def impressao(caminho):
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


def backup():
    pasta = aj.DASH / "backups" / f"financeiro_{datetime.now():%Y-%m-%d_%H%M%S}"
    pasta.mkdir(parents=True)
    for nome in ("index.html", "api/_inbound-reserva.json", *(f"{p}/dados.json" for p in aj.PARCEIROS)):
        shutil.copy2(aj.DASH / nome, pasta / nome.replace("api/", "").replace("/", "_"))
    print(f"Backup: {pasta}")
    return pasta


def mostrar(rel):
    titulos = {"mudancas": "VÃO MUDAR", "divergencias": "DIVERGÊNCIAS (aplicadas e avisadas no painel)",
               "fechado": "MÊS FECHADO, NÃO ALTERADO", "decidir": "PARA VOCÊ CONFERIR"}
    for chave, titulo in titulos.items():
        if rel[chave]:
            print(f"\n{titulo} ({len(rel[chave])})")
            print("\n".join(f"  {t}" for t in rel[chave]))
    if rel["faltando"]:
        print("\nSEM CUSTO NA PLANILHA")
        print("\n".join(f"  {c}: {', '.join(d)}" for c, d in rel["faltando"].items()))


def executar(a):
    index = aj.DASH / "index.html"
    pendente = json.loads(PENDENTE.read_text()) if PENDENTE.exists() else None
    if a.publicar:
        retomando = pendente and pendente["index"] == impressao(index)
        if not retomando:
            aj.index_igual_ao_publicado()
        aj.contas_da_planilha()  # publicar com a CAC Diário fora do ar deixa o painel sem dados
    hoje = date.today()
    ontem = hoje - timedelta(days=1)
    fechado = fechado_ate(aj.constante((aj.DASH / "api/cac.js").read_text(), "MANUAL_ATE"))
    planilha = ler_planilhas(fechado, ontem)
    original = index.read_text(encoding="utf-8")
    novo, rel = aplicar(original, planilha, ler_fontes_de_leads(), fechado, ontem.isoformat())
    novo = avisos(novo, rel, hoje.isoformat())
    mostrar(rel)

    if a.previa:
        if a.previa.resolve() == index.resolve():
            raise Erro("--previa não pode ser o index.html oficial.")
        a.previa.write_text(novo, encoding="utf-8")
        conferir_javascript(a.previa.resolve())
        print(f"\nPrévia salva em {a.previa}")
    if not a.publicar:
        return print("\nSIMULAÇÃO: nada gravado nem publicado." if novo != original else "\nNada a mudar.")
    if novo == original and not pendente and not a.republicar:
        return print("\nNada novo. Nada foi publicado.")

    copia = backup()
    index.write_text(novo, encoding="utf-8")
    try:
        conferir_javascript(index)
    except Erro:
        shutil.copy2(copia / "index.html", index)
        raise
    aj.gravar_json(PENDENTE, {"index": impressao(index), "quando": time.strftime("%Y-%m-%d %H:%M")})
    ruim, saida = aj.rodar([aj.node(), "dev/gerar_reserva.js"], aj.DASH)
    print("Reserva de leads: " + (saida.strip() if not ruim else "não atualizou, uso a cópia anterior"))
    print("\nPublicando o painel geral...")
    aj.publicar_geral()
    print("Gerando e publicando as fotos...")
    sobrou = publicar_fotos(copia)
    if sobrou:
        print("\nPENDENTE (rode de novo com --publicar mais tarde):\n" + "\n".join(f"  {s}" for s in sobrou))
        sys.exit(1)
    PENDENTE.unlink()
    print("\nConcluído.")


def main():
    p = argparse.ArgumentParser(description="Atualiza os dados financeiros dos painéis de CAC.")
    p.add_argument("--publicar", action="store_true", help="grava e publica (sem isto, só simula)")
    p.add_argument("--republicar", action="store_true", help="publica mesmo sem custo novo")
    p.add_argument("--previa", type=aj.Path, help="salva o index.html resultante neste arquivo")
    a = p.parse_args()
    (aj.AQUI / "logs").mkdir(exist_ok=True)
    # mesma trava do ajuste de atribuição: os dois publicam o mesmo painel
    with open(aj.AQUI / "logs/ajuste.lock", "w") as trava:
        try:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
            executar(a)
        except BlockingIOError:
            sys.exit("ERRO: já existe uma publicação rodando. Espere terminar.")
        except Erro as e:
            sys.exit(f"ERRO: {e}")
        except FileNotFoundError as e:
            sys.exit(f"ERRO: arquivo não encontrado: {e.filename}. Confira a pasta do dashboard.")


if __name__ == "__main__":
    main()
