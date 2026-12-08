# Plano de migração do Painel Aliest para a nuvem

Objetivo: as rotinas rodam e o painel abre sem depender do Mac ligado. O Mac passa a ser só mais um navegador.

## 1. Por que não Vercel

A Vercel roda funções curtas e sem estado. O painel precisa de coisas que ela não oferece:

- um processo Streamlit sempre ligado;
- Chrome/Playwright rodando por minutos;
- disco para planilhas, perfis de navegador e logs;
- `node` e a Vercel CLI para publicar os dashboards.

Os dashboards (`dashboard-*-aliest`) continuam na Vercel, como estão hoje. O que muda é onde o painel e os scripts rodam.

## 2. Onde hospedar

O alvo é um servidor pequeno, sempre ligado, com Docker. Ele precisa de pelo menos 2 GB de RAM, porque o Chromium headless consome bastante.

| Opção | Custo aproximado/mês | Observação |
|---|---|---|
| **AWS Lightsail São Paulo, 2 GB** (recomendado) | US$ 12 | Dados de cliente ficam no Brasil (LGPD mais simples); IP brasileiro, menos bloqueio nos portais |
| Hetzner CX22, 4 GB | € 5 | Mais barato, mas fica na Europa e usa IP estrangeiro |
| Railway / Render | US$ 10–25 | Deploy fácil via GitHub, mas o disco persistente e o Chrome dão mais trabalho |
| Fly.io | US$ 5–15 | Bom, mas com mais configuração |

Para o acesso, a recomendação é o **Cloudflare Tunnel + Cloudflare Access**, que é gratuito até 50 usuários:

- o servidor não abre nenhuma porta para a internet;
- o login é por e-mail, com código ou Google, e só os endereços autorizados entram;
- isso resolve a regra "o painel não pode ficar exposto sem autenticação" desde o primeiro dia.

Custo total estimado: **US$ 12–15/mês**, mais um domínio caso ainda não exista um (cerca de R$ 40/ano).

## 3. O que muda em cada rotina

### Funcionam como estão (só sobem para o servidor)

| Rotina | Por quê |
|---|---|
| Repesca | Só usa a data e gera texto |
| Tentativa de carimbo | Recebe o upload da aba Lead no navegador |
| Atualizações de Edri e HSG | Recebe upload |
| Edri diária | Recebe upload |

### Mudam pouco

**Aba Lead / recortes (`gerar_recortes.py`)**
- Hoje grava em `~/Downloads`. Na nuvem, gera os arquivos numa pasta do servidor e o painel oferece botões de download.
- A saída passa a ser configurável por variável de ambiente, em vez do caminho fixo.

**Enviar ao CRM (`subir_crm.py`)**
- Hoje lê de `~/Downloads`. Na nuvem, lê os recortes gerados no próprio servidor.
- A senha sai do Keychain (`aliest-crm`) e vai para um segredo de ambiente (`CRM_USUARIO`, `CRM_SENHA`).
- Os `input()` interativos saem: o painel já confirma antes de enviar.
- O perfil do navegador (`crm-profile`) passa a ficar num volume persistente do servidor.

**Atualizar F.P. e Dados financeiros (`ajuste_atribuicao.py`, `atualizar_financeiro.py`)**
- Hoje dependem da pasta `~/Desktop/Aliest/Dashboard CAC Aliest`, que **não está em git**.
  - Primeiro passo: transformar essa pasta num repositório privado no GitHub (sem `backups/` nem dados sensíveis). O servidor clona esse repositório.
- O login da Vercel CLI (`~/.vercel/auth.json`) vira um token (`VERCEL_TOKEN`), criado no painel da Vercel com escopo do time `fashion-gen-arq`.
- `node` e `npx` entram na imagem Docker.
- As planilhas do BI (`~/Desktop/Aliest/*.xlsx`) chegam ao servidor de uma destas formas:
  - upload pelo painel, que é o mais simples e funciona no primeiro dia;
  - ou uma pasta do Google Drive lida pelo servidor, que fica para depois, se o upload incomodar.
- A trava `logs/ajuste.lock` continua igual, porque funciona em Linux.

### Mudam mais (maior risco)

