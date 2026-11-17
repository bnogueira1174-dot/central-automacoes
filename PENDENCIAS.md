# Automação #1 — Coleta CAC diário: pendências

Situação em 13/10/2026 04:20: a automação está no ar (launchd `com.aliest.coletar-cac`, às 06:00 e no login). Os dias 09 a 12/10 foram preenchidos e conferidos na planilha.

## Prioridade alta (podem parar a automação sem aviso)

1. **Planilha do mês seguinte não existe.** No dia 01/11 o script procura `BI_Aquisicao_Diario_novembro_2026.xlsx` em `~/Desktop/Aliest`. Se o arquivo não estiver lá, a rodada falha. Decidir: Bruno cria o arquivo todo mês, ou o script gera a partir de um modelo.
2. **Erros fatais não geram notificação.** Hoje só os erros por portal avisam. Estes três encerram o script sem notificação, deixando o erro apenas em `logs/agendamento.log`:
   - planilha aberta no Excel;
   - planilha do mês não encontrada;
   - Chrome não abre.

   Correção: envolver o `main()` num try que chama `notificar()` com o motivo.
3. **Login do Rooster (Google) pode expirar.** Não se sabe quanto tempo a sessão dura. Quando expirar, a notificação mostra "FALHOU — portal não abriu", mas não diz o que fazer. Correção: incluir "rode --login" na notificação. Opcional: rodar uma checagem semanal da sessão.
4. ~~**Login do Edri**~~ **RESOLVIDO em 26/10.** Login automático em 2 passos (e-mail, Continuar, senha) usando o Keychain `aliest-edri`. Testado com um perfil vazio.

## Prioridade média (riscos e efeitos colaterais)

5. **reCAPTCHA da Otima.** O login é feito com a senha do Keychain a cada rodada, porque a sessão não persiste. Hoje o reCAPTCHA aceita. Se passar a barrar, o RCS falha todo dia. Investigar se existe opção "manter conectado" ou uma API ou exportação da Otima.
6. **HSG altera o dashboard compartilhado.** Ao aplicar o período, o Reportei mostra "Dashboard salva com sucesso". Quem abre o link passa a ver o último dia coletado, e não mais o período que estava configurado. Opções:
   - restaurar o período original depois de ler;
   - usar outra fonte, como o gráfico "Valor investido por dia" ou uma exportação.
7. **Valores mudam depois da coleta.** A Meta ajusta centavos nos dias seguintes (HSG em 08/10: 86,49 no portal contra 86,45 digitado). O Edri também variou. Decidir se vale recoletar D-2 e D-3 e atualizar quando a diferença passar de um limite.
8. **Edri: diferença com o histórico manual.** Decisão de 13/10: vale o valor do portal. Em aberto: revisar os dias 01 a 08/10, que foram digitados à mão com números menores (08/10: 334,19 na planilha contra 395,62 no portal).
9. **Regra do RCS.** O valor gravado é Disparado + Não Entregues. A regra foi deduzida do histórico (07/10 e 08/10 batem) e ainda não foi confirmada explicitamente pelo Bruno.
10. **Mac dormindo às 06:00.** Nesse caso a rodada acontece quando o Mac acorda. Para rodar no horário mesmo com o Mac fechado, há a opção `sudo pmset repeat wakeorpoweron MTWRFSU 05:58:00`, com o Mac na tomada. Não foi testado com a tampa fechada.

## Prioridade baixa (limitações e manutenção)

11. **HSG só reprocessa dias do mês corrente.** O calendário não navega para meses anteriores.
12. **Dias pendentes do mês anterior não são revisitados.** Do dia 02 em diante, o script olha só o mês de "ontem".
13. **Rooster reprocessa só o mês atual ou o anterior.** Limitação dos atalhos "Este Mês" e "Mês Anterior".
14. **Cópias de segurança acumulam em `logs/`.** Uma cópia por rodada que grava, e o `agendamento.log` cresce sem limite. Correção: apagar o que tiver mais de 30 dias.
15. **Sem controle de versão.** Recomendado `git init` na pasta `automacao-cac`. Adicionar `.venv/` e `logs/` ao `.gitignore`.
16. **Fora de escopo, por definição do briefing.** Linhas Lemit e Campanhas.

17. **Dias sem disparo de RCS são recoletados a cada rodada.** Exemplo: 10, 11 e 12/10. A célula fica vazia, então esses dias continuam aparecendo como pendentes, e a notificação diz "Preenchido: 10/10…" sem ter gravado nada. Ficam assim até que um dia posterior esteja completo. Correção: guardar os dias marcados como "sem disparo", ou ignorar o RCS vazio em dia sem campanha.

## Referência rápida

- Rodar à mão, só conferindo e sem gravar: `.venv/bin/python coletar_cac.py --dry-run`
- Um dia específico: `--data 2026-10-12` (com `--force` sobrescreve)
- Refazer os logins: `--login`
- Testes da parte da planilha: `.venv/bin/python test_coletar.py`
- Desligar o agendamento: `launchctl bootout gui/$(id -u)/com.aliest.coletar-cac`
- Religar o agendamento: `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.aliest.coletar-cac.plist`
