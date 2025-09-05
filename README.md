# paljapick-team2

## 요구 사항
- Python 3.11+ (권장)
- Windows PowerShell / Git

## 설치
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # 값 채워 넣기
python manage.py migrate
python manage.py runserver

```               #  백틱 3개(코드블록 닫기)
