# Briefing — Automação #1: Atualização do Dashboard Diário (BI Aquisição Aliest)

> Documento para ser enviado ao Claude Code como especificação. Escreve o código da automação a partir daqui.

## 1. Objetivo

Todo dia, preencher automaticamente as células amarelas do **dia anterior** na planilha `BI_Aquisicao_Diario_<mês>.xlsx`, aba **Diário**, lendo os valores de 4 portais web. Depois disso o Bruno salva a planilha e envia manualmente ao Claude Code para atualizar o dashboard HTML. Esta automação cobre **só a etapa de preencher a planilha**.

## 2. Modelo de execução

- **Tipo:** script de automação de navegador (Selenium ou Playwright) rodando na máquina local do Bruno, usando o Chrome com os **logins já salvos**.
- **Quando:** 1x por dia, a partir da meia-noite (o dia anterior já fechou). Pode ser agendado ou disparado manualmente.
- **Janela de dados:** sempre o **dia anterior** (`data_alvo = hoje - 1 dia`).
- **Acesso aos portais:** todos são contas/relatórios que o Bruno acessa legitimamente. Dois não pedem login, dois usam login já salvo no Chrome. **Nenhum envolve replicar 2FA nem preencher formulário** — é só leitura de relatório.

## 3. Estrutura da planilha (aba "Diário")

- Cabeçalho na **linha 3**. Dados a partir da **linha 4**.
- **6 linhas por dia**, sempre nesta ordem de canal (coluna B): `Rooster`, `Inbound Edri`, `Lemit`, `HSG`, `Campanhas`, `RCS`.
- Coluna **A** = Data. Coluna **B** = Canal.
- **Achar a linha certa casando `coluna A == data_alvo` E `coluna B == canal`.** Não contar linha por aritmética.
- Preencher **somente** as células indicadas abaixo. Não tocar em fórmulas, nem nas abas `Repesca Diária`, `Resumo` e `Instruções`.

### Células a preencher (na linha do dia_alvo)

| Canal (coluna B) | Célula | Conteúdo |
|---|---|---|
| Rooster | `D` | Base BR |
| Rooster | `I` | Base USD |
| Rooster | `L` | Remuneração Rooster |
| Inbound Edri | `D` | custo do dia (R$) |
| HSG | `D` | custo do dia (R$) |
| RCS | `D` | nº entregue no dia |

**Fora de escopo:** linhas `Lemit` (operação encerrando) e `Campanhas` (fluxo parado). Não preencher, não apagar.

## 4. Fontes e extração (passo a passo por portal)

### 4.1 Rooster — `https://portal.roostertech.com.br/portal-cliente`
- Login salvo no Chrome (conta Google do Bruno).
- Ler as linhas identificadas como **"Aliest"**.
  - Linha **"Aliest"** → coluna **"Gasto + Imposto"** → vai para `D` (Base BR).
  - Linha **"Aliest USD"** → coluna **"Gasto + Imposto"** → vai para `I` (Base USD).
  - **Remuneração (`L`)** = coluna **"Custo Rooster"** da linha "Aliest" **+** da linha "Aliest USD" (soma das duas).
- Garantir que o relatório esteja filtrado na `data_alvo`.

### 4.2 HSG — `[URL DO REPORTEI]`
- Não precisa de login.
- Filtrar a `data_alvo` no **campo de data centralizado no topo**.
- Ler o valor de **"Valor investido"** → vai para `D` da linha HSG.

### 4.3 Inbound Edri — `https://www.creditonamira.online/admin/reports`
- Não precisa de login (já salvo no Chrome).
- Clicar no menu da **esquerda → "Meta ads"**.
- Filtrar por **"Ontem"**.
- Ler o valor de **"investimento"** → vai para `D` da linha Inbound Edri.

### 4.4 RCS — `https://360.otima.digital/index.php`
- Login já preenchido; se aparecer a tela de login, clicar em **"Entrar"** (se já estiver logado, abre o painel direto).
- Filtrar a `data_alvo`.
- Selecionar **"Centro de Custo" = "Comercial"**.
- Ler o valor de **"Disparado"** → vai para `D` da linha RCS.

## 5. Regras obrigatórias

1. **Nunca inventar número.** Se um portal falhar (login caiu, site fora, elemento não encontrado), **deixar a célula em branco** e registrar o erro. Não repetir o valor de ontem, não estimar.
2. Ao final, imprimir um **resumo**: para cada canal, valor lido ou "FALHOU — motivo". O Bruno confere antes de mandar pro dashboard.
3. Preencher só as 6 células listadas. **Não** mexer em fórmulas (colunas E, F, K, M, T, V etc.), nem nas abas Repesca/Resumo/Instruções.
4. Salvar o arquivo preservando as fórmulas existentes (ex.: openpyxl com `keep_vba`/fórmulas intactas; escrever só valores nas células amarelas).
5. Normalizar números: os portais podem usar formato BR (`1.234,56`). Converter para número antes de gravar.

## 6. Saída e passo manual

- A automação **salva a planilha** `.xlsx` atualizada.
- O Bruno então envia a planilha na aba do Claude Code **"Atualizar dados do dashboard Aliest (fork 5)"** e dá o comando **"Atualize os dados financeiros por favor"**.
- A atualização do dashboard HTML em si **não faz parte desta automação**.

## 7. Pontos a confirmar na primeira execução

- **Rooster / Base USD:** confirmar se o valor de "Aliest USD" entra na planilha em USD ou já convertido em R$ (a coluna I se chama "Base USD", mas o Resumo soma com valores em R$). Validar com o Bruno no primeiro run.
- **Formato de data de cada portal:** cada filtro pode esperar um formato diferente (dd/mm/aaaa, seletor de calendário). Mapear no primeiro run.
- **Persistência de sessão (Otima e Rooster):** confirmar se o login salvo aguenta execução automática diária ou se expira. Se expirar, a automação deve falhar de forma limpa (regra 1), não travar.

## 8. Fora de escopo deste briefing (não implementar aqui)

- Qualquer acesso ao portal de parceiros do C6 / replicação de 2FA / carimbo de leads. Não faz parte desta automação.
- Automações #2, #3 e #4 (contas abertas, atualização C6, inbound Rooster) — serão especificadas em briefings próprios.
