import json

def format_alpaca(example: dict) -> str:
    if example['input']:
        return (
            f"Instruction:\n{example['instruction']}\n\n"
            f"Input:\n{example['input']}\n\n"
            f"Response:\n{example['output']}"
        )
    else:
        return (
            f"Instruction:\n{example['instruction']}\n\n"
            f"Response:\n{example['output']}"
        )

with open("data/training/train.json") as f:
    train_data = json.load(f)

with open("data/training/val.json") as f:
    val_data = json.load(f)

train_formatted = [{"text": format_alpaca(d)} for d in train_data]
val_formatted = [{"text": format_alpaca(d)} for d in val_data]

with open("data/training/train_formatted.json", "w") as f:
    json.dump(train_formatted, f, indent=2)

with open("data/training/val_formatted.json", "w") as f:
    json.dump(val_formatted, f, indent=2)

print(f"Formatted {len(train_formatted)} training examples")
print(f"Formatted {len(val_formatted)} validation examples")

print("\nFORMATTED EXAMPLE")
print(train_formatted[0]['text'])
