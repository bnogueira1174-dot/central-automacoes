# automacao-cac

Coleta diaria do CAC (agendada no macOS via launchd, 06:00 e 08:00) e geracao de recortes para o CRM.

Credenciais ficam no Keychain do macOS (`aliest-crm`, `aliest-edri`, `aliest-otima`), nunca neste repositorio.
Dados de coleta (`logs/`, planilhas) tambem ficam fora do git.

**Nunca tornar este repositorio publico sem antes trocar o link do Reportei no `coletar_cac.py`.**
