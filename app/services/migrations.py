"""Micro-migrations automatiques : ajoute les colonnes manquantes aux
tables déjà existantes en production, sans jamais toucher aux données.

SQLAlchemy `Base.metadata.create_all()` ne crée que les TABLES manquantes,
jamais les colonnes manquantes sur une table déjà existante. Comme ce
projet n'utilise pas d'outil de migration dédié (Alembic serait
disproportionné ici), ce module comble ce manque de façon minimaliste :
au démarrage, pour chaque colonne du modèle absente de la table réelle,
on exécute un simple `ALTER TABLE ... ADD COLUMN`.
"""

from sqlalchemy import Integer, String, Boolean, Float, inspect, text
from sqlalchemy.engine import Engine

from app.database import Base


def _column_ddl_type(col) -> str:
    if isinstance(col.type, Boolean):
        return "BOOLEAN"
    if isinstance(col.type, Integer):
        return "INTEGER"
    if isinstance(col.type, Float):
        return "FLOAT"
    if isinstance(col.type, String):
        return f"VARCHAR({col.type.length})" if col.type.length else "VARCHAR"
    return "TEXT"


def run_lightweight_migrations(engine: Engine) -> None:
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue  # table toute neuve : create_all() l'a déjà créée complète
            existing_columns = {c["name"] for c in inspector.get_columns(table.name)}
            for col in table.columns:
                if col.name in existing_columns:
                    continue
                ddl_type = _column_ddl_type(col)
                default_clause = ""
                if col.default is not None and col.default.is_scalar:
                    value = col.default.arg
                    if isinstance(value, bool):
                        default_clause = f" DEFAULT {1 if value else 0}"
                    elif isinstance(value, (int, float)):
                        default_clause = f" DEFAULT {value}"
                    elif isinstance(value, str):
                        default_clause = f" DEFAULT '{value}'"
                conn.execute(text(
                    f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {ddl_type}{default_clause}'
                ))
