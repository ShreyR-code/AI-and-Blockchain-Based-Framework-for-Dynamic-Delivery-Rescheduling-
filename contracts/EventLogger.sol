// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

contract EventLogger {
    mapping(uint256 => bytes32) public log;
    uint256 public n;

    function logEvent(bytes32 data) external { log[n++] = data; }
}