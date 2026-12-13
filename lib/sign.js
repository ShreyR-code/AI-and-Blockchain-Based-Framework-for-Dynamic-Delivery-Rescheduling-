const { ethers } = require("hardhat");

async function makeProposal(c, name, customer) {
  const now = (await ethers.provider.getBlock("latest")).timestamp;
  return { deliveryId: ethers.id(name), customer,
    origStart: now + 1800, origEnd: now + 3600,
    revStart: now + 2700, revEnd: now + 4500, deadline: now + 86400 };
}
async function signProposal(c, signer, p) {
  const { chainId } = await ethers.provider.getNetwork();
  const domain = { name: "DeliveryAgreement", version: "1", chainId,
                   verifyingContract: await c.getAddress() };
  const types = { Proposal: [
    { name: "deliveryId", type: "bytes32" }, { name: "customer", type: "address" },
    { name: "origStart", type: "uint32" }, { name: "origEnd", type: "uint32" },
    { name: "revStart", type: "uint32" }, { name: "revEnd", type: "uint32" },
    { name: "deadline", type: "uint64" } ] };
  return signer.signTypedData(domain, types, p);
}
module.exports = { makeProposal, signProposal };