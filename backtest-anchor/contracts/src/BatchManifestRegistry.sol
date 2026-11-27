// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @notice Commit one ordered Merkle root per workload, scoped to the publisher.
contract BatchManifestRegistry {
    struct Batch {
        uint64 timestamp;
        uint32 leafCount;
    }

    mapping(address => mapping(bytes32 => Batch)) public batches;
    mapping(address => mapping(bytes32 => mapping(address => bool))) public attestations;

    event BatchCommitted(address indexed publisher, bytes32 indexed root, uint32 leafCount);
    event BatchAttested(address indexed publisher, bytes32 indexed root, address indexed auditor);

    function commitBatch(bytes32 root, uint32 leafCount) external {
        require(root != bytes32(0) && leafCount != 0, "empty batch");
        require(batches[msg.sender][root].leafCount == 0, "batch already committed");
        batches[msg.sender][root] = Batch(uint64(block.timestamp), leafCount);
        emit BatchCommitted(msg.sender, root, leafCount);
    }

    function attestBatch(address publisher, bytes32 root) external {
        require(msg.sender != publisher, "publisher cannot attest");
        require(batches[publisher][root].leafCount != 0, "unknown batch");
        require(!attestations[publisher][root][msg.sender], "already attested");
        attestations[publisher][root][msg.sender] = true;
        emit BatchAttested(publisher, root, msg.sender);
    }
}
