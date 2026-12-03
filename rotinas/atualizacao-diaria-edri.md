# Rotina: atualização diária Edri (planilha enviada ao sócio)

Status: levantamento (etapa 1). Nenhum código escrito. Itens marcados **[a confirmar]** dependem de resposta.
Base: o que foi feito em conversa entre 25/11 e 30/11/2026 (quatro rodadas), mais a leitura de `atribuicao.py`, `coletar_cac.py`, `painel.py`, `PENDENCIAS.md` e `rotinas/atribuicao-contas-edri-hsg.md`. Todos os CNPJs abaixo são fictícios.

## 1. Nome, objetivo, frequência e prazo
- Nome: atualização diária Edri.
- Objetivo: preencher, por dia, a planilha "Atualização diária Edri" (enviada a um dos sócios) com Entradas, Carimbados, Cont. Abertas e Investimento. Conversão% e CAC são fórmulas da própria planilha.
- Frequência: diária, a cada nova exportação de leads e de contas abertas. **[a confirmar]** horário fixo.
- Prazo: **[a confirmar]** (antes de qual horário o sócio precisa receber).
- Mês de referência: o da data de cada coluna. **[a confirmar]** como tratar a virada para dezembro (coorte de dezembro só com última entrada em dezembro? a planilha de dezembro já existe?).

## 2. Entradas

| Entrada | Origem | Colunas usadas | Observação |
|---|---|---|---|
| Leads, Inbound Aliest - EDRI | CSV exportado da planilha | DATA, CNPJ, CARIMBADO (SIM/NÃO) | Data ISO com fuso. Pode ter várias cópias (-2, -3) e linhas "Carregando…" |
| Leads, Edri - Página2 | CSV exportado | DATA/HORA, CNPJ, Retorno P1, P2, GERAL (SIM/NÃO/MEI/vazio) | Data ISO com fuso -05:00. Acumulativo: cada exportação traz tudo desde 12/11 |
| Leads, Edri - Página1 | CSV exportado | DATA (só dia), CNPJ | Citado no `atribuicao-contas-edri-hsg.md`, mas não foi enviado nesta conversa. **[a confirmar]** se ainda existe e se cobre 01 a 05/11 |
| Contas abertas | CSV `Contas_Abertas_-_DD.MM_-_c._abertas` | CNPJ, Data (dd/mm/aaaa) | Menor data por CNPJ. Linhas vazias são descartadas. CNPJ perde zeros à esquerda |
| Gasto do Edri | Planilha BI do mês (`~/Desktop/Aliest`), aba "Diário", linha canal "Inbound Edri", coluna D | valor em R$ do dia | Já é gravada pelo `coletar_cac.py` (coleta do portal do Edri). Reaproveitar `achar_planilha` e `achar_linha` |
| Planilha de destino | "Atualização diária Edri", aba "Atualização diária Edri" | blocos semanais: data no cabeçalho (linhas 10, 19, 28, 37, 46), depois Entradas, Carimbados, Cont. Abertas, Conversão%, Investimento, CAC | Local do arquivo **[a confirmar]** (hoje chega como anexo na conversa) |

Na conversa, a lista de contas por dia ("dia que conta: CNPJ (abriu dd/mm)") era digitada por você. Pela regra abaixo ela sai do cruzamento de leads com contas abertas, então deixa de ser entrada.

## 3. Passo a passo
1. Localizar os arquivos da rodada: leads (Inbound, Página2 e, se existir, Página1), contas abertas e a planilha BI do mês. **[a confirmar]** pasta e critério para escolher o mais recente.
2. Ler os leads, achar a coluna de data (DATA/HORA, DATA) e a de CNPJ, descartar "Carregando…" e linhas sem data (contar e listar).
3. Converter data/hora para São Paulo antes de tirar o dia. Normalizar CNPJ para 14 dígitos.
4. Juntar as fontes e remover duplicatas por (CNPJ, data/hora).
5. Por CNPJ, pegar a última entrada. Entra no mês quem tem a última entrada no mês.
6. Por dia, contar Entradas (CNPJs únicos pela última entrada) e Carimbados (R3).
7. Ler contas abertas, menor data por CNPJ, e classificar cada lead (R2). Contar as contas no dia da última entrada.
8. Ler o gasto diário de "Inbound Edri" no BI.
9. Calcular o Investimento do dia: gasto + Entradas × R$ 1 (R4).
10. Comparar com o que já está na planilha e montar a lista de mudanças e de exceções.
11. Em modo de simulação, só mostrar. Fora dele, fazer backup e gravar nas células do dia. Envio ao sócio continua manual.

