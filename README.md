# PS4 DB Rebuilder — fix_db.py

Script para reconstruir/completar o `app.db` do PS4 (usado pelo sistema para
listar os jogos instalados), preenchendo automaticamente os jogos que estão
na pasta `/user/app/` mas que não aparecem no banco de dados.

## O que o script faz

1. Conecta via FTP no PS4 (jailbreak com servidor FTP ativo, ex: FTP payload).
2. Lista os títulos presentes em `/user/app/`.
3. Baixa o `app.db` de `/system_data/priv/mms/`.
4. Para cada tabela `tbl_appbrowse_*`, descobre quais `titleId` estão
   faltando e insere uma linha para cada um, lendo as infos do jogo
   (`param.sfo` e tamanho do `.pkg`) diretamente do PS4.
5. Faz o mesmo para a tabela `tbl_appinfo`.
6. Reenvia o `app.db` corrigido de volta para o PS4.

## Requisitos

- Python 3
- PS4 em jailbreak com FTP habilitado
- Módulos do projeto original: `appinfo.py` e a pasta `sfo/` (com `sfo.py`)
  precisam estar no mesmo diretório do script
- Bibliotecas padrão: `sqlite3`, `ftplib`, `argparse` (já vêm com o Python)

## Uso

```bash
python3 fix_db.py <IP_DO_PS4> [--port 2121] [--fw 6.72]
```

Exemplo:

```bash
python3 fix_db.py 192.168.1.50
```

Parâmetros:

| Parâmetro | Obrigatório | Padrão | Descrição |
|---|---|---|---|
| `PS4_IP` | Sim | — | IP do PS4 na rede local |
| `--port` | Não | `2121` | Porta do servidor FTP do PS4 |
| `--fw` | Não | `6.72` | Mantido por compatibilidade — **não é mais necessário** (veja abaixo) |

## O problema corrigido

A versão anterior montava o `INSERT INTO tbl_appbrowse_... VALUES (...)`
com uma tupla de valores fixa (`value_format`), escolhida com base no
`--fw` informado. Se o número de valores nessa tupla não batesse
exatamente com o número de colunas da tabela real do seu `app.db`, o
SQLite recusava a query:

```
sqlite3.OperationalError: table tbl_appbrowse_XXXXXXXXXX has 57 columns but 53 values were supplied
```

Isso acontecia porque o `app.db` enviado tinha tabelas com **57 colunas**,
mas os templates hardcoded do script só previam **53** valores — ou seja,
o dicionário de colunas estava desatualizado em relação ao esquema real.

**Correção:** o script agora lê o esquema real de cada tabela com
`PRAGMA table_info(tabela)` antes de montar o `INSERT`. Assim:

- O número de colunas e de valores **sempre bate**, seja qual for a
  versão/variação do `app.db`.
- Um dicionário (`build_known_values`) preenche os campos que sabemos
  gerar (título, tamanho, ID de conteúdo, datas, etc.); qualquer coluna
  desconhecida recebe `NULL` automaticamente.
- O `INSERT` passou a usar parâmetros (`?`) em vez de montar a query por
  concatenação de string, evitando erros de aspas em nomes de jogos com
  caracteres especiais.

## Observações

- Faça backup do `app.db` original antes de rodar o script (ele já baixa
  uma cópia para `tmp/app.db`, mas é bom guardar uma cópia extra à parte).
- Se uma versão futura do firmware mudar novamente os nomes/tipos de
  coluna das tabelas, basta ajustar o dicionário `build_known_values()`
  em `fix_db.py` — a lógica de montagem do `INSERT` não precisa mudar.
