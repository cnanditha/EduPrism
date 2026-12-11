"""Create all tables. Run from the backend folder:  python ../scripts/init_db.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.db.session import init_db, engine
from sqlalchemy import inspect

init_db()
print(f"Created {len(inspect(engine).get_table_names())} tables.")