## 4. Regras de decisão

- **R1. Entradas = CNPJs únicos pela última entrada, não linhas.** Exemplo: o CNPJ 11111111000111 aparece em 09/11 e em 10/11. Conta só em 10/11. Num caso real isso baixou 09/11 de 136 linhas para 131 e 10/11 de 134 para 126.
- **R2. Conta no dia da última entrada, só se aberta no mesmo dia ou depois.** Exemplo: 22222222000122 entrou em 16/11 e abriu em 24/11. Soma 1 em 16/11, não em 24/11. Se abriu antes da entrada, não conta. Se não está nas contas abertas, "Não abriu". Esta regra já existe em `atribuicao.calcular` e deve ser reaproveitada.
- **R3. Carimbado.** Inbound: coluna CARIMBADO = SIM. Página2: GERAL = SIM; se GERAL estiver vazio, Retorno P1 ou P2 = SIM. MEI não conta. **[a confirmar]** este critério. Ele bate com as suas contagens em alguns dias e não em outros. O GERAL é preenchido depois da entrada, então o valor de um dia sobe com o tempo (num caso real, 10 virou 14 em quatro dias).
- **R4. Investimento = gasto do BI + (Entradas × R$ 1).** Exemplo: 100 entradas e gasto de R$ 300,00 dão R$ 400,00. A planilha grava como fórmula, por exemplo `=C21+300`. Dia sem gasto no BI: deixar o Investimento vazio, nunca zero.
- **R5. Gasto já gravado na planilha é preservado**, mesmo quando o BI mostra outro valor. Exemplo real: a planilha tinha 539,11 e o BI 537,16 no mesmo dia. Em 11 dos 18 dias comparados houve diferença de centavos até R$ 1,40. O script só preenche o gasto de dias que ainda não têm e lista as divergências. **[a confirmar]** se isso vale também para o caso do BI ter sido corrigido de propósito.
- **R6. Dia parcial ou sem cobertura.** O último dia de cada exportação é parcial. Uma janela sem dados é exceção, não zero. Exemplo real: leads sem cobertura entre 15:26 e 17:27 de 12/11 deixaram uma conta daquele dia sem lead correspondente na base. O script mantém o valor já existente na planilha e alerta.
- **R7. Linha sem data.** Linha com CNPJ mas sem DATA/HORA vai para uma lista de revisão manual e não é contada. Exemplo real: duas linhas assim apareceram em 27/11 e 28/11, uma delas carimbada. **[a confirmar]** se devem entrar por posição na exportação.
- **R8. Células já preenchidas.** Hoje Entradas, Carimbados e Cont. Abertas são recalculados e o Investimento é preservado (R5). **[a confirmar]** se o script também deve sobrescrever Entradas e Carimbados de dias antigos, ou só preencher vazios e listar diferenças.

Erros e exceções que já aconteceram:
- **E1. Página1 ausente.** 01 a 05/11 ficaram sem leads na base.
- **E2. Carga em lote.** Cerca de 40 leads entraram em poucos segundos às 07:25 de 13/11, e o dia passou de 57 (planilha manual) para 143. Não sei se são leads reais ou carga retroativa. O script só pode sinalizar picos.
- **E3. Contas listadas à mão que a base não reproduz.** Duas contas da lista digitada não aparecem no cruzamento: uma de lead que entrou na janela sem dados, e outra cujo CNPJ não está em nenhuma fonte de leads. O script deve listar o que a lista manual traria a mais, não contar sozinho.
- **E4. Arquivo de contas defasado.** Com contas abertas só até 25/11, a data de abertura de contas de 27 a 29/11 não podia ser confirmada. O script deve avisar a data da última conta e marcar dias recentes como "sujeitos a subir".
- **E5. Divergência gasto BI x planilha** (R5).
- **E6. Nome do arquivo e colunas.** Já tratado em `atribuicao.py` (alerta quando falta CNPJ ou data).

