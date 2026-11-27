// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title ManifestRegistry
/// @notice 将回测运行清单的 manifest_hash 锚定到链上，作为不可篡改的完整性证明。
///         链上只存 32 字节哈希 + 最小元数据，完整运行包留在链下（storageRef 指向）。
contract ManifestRegistry {
    struct Anchor {
        address anchorer;
        uint256 timestamp;
        string runId;
        string storageRef;
    }

    mapping(bytes32 => Anchor) public anchors;

    event ManifestAnchored(
        bytes32 indexed manifestHash,
        address indexed anchorer,
        uint256 timestamp,
        string runId,
        string storageRef
    );

    function anchor(
        bytes32 manifestHash,
        string calldata runId,
        string calldata storageRef
    ) external {
        require(anchors[manifestHash].anchorer == address(0), "manifest already anchored");
        anchors[manifestHash] = Anchor(msg.sender, block.timestamp, runId, storageRef);
        emit ManifestAnchored(manifestHash, msg.sender, block.timestamp, runId, storageRef);
    }

    function getAnchor(bytes32 manifestHash)
        external
        view
        returns (address anchorer, uint256 timestamp, string memory runId, string memory storageRef)
    {
        Anchor storage a = anchors[manifestHash];
        return (a.anchorer, a.timestamp, a.runId, a.storageRef);
    }

    function isAnchored(bytes32 manifestHash) external view returns (bool) {
        return anchors[manifestHash].anchorer != address(0);
    }
}
