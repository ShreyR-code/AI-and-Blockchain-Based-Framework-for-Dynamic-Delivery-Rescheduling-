const { ethers } = require("hardhat");
const fs = require("fs");
const { makeProposal, signProposal } = require("../lib/sign");

const N = 200;
const ACCEPT_RATE = 0.10773333;
const M = 47.7228;
const mean = a => a.reduce((x, y) => x + y, 0) / a.length;
const med = a => [...a].sort((x, y) => x - y)[Math.floor(a.length / 2)];

async function main() {
  fs.mkdirSync("out", { recursive: true });
  const [platform, ...users] = await ethers.getSigners();
  const da = await (await ethers.getContractFactory("DeliveryAgreement")).connect(platform).deploy();
  const deployGas = Number((await da.deploymentTransaction().wait()).gasUsed);
  const lg = await (await ethers.getContractFactory("EventLogger")).connect(platform).deploy();

  const accGas = [], accLat = [], outGas = [], fulfilledGas = [], breachedGas = [], evGas = [];
  let customerSpent = 0n;
  for (let i = 0; i < N; i++) {
    const cust = users[i % users.length];
    const p = await makeProposal(da, "delivery-" + i, cust.address);
    const sig = await signProposal(da, cust, p);
    const before = await ethers.provider.getBalance(cust.address);
    const t0 = performance.now();
    const r = await (await da.recordAcceptance(p, sig)).wait();
    accLat.push(performance.now() - t0);
    accGas.push(Number(r.gasUsed));
    customerSpent += before - (await ethers.provider.getBalance(cust.address));
    const arrival = i % 2 === 0 ? p.revEnd - 60 : p.revEnd + 60;
    const r2 = await (await da.reportArrival(p.deliveryId, arrival)).wait();
    outGas.push(Number(r2.gasUsed));
    (arrival <= p.revEnd ? fulfilledGas : breachedGas).push(Number(r2.gasUsed));
    const r3 = await (await lg.logEvent(ethers.id("evt-" + i))).wait();
    evGas.push(Number(r3.gasUsed));
  }

  const txAcc = ACCEPT_RATE * 1000, txCont = M * 1000, txShip = 3000;
  const out = {
    deployGas,
    recordAcceptance: { meanGas: mean(accGas), medianGas: med(accGas), minGas: Math.min(...accGas),
      maxGas: Math.max(...accGas), medianLatencyMs: med(accLat) },
    reportArrivalMeanGas: mean(outGas),
    reportArrivalFulfilledMeanGas: mean(fulfilledGas),
    reportArrivalBreachedMeanGas: mean(breachedGas),
    eventLogMeanGas: mean(evGas),
    customerGasSpentWei: customerSpent.toString(),
    gasPer1000Deliveries: {
      proposed_agreement_only: txAcc * mean(accGas),
      proposed_with_outcome: txAcc * (mean(accGas) + mean(outGas)),
      shipment_3_events: txShip * mean(evGas),
      every_monitoring_event: txCont * mean(evGas) },
  };
  fs.writeFileSync("out/chain_results.json", JSON.stringify(out, null, 2));
  console.log(JSON.stringify(out, null, 2));
}
main().catch(e => { console.error(e); process.exit(1); });