## 5. Saídas
- **Gravação** (somente fora do modo simulação): Entradas, Carimbados, Cont. Abertas e Investimento (fórmula `=<célula de Entradas>+<gasto>`) de cada dia, na aba "Atualização diária Edri". Células alteradas em amarelo, como hoje. Conversão%, CAC e acumulado mensal continuam por fórmula.
- **Relatório de conferência** (xlsx ou tabela no painel): para cada dia, valor anterior x valor novo, origem do gasto (planilha ou BI) e a lista de exceções (R5 a R7, E2 a E4). Formato igual ao das abas "Alterações" e "Conferência da lista" que já usamos.
- **Cópia de segurança** da planilha antes de gravar, e registro em `logs/` da rodada (quem, quando, o que mudou).
- Nada é enviado ao sócio.

## 6. Automatizável x manual

Automatizável (regras escritas):
- Leitura, normalização, fuso, deduplicação, cruzamento, classificação e contagens (R1, R2, R3).
- Gasto do BI e cálculo do Investimento (R4, R5).
- Comparar com a planilha e listar exceções.

Continua manual:
- **Baixar as exportações de leads e contas**, salvo se o Drive for automatizado **[a confirmar]**.
- **Decidir sobre linhas sem data** (R7), **picos de lote** (E2) e **contas que só a lista manual traz** (E3).
- **Escolher o critério de carimbado** (R3) enquanto não for confirmado.
- **Enviar a planilha ao sócio.**

## 7. Riscos
- **Gravar duplicado ou no dia errado.** Rodar duas vezes soma de novo se a gravação for incremental. Mitigação: gravar valor absoluto por dia e dar uma chave por rodada.
- **Sobrescrever um valor corrigido à mão.** Mitigação: backup, relatório de diferenças e simulação por padrão.
- **Exportação parcial tratada como completa**: leads e contas subestimados (R6, E4).
- **Fuso:** lead no dia errado perto da meia-noite.
- **Planilha aberta no Excel** ou fora do lugar: o script deve parar com mensagem em português e não gravar.
- **Apagar dados:** o script não apaga nada, só altera as células da lista acima.
- **Credenciais:** nenhuma nova. O gasto vem do BI já coletado pelo `coletar_cac.py`.

## 8. Reaproveitamento no projeto (para a etapa 2)
- `atribuicao.py`: leitura de CSV, CNPJ, fuso, última entrada, contas abertas e classificação. Falta só extrair as colunas de carimbado, que ele ainda não lê. Para não alterar o arquivo existente, o novo script importa e estende.
- `coletar_cac.py`: `achar_planilha`, `achar_linha`, `MESES`, `PASTA_PLANILHA` e o padrão de simulação e backup.
- `painel.py`: o card seguiria o padrão do card "Contas por lead (EDRI e HSG)", com envio de arquivos, tabela de mudanças e botões Simular e Gravar. Nesta etapa só descrevo o card, sem alterar o painel.

## 9. Perguntas para aprovação
1. Frequência e prazo da rotina?
2. Em qual pasta ficam os arquivos (leads, contas, planilha "Atualização diária Edri") e como escolher o mais recente?
3. Critério de Carimbado: GERAL = SIM, com P1/P2 quando GERAL estiver vazio, está certo? MEI conta?
4. A Página1 ainda existe? Preciso dela para 01 a 05/11?
5. Para dias antigos, sobrescrever Entradas e Carimbados ou só preencher vazios e listar diferenças?
6. Gasto: manter sempre o valor da planilha mesmo quando o BI diverge?
7. Linha sem data (R7): contar por posição ou deixar sempre para revisão manual?
8. Virada de mês: a planilha de dezembro já existe? Cada coluna usa a coorte do próprio mês?
9. O download das exportações continua manual?
10. A lista digitada de contas deixa de ser usada, com divergências listadas à parte (E3)?
