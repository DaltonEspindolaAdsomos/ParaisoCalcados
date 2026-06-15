# Sistema de Necessidade de Compra

Aplicação Python para analisar **estoque atual x histórico de vendas** em um
período e calcular a **Necessidade de Compra** por item, com agrupamentos
flexíveis (loja, grupo de loja, departamento, marca, grupo, subgrupo, grade,
produto).

Arquitetura pensada para ser reutilizada em múltiplos projetos de BI:

```
run_app.py            -> orquestração / CLI
config.py             -> configurações (.env)
database.py           -> conexão PostgreSQL (SQLAlchemy)
src/
  queries/            -> SQL versionado
  services/           -> regras de negócio
  utils/              -> utilidades (logger, etc)
```

## Requisitos

- Python 3.11+
- PostgreSQL acessível
- Dependências: ver `requirements.txt`

## Instalação

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # ajuste as credenciais
```

Variáveis de ambiente:

| Variável     | Descrição                |
|--------------|--------------------------|
| `DB_HOST`    | Host PostgreSQL          |
| `DB_PORT`    | Porta (default 5432)     |
| `DB_NAME`    | Nome do banco            |
| `DB_USER`    | Usuário                  |
| `DB_PASSWORD`| Senha                    |
| `LOG_LEVEL`  | INFO / DEBUG (opcional)  |

## Uso

```bash
python run_app.py --emi-de 2026-05-01 --emi-ate 2026-05-31 --dias-cobertura 30
```

Filtros opcionais (aceitam lista separada por vírgula):

```bash
python run_app.py \
  --emi-de 2026-05-01 --emi-ate 2026-05-31 \
  --dias-cobertura 45 \
  --loja 1,2,3 --marca NIKE,ADIDAS \
  --departamento CALCADOS \
  --export saida.xlsx --top 50
```

Saída: tabela com `cod_loja`, `cod_produto`, `cod_cor`, `cod_tam`, `saldo`,
`quantidade_faturada`, `media_diaria`, `cobertura_dias`, `necessidade_compra`.

## Lógica de cálculo

```
dias_periodo       = (emi_ate - emi_de) + 1
media_diaria       = quantidade_faturada / dias_periodo
estoque_desejado   = media_diaria * dias_cobertura_desejada
necessidade_compra = max(0, estoque_desejado - saldo)
cobertura_dias     = saldo / media_diaria  (NaN quando média = 0)
```

## Agrupamentos

Use `NecessidadeService.agrupar(df, by=[...])` para somar por qualquer
combinação de colunas presentes no DataFrame (ex.: loja+marca, departamento,
etc.).

## Observação importante sobre o SQL

O arquivo `src/queries/necessidade_compra.sql` foi escrito a partir da consulta
de referência fornecida. **Os nomes de coluna para os filtros opcionais
(grupo, subgrupo, departamento, marca, grupo de loja) precisam ser ajustados
ao schema real do seu ERP** — os placeholders estão comentados ao final do
SQL e mapeados em `FILTROS_DISPONIVEIS` dentro do serviço.

## Reuso em outros projetos de BI

- `database.py` é genérico — qualquer projeto pode usar `Database.read_sql()`.
- `src/utils/logger.py` é genérico.
- Para um novo indicador: crie `src/queries/<novo>.sql` e
  `src/services/<novo>_service.py` seguindo o mesmo padrão.
