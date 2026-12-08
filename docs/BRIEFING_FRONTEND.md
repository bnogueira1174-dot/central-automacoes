# Painel Aliest: briefing para o front-end

## 1. Contexto

O Painel Aliest é um app local, para um único usuário no Mac, que roda as rotinas diárias de aquisição (leads, CAC e custos). Antes, cada rotina era feita à mão ou pedida a um assistente de IA, o que consumia tempo e tokens. Agora cada rotina é um script Python e o painel é a interface para rodá-las com um clique.

- **Quem usa:** uma pessoa do time de Inteligência. Às vezes ela repassa listas para colegas.
- **Onde roda:** só em `http://localhost:8765`, nunca exposto na rede. O painel envia dados ao CRM e publica dashboards; por isso não pode ficar acessível de fora.
- **Como abre:** atalho `~/Applications/Painel Aliest.app`, criado por `criar_atalho.sh`, que sobe o servidor e abre o navegador.
- **Hoje:** front-end em Streamlit (`painel.py`). O visual atual foi aprovado como direção. O trabalho é deixar a interface mais caprichada e robusta **sem mudar regras de negócio**.

## 2. Arquitetura atual

```
painel.py (Streamlit, UI)
   ├── chama scripts por subprocess (rotinas longas, com navegador ou publicação)
   │     coletar_cac.py, gerar_recortes.py, subir_crm.py,
   │     ajuste_atribuicao.py, atualizar_financeiro.py
   └── chama funções Python direto (rotinas rápidas, só leitura/arquivo)
         repesca.py, atribuicao.py, edri_diario.py, gerar_recortes.carimbo_do_arquivo
```

- Python 3.14 em `.venv`. Dependências: `streamlit`, `openpyxl`, `playwright`.
- Cada script tem teste próprio (`test_*.py`, sem framework: `python test_x.py` imprime `ok`).
- As regras de cada rotina estão em `rotinas/*.md`. É a fonte de verdade do comportamento.
- Credenciais ficam no Keychain do macOS. Nada de senha em arquivo, variável de ambiente ou front.
- Saídas de execução ficam em `logs/`, que está no `.gitignore` porque pode ter dados de clientes.

**Contrato que o front precisa respeitar:** os scripts são a camada de negócio. O front só monta argumentos, mostra a saída e controla quando um botão fica liberado. Se o dev trocar Streamlit por outra stack (por exemplo FastAPI + React), as chamadas abaixo continuam iguais.

## 3. Visual aprovado

Telas atuais em `docs/telas/`:

| Tela | Arquivo |
|---|---|
| Visão geral | `telas/1_visao_geral.png` |
| Coleta CAC | `telas/2_coleta_cac.png` |
| Aba Lead | `telas/3_aba_lead.png` |
| Tentativa de carimbo | `telas/4_tentativa_de_carimbo.png` |
| Atualizar F.P. | `telas/5_atualizar_fp.png` |
| Dados financeiros | `telas/6_dados_financeiros.png` |

![Visão geral](telas/1_visao_geral.png)

Referência de estilo: a ferramenta interna "AliPro" da empresa, com menu lateral escuro, conteúdo claro, amarelo como cor de destaque e cards com cantos arredondados.

### Tokens

| Token | Valor |
|---|---|
| Destaque (primária) | `#F2C21A` (amarelo) |
| Texto sobre destaque | `#1A1A1A` |
| Fundo do conteúdo | `#F8F8F6` |
| Fundo dos cards | `#FFFFFF` |
| Borda | `#E4E4E0` (hover do card: `#F2C21A`) |
| Menu lateral: fundo | `#111111` |
| Menu lateral: hover | `#1E1E1E` |
| Menu lateral: texto | `#CFCFCF` (ativo: fundo amarelo, texto escuro) |
| Raio | `0.6rem` |
| Sombra do card | `0 1px 2px rgba(0,0,0,.04)`, hover `0 6px 18px rgba(0,0,0,.06)` |
| Ícones | Material Symbols |

Status (badge com ícone):

| Cor | Significado | Ícone |
|---|---|---|
| Verde | Em dia | `check_circle` |
| Laranja | Pendente / fazer hoje | `schedule` |
| Vermelho | Erro / publicação pendente | `error` |
| Cinza | Sob demanda | `radio_button_unchecked` |

