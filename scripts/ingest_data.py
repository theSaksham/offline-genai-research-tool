import pandas as pd
import psycopg2
from psycopg2.extras import execute_batch
from dotenv import load_dotenv
import os
import re

load_dotenv()

TSV_PATH = "raw_data/human_proteins.tsv"
BATCH_SIZE = 500

def clean_text(val):
    if pd.isna(val):
        return None
    return str(val).strip()

def extract_length(val):
    try:
        return int(val)
    except:
        return None

print("Loading TSV...")
df = pd.read_csv(TSV_PATH, sep='\t', low_memory=False)
print(f"Loaded {len(df)} rows, {len(df.columns)} columns")
print(f"Columns: {df.columns.tolist()}")

df.columns = [col.strip() for col in df.columns]

COLUMN_MAP = {
    'Entry Name': 'entry_name',
    'Protein names': 'protein_name',
    'Gene Names': 'gene_names',
    'Organism': 'organism',
    'Length': 'length',
    'Function [CC]': 'function_cc',
    'Catalytic activity': 'catalytic_activity',
    'Pathway': 'pathway',
    'Active site': 'active_site',
    'Cofactor': 'cofactor',
    'DNA binding': 'dna_binding',
    'EC number': 'ec_number',
    'Subcellular location [CC]': 'subcellular_location'
}

df.rename(columns=COLUMN_MAP, inplace=True)

conn = psycopg2.connect(
    dbname=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT")
)
cur = conn.cursor()

INSERT_QUERY = """INSERT INTO proteins (entry_name, protein_name, gene_names, organism, length, function_cc, catalytic_activity, pathway, active_site, cofactor, dna_binding, ec_number, subcellular_location) VALUES (%s, %s, %s, %s,%s, %s, %s, %s, %s, %s, %s, %s,%s)ON CONFLICT (entry_name) DO NOTHING;"""

records = []
for _, row in df.iterrows():
    records.append((
        clean_text(row.get('entry_name')),
        clean_text(row.get('protein_name')),
        clean_text(row.get('gene_names')),
        clean_text(row.get('organism')),
        extract_length(row.get('length')),
        clean_text(row.get('function_cc')),
        clean_text(row.get('catalytic_activity')),
        clean_text(row.get('pathway')),
        clean_text(row.get('active_site')),
        clean_text(row.get('cofactor')),
        clean_text(row.get('dna_binding')),
        clean_text(row.get('ec_number')),
        clean_text(row.get('subcellular_location'))
    ))

print(f"Records - {len(records)}  in batches - {BATCH_SIZE}")
execute_batch(cur, INSERT_QUERY, records, page_size=BATCH_SIZE)
conn.commit()
print("Data inserted")

print("Updating search")
cur.execute("""
    UPDATE proteins SET search_vector = to_tsvector('english',
            COALESCE(entry_name, '') || ' ' ||
            COALESCE(protein_name, '') || ' ' ||
            COALESCE(gene_names, '') || ' ' ||
            COALESCE(function_cc, '') || ' ' ||
            COALESCE(pathway, '') || ' ' ||
            COALESCE(subcellular_location, '')
        );
""")
conn.commit()
print("Search vectors updated")

cur.execute("SELECT COUNT(*) FROM proteins;")
count = cur.fetchone()[0]
print(f"\nTotal proteins in DB: {count}")

cur.close()
conn.close()
