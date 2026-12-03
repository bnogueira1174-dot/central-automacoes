# Rotina: atualização dos dados financeiros nos painéis de CAC

Status: levantamento (etapa 1). Nenhum código escrito. Itens marcados **[a confirmar]** dependem de resposta.
Base: o que foi feito em conversa entre 16/11 e 03/12/2026, mais a leitura de `coletar_cac.py`, `ajuste_atribuicao.py`, `atualiza_custo.py`, `edri_custo.py`, `dev/gerar_reserva.js`, `dev/gerar_fotos.js` e `api/cac.js`.

## 1. Nome, objetivo, frequência e prazo

- Nome: atualização dos dados financeiros.
- Objetivo: levar o custo diário da planilha `BI_Aquisicao_Diario` para o painel geral e para os três painéis de parceiros (HSG, Edri, Rooster), publicados na Vercel.
- Frequência: em dias úteis, para o dia anterior. Na segunda e depois de feriado, todos os dias que faltam.
- Prazo: **[a confirmar]**.

Cadeia: `coletar_cac.py` (preenche a planilha BI, já automático) → você confere e completa a planilha → **esta rotina** (lança, publica, confere).

## 2. Entradas

Pasta do dashboard: `~/Desktop/Aliest/Dashboard CAC Aliest` (abaixo, `DASH`).

### 2.1 Planilha BI do mês
`~/Desktop/Aliest/BI_Aquisicao_Diario_<mês>_<ano>.xlsx`. Às vezes chegou por `~/Downloads`.

Aba `Diário` (cabeçalho na linha 3, dados a partir da 4, uma linha por dia e canal: Rooster, Inbound Edri, HSG, RCS):

| Coluna | Conteúdo | Uso |
|---|---|---|
| A | Data | dia |
| B | Canal | chave |
| D | Base BR / valor do canal | Rooster: campanha BR (com custo unitário). Edri: plataforma. HSG: valor. RCS: quantidade disparada |
| F | Custo Total | total do canal |
| I, K | Base USD, Custo Total | campanha USD da Rooster |
| L | Remuneração Rooster | costuma ser fórmula, ex.: `=11757+12543` |
| M | Custo Total | total da Rooster |

Aba `Repesca Diária`: Data, Disparos entregues, Custo unit., Custo Total.
As abas `Instruções` e `Resumo` não são usadas. Lemit e Campanhas existiam até novembro e não existem em dezembro.

### 2.2 Planilhas de leads (Google, leitura por link, sem senha)
- Inbound Aliest, aba `EDRI`: A data/hora com fuso, B CNPJ, E carimbado, G data.
- Inbound Aliest, aba `HSG`: A data/hora de Brasília, B CNPJ, F CARIMBADO.
- Planilha nova do Edri (usada de 12/11 em diante): CNPJ, RAZAO, TELEFONE, DATA (dd/mm/aaaa), C6 (SIM, NÃO, MEI).

### 2.3 Planilha Geral (Google)
Aba `CAC Diário`: A, B CNPJ, C data, D F.P., E consultor. É lida pelo painel (`api/cac.js`), não pela rotina de custo. A rotina só precisa que ela responda antes de publicar.

### 2.4 Arquivos do dashboard
- `index.html`: bloco `const CUSTO_MANUAL={...};` (destino do custo).
- `api/*.js` e `api/*.json`, `vercel.json`, `package.json`, `package-lock.json`: pacote do painel geral.
- `hsg/`, `edri/`, `rooster/`: `index.html` e `dados.json`.

### 2.5 Credenciais
Nenhuma senha nova. A publicação usa o login já salvo da CLI da Vercel (`~/.vercel/auth.json`), que não está no Keychain. **[a confirmar]** se isso é aceitável.

## 3. Passo a passo

1. Achar a planilha BI e confirmar que ela não está aberta no Excel (leitura salva em disco).
2. Comparar a planilha com o `CUSTO_MANUAL` (`atualiza_custo.py`): lista dias NOVO e DIVERGE.
3. Testar se a CAC Diário responde. Se não responder, não publicar.
4. Conferir se o `index.html` publicado é igual ao da pasta (ninguém publicou por fora).
5. Fazer backup de `index.html`, `api/_inbound-reserva.json` e dos três `dados.json`.
6. Gravar os dias no `CUSTO_MANUAL`. **Hoje este passo é feito à mão por mim; é o principal a escrever no script.**
7. Rodar `edri_custo.py` (soma R$ 1 por lead ao Edri e grava carimbados de Edri e HSG).
8. Atualizar a reserva de leads (`node dev/gerar_reserva.js`).
9. Validar: JavaScript do `index.html` sem erro, `cac.js` e `c6.js` carregam, sem a marca `PREVIEW LOCAL`.
10. Publicar o painel geral a partir de uma pasta temporária.
11. Chamar `/api/c6` e `/api/cac` duas vezes (o cache da borda entrega cópia antiga na primeira).
12. Gerar as fotos (`node dev/gerar_fotos.js`).
13. Conferir cada foto contra a anterior e contra o geral.
14. Publicar os três painéis (só `index.html` e `dados.json`).
15. Conferir o que está no ar.
16. Copiar os arquivos alterados para `~/Desktop/Dashboard CAC Aliest`.

