import json
import os


def split_into_batches(events, n_batches):
    """Cut a list of updates into n roughly equal batches, keeping their order."""
    size = -(-len(events) // n_batches)  # ceiling division
    return [events[i:i + size] for i in range(0, len(events), size)]


def write_batch(events, folder, batch_no):
    """Write one batch as a JSON Lines file: one update per line. Returns the file path."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"payments_{batch_no:05d}.jsonl")
    if os.path.exists(path):
        raise FileExistsError(f"{path} already exists; never rewrite a landed file")
    with open(path, "w") as f:
        for event in events:
            f.write(json.dumps(event) + "\n")
    return path