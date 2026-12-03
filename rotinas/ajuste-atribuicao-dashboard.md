# Rotina: conferir e corrigir a atribuição de contas no dashboard CAC e publicar os painéis

Status: aprovado em 03/12/2026 com as sugestões. Código em `ajuste_atribuicao.py`, teste em `test_ajuste_atribuicao.py`.

Decisões: ajustes em `api/_reclassifica.json` (feito); `--publicar` grava e publica, sem ele só simula; CNPJ sem lead do Edri vai para decisão manual (`--forcar` para ordem explícita); relatório em `rotinas/saidas/` (só ao publicar); HSG sem ajuste manual.
Assumido, sem resposta (mude se não for isso): uso sob demanda, novembro ainda aceita ajuste, token da Vercel no arquivo da CLI.
CNPJs deste documento são fictícios.

Não é a mesma rotina de `atribuicao-contas-edri-hsg.md` (coorte a partir de CSVs) nem da atualização diária do Edri. Esta mexe no dashboard publicado.

## 1. Nome, objetivo, frequência e prazo
- Nome: ajuste de atribuição de contas.
- Objetivo: dada uma lista de CNPJs e o canal esperado (Edri, HSG ou Rooster), conferir como o dashboard está contando, corrigir o que estiver diferente e publicar os painéis afetados.
- Frequência: sob demanda, várias vezes por semana (ex.: 25/11, 27/11, 30/11, 03/12). **[a confirmar]**
- Prazo: **[a confirmar]**. Na prática, no mesmo dia em que o pedido chega.

## 2. Entradas

Pasta do dashboard: `~/Desktop/Aliest/Dashboard CAC Aliest` (fora do projeto automacao-cac).

| Entrada | Onde | Colunas / campos |
|---|---|---|
| Pedido | lista colada por você | CNPJs + canal. Modos: "confira e ajuste para X" ou "force X" |
| Contas abertas | planilha CAC Diário, aba `CAC Diário`; até 30/11 vem de `api/_cac-manual.json` | A CNPJ com fórmula, B CNPJ, C DATA, D canal (F.P.), E |
| Leads Edri | planilha Inbound Aliest, aba `EDRI`; planilha nova do Edri (a partir de 12/11) | Inbound: A data/hora, B CNPJ. Nova: A CNPJ, D DATA |
| Leads HSG | planilha Inbound Aliest, aba `HSG` | A data/hora, B CNPJ |
| Cópia de reserva dos leads | `api/_inbound-reserva.json` (`node dev/gerar_reserva.js`) | CNPJ → 1ª entrada |
| Ajustes manuais | `RECLASSIFICA` em `api/cac.js` | CNPJ → `Inbound Edri` ou `Inbound Rooster` |
| Resultado atual | `/api/cac` do painel geral publicado | `contasEdri`, `contasHSG`, `contasRooster` = [data, CNPJ, ...] |

IDs das planilhas: já estão em `api/cac.js`.

