# Web-PACS

영상처리와 사전학습 AI 폐렴 소견 분류 기능을 갖춘 **교육용 웹 PACS 프로토타입**입니다.  
(Python Streamlit · Firebase Authentication · Cloud Firestore · TorchXRayVision · JCloud)

> **교육용 안내:** 본 서비스는 공개 데이터셋과 모의 케이스로 동작하는 교육용 프로토타입입니다. 실제 환자 정보를 사용하지 않으며, 영상처리·ROI 분석·AI 추론 결과는 참고용 교육 지표일 뿐 실제 임상 진단 목적이 아닙니다.

---

## 1. 주요 기능

- **케이스·영상 관리:** 모의 환자·케이스 등록, DICOM(`.dcm`) 원본 저장(덮어쓰기 방지), 검색 및 상태 필터
- **이미지 뷰어:** 원본 표시, 마우스 휠·슬라이더 확대/축소(1~4배), 이동·초기화, 원본/처리 결과 전후 비교
- **영상처리 알고리즘 3종 & ROI 분석:**
  - **CLAHE** (국소 명암 대비 향상)
  - **Median** (경계 보존 잡음 제거)
  - **Otsu** (사전 블러 기반 자동 임계값 영역 분리)
  - ROI(드래그/좌표 지정) 범위 검사 및 평균·분산·히스토그램 표시
- **AI 폐렴 소견 분류:** TorchXRayVision 사전학습 모델(`densenet121-res224-all`)을 활용한 흉부 X-ray 폐렴 소견 점수(0~1) 추론
- **특화 기능:** RSNA CSV 의심 영역 바로보기(선택 시 자동 확대 및 동일 위치·배율 전후 비교)
- **로그인·권한·검토 업무:** Firebase Authentication 로그인/로그아웃, 3개 역할(등록/검토/관리) 기반 서버 측 권한·접근 범위 제어, 상태 전이(`접수 → 배정 → 검토 중 → 완료`, 관리자 사유 기반 재검토), 메모(수정 이력 보존)·요약 리포트·변경 이력 Cloud Firestore 영구 저장

---

## 2. 디렉터리 구조

