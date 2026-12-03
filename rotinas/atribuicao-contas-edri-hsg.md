# Rotina: atribuição de contas abertas por lead (EDRI e HSG)

Status: levantamento (etapa 1). Nenhum código escrito. Itens marcados **[a confirmar]** dependem de resposta.
Dados de referência: última rodada com contas abertas até 03/12/2026 (exportada às 13:36).

## 1. Nome, objetivo, frequência e prazo
- Nome: atribuição de contas abertas por lead (EDRI e HSG).
- Objetivo: para os leads que entraram no mês de referência, dizer quais abriram conta na Aliest, em qual data abriram, e em qual dia a conta conta (regra de atribuição).
- Frequência: **[a confirmar]**. Hoje é feita a cada nova exportação, em geral diária.
- Prazo: **[a confirmar]**. Provavelmente antes do relatório diário ao sócio.
- Mês de referência: novembro/2026 até aqui. **[a confirmar]** se dezembro usa coorte de dezembro ou continua em novembro até fechar.

## 2. Entradas

| Entrada | Exemplo de nome de arquivo | Colunas usadas | Formato de data | Observação |
|---|---|---|---|---|
| Leads EDRI (inbound) | Inbound_Aliest_-_EDRI.csv | DATA/HORA ou DATA; CNPJ | ISO com fuso (ex.: 2026-11-12T15:27:46.727-05:00) | Há cópias com sufixo -2, -3 etc. |
| Leads EDRI (página 1) | Edri_-_P_gina1.csv | DATA; CNPJ (também RAZAO, TELEFONE, C6) | dd/mm/aaaa (só data) | Data sem hora: entra como meia-noite de SP |
| Leads EDRI (página 2) | Edri_-_P_gina2.csv | DATA/HORA; CNPJ (também Telefone, Retorno P1, P2, GERAL) | ISO com fuso | |
| Leads HSG (inbound) | Inbound_Aliest_-_HSG.csv | Data/Hora; CNPJ | aaaa-mm-dd hh:mm:ss, sem fuso (horário de SP) | Pode haver cópia com nome "C_pia_de_..." |
| Contas abertas | Contas_Abertas_-_DD.MM_-_c._abertas.csv | CNPJ; Data | dd/mm/aaaa | Uma base serve para EDRI e HSG. Pode haver sufixos -2, -3, -4 |

Pastas: **[a confirmar]**. Hoje os arquivos são baixados manualmente (Drive/Sheets) e entram como arquivos locais.

Ruídos conhecidos:
- Exportação ainda carregando: linhas com "Carregando…" no campo de data (um arquivo inteiro assim já ocorreu e veio vazio).
- Linhas sem CNPJ ou sem data (contas abertas com células vazias).
- Cópias do mesmo arquivo, às vezes com conteúdo ligeiramente diferente.

## 3. Passo a passo
1. Localizar os arquivos da rodada, um de cada tipo. **[a confirmar]** como escolher quando há mais de um da mesma data.
2. Ler cada arquivo de leads e achar a coluna de data (ordem: DATA/HORA, Data/Hora, DATA) e a coluna CNPJ.
3. Descartar linhas sem data válida ou com "Carregando…". Contar e mostrar o total descartado.
4. Converter a data para o dia de São Paulo: com fuso, converter; sem fuso (HSG), assumir São Paulo; só data, meia-noite de São Paulo.
5. Normalizar CNPJ: só dígitos, completar com zeros à esquerda até 14.
6. Juntar as exportações da mesma origem e remover duplicatas (CNPJ + data/hora).
7. Por CNPJ: primeira entrada, última entrada e número de entradas.
8. Manter os CNPJs cuja última entrada cai no mês de referência (coorte). Descartar os demais.
9. Juntar todas as planilhas de contas abertas. Para cada CNPJ, guardar a menor data de abertura.
10. Classificar cada lead pelas regras da seção 4.
11. Montar a tabela diária (leads, já tinham conta, conta após entrada) e a lista de contas atribuídas.
12. Gravar as saídas (seção 5). Envio ao sócio: manual.

## 4. Regras de decisão

Regras:
- **R1. Dia de atribuição:** a conta conta para o dia da última entrada do CNPJ no mês de referência.
  Exemplo: 11111111000111 entrou em 01/11 e abriu em 03/11. Conta para 01/11.
- **R2. Abriu antes da entrada:** se a conta abriu antes do dia da última entrada, o lead fica de fora ("Abriu antes da entrada").
  Exemplo: 22222222000122 entrou em 09/11 e a conta abriu em 06/11. Fica de fora.
- **R3. Mesmo dia conta:** se a conta abriu no mesmo dia da entrada, conta para esse dia.
  Exemplo: 33333333000133 entrou e abriu em 22/11. Conta para 22/11.