## 3. Passo a passo
1. Normalizar os CNPJs: só dígitos, 14 posições.
2. Buscar `/api/cac` publicado e, para cada CNPJ, achar canal e data de abertura (ou "sem conta aberta").
3. Buscar a data do 1º lead nas fontes de leads (para explicar o motivo).
4. Classificar: já certo / precisa mudar / sem conta / caso para decisão manual (seção 4).
5. Mostrar o relatório (modo simulação termina aqui).
6. Se houver mudança: backup de `api/cac.js`, `api/_inbound-reserva.json`, `edri/dados.json`, `rooster/dados.json` (e `hsg/dados.json`).
7. Incluir os CNPJs em `RECLASSIFICA`, com data e motivo.
8. Atualizar a reserva: `node dev/gerar_reserva.js`.
9. Conferir que o `index.html` publicado é igual ao local (se não for, parar).
10. Montar pacote limpo (index.html, vercel.json, package.json, package-lock.json, api/*.js, api/*.json), testar `require` de `cac.js` e `c6.js`, publicar com a CLI da Vercel. Nunca rodar a CLI dentro da pasta oficial.
11. Conferir no `/api/cac` publicado que cada CNPJ está no canal certo e saiu do antigo (a borda pode demorar alguns segundos).
12. Chamar `/api/c6` e `/api/cac` duas vezes (aquecer) e gerar as fotos: `node dev/gerar_fotos.js edri rooster hsg` (só os afetados).
13. Validar a foto nova contra a anterior (seção 4, R8).
14. Publicar cada painel afetado: `index.html` + `dados.json` + `vercel.json` vazio (`{}`). Conferir que o publicado é igual ao pacote.

## 4. Regras de decisão

- **R1. Ajuste manual vence tudo.** O que está em `RECLASSIFICA` vale sobre a regra automática. Uma lista nova para um CNPJ já ajustado substitui o valor, não duplica a chave.
- **R2. Regra automática Edri/HSG:** a conta é do Edri/HSG se o CNPJ entrou como lead até o dia da abertura. Se entrou nos dois, vale a entrada mais antiga. Canal Edri/HSG sem lead até a abertura vira Rooster. Leads Media não muda.
- **R3. "Confira e ajuste":** se já está no canal pedido, não alterar.
- **R4. Pedido explícito vence a regra:** se você manda contar para um canal, vale mesmo sem lead nas planilhas.
- **R5. Só conta aberta conta.** CNPJ que é só lead não entra em painel nenhum como conta; listar como "sem conta aberta".
- **R6. Fechamento:** até 31/10 está congelado no `index.html`, e `RECLASSIFICA` não altera. Vai para a lista manual. Novembro (JSON manual) aceita ajuste. **[a confirmar]** se novembro fechado ainda pode mudar a partir de agora.
- **R7. Ajuste para HSG:** hoje só existem ajustes manuais para Edri e Rooster. Se um CNPJ pedido como HSG não estiver como HSG, vai para decisão manual. **[a confirmar]**
- **R8. Foto degradada:** `gerar_fotos.js` pode dizer "OK" mesmo com o Google fora. Rejeitar se o log tiver "indisponível", ou se leads novos ou o mapa por estado zerarem onde a foto anterior tinha valor. Nesse caso, restaurar o backup e não publicar o painel.
- **R9. Corte das fotos:** vão só até o último dia com custo lançado. Conta de dia posterior aparece só depois do lançamento; avisar, não é erro.

Exemplos (padrões reais, CNPJs fictícios):

| Caso | Situação | Decisão |
|---|---|---|
| A. 11111111000111 | lead Edri em 25/11, conta em 01/12, contando como Rooster; pedido: Edri | incluir em `RECLASSIFICA` como Edri |
| B. 22222222000122 | conta em 03/12 contando como Edri; pedido: Rooster | ajuste para Rooster; só entra na foto quando o dia 03 for lançado (R9) |
| C. 33333333000133 | lead na aba EDRI antes da conta, mas você disse que a conta é da Rooster | R4: Rooster |
| D. 44444444000144 | está na lista, mas é só lead | "sem conta aberta", nada muda |
| E. 55555555000155 | lead do Edri que não consta em nenhuma planilha do Edri | só muda com pedido explícito; no modo "confira", ainda assim é ajustado quando a lista é do Edri **[a confirmar]** |
| F. 66666666000166 | conta HSG que não veio na sua lista de HSG | não mexer; listar como "no painel e fora da lista" |

Erros que já aconteceram:
- **E1.** Google com timeout ou 429 na Inbound Aliest desligava a regra e jogava contas de Edri/HSG para a Rooster. Hoje há a reserva no painel geral.
- **E2.** Os painéis de parceiros não usam a reserva: fotos saíram com leads novos e estados zerados (R8).
- **E3.** Foto sem 2 contas porque `/api/cac` ainda entregava cópia antiga da borda (passo 12).
- **E4.** Quando o Google continuou fora, as contagens foram corrigidas à mão no `dados.json`. Isso é manual e fica fora do script.
- **E5.** Várias pessoas ou sessões editam a pasta do dashboard: publicar sem comparar pode apagar trabalho alheio.

## 5. Saídas
- Relatório por CNPJ: canal atual, canal pedido, data do lead, data da conta, ação, motivo. Em tela e em `rotinas/saidas/AAAA-MM-DD/` **[a confirmar]**.
- Lista de decisão manual: congelados, HSG fora do canal, canal diferente de Edri/HSG/Rooster, contas no painel fora da lista.
- Arquivos alterados: ajustes manuais, `_inbound-reserva.json`, `dados.json` dos painéis.
- Publicação: projetos Vercel `dashboard-aquisicao-aliest`, `dashboard-edri-aliest`, `dashboard-rooster-aliest`, `dashboard-hsg-aliest` (equipe `fashion-gen-arq`).
- Backup em pasta datada dentro da pasta do dashboard.
- Nenhuma mensagem é enviada a parceiros.

## 6. Automatizável x manual

Automatizável: passos 1 a 14, com R1 a R9, parando em qualquer falha.

Manual:
- Informar a lista e o canal.
- Casos da lista de decisão (R6, R7, F).
- Correção à mão de foto com o Google fora (E4).
- Login na Vercel (`vercel login`) quando expirar. A CLI guarda o token no próprio arquivo dela, não no Keychain. **[a confirmar]** se isso é aceitável.
- Aprovar mudança visual (print antes): não faz parte desta rotina.
- Aviso aos parceiros.

Mudança necessária fora do script (precisa da sua aprovação): hoje os ajustes ficam dentro do código de `api/cac.js`. Para o script não editar código, proponho mover a lista para `api/_reclassifica.json` e fazer o `cac.js` ler esse arquivo (mudança única, no projeto do dashboard). **[a confirmar]**

## 7. Riscos
- Publicar o painel geral a partir de pasta desatualizada ou com edição alheia em andamento.
- Publicar no projeto Vercel errado (mostraria dados de um parceiro a outro).
- Publicar foto degradada (R8).
- CNPJ digitado errado criando um ajuste que nunca aparece: validar que há conta aberta.
- Chave repetida em `RECLASSIFICA`: a última vence em silêncio.
- Sobrescrever backup: usar pasta com data e hora.
- Reenvio: rodar de novo a mesma lista não deve mudar nem publicar nada.
- Rodar junto com o lançamento diário do dashboard pode misturar mudanças.
- Nada é apagado pela rotina.

## 8. Perguntas para aprovação
1. Frequência e prazo?
2. Posso mover os ajustes para `api/_reclassifica.json` e alterar o `cac.js` uma vez?
3. O script publica sozinho com uma opção `--publicar`, ou só prepara e você publica? (Sem a opção, apenas simula.)
4. Novembro fechado ainda aceita ajuste?
5. Ajuste manual para HSG deve passar a existir?
6. No modo "confira e ajuste", CNPJ sem nenhum lead nas planilhas é ajustado direto ou vai para a lista manual? Sugiro lista manual.
7. Onde salvar o relatório?
8. Token da Vercel no arquivo da própria CLI é aceitável?
