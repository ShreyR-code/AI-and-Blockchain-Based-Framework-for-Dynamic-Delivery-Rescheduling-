"""DSCM API: ETA prediction, slot scoring, hash-chained agreement ledger,
and server-side proxies for TomTom (traffic) and Tomorrow.io (weather)."""
import hashlib, json, math, os, time
from pathlib import Path
from web3 import Web3
from fastapi.staticfiles import StaticFiles
import httpx
import joblib, pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv()  # must run before any os.getenv call below

app = FastAPI(title="DSCM Rescheduling API", version="0.3")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8080", "http://127.0.0.1:8080"],
    allow_methods=["*"],
    allow_headers=["*"],
)

MP = Path(os.getenv("MODEL_PATH", "ml/eta_model.joblib"))
model = joblib.load(MP) if MP.exists() else None
THETA = float(os.getenv("THETA", "5"))
TOMTOM_KEY = os.getenv("TOMTOM_KEY")
TOMORROW_KEY = os.getenv("TOMORROW_KEY")
CHAIN_RPC_URL = os.getenv("CHAIN_RPC_URL", "http://127.0.0.1:8545")
CHAIN_CONTRACT_ADDRESS = os.getenv("CHAIN_CONTRACT_ADDRESS")
CHAIN_PLATFORM_PRIVATE_KEY = os.getenv("CHAIN_PLATFORM_PRIVATE_KEY")

PROFILES = {"balanced": (1, .3, .5, .4), "fastest": (2, .2, .3, .2), "safest": (.5, .2, .3, 1.2)}
LEDGER: list[dict] = []
ZERO = "0" * 64


class Trip(BaseModel):
    now: float
    window_start: float
    window_end: float
    features: dict
    priority: str = "balanced"


class Accept(BaseModel):
    delivery_id: str
    orig: tuple[int, int]
    rev: tuple[int, int]


class ChainAcceptance(BaseModel):
    delivery_id: str
    customer: str
    orig_start: int
    orig_end: int
    rev_start: int
    rev_end: int
    deadline: int
    signature: str


class ChainArrival(BaseModel):
    delivery_id: str
    arrival: int


def minutes(f: dict) -> float:
    if model is not None:
        return float(model.predict(pd.DataFrame([f])[list(model.feature_names_in_)])[0])
    return f.get("distance_km", 5) * 2.2 * (1 + f.get("traffic_idx", 0)) + f.get("rain_mm", 0) * .4


def sha(o) -> str:
    return hashlib.sha256(json.dumps(o, sort_keys=True).encode()).hexdigest()


def chain_context():
    if not CHAIN_CONTRACT_ADDRESS or not CHAIN_PLATFORM_PRIVATE_KEY:
        raise HTTPException(503, "Set CHAIN_CONTRACT_ADDRESS and CHAIN_PLATFORM_PRIVATE_KEY in .env")
    w3 = Web3(Web3.HTTPProvider(CHAIN_RPC_URL, request_kwargs={"timeout": 5}))
    if not w3.is_connected():
        raise HTTPException(503, f"Cannot connect to chain RPC at {CHAIN_RPC_URL}")
    artifact_path = Path(__file__).resolve().parents[1] / "artifacts/contracts/DeliveryAgreement.sol/DeliveryAgreement.json"
    if not artifact_path.exists():
        raise HTTPException(503, "Compile the DeliveryAgreement contract first")
    artifact = json.loads(artifact_path.read_text())
    contract = w3.eth.contract(
        address=Web3.to_checksum_address(CHAIN_CONTRACT_ADDRESS), abi=artifact["abi"]
    )
    account = w3.eth.account.from_key(CHAIN_PLATFORM_PRIVATE_KEY)
    if contract.functions.platform().call() != account.address:
        raise HTTPException(503, "CHAIN_PLATFORM_PRIVATE_KEY does not match the deployed contract platform")
    return w3, contract, account


def submit_chain_transaction(w3, contract_fn, account):
    tx = contract_fn.build_transaction({
        "from": account.address,
        "nonce": w3.eth.get_transaction_count(account.address),
        "chainId": w3.eth.chain_id,
        "gas": 600_000,
        "gasPrice": w3.eth.gas_price,
    })
    signed = account.sign_transaction(tx)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=30)
    if receipt.status != 1:
        raise HTTPException(400, "Contract transaction reverted")
    return {"transaction_hash": tx_hash.hex(), "block_number": receipt.blockNumber}


@app.get("/health")
def health():
    return {"ok": True, "model_loaded": model is not None, "blocks": len(LEDGER)}


@app.get("/keys-check")
def keys_check():
    return {"tomtom": bool(TOMTOM_KEY), "tomorrow": bool(TOMORROW_KEY)}


@app.get("/chain/config")
def chain_config():
    w3, contract, _ = chain_context()
    return {
        "chain_id": w3.eth.chain_id,
        "contract_address": contract.address,
        "rpc_url": CHAIN_RPC_URL,
    }


