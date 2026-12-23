import requests, json
from pathlib import Path
from datetime import datetime

BASE = "https://openrouter.ai/api/frontend/v1/stats/"
EXTENSION = "model-activity"

def fetch_activity(permaslug: str, variant: str = "standard") -> list[dict]:
    r = requests.get(BASE, params={"permaslug": permaslug, "variant": variant}, headers={"User-Agent": "ASVSP-project"}, timeout=20)
    r.raise_for_status()
    return r.json()["data"]["analytics"]

if __name__ == "__main__":
    model = "openai/gpt-oss-120b"
    rows = fetch_activity(model)

    dir_path = Path("/home/windhawk/Desktop/BigData/projekat/model-analysis/src/model_analysis/data/openrouter/")
    today = datetime.now()
    file_dir = dir_path / model.replace('/', '_') / today.strftime("%d-%m-%Y") / f"{today.strftime("%H%M%S")}.json"
    file_dir.parent.mkdir(parents=True, exist_ok=True)

    with open(file_dir, 'w', encoding='utf-8') as f:
        json.dump(rows, f, ensure_ascii=False, indent=4)
    