**Coleta CAC (`coletar_cac.py`)**
- O Chrome com perfil persistente (`chrome-profile`, `channel="chrome"`) vira Chromium headless, com o perfil num volume do servidor.
- As senhas `aliest-edri` e `aliest-otima` saem do Keychain e viram segredos de ambiente.
- As notificações por `osascript` viram e-mail ou mensagem: o painel já mostra o status, e um aviso só quando falhar basta.
- O agendamento sai do launchd (06:00/08:00) e vira cron dentro do container.
- Riscos reais:
  - **Otima**: pode pedir token ou reCAPTCHA. Num servidor, ninguém está na frente para resolver. Se pedir com frequência, essa fonte continua manual ou passa a ser coletada pelo Mac quando ligado.
  - **Rooster**: depende de uma sessão Google. Logins Google de servidor costumam ser bloqueados. A saída é fazer login uma vez com o modo `--login` via navegador remoto (VNC ou noVNC temporário) e torcer para a sessão durar; se ela expirar toda semana, essa fonte fica manual.
  - **RCS**: já está falhando no Mac ("Target page, context or browser has been closed", 07/12 e 08/12). Isso precisa ser corrigido antes da migração, senão a falha só muda de lugar.

## 4. Segredos e dados de cliente

- Todos os segredos ficam num arquivo `.env` **só no servidor**, com permissão 600, ou no gerenciador de segredos do provedor. Nunca vão para o git.
- Os itens `logs/`, `.xlsx` e `.csv` continuam fora do git e ficam num volume do servidor.
- Os arquivos de cliente devem ser apagados após X dias, com uma limpeza automática diária.
- O repositório continua **privado**. O link do Reportei em `coletar_cac.py` sai do código e vira variável de ambiente na própria migração.
- O backup do volume pode ser um snapshot semanal do Lightsail, que custa cerca de US$ 1/mês.

## 5. Fases

Cada fase entrega algo usável. É possível parar em qualquer uma.

**Fase 0: preparação (Mac, sem custo)**
1. Corrigir a falha do RCS na coleta.
2. Criar o repositório privado para a pasta do Dashboard.
3. Tirar os caminhos fixos (`~/Downloads`, `~/Desktop/Aliest`, Keychain) e passá-los para variáveis de ambiente. No Mac, os valores padrão continuam os mesmos, então nada muda no uso diário.

**Fase 1: painel na nuvem, só com as rotinas de upload (≈ 1 dia)**
- Contratar o servidor, montar o `Dockerfile` (Python 3.14, Playwright, Node) e configurar o Cloudflare Tunnel e o Access.
- No ar: Repesca, Tentativa de carimbo, Aba Lead (com download), Edri e HSG, Edri diária.
- A coleta e a publicação continuam no Mac nessa fase.

**Fase 2: publicação dos dashboards (≈ 1 dia)**
- Configurar o `VERCEL_TOKEN`, clonar o repositório do Dashboard e fazer o upload do BI pelo painel.
- No ar: Atualizar F.P. e Dados financeiros.
- Primeiro teste: uma simulação. Publicar de verdade só junto com você.

**Fase 3: CRM e coleta (≈ 1–2 dias, mais observação)**
- Configurar o Enviar ao CRM com a sessão no servidor.
- Configurar a coleta com cron no container, testando cada fonte separadamente.
- Rodar por uma semana em paralelo com o Mac. Desligar o launchd só depois de 5 coletas seguidas sem falha.
- O que não se sustentar (Otima e Rooster, provavelmente) fica marcado no painel como "manual" ou continua no Mac.

**Fase 4: limpeza**
- Remover o atalho `Painel Aliest.app` e o agente `com.aliest.coletar-cac`.
- Atualizar o README e o `BRIEFING_FRONTEND.md`.

## 6. Esforço e custo, resumo

| Item | Valor |
|---|---|
| Servidor + backup | ≈ US$ 13/mês |
| Cloudflare Tunnel/Access | grátis |
| Domínio | ≈ R$ 40/ano (se não houver) |
| Trabalho | 3–5 dias, espalhados por 2 semanas por causa do período em paralelo |

## 7. Decisões que dependem de você

1. **Provedor**: Lightsail São Paulo (recomendado) ou Hetzner (mais barato).
2. **Domínio**: existe algum da Aliest para usar como `painel.<dominio>`?
3. **Quem acessa**: lista de e-mails autorizados no Cloudflare Access.
4. **BI**: upload pelo painel (recomendado no início) ou pasta do Google Drive.
5. **Fontes difíceis**: aceitar que Otima e Rooster possam continuar manuais ou no Mac.
