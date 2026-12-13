require("@nomicfoundation/hardhat-toolbox");
require("dotenv").config();
module.exports = {
  solidity: { version: "0.8.24",
    settings: { optimizer: { enabled: true, runs: 200 }, evmVersion: "cancun" } },
  networks: {
    localhost: {
      url: process.env.CHAIN_RPC_URL || "http://127.0.0.1:8545",
      accounts: process.env.CHAIN_PLATFORM_PRIVATE_KEY ? [process.env.CHAIN_PLATFORM_PRIVATE_KEY] : [],
    },
  },
};