```text
Web-PACS/
├── .gitignore                  # 로컬 데이터·가상 환경·비밀 설정의 Git 추적 제외 규칙
├── .python-version             # 프로젝트 실행에 사용할 Python 버전 지정
├── .streamlit/
│   └── secrets.toml.example    # Firebase 연결에 필요한 Streamlit 설정 예시
├── README.md                   # 프로젝트 소개, 설치, 실행, 테스트 및 배포 안내
├── pacs_app.py                 # Streamlit 진입점, Firebase 로그인 및 세션 재검증
├── ui.py                       # 페이지 전환, 사이드바, RSNA CSV 의심 영역 불러오기
├── case_ui.py                  # 케이스 목록·검색·상세 조회 및 변경 이력 화면
├── viewer_ui.py                # DICOM 뷰어, 확대·축소, ROI 지정 및 영상 전후 비교
├── viewer_processing.py        # 영상 뷰어와 영상처리·ROI 분석 기능 연동
├── connected_ui.py             # 접수·배정·검토·결과 저장·기록 서비스와 화면 연동
├── ai_xray.py                  # 사전 학습 모델 연동, 흉부 X-ray 추론 및 폐렴 소견 점수 표시
├── page_meta.py                # 페이지 제목과 메뉴 등 화면 구성 정보 정의
├── styles.py                   # Streamlit 화면에 공통 스타일 적용
├── assets/
│   ├── ui/
│   │   ├── brand.html          # 서비스 이름과 브랜딩 표시용 HTML
│   │   ├── common.css          # 웹 화면의 공통 스타일 정의
│   │   └── home.html           # 홈 화면 표시용 HTML
│   └── viewer/
│       ├── canvas.css          # 영상 캔버스의 배치와 스타일 정의
│       ├── canvas.html         # 영상 캔버스를 표시하는 HTML 구조
│       ├── canvas.mjs          # 영상 확대·이동 및 마우스 드래그 ROI 지정 처리
│       └── roi-legend.html     # CSV 의심 영역과 직접 지정 ROI의 색상 범례
├── processing/
│   ├── algorithms.py           # CLAHE, Median, Otsu 알고리즘 및 공통 처리 함수
│   └── roi.py                  # ROI 범위 검증 및 평균·분산·히스토그램 계산
├── core/
│   ├── __init__.py             # core 패키지 초기화 파일
│   ├── roles.py                # 등록·검토·관리 역할과 역할별 권한 정의
│   └── workflow.py             # 검토 상태 전이 규칙과 상태별 허용 동작 정의
├── services/
│   ├── __init__.py             # services 패키지 초기화 파일
│   ├── auth.py                 # Firebase 로그인, ID 토큰 검증 및 사용자 역할 조회
│   ├── guard.py                # 서버 측 역할·접근 권한 검사
│   ├── store.py                # Firestore·메모리 저장소와 일괄 저장 기능
│   ├── files.py                # 영상처리 결과 배열(.npy)의 디스크 저장 및 조회
│   ├── intake.py               # DICOM 검증·원본 저장 및 케이스 접수 처리
│   └── review.py               # 담당자 배정, 상태 변경, 결과 저장, 메모·리포트·이력 관리
├── scripts/
│   ├── make_secrets.py         # 서비스 계정 JSON과 웹 API 키로 secrets.toml 생성
│   └── seed_firebase.py        # 역할별 테스트 계정 및 Firestore 사용자 문서 생성
├── docs/
│   ├── interface.md            # 화면과 영상처리 모듈 간 연동 규격
│   └── interface_C.md          # 인증·권한·검토·기록 서비스 연동 규격
├── tests/
│   ├── __init__.py             # tests 패키지 초기화 파일
│   ├── test_ai_xray.py          # AI 입력 검증 및 선택 실행 방식의 실제 모델 추론 테스트
│   ├── test_csv_regions.py      # RSNA CSV 소수점 좌표 파싱 테스트
│   ├── test_processing.py      # 영상처리 알고리즘, 원본 보존 및 ROI 분석 테스트
│   └── test_review.py          # 역할별 권한, 상태 전이, 중복 방지 및 저장 실패 복구 테스트
├── pyproject.toml              # 프로젝트 설정, Python 요구 버전 및 의존성 정의
└── uv.lock                     # 재현 가능한 설치를 위한 의존성 버전 잠금 파일
```

---

## 3. 설치 및 실행 환경 준비

