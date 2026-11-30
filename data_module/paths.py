from pathlib import Path


DATA_DIR = Path(__file__).resolve().parent
DB_PATH = str(DATA_DIR / "bank_data.db")
DICTIONARY_PATH = str(DATA_DIR / "data_dictionary.json")
ETALON_PATH = str(DATA_DIR / "etalon_sql.json")