@app.post("/chain/accept")
def chain_accept(proposal: ChainAcceptance):
    w3, contract, account = chain_context()
    if not Web3.is_address(proposal.customer):
        raise HTTPException(422, "customer must be a valid EVM address")
    if not proposal.delivery_id.startswith("0x") or len(proposal.delivery_id) != 66:
        raise HTTPException(422, "delivery_id must be a bytes32 hex value")
    values = (
        proposal.delivery_id,
        Web3.to_checksum_address(proposal.customer),
        proposal.orig_start,
        proposal.orig_end,
        proposal.rev_start,
        proposal.rev_end,
        proposal.deadline,
    )
    result = submit_chain_transaction(
        w3, contract.functions.recordAcceptance(values, proposal.signature), account
    )
    return {"delivery_id": proposal.delivery_id, **result}


@app.post("/chain/arrival")
def chain_arrival(arrival: ChainArrival):
    w3, contract, account = chain_context()
    if not arrival.delivery_id.startswith("0x") or len(arrival.delivery_id) != 66:
        raise HTTPException(422, "delivery_id must be a bytes32 hex value")
    result = submit_chain_transaction(
        w3,
        contract.functions.reportArrival(arrival.delivery_id, arrival.arrival),
        account,
    )
    return {"delivery_id": arrival.delivery_id, **result}


@app.get("/chain/agreement/{delivery_id}")
def chain_agreement(delivery_id: str):
    w3, contract, _ = chain_context()
    if not delivery_id.startswith("0x") or len(delivery_id) != 66:
        raise HTTPException(422, "delivery_id must be a bytes32 hex value")
    agreement = contract.functions.getAgreement(delivery_id).call()
    return {
        "delivery_id": agreement[0].hex(),
        "customer": agreement[1],
        "orig_start": agreement[2],
        "orig_end": agreement[3],
        "rev_start": agreement[4],
        "rev_end": agreement[5],
        "timestamp": agreement[6],
        "status": agreement[7],
        "chain_id": w3.eth.chain_id,
    }


@app.post("/predict")
def predict(t: Trip):
    rem = minutes(t.features)
    eta = t.now + rem
    delay = eta - t.window_end
    if delay <= THETA:
        return {"reschedule": False, "eta": eta, "delay": delay}
    w = PROFILES.get(t.priority, PROFILES["balanced"])
    slots = []
    for k in range(5):
        s = math.ceil(eta / 5) * 5 + 15 * k
        e = s + 30
        d = s - t.window_start
        fp = 100 / (1 + math.exp((e - eta) / 6))
        cost = .3 * d
        slots.append({
            "start": s, "end": e, "fail_pct": round(fp, 1),
            "score": round(w[0] * d + w[1] * rem + w[2] * cost + w[3] * fp, 1),
        })
    return {"reschedule": True, "eta": eta, "delay": delay,
            "slots": sorted(slots, key=lambda x: x["score"])}


@app.post("/accept")
def accept(a: Accept):
    blk = {
        "idx": len(LEDGER),
        "delivery": sha(a.delivery_id)[:16],  # hashed ID, no personal data stored
        "orig": a.orig,
        "rev": a.rev,
        "ts": time.time(),
        "prev": LEDGER[-1]["hash"] if LEDGER else ZERO,
    }
    blk["hash"] = sha(blk)
    LEDGER.append(blk)
    return blk


@app.get("/ledger")
def ledger():
    return LEDGER


@app.get("/ledger/verify")
def verify():
    prev = ZERO
    for b in LEDGER:
        body = {k: v for k, v in b.items() if k != "hash"}
        if b["prev"] != prev or sha(body) != b["hash"]:
            return {"valid": False, "broken_at": b["idx"]}
        prev = b["hash"]
    return {"valid": True, "blocks": len(LEDGER)}


@app.get("/proxy/route")
async def proxy_route(a: str, b: str):
    """TomTom traffic-aware route. a and b are 'lat,lon' strings."""
    if not TOMTOM_KEY:
        raise HTTPException(500, "TOMTOM_KEY is missing from .env")
    url = f"https://api.tomtom.com/routing/1/calculateRoute/{a}:{b}/json"
    params = {
        "key": TOMTOM_KEY, "traffic": "true", "travelMode": "car",
        "computeTravelTimeFor": "all", "maxAlternatives": 2, "routeType": "fastest",
    }
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(url, params=params)
    if r.status_code != 200:
        raise HTTPException(r.status_code, "TomTom request failed")
    return r.json()


@app.get("/proxy/weather")
async def proxy_weather(lat: float, lon: float):
    """Tomorrow.io current weather at a point."""
    if not TOMORROW_KEY:
        raise HTTPException(500, "TOMORROW_KEY is missing from .env")
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(
            "https://api.tomorrow.io/v4/weather/realtime",
            params={"location": f"{lat},{lon}", "apikey": TOMORROW_KEY},
        )
    if r.status_code != 200:
        raise HTTPException(r.status_code, "Tomorrow.io request failed")
    return r.json()

app.mount("/site", StaticFiles(directory="web", html=True), name="site")