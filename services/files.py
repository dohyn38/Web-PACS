"""처리 결과 이미지 파일 저장소(JCloud 영구 디스크). 담당: C(참조 정보), 이미지 배열은 B/A가 전달."""
from pathlib import Path

import numpy as np


class LocalFileStore:
    def __init__(self, root="data/results"):
        self.root = Path(root)

    def save_array(self, rel_path: str, image: np.ndarray) -> str:
        """결과 배열을 .npy로 저장하고 참조 경로를 반환. 기존 파일은 덮어쓰지 않는다."""
        path = self.root / rel_path
        if path.exists():
            raise FileExistsError(rel_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.save(path, image)
        return rel_path

    def load_array(self, rel_path: str) -> np.ndarray:
        return np.load(self.root / rel_path)

    def exists(self, rel_path: str) -> bool:
        return (self.root / rel_path).exists()

    def delete(self, rel_path: str):
        (self.root / rel_path).unlink(missing_ok=True)