Regra de cor: **vermelho e botão de destaque só para o que tem efeito fora do Mac** (publicar dashboard, enviar ao CRM). Simular ou ler é sempre botão neutro.

## 4. Estrutura de navegação

Menu lateral com marca "Aliest." e grupos:

- **Visão geral**
- PRINCIPAL: Coleta CAC
- LEADS: Aba Lead, Tentativa de carimbo, Repesca
- ATUALIZAÇÕES: Atualizações de Edri e HSG, Edri diária, Atualizar F.P.
- FINANCEIRO: Dados financeiros

Cabeçalho de cada página: título à esquerda, data de hoje à direita (`dd/mm/aaaa`).

## 5. Telas

Para cada tela: o que mostra, entradas, ações e regras de UI que **não podem se perder**.

### 5.1 Visão geral
- Faixa de aviso da última coleta, a partir de `logs/ultima_rodada.json` (`{"quando", "falhas": [...]}`). Verde sem falhas; vermelho com a lista de falhas, a dica do que fazer e o comando de login.
- **Widget "Repesca de hoje"** à esquerda, sempre com a data do computador e o texto pronto para copiar (`repesca.mensagem(date.today())`). Em fim de semana ou feriado mostra "não há repesca". É o uso mais frequente: abrir o app e copiar.
- Grade de cards, um por rotina: ícone, nome, descrição curta, badge de status e seta para abrir.
- Status hoje:
  - Coleta CAC: sem planilha ou com falhas = vermelho; células vazias = laranja; senão verde.
  - Atualizar F.P. e Dados financeiros: vermelho se existir publicação pendente (`logs/*_pendente.json`).
  - As demais: "Sob demanda".

### 5.2 Coleta CAC
- Mostra, para ontem, um indicador por canal (Rooster, Inbound Edri, HSG, RCS): preenchido ou pendente na planilha BI do mês.
- Aviso das células vazias dos dias anteriores.
- Botões: **Simular** (`coletar_cac.py --headless --dry-run`, não grava) e **Coletar** (`coletar_cac.py --headless`, grava na planilha).
- A coleta abre navegador automatizado e pode levar alguns minutos.

### 5.3 Aba Lead
- Upload do "Analítico Leads" (.xlsx, cerca de 20 MB e 230 mil linhas).
- **Gerar recortes**: `gerar_recortes.py <arquivo>`. Gera `pendencias.xlsx`, `bko.xlsx` e `reprovados.xlsx` em `~/Downloads` e imprime as contagens.
- **Verificar CRM** (`subir_crm.py --verificar`, não importa nada).
- **Enviar ao CRM** (`subir_crm.py`): só liberado depois que os recortes deram certo **e** o usuário marcou "Conferi as contagens". Trocar o arquivo invalida o resultado anterior.

### 5.4 Tentativa de carimbo
- Upload do mesmo Analítico Leads. Leitura em processo com cache (`gerar_recortes.carimbo_do_arquivo`), leva até um minuto.
- Filtro: STATUS_FINAL = "LEAD FORA DO PERIODO DE AVALIACAO", DT_CONTA_ABERTA **ontem ou anteontem (dias corridos, fim de semana conta)** e NOME_CLIENTE vazio. O subtítulo mostra quais são esses dias.
- Saída para **copiar e colar** (a lista vai para um colega): três blocos com botão de copiar.
  - CNPJ e telefone separados por tab, para colar em duas colunas no Excel.
  - Só CNPJ.
  - Só telefone.
- CNPJ sempre com 14 dígitos, sem repetição.

### 5.5 Repesca
- Seletor de data. Mostra o texto da repesca daquele dia, pronto para copiar. Para dia não útil, mostra aviso.
- Formato do texto:
  ```
  Repesca - 03/12

  D2 - 01/12
  D3 - 30/11 e 29/11
  D4 - 27/11 e 28/11
  D6 - 25/11
  D9 - 19/11
  ```

### 5.6 Atualizações de Edri e HSG
- Três uploads de CSV, todos múltiplos: Leads EDRI, Leads HSG e Contas abertas. Seletor de mês de referência (últimos 6 meses).
- Calcula em processo (`atribuicao.contas_abertas` e `atribuicao.calcular`). Para cada programa: métricas (leads, já tinham conta, contas após entrada), tabela por dia e tabela de contas.
- Lista de alertas num bloco expansível aberto.
- Download de Excel. Não grava em nenhuma planilha.

