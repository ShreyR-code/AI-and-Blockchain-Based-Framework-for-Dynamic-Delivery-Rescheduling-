const { expect } = require("chai");
const { ethers } = require("hardhat");
const { makeProposal, signProposal } = require("../lib/sign");

describe("DeliveryAgreement", () => {
  let da, platform, alice, bob;
  beforeEach(async () => {
    [platform, alice, bob] = await ethers.getSigners();
    da = await (await ethers.getContractFactory("DeliveryAgreement")).deploy();
  });

  it("records a customer-signed acceptance", async () => {
    const p = await makeProposal(da, "d1", alice.address);
    await expect(da.recordAcceptance(p, await signProposal(da, alice, p)))
      .to.emit(da, "AgreementRecorded");
    expect((await da.getAgreement(p.deliveryId)).status).to.equal(1n);
  });
  it("rejects replay of the same delivery", async () => {
    const p = await makeProposal(da, "d2", alice.address);
    const s = await signProposal(da, alice, p);
    await da.recordAcceptance(p, s);
    await expect(da.recordAcceptance(p, s)).to.be.revertedWithCustomError(da, "AlreadyRecorded");
  });
  it("rejects a tampered window", async () => {
    const p = await makeProposal(da, "d3", alice.address);
    const s = await signProposal(da, alice, p);
    await expect(da.recordAcceptance({ ...p, revEnd: p.revEnd + 3600 }, s))
      .to.be.revertedWithCustomError(da, "BadSignature");
  });
  it("rejects a signature from the wrong account", async () => {
    const p = await makeProposal(da, "d4", alice.address);
    await expect(da.recordAcceptance(p, await signProposal(da, bob, p)))
      .to.be.revertedWithCustomError(da, "BadSignature");
  });
  it("rejects an expired proposal", async () => {
    const p = await makeProposal(da, "d5", alice.address);
    p.deadline = 1;
    await expect(da.recordAcceptance(p, await signProposal(da, alice, p)))
      .to.be.revertedWithCustomError(da, "Expired");
  });
  it("only the platform can submit", async () => {
    const p = await makeProposal(da, "d6", alice.address);
    await expect(da.connect(alice).recordAcceptance(p, await signProposal(da, alice, p)))
      .to.be.revertedWithCustomError(da, "NotPlatform");
  });
  it("flags a breach and a credit when arrival is late", async () => {
    const p = await makeProposal(da, "d7", alice.address);
    await da.recordAcceptance(p, await signProposal(da, alice, p));
    await expect(da.reportArrival(p.deliveryId, p.revEnd + 10)).to.emit(da, "CreditDue");
    expect((await da.getAgreement(p.deliveryId)).status).to.equal(3n);
  });
  it("marks fulfilled when arrival is on time", async () => {
    const p = await makeProposal(da, "d8", alice.address);
    await da.recordAcceptance(p, await signProposal(da, alice, p));
    await da.reportArrival(p.deliveryId, p.revEnd - 10);
    expect((await da.getAgreement(p.deliveryId)).status).to.equal(2n);
  });
});