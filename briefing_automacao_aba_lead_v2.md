# Briefing — Automação #2: Recortes da Aba Lead (v2, como foi implementado em 13/10/2026)

> Versão atualizada do briefing original. Marcações: **[MUDOU]** = diferente do original; **[NOVO]** = não estava no original; **[CONFIRMADO]** = ponto em aberto que foi resolvido.
> Script: `~/Desktop/Projetos/automacao-cac/gerar_recortes.py`. Teste: `test_recortes.py`.

## 1. Objetivo
A partir do arquivo "Analitico Leads" (a Aba Lead), gerar três planilhas para subir no CRM interno: Pendências, BKO e Reprovados.

## 2. Operação
- O Bruno envia o arquivo "Analitico Leads - <data>.xlsx" no chat e pede as planilhas.
- O Claude roda o script e devolve o resumo.
- **[MUDOU]** As saídas vão sempre para `~/Downloads`, independentemente de onde está o arquivo de entrada.
- **[NOVO]** Os arquivos da rodada anterior são sobrescritos sem perguntar.

## 3. Entrada
- **[CONFIRMADO]** A planilha de origem tem uma aba (`sheet1`), com cabeçalho na linha 1.
- **[NOVO]** Se houver mais de uma aba, o script usa a primeira que tiver as três colunas.
- As colunas são localizadas pelo nome: `CNPJ_CLIENTE`, `PENDENCIAS`, `STATUS_ABERTURA_CONTA`.
- **[NOVO]** Se faltar alguma das três colunas, o script para com erro dizendo qual falta.
- **[CONFIRMADO]** Na origem, `CNPJ_CLIENTE` vem como **número**. Cerca de 9% dos CNPJs já chegam sem o zero à esquerda (13 dígitos ou menos).

## 4. Saídas

| Arquivo | Filtro | Colunas |
|---|---|---|
| `pendencias.xlsx` | `PENDENCIAS` não vazia | A = CNPJ, B = Pendências |
| `bko.xlsx` | status = `Aguardar atuação manual BKO` | A = CNPJ |
| `reprovados.xlsx` | status = `Desacordo comercial` | A = CNPJ |

- **[CONFIRMADO]** Os textos dos status estão escritos exatamente assim na origem.
- **[CONFIRMADO]** Reprovados é **só** "Desacordo comercial". A contagem manual de 1.616 incluía outros status por engano; o correto é 1.426.
- **[NOVO]** Interpretação de "vazia" em Pendências: célula vazia, ou só com espaços, conta como vazia.

## 5. Regras
1. Status comparado após trim e sem diferenciar maiúsculas de minúsculas (como no original).
2. **[MUDOU]** O CNPJ é gravado como **número**, com formato `0` (sem ",00" e sem notação científica). O original pedia texto. Mudou a pedido do Bruno, para a importação no CRM.
3. **[MUDOU]** O zero à esquerda não é completado. O CNPJ fica como veio da origem, e o próprio CRM corrige para 14 dígitos.
4. A ordem original das linhas é mantida e não há deduplicação (como no original).
5. Filtro com 0 linhas: ALERTA no resumo, e o arquivo não é gerado (como no original).
   - **[NOVO]** Se já existir um arquivo antigo com esse nome em Downloads, o alerta avisa para não usá-lo.

## 6. Resumo ao final
- Para cada arquivo: nome e número de linhas.
- **[NOVO]** Para cada arquivo, também a quantidade de CNPJs com menos de 14 dígitos. É informativo, já que o CRM corrige.
- **[NOVO]** Código de saída 1 quando houver alerta, útil para um futuro agendamento.

Resultado da primeira execução (arquivo de 13/10/2026, com 181.541 linhas):
- `pendencias.xlsx`: 388 linhas
- `bko.xlsx`: 104 linhas
- `reprovados.xlsx`: 1.426 linhas

## 7. Fora de escopo (sem mudança)
- Envio automático para o CRM ou para o portal do C6.
- C6, 2FA e carimbo de leads.

## 8. Ideias para a próxima versão (sugestões, não implementadas)
- Pegar sozinho o "Analitico Leads" mais recente em Downloads, sem precisar mandar o arquivo no chat.
- Colocar a data no nome dos arquivos (ex.: `reprovados_2026-10-13.xlsx`), para manter histórico e evitar sobrescrever.
- Gerar os arquivos assim que um novo "Analitico Leads" aparecer em Downloads.
- Envio direto ao CRM interno, se ele tiver importação por API ou formulário.
