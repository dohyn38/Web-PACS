"""문서 저장소 추상화. 담당: C.

운영: FirestoreStore (Cloud Firestore), 테스트: MemoryStore.
업무 로직은 이 인터페이스만 사용하므로 Firebase 없이 테스트할 수 있다.
"""
import copy
import uuid


class AlreadyExists(Exception):
    pass


class NotFound(Exception):
    pass


class MemoryStore:
    def __init__(self):
        self._data = {}

    def get(self, col, doc_id):
        doc = self._data.get(col, {}).get(doc_id)
        return copy.deepcopy(doc) if doc is not None else None

    def create(self, col, doc_id, data):
        """이미 있으면 AlreadyExists (중복 기록 방지용)."""
        docs = self._data.setdefault(col, {})
        if doc_id in docs:
            raise AlreadyExists(f"{col}/{doc_id}")
        docs[doc_id] = copy.deepcopy(data)

    def add(self, col, data):
        doc_id = uuid.uuid4().hex
        self.create(col, doc_id, data)
        return doc_id

    def create_many(self, items):
        """[(col, doc_id, data), ...] 전부 만들거나 하나도 만들지 않는다(원자적)."""
        for col, doc_id, _ in items:
            if doc_id in self._data.get(col, {}):
                raise AlreadyExists(f"{col}/{doc_id}")
        for col, doc_id, data in items:
            self.create(col, doc_id, data)

    def update(self, col, doc_id, data):
        docs = self._data.get(col, {})
        if doc_id not in docs:
            raise NotFound(f"{col}/{doc_id}")
        docs[doc_id].update(copy.deepcopy(data))

    def query(self, col, **filters):
        out = []
        for doc_id, doc in self._data.get(col, {}).items():
            if all(doc.get(k) == v for k, v in filters.items()):
                out.append({"id": doc_id, **copy.deepcopy(doc)})
        return out

    def delete(self, col, doc_id):
        self._data.get(col, {}).pop(doc_id, None)


class FirestoreStore:
    """firebase-admin 기반. 서버(Streamlit)에서만 사용한다."""

    def __init__(self, client):
        self._db = client

    def get(self, col, doc_id):
        snap = self._db.collection(col).document(doc_id).get()
        return snap.to_dict() if snap.exists else None

    def create(self, col, doc_id, data):
        from google.api_core.exceptions import AlreadyExists as _AE
        try:
            self._db.collection(col).document(doc_id).create(data)
        except _AE as e:
            raise AlreadyExists(f"{col}/{doc_id}") from e

    def add(self, col, data):
        _, ref = self._db.collection(col).add(data)
        return ref.id

    def create_many(self, items):
        """[(col, doc_id, data), ...] 하나의 배치로 원자적 생성. 이미 있으면 AlreadyExists."""
        from google.api_core.exceptions import AlreadyExists as _AE
        batch = self._db.batch()
        for col, doc_id, data in items:
            batch.create(self._db.collection(col).document(doc_id), data)
        try:
            batch.commit()
        except _AE as e:
            raise AlreadyExists(str(e)) from e

    def update(self, col, doc_id, data):
        from google.api_core.exceptions import NotFound as _NF
        try:
            self._db.collection(col).document(doc_id).update(data)
        except _NF as e:
            raise NotFound(f"{col}/{doc_id}") from e

    def query(self, col, **filters):
        q = self._db.collection(col)
        for k, v in filters.items():
            q = q.where(k, "==", v)
        return [{"id": s.id, **s.to_dict()} for s in q.stream()]

    def delete(self, col, doc_id):
        self._db.collection(col).document(doc_id).delete()