Formato de um dia no `CUSTO_MANUAL`:

```
 '2026-12-02':{Rooster:{custo:47617.90,base:0,det:{br:{campanha:13124.25},usd:{campanha:10193.65},remun:24300.00}},
  'Inbound Edri':{custo:518.00,base:0,det:{plataforma:415.00,leads:103,carimbados:18}},
  HSG:{custo:313.05,base:0,det:{carimbados:0}},RCS:{custo:661.20,base:8163}},
```

## 4. Regras de decisão

- **R1. Custo da Rooster** = campanha BR + campanha USD + remuneração. Exemplo de 02/12: 13.124,25 + 10.193,65 + 24.300,00 = 47.617,90.
- **R2. Dia sem Rooster não é lançado** (normalmente é o dia de hoje). Exceção real: em 27/11 um dia passado veio sem Rooster; lançamos só HSG e leads do Edri e completamos depois. **[a confirmar]** se o script deve fazer isso sozinho ou só listar o dia.
- **R3. Edri** = plataforma (planilha BI) + R$ 1 por lead do dia. Exemplo: 415,00 + 103 = 518,00.
- **R4. HSG** = valor da planilha. Os carimbados entram só no detalhe, não no custo.
- **R5. RCS** = base × 0,081. Exemplo: 8.163 × 0,081 = 661,20.
- **R6. Repesca** = disparos × 0,35, no mesmo dia. Sem valor, o item é omitido e entra depois.
- **R7. Canal em branco é omitido, nunca gravado como zero.**
- **R8. Lemit** não tem custo desde 18/11. Não lançar nos dias novos.
- **R9. Lead do Edri:** de 12/11 em diante vem da planilha nova. De 12 a 22/11 valem as entradas da sua conferência (fixas no `edri_custo.py`).
- **R10. Carimbado:** CNPJ contado uma vez, no dia da primeira entrada, quando essa linha diz SIM. Na planilha nova, CNPJs únicos com SIM por dia.
- **R11. Meses fechados não mudam.** Outubro está congelado no `index.html`; novembro está fixado pelos arquivos manuais. Divergência nesses meses vai para a lista de decisão. **[a confirmar]**.
- **R12. Valor muito fora do padrão** vai para revisão. Você já pediu para desconfiar quando o dia da Rooster não fica perto de R$ 30 mil, mas dezembro teve 62.592,70 e 47.617,90. **[a confirmar]** a faixa.
- **R13. Painel de parceiro nunca é publicado** vazio, com FALHOU, com menos dias, ou com `novos`/`uf` zerados em dia que tinha valor.

Erros e exceções que já aconteceram:

- **E1. Google com 429 ou resposta de vários minutos.** A regra Edri/HSG desligava e contas iam para a Rooster (num caso, Edri de 38 para 25 e HSG de 22 para 9). Hoje há a reserva de leads.
- **E2. Foto "OK" mas degradada (03/12):** sem a planilha de parceiros, `gerar_fotos.js` imprimiu OK e tirou `novos` e `uf`.
- **E3. `edri_custo.py` falha inteiro** quando a aba EDRI antiga dá 429, mesmo que só precise da planilha nova.
- **E4. Cache antigo na foto:** contas do dia anterior ficaram fora.
- **E5. Publicação da pasta errada (24/11):** a troca de pasta falhou e o deploy saiu da pasta do projeto.
- **E6. Arquivo esquecido no pacote (25/11):** `/api/cac` passou a dar erro 500.
- **E7. Célula quebrada na planilha (novembro):** uma data aparecia como 01/01/1900. Não alteramos a planilha.
- **E8. Fórmula sem valor salvo:** arquivo gravado sem recálculo. Somas simples são resolvidas; fórmulas mais complexas viram zero sem aviso.
- **E9. Planilha de leads e sua conferência divergem** (12/11: 32 contra 112).

## 5. Saídas

| Saída | Formato |
|---|---|
| `DASH/index.html` | bloco `CUSTO_MANUAL` |
| `DASH/api/_inbound-reserva.json` | JSON |
| `DASH/<painel>/dados.json` | JSON `{dias, fechadoAte, dadosAte, geradoEm}` |
| `dashboard-aquisicao-aliest.vercel.app` | publicação do painel geral |
| `dashboard-hsg-aliest`, `dashboard-edri-aliest`, `dashboard-rooster-aliest` | publicação das fotos |
| `~/Desktop/Dashboard CAC Aliest` | cópia dos arquivos alterados |
| `DASH/backups/financeiro_<data_hora>/` | cópia antes de gravar (proposta) |
| Resumo na tela | dias lançados, divergências, itens em branco, o que publicou e o que ficou para decidir |