사전 요구사항: **Python 3.12**, **[uv](https://docs.astral.sh/uv/)**

```bash
git clone https://github.com/dohyn38/Web-PACS.git
cd Web-PACS
uv sync
```
> Linux/Windows 환경에서는 `pyproject.toml`의 `pytorch-cpu` 인덱스를 통해 CPU 전용 PyTorch가 자동 설치됩니다.

---

## 4. Firebase 설정 (Authentication · Cloud Firestore)

1. Firebase 콘솔에서 프로젝트를 생성하고 아래 서비스를 활성화합니다.
   - **Authentication → 로그인 방법 → 이메일/비밀번호** 사용 설정
   - **Firestore Database** 생성 (Standard, 위치 `asia-northeast3`, 프로덕션 모드)
2. Firestore 보안 규칙은 클라이언트 직접 접근을 전면 차단합니다(Streamlit 서버 Admin SDK만 접근).
   ```javascript
   rules_version = '2';
   service cloud.firestore {
     match /databases/{database}/documents {
       match /{document=**} { allow read, write: if false; }
     }
   }
   ```
3. **프로젝트 설정 → 서비스 계정 → 새 비공개 키 생성**으로 JSON 파일을 받아 **저장소 밖**(예: `~/keys/pacs-sa.json`)에 보관하고, **일반 → 내 앱(웹 앱)** 의 `apiKey`를 복사합니다.
4. 아래 스크립트로 `.streamlit/secrets.toml`을 생성합니다. (`.gitignore` 처리되어 저장소에 올라가지 않습니다.)
   ```bash
   uv run python scripts/make_secrets.py ~/keys/pacs-sa.json "<FIREBASE_WEB_API_KEY>"
   ```
5. 역할별 테스트 계정(등록/검토/관리)과 Firestore `users/{uid}` 역할 문서를 생성합니다.
   ```bash
   uv run python scripts/seed_firebase.py ~/keys/pacs-sa.json
   ```
   > 테스트 계정 이메일·비밀번호는 저장소에 기록하지 않으며, 채점용 계정 정보는 LMS 제출란에 별도 기재합니다.

---

## 5. 시연 데이터 준비 및 출처

- **데이터셋:** [RSNA Pneumonia Detection Challenge](https://www.kaggle.com/competitions/rsna-pneumonia-detection-challenge/data) (`stage_2_train_images` DICOM + `stage_2_train_labels.csv`)
- **이용 조건:** Kaggle 계정 로그인 및 개별 대회 약관 동의 후 직접 다운로드합니다. 원본 데이터셋은 저장소에 포함하지 않습니다(`data/`, `*.dcm`은 `.gitignore` 처리).
- **시연 데이터 배치:**
  1. 다운로드한 `stage_2_train_labels.csv`를 `data/stage_2_train_labels.csv` 위치에 둡니다.
  2. 시연용 `.dcm` 파일은 앱 실행 후 **`환자 접수·케이스 등록`** 화면에서 업로드합니다. (의심 영역 바로보기 확인 시 `stage_2_train_images` 중 `Target=1` 파일 사용)
- **사전학습 AI 모델:** [TorchXRayVision](https://github.com/mlmed/torchxrayvision) `densenet121-res224-all` (첫 AI 추론 시 `data/models/`에 자동 다운로드)

---

## 6. 로컬 실행 및 테스트

```bash
# 로컬 웹 앱 실행 (http://localhost:8501)
uv run streamlit run pacs_app.py

# 자동화 테스트 실행 (Firebase 연결·모델 다운로드 불필요)
uv run pytest

# 실제 사전학습 AI 모델 추론 테스트 포함 실행
PACS_TEST_AI_MODEL=1 uv run pytest
```

---

## 7. JCloud 배포 실행 및 복구 방법

### 최초 배포 준비
1. JCloud 서버에 저장소를 클론하고 `uv sync`를 실행합니다.
2. `.streamlit/secrets.toml`과 `data/stage_2_train_labels.csv`를 `scp`로 서버 프로젝트 폴더에 배치합니다.
   ```bash
   mkdir -p ~/Web-PACS/.streamlit ~/Web-PACS/data
   # 로컬 PC에서 전송
   scp -i <키.pem> .streamlit/secrets.toml <계정>@<서버IP>:~/Web-PACS/.streamlit/secrets.toml
   scp -i <키.pem> stage_2_train_labels.csv <계정>@<서버IP>:~/Web-PACS/data/stage_2_train_labels.csv
   ```

### 실행 · 업데이트 · 장애 복구
```bash
cd ~/Web-PACS
git checkout main
git pull
uv sync

# 기존 프로세스 종료(재시작/복구 시)
pkill -f "streamlit run" || true

# 백그라운드 실행 (SSH 종료 후에도 유지)
nohup uv run streamlit run pacs_app.py --server.port 8501 --server.address 0.0.0.0 > streamlit.log 2>&1 &

# 실행 상태 및 로그 확인
ps aux | grep "[s]treamlit"
tail -n 50 streamlit.log
```
- `.streamlit/secrets.toml`과 `data/`(업로드된 원본 DICOM, 처리 결과 `.npy`, 라벨 CSV, AI 모델 캐시)는 `.gitignore` 대상이므로 `git pull` 및 앱 재시작 후에도 그대로 유지됩니다.

---

## 8. 보안 주의사항
- `.streamlit/secrets.toml`, 서비스 계정 키(`*firebase-adminsdk*.json`), `.env`, 비밀번호, 원본 `.dcm` 파일은 절대 GitHub에 커밋하지 않습니다.
- 키가 노출된 경우 Firebase 콘솔에서 즉시 폐기하고 재발급해야 합니다.
