import sys
from datetime import date
from config import load_settings
from database import Database
from src.queries import __file__ as q
from pathlib import Path

settings = load_settings()
db = Database(settings.database_url)

sql = Path("src/queries/necessidade_compra.sql").read_text(encoding="utf-8")
df = db.read_sql(sql, {"emi_de": "2026-04-01", "emi_ate": "2026-04-10"})

resultado = []
resultado.append(f"Total linhas: {len(df)}")
resultado.append(f"Colunas: {list(df.columns)}")

if not df.empty:
    resultado.append(f"\ncod_loja únicos: {sorted(df['cod_loja'].dropna().unique().astype(str).tolist())}")
    if 'loja_codigo_descricao' in df.columns:
        resultado.append(f"loja_codigo_descricao sample: {df['loja_codigo_descricao'].dropna().unique()[:5].tolist()}")
    if 'cod_departamento' in df.columns:
        resultado.append(f"cod_departamento sample: {df['cod_departamento'].dropna().unique()[:10].tolist()}")
        resultado.append(f"cod_departamento nulls: {df['cod_departamento'].isna().sum()}")

with open("diagnostico.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(resultado))

db.dispose()
print("OK - ver diagnostico.txt")
