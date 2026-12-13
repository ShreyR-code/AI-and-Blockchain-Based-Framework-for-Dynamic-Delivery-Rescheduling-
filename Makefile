setup: ; pip install -r requirements.txt
data:  ; python scripts/make_synthetic_data.py
train: ; python ml/train_eta.py
serve: ; uvicorn api.app:app --reload
test:  ; python -m pytest -q
