# Afsphere

P?ginas web, API Flask e acesso a PostgreSQL com Psycopg 3.

## Executar

```powershell
python -m pip install -r requirements.txt
$env:DATABASE_URL = "postgresql://utilizador:password@localhost/afsphere"
psql $env:DATABASE_URL -v ON_ERROR_STOP=1 -f psql/init_tables.sql
psql $env:DATABASE_URL -v ON_ERROR_STOP=1 -f psql/init_functions.sql
psql $env:DATABASE_URL -v ON_ERROR_STOP=1 -f psql/init_procedures.sql
python -m flask --app afsphere.FlaskApp run
```

Numa instalaÃ§Ã£o existente, reaplica `init_functions.sql` para atualizar a criaÃ§Ã£o
 e a validaÃ§Ã£o de sessÃµes. Os scripts nÃ£o foram executados automaticamente.

A aplica??o ? criada diretamente em `FlaskApp.py`, com rotas `@app.route`.
A liga??o de cada pedido fica em `flask.g.db`, evitando partilhar transa??es
entre utilizadores. Configura `DATABASE_URL` e `SESSION_COOKIE_SECURE` em `app.config`.
Ativa `SESSION_COOKIE_SECURE=True` quando servires a aplicaÃ§Ã£o por HTTPS.
Cada pedido usa a sua prÃ³pria ligaÃ§Ã£o: respostas abaixo de 400 fazem commit;
erros fazem rollback e a ligaÃ§Ã£o Ã© sempre fechada.

## Base de dados e OIDs

```python
import os
from afsphere.AfsphereDB import AfsphereDB

with AfsphereDB(os.environ["DATABASE_URL"]) as db:
    file = db.insert_file_content("exemplo.txt", b"ola mundo")
    oid = file["file_content"]
    content = db.read_oid(oid)
    part = db.read_oid(oid, offset=0, length=3)
    db.write_oid(oid, b"OLA", offset=0)
```

- `create_oid(content=b"")`: cria um large object e devolve o OID.
- `read_oid(oid, offset=0, length=None)`: lÃª bytes; sem length carrega o objeto completo em memÃ³ria.
- `write_oid(oid, content, offset=0)`: escreve bytes, preservando o conteÃºdo posterior.
- `delete_oid(oid)`: apaga o objeto; as referÃªncias nas tabelas devem ser removidas na mesma transaÃ§Ã£o.
- `insert_file_content(file_name, content)`: cria o objeto e o registo de ficheiro atomicamente.

As operaÃ§Ãµes usam as [funÃ§Ãµes oficiais de large objects](https://www.postgresql.org/docs/current/lo-funcs.html).
O contexto `with` confirma alteraÃ§Ãµes no sucesso e reverte-as em caso de erro.
Fora do contexto, chama `commit()` ou `rollback()` e `close()` explicitamente.
Uma instÃ¢ncia de `AfsphereDB` deve pertencer a uma Ãºnica unidade de trabalho.

## API

`POST /api/login` recebe `username` (ou `user`) e `password` em JSON.
Devolve `session_token` e define o cookie `login_key`, HttpOnly e SameSite=Lax.
As restantes rotas exigem esse cookie e uma sessÃ£o nÃ£o expirada.

`POST /api/question` recebe `question`, `tags` (lista de nomes) e `question_types`
(lista de c?digos existentes), e devolve `question_id` com estado 201. Tags e
tipos s?o opcionais. A pergunta e as associa??es s?o guardadas numa transa??o.
`insert_tag(nome)` cria uma tag s? com o nome se n?o existir; preserva o conte?do
e os restantes campos das tags existentes.
O campo `user_id` deixou de ser devolvido: a tabela question nÃ£o tem esse campo.

MantÃªm-se as seis rotas GET `/api/search_{tags,questions,files}_{all,paginated}`.
`tags` e `question_types` sÃ£o listas separadas por espaÃ§os. A paginaÃ§Ã£o comeÃ§a
em zero, usa 32 resultados por omissÃ£o e aceita entre 1 e 100 por pÃ¡gina.
Pedidos invÃ¡lidos devolvem 400 em JSON.

Foram removidos o import inexistente de AppUser, redirecionamentos para pÃ¡ginas
inexistentes e a blacklist permanente em memÃ³ria. Se precisares de limitar
 tentativas de login, configura esse limite no proxy ou num armazenamento partilhado.

## Testes

```powershell
python -m unittest discover -s tests -v
```

Os testes usam doubles da base de dados e verificam as rotas, validaÃ§Ã£o,
transaÃ§Ãµes e chamadas de OID. NÃ£o substituem um teste de integraÃ§Ã£o com PostgreSQL.

## P?ginas web

- `/`: in?cio, com liga??es para criar e pesquisar perguntas.
- `/login`: formul?rio que chama `POST /api/login` e abre o in?cio ap?s autentica??o.
- `/questions/new`: conte?do, sele??o de tipos existentes e tags separadas por espa?os.
- `/questions`: pesquisa paginada por tags e tipos; filtros vazios mostram todas as perguntas.

Sem sess?o v?lida, os pedidos a p?ginas e APIs protegidas redirecionam para
`/login`. O JavaScript acompanha esse redirecionamento quando a sess?o expira.
Login e ficheiros est?ticos s?o p?blicos; os ficheiros est?ticos n?o contam
para o limite de acessos. IPs na blacklist continuam a receber 401.

Os tipos s?o lidos da tabela `question_type`. Podem ser configurados com
`db.insert_question_type("texto", "Resposta em texto")` dentro de uma transa??o.
A pesquisa exige todas as tags e aceita qualquer um dos tipos selecionados.

Os testes renderizam os templates e exercitam as rotas com a base de dados
simulada. A integra??o com PostgreSQL e a intera??o visual num navegador
n?o foram validadas neste ambiente.