### 5.7 Edri diária
- Três uploads: planilha do sócio (.xlsx), leads (CSV, vários) e contas abertas (CSV, vários).
- `edri_diario.atualizar(...)` devolve uma **cópia** preenchida, a lista de mudanças e os alertas. Mostra alertas, a tabela de células que vão mudar e o download da cópia. O original nunca é alterado.

### 5.8 Atualizar F.P.
- Escolha do canal (radio), caixa de CNPJs e checkbox "Forçar".
- **Simular**: `ajuste_atribuicao.py --canal X --arquivo lista.txt [--forcar]`. A lista vai por arquivo temporário para que nada digitado vire opção de linha de comando.
- **Publicar** (`--publicar`): só liberado se a simulação foi feita **com as mesmas entradas** e o usuário marcou a confirmação. Publicar exige nova simulação para publicar de novo.
- Se houver publicação pendente: aviso e botão **Terminar publicação pendente**.

### 5.9 Dados financeiros
- **Simular**: `atualizar_financeiro.py --previa <tmp.html>`. Mostra dias que vão mudar, divergências, mês fechado e canais sem custo. Oferece download da prévia do dashboard geral.
- Uma simulação deixa de valer se a planilha BI for salva de novo, porque o front compara nome e data de modificação.
- **Publicar** (`--publicar`, opcional `--republicar`): só liberado depois de uma simulação válida e da confirmação. Publica o dashboard geral e os três de parceiros na Vercel, o que leva de 3 a 5 minutos.
- **Terminar publicação pendente**, quando existir `logs/financeiro_pendente.json`.

## 6. Regras transversais (obrigatórias)

1. **Publicação em andamento trava tudo que publica.** Atualizar F.P. e Dados financeiros compartilham a trava `logs/ajuste.lock` (flock). Enquanto ela estiver ocupada, a UI mostra "Publicação em andamento" e desabilita os botões de publicar. Já aconteceu de o usuário clicar duas vezes e perder a saída.
2. **A saída de cada execução vai para arquivo** (`logs/saida_<script>[_publicar].txt`) e o card mostra "Saída da última publicação". Recarregar a página não pode apagar o resultado.
3. **Executar é longo.** Coleta e publicação levam minutos; limite atual: 15 minutos (40 nas publicações). A UI precisa de estado de "rodando", impedir clique duplo e, idealmente, mostrar a saída ao vivo.
4. **Sucesso e erro** seguem o código de saída: 0 = concluído (verde); diferente de 0 = "Terminou com erro ou alerta" (vermelho), sempre com a saída completa em bloco monoespaçado.
5. **Ação externa sempre com dois passos:** simular ou gerar, depois confirmar (checkbox) e só então publicar ou enviar.
6. **Nada de dado de cliente fora do Mac:** sem analytics, CDN de fontes com rastreio ou envio de erros para serviços externos. No Streamlit: `gatherUsageStats = false`.
7. **Copiar e colar** é central (repesca, tentativa de carimbo): todo texto para copiar fica em bloco com botão de copiar visível.

## 7. O que melhorar (sugestões para o dev)

- Saída ao vivo das execuções longas, em vez de spinner até o fim.
- Cards da visão geral clicáveis por inteiro, não só a seta.
- Estado do upload preservado ao trocar de página.
- Toast de "copiado" nos blocos de copiar.
- Indicadores da Coleta CAC como chips de status em vez de emoji.
- Modo responsivo básico (janela estreita do Mac).

## 8. Fora do escopo do front

- Regras de cálculo, filtros e formatos de arquivo: ficam nos scripts e em `rotinas/*.md`.
- Login dos sites, Keychain e agendamento da coleta (`launchd`).
- Publicação na Vercel e conteúdo dos dashboards publicados.

## 9. Como rodar e testar

```bash
cd automacao-cac
.venv/bin/python -m streamlit run painel.py      # http://localhost:8765
for t in test_*.py; do printf '%s: ' $t; .venv/bin/python $t 2>/dev/null | tail -1; done
```

`test_painel.py` sobe o painel com uma HOME falsa, a partir de uma cópia da planilha, e confere títulos, navegação e que os botões de publicar e enviar ao CRM começam desabilitados. **Nunca teste "Publicar" ou "Enviar ao CRM" de verdade:** eles mexem em sistemas reais.
