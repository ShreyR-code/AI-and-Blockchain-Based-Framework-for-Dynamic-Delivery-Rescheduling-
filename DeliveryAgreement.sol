// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {EIP712} from "@openzeppelin/contracts/utils/cryptography/EIP712.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";

contract DeliveryAgreement is EIP712 {
    enum Status { None, Accepted, Fulfilled, Breached }

    struct Proposal {
        bytes32 deliveryId; address customer;
        uint32 origStart; uint32 origEnd; uint32 revStart; uint32 revEnd;
        uint64 deadline;
    }
    // 3 storage slots = 96 bytes, matching Table IV of the paper
    struct Agreement {
        bytes32 deliveryId;
        address customer; uint32 origStart; uint32 origEnd; uint32 revStart;
        uint32 revEnd; uint40 timestamp; Status status;
    }

    bytes32 private constant PROPOSAL_TYPEHASH = keccak256(
        "Proposal(bytes32 deliveryId,address customer,uint32 origStart,uint32 origEnd,uint32 revStart,uint32 revEnd,uint64 deadline)");

    address public immutable platform;
    mapping(bytes32 => Agreement) private agreements;

    event AgreementRecorded(bytes32 indexed deliveryId, address indexed customer,
        uint32 revStart, uint32 revEnd, uint40 timestamp);
    event OutcomeRecorded(bytes32 indexed deliveryId, Status status, uint40 arrival);
    event CreditDue(bytes32 indexed deliveryId, address indexed customer);

    error NotPlatform(); error AlreadyRecorded(); error Expired();
    error BadSignature(); error BadWindow(); error NotAccepted();

    modifier onlyPlatform() { if (msg.sender != platform) revert NotPlatform(); _; }

    constructor() EIP712("DeliveryAgreement", "1") { platform = msg.sender; }

    function _digest(Proposal calldata p) internal view returns (bytes32) {
        return _hashTypedDataV4(keccak256(abi.encode(PROPOSAL_TYPEHASH, p.deliveryId,
            p.customer, p.origStart, p.origEnd, p.revStart, p.revEnd, p.deadline)));
    }

    function recordAcceptance(Proposal calldata p, bytes calldata sig) external onlyPlatform {
        if (agreements[p.deliveryId].status != Status.None) revert AlreadyRecorded();
        if (block.timestamp > p.deadline) revert Expired();
        if (p.revEnd <= p.revStart || p.origEnd <= p.origStart) revert BadWindow();
        if (ECDSA.recover(_digest(p), sig) != p.customer) revert BadSignature();
        agreements[p.deliveryId] = Agreement(p.deliveryId, p.customer, p.origStart,
            p.origEnd, p.revStart, p.revEnd, uint40(block.timestamp), Status.Accepted);
        emit AgreementRecorded(p.deliveryId, p.customer, p.revStart, p.revEnd, uint40(block.timestamp));
    }

    function reportArrival(bytes32 id, uint40 arrival) external onlyPlatform {
        Agreement storage a = agreements[id];
        if (a.status != Status.Accepted) revert NotAccepted();
        if (arrival <= a.revEnd) { a.status = Status.Fulfilled; }
        else { a.status = Status.Breached; emit CreditDue(id, a.customer); }
        emit OutcomeRecorded(id, a.status, arrival);
    }

    function getAgreement(bytes32 id) external view returns (Agreement memory) {
        return agreements[id];
    }
}
