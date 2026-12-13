# DSCM delivery agreement demo

This project combines an EIP-712 delivery-agreement contract, a route-planning browser demo, and a FastAPI relayer. Customers sign agreement proposals with their wallet; the platform account submits them on-chain, so customers do not pay transaction gas. Late or on-time arrival is recorded by the platform and updates the agreement status.

## Requirements

- Node.js 18, 20, or 22
- Python 3.10+
- A browser wallet such as MetaMask for customer signatures
- Geoapify key for the map; TomTom and Tomorrow.io keys for live route and weather data

## Install and test

From the project root in PowerShell:

```powershell
npm install
npx hardhat test
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
```

The Hardhat suite contains eight contract tests covering EIP-712 acceptance, replay and signature rejection, platform authorization, and on-time/late outcomes.

## Run the browser demo with a local chain

1. Start a local Hardhat chain in its own terminal:

	```powershell
	npx hardhat node
	```

2. Copy the private key for the first account printed by Hardhat into `.env` as the platform key. Add the RPC URL:

	```dotenv
	CHAIN_RPC_URL=http://127.0.0.1:8545
	CHAIN_PLATFORM_PRIVATE_KEY=your-local-hardhat-platform-private-key
	```

	Keep this key local and use only a disposable Hardhat account. Do not use a mainnet key.

3. In another terminal, deploy the contract:

	```powershell
	npm run deploy:local
	```

	Copy the reported contract address into `.env`:

	```dotenv
	CHAIN_CONTRACT_ADDRESS=the-deployed-contract-address
	```

4. Add `TOMTOM_KEY` and `TOMORROW_KEY` to `.env` if you want live traffic and weather. Start the API from the project root:

	```powershell
	.\.venv\Scripts\Activate.ps1
	uvicorn api.app:app --reload --port 8000
	```

5. Open `http://127.0.0.1:8000/site/live_free.html`, enter a Geoapify key, and load the map. Connect MetaMask with a different funded local Hardhat account than the platform account; the page will request the local network and a typed-data signature when a customer accepts a window.

The local chain is ephemeral. If you restart it, deploy again and update `CHAIN_CONTRACT_ADDRESS` if it changes. The page records the acceptance and outcome on-chain; its displayed list is only a session view, not a separate persistent ledger.

## Commands

```powershell
npx hardhat compile
npx hardhat test
npm run measure
python scripts/make_synthetic_data.py
python ml/train_eta.py
python dscm_experiments.py
python -m pytest -q
```

`npm run measure` writes gas and latency measurements to `out/chain_results.json`. `dscm_experiments.py` writes its simulation results to `out/results.json`; the acceptance-rate and monitoring-event constants in `scripts/measure.js` must be updated manually when using new simulation results.

## Main files

- `contracts/DeliveryAgreement.sol`: EIP-712 acceptance, replay protection, and fulfillment/breach status.
- `contracts/EventLogger.sol`: event-only gas baseline.
- `lib/sign.js`: proposal construction and test signing helper.
- `test/DeliveryAgreement.test.js`: eight contract behavior tests.
- `scripts/measure.js`: gas and latency measurements.
- `scripts/deploy.js`: local-network contract deployment.
- `api/app.py`: ETA, route/weather proxies, and platform transaction relayer.
- `web/live_free.html`: browser route demo with wallet-signed agreements.

The measured latency is from Hardhat's in-process chain and is not representative of a real network. Initial compilation downloads the Solidity compiler and requires internet access.
