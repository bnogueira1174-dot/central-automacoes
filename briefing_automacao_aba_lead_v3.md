# Briefing — Automação #2: v3 (geração v2 + upload automático no CRM)

> Estende a v2. A **geração** dos três arquivos continua exatamente como está em `gerar_recortes.py` (v2). O que este documento adiciona é a **Parte B**: subir os três arquivos no CRM interno da Aliest por automação de navegador.
> Nada aqui toca C6, 2FA ou carimbo de leads.

---

## PARTE A — Geração (sem mudança, só referência)

Mantém a v2:
- Entrada: "Analitico Leads - <data>.xlsx".
- Saídas em `~/Downloads`: `pendencias.xlsx` (CNPJ, Pendência), `bko.xlsx` (CNPJ), `reprovados.xlsx` (CNPJ).
- **Cabeçalho mantido** nos três arquivos — o CRM descarta a primeira linha por reconhecê-la como cabeçalho. Não remover.

---

## PARTE B — Upload no CRM (novo)

### B.1 Alvo
- CRM: `https://crmaliest.up.railway.app/kanban`
- Usuário: Bruno (superadmin), já autenticado.
- É o CRM interno da Aliest; o upload é o uso normal da ferramenta de importação.

### B.2 Caminho na interface (idêntico nos três casos, muda só o item e o botão)
1. Menu lateral esquerdo → ícone **Evidências**.
2. Aba **CADASTRO** (fica à direita, abre submenu).
3. Escolher o item do submenu conforme o arquivo.
4. Em "Planilha de ...", clicar em **Selecionar arquivo** e apontar o arquivo.
5. Clicar no botão **Importar ...**.
6. Aguardar e capturar a confirmação (sucesso/erro).

### B.3 Mapa arquivo → destino

| Arquivo (`~/Downloads`) | Submenu em CADASTRO | Botão de importação |
|---|---|---|
| `pendencias.xlsx` | CADASTRAR PENDÊNCIAS | Importar pendências |
| `reprovados.xlsx` | CADASTRAR REPROVADOS | Importar reprovados |
| `bko.xlsx` | CADASTRAR BKO | Importar BKO |

### B.4 Mecânica (como implementar sem fragilidade)
- Usar **Playwright (Python)**, mesma stack do script da v2.
- **Sessão logada:** rodar com um **perfil persistente** (`launch_persistent_context` apontando para uma pasta de perfil dedicada). Na primeira vez, o Bruno faz login manual uma vez; nas próximas, a sessão é reaproveitada. Não automatizar/guardar senha no código.
- **Upload do arquivo:** localizar o `<input type="file">` (o "Selecionar arquivo" é um rótulo estilizado por cima dele) e usar **`set_input_files(caminho)`**. **Não** tentar dirigir a janela de arquivo do sistema operacional — é o que mais quebra.
- **Seleção por texto exato:** clicar a aba "CADASTRO" e depois o item do submenu pelo texto exato ("CADASTRAR PENDÊNCIAS" etc.), e o botão pelo texto exato ("Importar pendências" etc.).
- **Confirmação:** após clicar em importar, aguardar e capturar o resultado (toast de sucesso/erro ou a resposta de rede da requisição de import). Registrar para cada arquivo: OK ou FALHOU + motivo.

### B.5 Regras de segurança (obrigatórias)
1. **Verificação antes de tudo:** na **primeira execução**, importar **somente `pendencias.xlsx`**, depois **parar** e pedir ao Bruno para conferir na aba **Listagem** se entrou certo. Só depois liberar os outros dois. Depois de validado, as execuções seguintes podem rodar os três em sequência.
2. **Parar no primeiro erro:** se uma importação falhar ou a confirmação não aparecer, **parar** e reportar qual arquivo falhou. Não seguir para o próximo às cegas.
3. **Não reimportar em caso de dúvida:** se não der para confirmar se o import foi aplicado, **não** repetir o upload (risco de duplicar registros). Reportar e deixar o Bruno checar.
4. **Rede de proteção:** o CRM tem a aba **DESFAZER AÇÕES**. Se um import entrar errado, é por ali que se reverte. A automação não deve tentar desfazer sozinha.
5. Pré-checagem: antes de subir, confirmar que os três arquivos existem em `~/Downloads` e não são de uma rodada antiga (conferir data de modificação). Se algum estiver velho ou faltando, avisar e não subir.

### B.6 Resumo ao final
Para cada arquivo: destino, nº de linhas enviadas, e resultado (OK / FALHOU + motivo).

---

## Fora de escopo
- C6, 2FA, carimbo de leads.
- Login automatizado com senha gravada (usar sessão persistente).

## Futuro (não implementar agora)
- Se o CRM expuser um **endpoint de API de importação**, trocar o upload por navegador por chamada direta à API — bem mais robusto que clicar na tela. Vale perguntar ao dev do CRM.
