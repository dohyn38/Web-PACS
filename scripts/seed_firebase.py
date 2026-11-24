"""테스트 계정 3개(등록/검토/관리)를 Firebase Auth에 만들고 users/{uid}에 역할을 기록한다.

사용: uv run python scripts/seed_firebase.py path/to/serviceAccount.json
비밀번호는 실행 시 입력(저장소에 남기지 않음). 키 파일 경로는 저장소 밖에 둔다.
"""
import getpass
import json
import sys

import firebase_admin
from firebase_admin import auth, credentials, firestore

ACCOUNTS = [
    ("registrar@pacs.test", "registrar"),
    ("reviewer@pacs.test", "reviewer"),
    ("admin@pacs.test", "admin"),
]


def main(key_path):
    firebase_admin.initialize_app(credentials.Certificate(json.load(open(key_path))))
    db = firestore.client()
    pw = getpass.getpass("테스트 계정 공통 비밀번호(6자 이상): ")
    for email, role in ACCOUNTS:
        try:
            u = auth.get_user_by_email(email)
            auth.update_user(u.uid, password=pw)
        except auth.UserNotFoundError:
            u = auth.create_user(email=email, password=pw)
        db.collection("users").document(u.uid).set({"email": email, "role": role})
        print(f"{role:10s} {email} uid={u.uid}")


if __name__ == "__main__":
    main(sys.argv[1])
