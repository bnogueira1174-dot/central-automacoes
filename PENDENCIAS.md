# Automação #1 — Coleta CAC diário: pendências

Atualizado em 03/12/2026.

## Aberto agora

- **Otima pede token (2FA).** Login refeito em 03/12; o `--dry-run` headless de 02/12 voltou a coletar (7.884). Não se sabe por quanto tempo o dispositivo fica confiável.

## Para o sistema que vamos construir (não implementar agora)

Notificar dentro do app:

1. Erros que encerram a coleta sem aviso: planilha aberta no Excel, planilha do mês não encontrada, Chrome não abre.
2. Falha de login em qualquer portal, com a instrução do que fazer. Inclui a sessão do Rooster (Google) expirada.
3. Otima: reCAPTCHA barrando o login ou pedido de token (2FA).

## Resolvido em 03/12/2026

- **Planilha do mês seguinte:** criada automaticamente quando o último dia do mês fica completo. Se ele ficar incompleto, é criada na primeira coleta que precisar dela. Células de entrada ficam vazias (não zero). Um arquivo existente nunca é sobrescrito.
- **Quais dias coletar:** só o dia anterior. Na segunda ou no dia seguinte a um feriado, tudo desde o último dia completo, dentro do mês. Feriados locais ou estaduais não estão na lista (`feriados()` em `coletar_cac.py`).
- **RCS:** grava apenas o card "Disparado", sem "Não Entregues". O dia 02/12 foi regravado (7.884); os demais valores antigos não foram alterados.
- **Limpeza:** arquivos de `logs/` com mais de 30 dias são apagados a cada rodada (exceto `agendamento.log`).
- **Lemit:** a planilha de dezembro já não tem as linhas Lemit e Campanhas, e as próximas copiam esse formato.
- **Controle de versão:** o repositório git já existe, com `.venv/` e `logs/` fora dele.
- **Login do Edri:** resolvido em 26/10.

## Descartado por decisão (03/12/2026)

HSG alterar o dashboard compartilhado, valores que mudam depois da coleta, diferença do Edri com o histórico manual, Mac dormindo às 06:00, limites de reprocessamento de meses anteriores (HSG, Rooster e pendências) e dias sem disparo de RCS recoletados.

## Referência rápida

- Rodar à mão, só conferindo e sem gravar: `.venv/bin/python coletar_cac.py --dry-run`
- Um dia específico: `--data 2026-12-01` (com `--force` sobrescreve)
- Refazer os logins: `--login`
- Testes (planilha, espelho, dias, limpeza): `.venv/bin/python test_coletar.py`
- Desligar o agendamento: `launchctl bootout gui/$(id -u)/com.aliest.coletar-cac`
- Religar o agendamento: `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.aliest.coletar-cac.plist`
