const { ethers } = require("hardhat");

async function main() {
  const [platform] = await ethers.getSigners();
  const agreement = await (await ethers.getContractFactory("DeliveryAgreement"))
    .connect(platform)
    .deploy();
  await agreement.waitForDeployment();
  console.log(JSON.stringify({
    address: await agreement.getAddress(),
    platform: platform.address,
    chainId: Number((await ethers.provider.getNetwork()).chainId),
  }, null, 2));
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});