- **R4. Reentrada:** com entradas em mais de um mês, vale a última entrada.
  Exemplo: 44444444000144 entrou em 15/09 e de novo em 13/11, e a conta abriu em 14/11. Conta para 13/11.
- **R5. Entrada antiga:** se a última entrada tem mais de 1 mês, o lead é desconsiderado.
  Exemplo: 55555555000155 entrou só em 24/09 e abriu em 24/09. Não entra na tabela.
- **R6. Não abriu:** sem nenhuma data nas contas abertas, o status é "Não abriu".
- **R7. Programa:** EDRI e HSG são calculados separadamente, cada um pela sua origem de leads. **[a confirmar]** o que fazer quando o mesmo CNPJ aparece nas duas origens.

Erros e exceções que já aconteceram:
- **E1. Exportação parcial:** exportações feitas de manhã tinham poucos leads do dia. O 30/11 do EDRI foi de 21 para 139 leads ao chegar uma exportação mais completa. O script precisa marcar o dia como parcial, não como fechado.
- **E2. Cópia divergente:** uma cópia do HSG (0e2dad8e) tinha 26 leads em 15/11, contra 27 numa exportação anterior, e 22 em 25/11 contra 21 depois. Não sei qual é a fonte oficial. O script deve alertar, não escolher sozinho.
- **E3. Dia sem leads:** o EDRI não teve nenhum lead em 04/11 e 05/11 em nenhuma exportação, e o HSG teve zero em 23/11. Pode ser falha de exportação. O script deve listar esses dias como alerta, nunca tratar como zero real.
- **E4. Nome trocado:** em uma mensagem, o usuário escreveu "HSG" no lugar de "EDRI". Identificar o programa só pelo nome do arquivo é frágil. O script deve conferir também as colunas e alertar quando não bater.
- **E5. Linhas vazias:** células vazias na planilha de contas quebravam o cálculo da menor data. Descartar linhas sem CNPJ ou data, e contar o total.
- **E6. Fuso:** um horário com -05:00 perto da meia-noite pode cair em outro dia em São Paulo. Sempre converter para São Paulo antes de agrupar por dia.

## 5. Saídas
- Tabela diária por programa (EDRI e HSG separados): dia, leads, já tinham conta, conta após entrada.
- Lista de contas atribuídas: CNPJ, programa, dia que conta, data de abertura, dias entre a última entrada e a abertura.
- Lista de exceções: dias sem leads, arquivos vazios ou parciais, cópias divergentes, linhas descartadas com o motivo.
- Destino: **[a confirmar]** (aba da planilha diária "Atualizacao_diaria_Edri" ou CSV/xlsx dentro de rotinas/saidas/AAAA-MM-DD/).
- Não envia mensagem e não grava na planilha do sócio sem confirmação.

## 6. Automatizável x manual

Automatizável (regras determinísticas): passos 2 a 11 — leitura, normalização, datas, deduplicação, cruzamento, classificação, tabelas e lista de exceções.

Continua manual:
- **Download das planilhas.** Hoje é feito à mão. Automatizar exigiria acesso ao Drive, com credenciais no Keychain. **[a confirmar]**
- **Escolher a versão oficial** quando há cópias divergentes (E2).
- **Decidir o que fazer com dias sem leads** (E3).
- **Investimento e CAC.** O dado ainda não foi enviado, então ficam fora desta rotina.
- **Envio ao sócio.** Sempre manual.
- **Coorte de dezembro.** Depende da resposta da pergunta 3.

## 7. Riscos
- **Gravar duplicado:** rodar duas vezes pode somar a mesma conta duas vezes na planilha diária. Usar chave por rodada e sobrescrever apenas a saída daquela rodada.
- **Exportação parcial tratada como completa:** leads e contas ficam subestimados, e a conta aparece como "Não abriu" quando na verdade abriu depois do download.
- **Trocar EDRI por HSG pelo nome do arquivo:** atribuição errada nos dois programas (E4).
- **Fuso horário:** lead atribuído ao dia errado (E6).
- **Apagar dados:** o script não deve apagar nada. Fazer backup antes de sobrescrever qualquer saída.
- **Credenciais:** nenhuma necessária hoje, pois os arquivos são locais. Se entrar o Drive, a chave deve ficar no Keychain.

## 8. Perguntas para aprovação
1. Frequência e prazo da rotina?
2. Em qual pasta ficam os arquivos e como escolher o mais recente de cada tipo?
3. A coorte de dezembro usa última entrada em dezembro, ou continua em novembro até fechar o mês?
4. Destino da saída: qual aba ou arquivo?
5. Investimento e CAC entram nesta rotina?
6. Entre cópias divergentes, qual é a fonte oficial?
7. CNPJ que aparece no EDRI e no HSG conta para os dois?
8. Dia sem leads: alertar ou tratar como zero?
9. O download continua manual ou deve ser automatizado via Drive?
