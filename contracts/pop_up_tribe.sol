// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/**
 * @title PopUpTribeEscrow
 * @notice Zero-Trust Smart Contract for Company-less Age "Pop-Up Tribes"
 * @dev Locks project bounty and member collateral stakes upfront, tracks
 *      cryptographic deliverable hashes, enforces game-theoretic slashing
 *      for defectors/freeriders, distributes payouts via pull-payments,
 *      and dissolves the temporary tribe upon completion.
 */
contract PopUpTribeEscrow {
    uint16 public constant BPS_DENOMINATOR = 10_000;

    enum TribeState {
        Forming,
        Active,
        Verifying,
        Settled,
        Dissolved,
        Cancelled
    }

    struct Member {
        uint16 shareBps;
        uint256 staked;
        bytes32 deliverableHash;
        bool isMember;
        bool isDefector;
        uint256 approvalCount;
        uint256 defectionVotes;
    }

    struct Tribe {
        bytes32 tribeId;
        address initiator;
        uint256 totalBounty;
        uint256 requiredStake;
        uint256 stakedMembers;
        uint256 memberCount;
        uint256 deadline;
        TribeState state;
    }

    uint256 private _locked = 1;

    mapping(bytes32 => Tribe) public tribes;
    mapping(bytes32 => address[]) private _tribeMemberList;
    mapping(bytes32 => mapping(address => Member)) private _members;
    mapping(bytes32 => mapping(address => mapping(address => bool))) public hasApproved;
    mapping(bytes32 => mapping(address => mapping(address => bool))) public hasFlaggedDefector;
    mapping(address => uint256) public pendingWithdrawals;

    error ReentrancyBlocked();
    error TribeAlreadyExists();
    error TribeNotFound();
    error InvalidTribeConfig();
    error InvalidState(TribeState expected, TribeState actual);
    error NotTribeMember();
    error SelfActionForbidden();
    error AlreadyVoted();
    error InsufficientStake();
    error AlreadyStaked();
    error EmptyDeliverable();
    error DeadlineNotReached();
    error AllMembersDefected();
    error NothingToWithdraw();
    error TransferFailed();

    event TribeCreated(
        bytes32 indexed tribeId,
        address indexed initiator,
        uint256 totalBounty,
        uint256 requiredStake,
        uint256 memberCount,
        uint256 deadline
    );
    event StakeDeposited(bytes32 indexed tribeId, address indexed member, uint256 amount);
    event TribeActivated(bytes32 indexed tribeId);
    event DeliverableSubmitted(
        bytes32 indexed tribeId,
        address indexed member,
        bytes32 deliverableHash
    );
    event MemberApproved(
        bytes32 indexed tribeId,
        address indexed approver,
        address indexed subject
    );
    event DefectorFlagged(
        bytes32 indexed tribeId,
        address indexed reporter,
        address indexed defector,
        bool slashed
    );
    event TribeSettled(
        bytes32 indexed tribeId,
        uint256 distributedPool,
        uint256 slashedStakeTotal
    );
    event TribeDissolved(bytes32 indexed tribeId);
    event TribeCancelled(bytes32 indexed tribeId);
    event Withdrawn(address indexed account, uint256 amount);

    modifier nonReentrant() {
        if (_locked != 1) revert ReentrancyBlocked();
        _locked = 2;
        _;
        _locked = 1;
    }

    /**
     * @notice Create a new Pop-Up Tribe with locked upfront bounty and exact BPS shares.
     */
    function createTribe(
        bytes32 tribeId,
        address[] calldata memberAddrs,
        uint16[] calldata sharesBps,
        uint256 requiredStake,
        uint256 durationSeconds
    ) external payable {
        if (tribes[tribeId].initiator != address(0)) revert TribeAlreadyExists();
        if (
            msg.value == 0 ||
            memberAddrs.length == 0 ||
            memberAddrs.length != sharesBps.length ||
            durationSeconds == 0
        ) {
            revert InvalidTribeConfig();
        }

        uint256 totalBps = 0;
        for (uint256 i = 0; i < memberAddrs.length; i++) {
            address addr = memberAddrs[i];
            uint16 bps = sharesBps[i];
            if (addr == address(0) || bps == 0 || _members[tribeId][addr].isMember) {
                revert InvalidTribeConfig();
            }
            _members[tribeId][addr] = Member({
                shareBps: bps,
                staked: 0,
                deliverableHash: bytes32(0),
                isMember: true,
                isDefector: false,
                approvalCount: 0,
                defectionVotes: 0
            });
            _tribeMemberList[tribeId].push(addr);
            totalBps += bps;
        }

        if (totalBps != BPS_DENOMINATOR) revert InvalidTribeConfig();

        uint256 deadline = block.timestamp + durationSeconds;
        tribes[tribeId] = Tribe({
            tribeId: tribeId,
            initiator: msg.sender,
            totalBounty: msg.value,
            requiredStake: requiredStake,
            stakedMembers: 0,
            memberCount: memberAddrs.length,
            deadline: deadline,
            state: TribeState.Forming
        });

        emit TribeCreated(
            tribeId,
            msg.sender,
            msg.value,
            requiredStake,
            memberAddrs.length,
            deadline
        );
    }

    /**
     * @notice Member deposits required game-theoretic collateral stake to activate tribe.
     */
    function stakeAndJoin(bytes32 tribeId) external payable {
        Tribe storage tribe = tribes[tribeId];
        if (tribe.initiator == address(0)) revert TribeNotFound();
        if (tribe.state != TribeState.Forming) {
            revert InvalidState(TribeState.Forming, tribe.state);
        }

        Member storage m = _members[tribeId][msg.sender];
        if (!m.isMember) revert NotTribeMember();
        if (m.staked > 0) revert AlreadyStaked();
        if (msg.value < tribe.requiredStake) revert InsufficientStake();

        m.staked = msg.value;
        tribe.stakedMembers += 1;
        emit StakeDeposited(tribeId, msg.sender, msg.value);

        if (tribe.stakedMembers == tribe.memberCount) {
            tribe.state = TribeState.Active;
            emit TribeActivated(tribeId);
        }
    }

    /**
     * @notice Submit cryptographic SHA-256/Keccak proof of completed mission artifact.
     */
    function submitDeliverable(bytes32 tribeId, bytes32 deliverableHash) external {
        Tribe storage tribe = tribes[tribeId];
        if (tribe.initiator == address(0)) revert TribeNotFound();
        if (tribe.state != TribeState.Active && tribe.state != TribeState.Verifying) {
            revert InvalidState(TribeState.Active, tribe.state);
        }
        if (deliverableHash == bytes32(0)) revert EmptyDeliverable();

        Member storage m = _members[tribeId][msg.sender];
        if (!m.isMember) revert NotTribeMember();

        m.deliverableHash = deliverableHash;
        if (tribe.state == TribeState.Active) {
            tribe.state = TribeState.Verifying;
        }

        emit DeliverableSubmitted(tribeId, msg.sender, deliverableHash);
    }

    /**
     * @notice Peer approval of another member's deliverable (no self-approval).
     */
    function approveMember(bytes32 tribeId, address subject) external {
        Tribe storage tribe = tribes[tribeId];
        if (tribe.initiator == address(0)) revert TribeNotFound();
        if (tribe.state != TribeState.Active && tribe.state != TribeState.Verifying) {
            revert InvalidState(TribeState.Verifying, tribe.state);
        }
        if (msg.sender == subject) revert SelfActionForbidden();
        if (!_members[tribeId][msg.sender].isMember || !_members[tribeId][subject].isMember) {
            revert NotTribeMember();
        }
        if (hasApproved[tribeId][msg.sender][subject]) revert AlreadyVoted();

        hasApproved[tribeId][msg.sender][subject] = true;
        _members[tribeId][subject].approvalCount += 1;

        emit MemberApproved(tribeId, msg.sender, subject);
    }

    /**
     * @notice Flag a freerider or non-delivering peer; slashes upon majority quorum.
     */
    function flagDefector(bytes32 tribeId, address defector) external {
        Tribe storage tribe = tribes[tribeId];
        if (tribe.initiator == address(0)) revert TribeNotFound();
        if (tribe.state != TribeState.Active && tribe.state != TribeState.Verifying) {
            revert InvalidState(TribeState.Verifying, tribe.state);
        }
        if (msg.sender == defector) revert SelfActionForbidden();
        if (!_members[tribeId][msg.sender].isMember || !_members[tribeId][defector].isMember) {
            revert NotTribeMember();
        }
        if (hasFlaggedDefector[tribeId][msg.sender][defector]) revert AlreadyVoted();

        hasFlaggedDefector[tribeId][msg.sender][defector] = true;
        Member storage target = _members[tribeId][defector];
        target.defectionVotes += 1;

        uint256 otherCount = tribe.memberCount > 1 ? tribe.memberCount - 1 : 1;
        uint256 quorum = (otherCount + 1) / 2;
        if (target.defectionVotes >= quorum) {
            target.isDefector = true;
        }

        emit DefectorFlagged(tribeId, msg.sender, defector, target.isDefector);
    }

    /**
     * @notice Settle payouts with defector stake slashing, credit pull-withdrawals, and dissolve tribe.
     */
    function settleAndDissolve(bytes32 tribeId) external nonReentrant {
        Tribe storage tribe = tribes[tribeId];
        if (tribe.initiator == address(0)) revert TribeNotFound();
        if (tribe.state != TribeState.Active && tribe.state != TribeState.Verifying) {
            revert InvalidState(TribeState.Verifying, tribe.state);
        }

        address[] storage addrs = _tribeMemberList[tribeId];
        uint256 honestBpsTotal = 0;
        uint256 honestCount = 0;
        uint256 slashedTotal = 0;

        for (uint256 i = 0; i < addrs.length; i++) {
            Member storage m = _members[tribeId][addrs[i]];
            if (m.deliverableHash == bytes32(0)) {
                m.isDefector = true;
            }
            if (m.isDefector) {
                slashedTotal += m.staked;
            } else {
                honestBpsTotal += m.shareBps;
                honestCount += 1;
            }
        }

        if (honestCount == 0 || honestBpsTotal == 0) {
            revert AllMembersDefected();
        }

        uint256 distributablePool = tribe.totalBounty + slashedTotal;
        uint256 allocated = 0;
        uint256 honestSeen = 0;

        for (uint256 i = 0; i < addrs.length; i++) {
            address memberAddr = addrs[i];
            Member storage m = _members[tribeId][memberAddr];
            if (!m.isDefector) {
                honestSeen += 1;
                uint256 reward;
                if (honestSeen == honestCount) {
                    reward = distributablePool - allocated;
                } else {
                    reward = (distributablePool * m.shareBps) / honestBpsTotal;
                    allocated += reward;
                }
                pendingWithdrawals[memberAddr] += m.staked + reward;
            }
        }

        tribe.state = TribeState.Settled;
        emit TribeSettled(tribeId, distributablePool, slashedTotal);

        tribe.state = TribeState.Dissolved;
        emit TribeDissolved(tribeId);
    }

    /**
     * @notice Cancel an unactivated tribe after its deadline to refund initiator and early stakers.
     */
    function cancelBeforeActivation(bytes32 tribeId) external nonReentrant {
        Tribe storage tribe = tribes[tribeId];
        if (tribe.initiator == address(0)) revert TribeNotFound();
        if (tribe.state != TribeState.Forming) {
            revert InvalidState(TribeState.Forming, tribe.state);
        }
        if (block.timestamp < tribe.deadline && msg.sender != tribe.initiator) {
            revert DeadlineNotReached();
        }

        pendingWithdrawals[tribe.initiator] += tribe.totalBounty;
        address[] storage addrs = _tribeMemberList[tribeId];
        for (uint256 i = 0; i < addrs.length; i++) {
            Member storage m = _members[tribeId][addrs[i]];
            if (m.staked > 0) {
                pendingWithdrawals[addrs[i]] += m.staked;
                m.staked = 0;
            }
        }

        tribe.state = TribeState.Cancelled;
        emit TribeCancelled(tribeId);
    }

    /**
     * @notice Pull-payment withdrawal (Checks-Effects-Interactions pattern).
     */
    function withdraw() external nonReentrant {
        uint256 amount = pendingWithdrawals[msg.sender];
        if (amount == 0) revert NothingToWithdraw();

        pendingWithdrawals[msg.sender] = 0;
        (bool ok, ) = payable(msg.sender).call{value: amount}("");
        if (!ok) revert TransferFailed();

        emit Withdrawn(msg.sender, amount);
    }

    function getMember(bytes32 tribeId, address account) external view returns (Member memory) {
        return _members[tribeId][account];
    }

    function getTribeMembers(bytes32 tribeId) external view returns (address[] memory) {
        return _tribeMemberList[tribeId];
    }
}
