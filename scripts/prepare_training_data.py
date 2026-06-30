import psycopg2
import json
import os
import random
from dotenv import load_dotenv

load_dotenv()

conn = psycopg2.connect(
    dbname=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT")
)
cur = conn.cursor()

cur.execute("""SELECT entry_name, protein_name, gene_names, function_cc, subcellular_location, pathway, catalytic_activity, cofactor, ec_number FROM proteins WHERE function_cc IS NOT NULL AND subcellular_location IS NOT NULL AND gene_names IS NOT NULL LIMIT 5000""")

rows = cur.fetchall()
columns = [desc[0] for desc in cur.description]
print(f"Fetched {len(rows)} proteins for training data")

training_pairs = []

for row in rows:
    data = dict(zip(columns, row))

    entry = data['entry_name']
    protein = data['protein_name']
    gene = data['gene_names'].split()[0] if data['gene_names'] else None
    function = data['function_cc']
    location = data['subcellular_location']
    pathway = data['pathway']
    catalytic = data['catalytic_activity']
    cofactor = data['cofactor']
    ec = data['ec_number']

    if function:
        training_pairs.append({
            "instruction": f"What is the function of the {gene} protein?",
            "input": "",
            "output": f"{entry} ({protein}) - {function[:500]}"
        })

    if location:
        training_pairs.append({
            "instruction": f"Where is {gene} located in the cell?",
            "input": "",
            "output": f"{entry} is located in: {location[:300]}"
        })

    if pathway:
        training_pairs.append({
            "instruction": f"Which biological pathway involves {gene}?",
            "input": "",
            "output": f"{entry} is involved in: {pathway[:300]}"
        })

    if catalytic:
        training_pairs.append({
            "instruction": f"What catalytic activity does {gene} have?",
            "input": "",
            "output": f"{entry} catalyzes: {catalytic[:300]}"
        })

    training_pairs.append({
        "instruction": f"Give me a brief scientific summary of {gene}.",
        "input": "",
        "output": (
            f"Protein: {protein}\n"
            f"Entry: {entry}\n"
            f"Function: {function[:300] if function else 'N/A'}\n"
            f"Location: {location[:200] if location else 'N/A'}\n"
            f"EC Number: {ec if ec else 'N/A'}"
        )
    })

random.shuffle(training_pairs)

split = int(len(training_pairs) * 0.9)
train_data = training_pairs[:split]
val_data = training_pairs[split:]

print(f"Training pairs: {len(train_data)}")
print(f"Validation pairs: {len(val_data)}")

os.makedirs("data/training", exist_ok=True)

with open("data/training/train.json", "w") as f:
    json.dump(train_data, f, indent=2)

with open("data/training/val.json", "w") as f:
    json.dump(val_data, f, indent=2)

print("Training data saved to data/training/")

print("\nSAMPLE TRAINING PAIR")
print(json.dumps(train_data[0], indent=2))

cur.close()
conn.close()