A planilha BI não é alterada. Nada é enviado por mensagem.

## 6. Automatizável x manual

Automatizável:
- Leitura da planilha, comparação e montagem do `CUSTO_MANUAL` (R1 a R10).
- Contagem de leads e carimbados.
- Backup, validações, publicação, geração e conferência das fotos, cópia.

Continua manual:
- **Completar a planilha BI** (Repesca e o que a coleta não conseguir): o dado vem de você.
- **Decidir divergências em dia já lançado**, se você preferir não aplicar sozinho (pergunta 3).
- **Valores fora da faixa** (R12) e mudanças em mês fechado (R11).
- **Refazer logins** quando a Vercel ou a coleta expirarem.
- **Fechamento do mês** (congelar leads e contas): precisa das suas cópias das planilhas. Fora desta rotina.
- **Ajuste de contas por CNPJ:** já tem o `ajuste_atribuicao.py`.

Quando o Google falhar: o script publica o custo usando a reserva de leads, não publica foto degradada e termina avisando o que ficou pendente.

Reaproveitamento para a etapa 2:
- `ajuste_atribuicao.py`: `publicar_geral`, `publicar_fotos`, `foto_degradada`, `index_igual_ao_publicado`, `conferir_publicado` e a trava contra duas execuções.
- `coletar_cac.py`: `achar_planilha`, `ontem`, `feriados`, trava de planilha aberta no Excel.
- `atualiza_custo.py` e `edri_custo.py` (em `DASH`): leitura da planilha e contagem de leads.
- Os arquivos existentes não serão alterados.

## 7. Riscos

- **Sobrescrever um valor corrigido à mão** no `CUSTO_MANUAL` com um valor da planilha. Mitigação: simulação, lista de antes e depois, backup.
- **Gravar o mesmo dia duas vezes.** Mitigação: substituir o bloco do dia, nunca acrescentar.
- **Correção para zero não detectada:** o `atualiza_custo.py` ignora canal vazio ou zero. Mitigação: listar canal que existe no painel e sumiu da planilha.
- **Rooster parcial** (só BR ou sem remuneração) lançada como dia completo. Mitigação: listar componente ausente.
- **Zero silencioso** por fórmula não calculada (E8). Mitigação: parar e avisar.
- **`edri_custo.py` reescreve todos os dias desde 01/10.** Se a planilha de leads mudar ou encolher, o custo de dias e meses fechados muda sem aviso. Mitigação: mostrar a diferença e não alterar mês fechado.
- **Publicar sem a CAC Diário no ar** apaga a cópia em cache e o painel fica sem dados.
- **Contas no canal errado** quando a reserva de leads está velha.
- **Dois lugares publicando ao mesmo tempo** (script, ajuste de atribuição, outra conversa). Mitigação: trava compartilhada e passo 4.
- **Vercel:** o `vercel link` baixa um `.env.local` com segredos; publicar de pasta temporária e apagar.
- **Parceiro vendo dado de outro canal:** conferir que a foto só tem o próprio canal.

## 8. Card sugerido para o painel (só descrição)

"Dados financeiros": mostra a planilha encontrada e sua data; botão **Simular** (tabela de dias novos, divergências e pendências); botão **Publicar** liberado depois da simulação; ao final, o resumo e os links dos quatro painéis.

## 9. Decisões (03/12/2026)

Estas decisões valem sobre qualquer item "a confirmar" ou texto anterior que as contrarie.

1. Não há horário limite.
2. A publicação usa o login salvo da CLI da Vercel.
3. Dia já lançado, em mês aberto, com valor diferente na planilha: aplicar sozinho e mostrar aviso de divergência no dashboard publicado.
4. Dia passado sem Rooster: lançar os outros canais e avisar, no mesmo lugar, qual canal ficou sem custo.
5. Sem faixa de valor para a Rooster. Avisar quando faltar BR, USD ou remuneração, e lançar o que existe.
6. Mês fechado nunca é alterado, nem custo nem leads do Edri. Diferença só é avisada.
7. As entradas fixas do Edri de 12 a 22/11 continuam.
8. Google fora nas planilhas de leads: publicar só o custo; leads e carimbados ficam pendentes.
9. Sem cópia para `~/Desktop/Dashboard CAC Aliest` (o passo 16 e a saída correspondente saem).
10. Roda apenas por clique no painel, sem agendamento.
11. A planilha BI é procurada só em `~/Desktop/Aliest`.

Consequências para a etapa 2:
- O aviso no dashboard é uma mudança visual no `index.html`: passa por preview e pelo seu ok antes de ir ao ar.
- O aviso fica só no painel geral. Os painéis de parceiros não mostram avisos, para não expor outros canais. **[a confirmar]**
