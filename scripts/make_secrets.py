"""서비스 계정 JSON + 웹 apiKey로 .streamlit/secrets.toml 을 만든다 (값은 출력하지 않음).

사용: uv run python scripts/make_secrets.py ~/keys/pacs-sa.json <웹 apiKey>
"""
import json
import sys
from pathlib import Path

FIELDS = ["type", "project_id", "private_key_id", "private_key", "client_email",
          "client_id", "token_uri"]


def main(key_path, api_key):
    sa = json.load(open(Path(key_path).expanduser()))
    lines = [f"firebase_web_api_key = {json.dumps(api_key)}", "",
             "[firebase_service_account]"]
    lines += [f"{k} = {json.dumps(sa[k])}" for k in FIELDS if k in sa]
    out = Path(__file__).resolve().parent.parent / ".streamlit" / "secrets.toml"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    print(f"작성 완료: {out} (project_id={sa.get('project_id')})")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
