"""Datas da repesca do dia (IT-INT-001 v1.0, mais o D3)."""
from datetime import timedelta

import coletar_cac as cac

SAFRAS = (2, 3, 4, 6, 9)


def util(d):
    # além dos nacionais, a Aliest também não trabalha no Carnaval nem em Corpus Christi
    return d.weekday() < 5 and d not in cac.feriados(d.year)


def datas(d0):
    """{n: [data]} contando n dias úteis para trás. Segunda leva o domingo; sexta leva o sábado."""
    saida, d, n = {}, d0, 0
    while n < max(SAFRAS):
        d -= timedelta(days=1)
        if util(d):
            n += 1
            if n in SAFRAS:
                extra = {0: -1, 4: 1}.get(d.weekday())
                saida[n] = [d] + ([d + timedelta(days=extra)] if extra else [])
    return saida


def mensagem(d0):
    linhas = [f"D{n} - " + " e ".join(f"{d:%d/%m}" for d in ds) for n, ds in datas(d0).items()]
    return "\n".join([f"Repesca - {d0:%d/%m}", ""] + linhas)
