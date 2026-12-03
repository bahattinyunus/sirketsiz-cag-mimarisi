"""Real asyncio TCP P2P Mesh with Ed25519 Challenge-Response Handshake."""

from __future__ import annotations

import asyncio
import hashlib
import json
import secrets
import struct
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from orchestration.dispatcher import AgentDispatcher
from orchestration.models import AgentTask, TaskPriority
from swarm_protocols.gossip import (
    GossipDirectory,
    SignedPeerAnnouncement,
    create_peer_announcement,
)
from swarm_protocols.node import NodeProfile
from swarm_protocols.tribe_call import (
    TribeBid,
    TribeCall,
    create_tribe_bid,
    verify_tribe_bid,
    verify_tribe_call,
)
from trust_graph.identity import SovereignIdentity

MAX_FRAME_BYTES = 2 * 1024 * 1024  # 2 MiB


async def _send_frame(writer: asyncio.StreamWriter, msg: dict[str, Any]) -> None:
    raw = json.dumps(msg, ensure_ascii=False).encode("utf-8")
    header = struct.pack("!I", len(raw))
    writer.write(header + raw)
    await writer.drain()


async def _recv_frame(reader: asyncio.StreamReader) -> dict[str, Any]:
    header = await reader.readexactly(4)
    (length,) = struct.unpack("!I", header)
    if length <= 0 or length > MAX_FRAME_BYTES:
        raise ValueError(f"Invalid frame length: {length}")
    payload = await reader.readexactly(length)
    return json.loads(payload.decode("utf-8"))


@dataclass
class PeerEntry:
    node_id: str
    alias: str
    public_key_hex: str
    host: str
    port: int
    profile: NodeProfile


BidDecisionFn = Callable[[TribeCall], tuple[bool, int, int]]
TaskExecFn = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


class P2PNode:
    """Autonomous TCP Peer-to-Peer Sovereign Node."""

    def __init__(
        self,
        identity: SovereignIdentity,
        profile: NodeProfile,
        host: str = "127.0.0.1",
        port: int = 0,
        dispatcher: AgentDispatcher | None = None,
        bid_policy: BidDecisionFn | None = None,
        task_handler: TaskExecFn | None = None,
    ) -> None:
        self.identity = identity
        self.profile = profile
        self.host = host
        self.port = port
        self.dispatcher = dispatcher
        self.bid_policy = bid_policy
        self.task_handler = task_handler

        self._server: asyncio.AbstractServer | None = None
        self.peers: dict[str, PeerEntry] = {}
        self.gossip = GossipDirectory()
        self.received_calls: list[TribeCall] = []
        self.dissolution_notices: list[dict[str, Any]] = []

    @property
    def node_id(self) -> str:
        return self.identity.node_id

    async def start(self) -> int:
        self._server = await asyncio.start_server(
            self._handle_connection, self.host, self.port
        )
        sockets = self._server.sockets
        if sockets:
            sockname = sockets[0].getsockname()
            self.port = int(sockname[1])
            self.profile = NodeProfile(
                node_id=self.profile.node_id,
                alias=self.profile.alias,
                public_key_hex=self.profile.public_key_hex,
                skills=self.profile.skills,
                hardware=self.profile.hardware,
                host=self.host,
                port=self.port,
                deep_work_mode=self.profile.deep_work_mode,
                metadata=self.profile.metadata,
            )
            self.gossip.merge([create_peer_announcement(self.identity, self.profile)])
        return self.port

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def _handle_connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            hello = await asyncio.wait_for(_recv_frame(reader), timeout=5.0)
            if hello.get("type") != "HELLO":
                await _send_frame(writer, {"type": "ERROR", "reason": "expected HELLO"})
                return

            remote_profile = NodeProfile.from_dict(hello["profile"])
            remote_pubkey = remote_profile.public_key_hex
            if SovereignIdentity.derive_node_id(remote_pubkey) != remote_profile.node_id:
                await _send_frame(writer, {"type": "ERROR", "reason": "node_id mismatch"})
                return

            # Send mutual challenge nonce + our signed proof
            server_nonce = secrets.token_hex(16)
            client_nonce = str(hello["nonce"])
            server_sig = self.identity.sign(client_nonce.encode("utf-8"))
            await _send_frame(
                writer,
                {
                    "type": "CHALLENGE",
                    "nonce": server_nonce,
                    "profile": self.profile.to_dict(),
                    "signature_hex": server_sig,
                },
            )

            auth = await asyncio.wait_for(_recv_frame(reader), timeout=5.0)
            if auth.get("type") != "AUTH":
                await _send_frame(writer, {"type": "ERROR", "reason": "expected AUTH"})
                return
            if not SovereignIdentity.verify(
                remote_pubkey, server_nonce.encode("utf-8"), str(auth["signature_hex"])
            ):
                await _send_frame(writer, {"type": "ERROR", "reason": "auth signature invalid"})
                return

            self.peers[remote_profile.node_id] = PeerEntry(
                node_id=remote_profile.node_id,
                alias=remote_profile.alias,
                public_key_hex=remote_pubkey,
                host=remote_profile.host,
                port=remote_profile.port,
                profile=remote_profile,
            )
            await _send_frame(writer, {"type": "WELCOME", "node_id": self.node_id})

            # Process request frame on the authenticated channel
            msg = await asyncio.wait_for(_recv_frame(reader), timeout=5.0)
            msg_type = msg.get("type")

            if msg_type == "PING":
                await _send_frame(writer, {"type": "PONG", "node_id": self.node_id})

            elif msg_type == "TRIBE_CALL":
                call = TribeCall.from_dict(msg["call"])
                if not verify_tribe_call(call):
                    await _send_frame(writer, {"type": "ERROR", "reason": "invalid TribeCall"})
                    return
                self.received_calls.append(call)
                bid = self._evaluate_call_for_bid(call)
                if bid is not None:
                    await _send_frame(writer, {"type": "TRIBE_BID", "bid": bid.to_dict()})
                else:
                    await _send_frame(writer, {"type": "TRIBE_PASS", "call_id": call.call_id})

            elif msg_type == "TASK_EXEC":
                tribe_id = str(msg["tribe_id"])
                task_payload = dict(msg["task"])
                sig_ok = SovereignIdentity.verify_json(
                    remote_pubkey,
                    {"tribe_id": tribe_id, "task": task_payload},
                    str(msg["signature_hex"]),
                )
                if not sig_ok:
                    await _send_frame(writer, {"type": "ERROR", "reason": "invalid task sig"})
                    return
                result_data = await self._execute_local_task(tribe_id, task_payload)
                res_sig = self.identity.sign_json(result_data)
                await _send_frame(
                    writer,
                    {
                        "type": "TASK_RESULT",
                        "result": result_data,
                        "signature_hex": res_sig,
                    },
                )

            elif msg_type == "TRIBE_DISSOLVE":
                notice = dict(msg["notice"])
                self.dissolution_notices.append(notice)
                await _send_frame(writer, {"type": "ACK", "tribe_id": notice.get("tribe_id")})

            elif msg_type == "PEER_EXCHANGE":
                incoming = [
                    SignedPeerAnnouncement.from_dict(item)
                    for item in msg.get("announcements", [])
                ]
                self.gossip.merge(incoming)
                await _send_frame(
                    writer,
                    {
                        "type": "PEER_TABLE",
                        "announcements": [a.to_dict() for a in self.gossip.all_announcements()],
                    },
                )

        except (asyncio.IncompleteReadError, asyncio.TimeoutError, ConnectionError, ValueError):
            pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    def _evaluate_call_for_bid(self, call: TribeCall) -> TribeBid | None:
        if self.bid_policy is not None:
            accept, share_bps, stake = self.bid_policy(call)
            if not accept:
                return None
            return create_tribe_bid(
                self.identity,
                call_id=call.call_id,
                profile=self.profile,
                proposed_share_bps=share_bps,
                stake_committed=stake,
            )

        # Default policy: bid if hardware matches and skill overlaps
        hw_ok, _ = call.hardware_req.satisfied_by(self.profile.hardware)
        overlap = set(call.required_skills) & set(self.profile.skills)
        if not hw_ok or (call.required_skills and not overlap):
            return None
        default_share = BPS_SPLIT(call.max_members)
        return create_tribe_bid(
            self.identity,
            call_id=call.call_id,
            profile=self.profile,
            proposed_share_bps=default_share,
            stake_committed=call.required_stake,
        )

    async def _execute_local_task(
        self, tribe_id: str, task_payload: dict[str, Any]
    ) -> dict[str, Any]:
        if self.task_handler is not None:
            return await self.task_handler(tribe_id, task_payload)

        prompt = str(task_payload.get("prompt", "execute tribe mission"))
        domain = str(task_payload.get("domain", "general"))
        if self.dispatcher is not None:
            task = AgentTask(prompt=prompt, domain=domain, priority=TaskPriority.HIGH)
            completed = await asyncio.to_thread(self.dispatcher.submit_and_wait, task, 5.0)
            output = completed.result or completed.error or ""
        else:
            output = f"[{self.profile.alias}] Completed {domain} task: {prompt}"

        deliverable_hash = hashlib.sha256(output.encode("utf-8")).hexdigest()[:24]
        return {
            "tribe_id": tribe_id,
            "worker_node_id": self.node_id,
            "alias": self.profile.alias,
            "output": output,
            "deliverable_hash": deliverable_hash,
        }

    async def _open_authenticated_channel(
        self, host: str, port: int
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter, PeerEntry]:
        reader, writer = await asyncio.open_connection(host, port)
        client_nonce = secrets.token_hex(16)
        await _send_frame(
            writer,
            {
                "type": "HELLO",
                "nonce": client_nonce,
                "profile": self.profile.to_dict(),
            },
        )
        challenge = await asyncio.wait_for(_recv_frame(reader), timeout=5.0)
        if challenge.get("type") != "CHALLENGE":
            writer.close()
            raise RuntimeError(f"Handshake failed: {challenge}")

        remote_profile = NodeProfile.from_dict(challenge["profile"])
        remote_pubkey = remote_profile.public_key_hex
        if SovereignIdentity.derive_node_id(remote_pubkey) != remote_profile.node_id:
            writer.close()
            raise RuntimeError("Remote peer node_id does not match public key.")

        if not SovereignIdentity.verify(
            remote_pubkey, client_nonce.encode("utf-8"), str(challenge["signature_hex"])
        ):
            writer.close()
            raise RuntimeError("Remote peer failed Ed25519 challenge verification.")

        auth_sig = self.identity.sign(str(challenge["nonce"]).encode("utf-8"))
        await _send_frame(writer, {"type": "AUTH", "signature_hex": auth_sig})

        welcome = await asyncio.wait_for(_recv_frame(reader), timeout=5.0)
        if welcome.get("type") != "WELCOME":
            writer.close()
            raise RuntimeError(f"Peer rejected authentication: {welcome}")

        peer = PeerEntry(
            node_id=remote_profile.node_id,
            alias=remote_profile.alias,
            public_key_hex=remote_pubkey,
            host=host,
            port=port,
            profile=remote_profile,
        )
        self.peers[peer.node_id] = peer
        return reader, writer, peer

    async def connect_peer(self, host: str, port: int) -> PeerEntry:
        """Perform Ed25519 mutual challenge-response handshake and register peer."""
        reader, writer, peer = await self._open_authenticated_channel(host, port)
        try:
            await _send_frame(writer, {"type": "PING"})
            pong = await asyncio.wait_for(_recv_frame(reader), timeout=5.0)
            if pong.get("type") != "PONG":
                raise RuntimeError(f"Unexpected handshake ping response: {pong}")
            return peer
        finally:
            writer.close()
            await writer.wait_closed()

    async def broadcast_tribe_call(
        self, call: TribeCall, timeout: float = 2.0
    ) -> list[TribeBid]:
        """Broadcast a signed TribeCall to all peers over TCP and collect valid bids."""

        async def _query_peer(peer: PeerEntry) -> TribeBid | None:
            reader, writer, _ = await self._open_authenticated_channel(peer.host, peer.port)
            try:
                await _send_frame(writer, {"type": "TRIBE_CALL", "call": call.to_dict()})
                resp = await asyncio.wait_for(_recv_frame(reader), timeout=timeout)
                if resp.get("type") == "TRIBE_BID":
                    bid = TribeBid.from_dict(resp["bid"])
                    if verify_tribe_bid(bid):
                        return bid
                return None
            finally:
                writer.close()
                await writer.wait_closed()

        results = await asyncio.gather(
            *[_query_peer(p) for p in self.peers.values()],
            return_exceptions=True,
        )
        return [r for r in results if isinstance(r, TribeBid)]

    async def dispatch_remote_task(
        self, peer_id: str, tribe_id: str, task_payload: dict[str, Any], timeout: float = 5.0
    ) -> dict[str, Any]:
        """Dispatch an authenticated task to a Tribe member over TCP and verify result."""
        if peer_id not in self.peers:
            raise KeyError(f"Unknown peer: {peer_id}")
        peer = self.peers[peer_id]
        reader, writer, _ = await self._open_authenticated_channel(peer.host, peer.port)
        try:
            sig = self.identity.sign_json({"tribe_id": tribe_id, "task": task_payload})
            await _send_frame(
                writer,
                {
                    "type": "TASK_EXEC",
                    "tribe_id": tribe_id,
                    "task": task_payload,
                    "signature_hex": sig,
                },
            )
            resp = await asyncio.wait_for(_recv_frame(reader), timeout=timeout)
            if resp.get("type") != "TASK_RESULT":
                raise RuntimeError(f"Remote task execution failed: {resp}")
            result = dict(resp["result"])
            if not SovereignIdentity.verify_json(
                peer.public_key_hex, result, str(resp["signature_hex"])
            ):
                raise RuntimeError("Remote TASK_RESULT signature verification failed.")
            return result
        finally:
            writer.close()
            await writer.wait_closed()

    async def broadcast_dissolution(
        self, tribe_id: str, settlement_summary: dict[str, Any]
    ) -> int:
        """Broadcast Pop-Up Tribe settlement & dissolution notice to all peers."""
        notice = {"tribe_id": tribe_id, "settlement": settlement_summary}

        async def _notify(peer: PeerEntry) -> bool:
            reader, writer, _ = await self._open_authenticated_channel(peer.host, peer.port)
            try:
                await _send_frame(writer, {"type": "TRIBE_DISSOLVE", "notice": notice})
                ack = await asyncio.wait_for(_recv_frame(reader), timeout=2.0)
                return ack.get("type") == "ACK"
            finally:
                writer.close()
                await writer.wait_closed()

        acks = await asyncio.gather(
            *[_notify(p) for p in self.peers.values()],
            return_exceptions=True,
        )
        return sum(1 for a in acks if a is True)

    async def gossip_discover(self, seed_host: str, seed_port: int) -> list[PeerEntry]:
        """Exchange signed peer tables with a seed node and connect newly discovered peers."""
        reader, writer, seed_peer = await self._open_authenticated_channel(seed_host, seed_port)
        discovered: list[PeerEntry] = []
        try:
            self.gossip.merge([create_peer_announcement(self.identity, self.profile)])
            await _send_frame(
                writer,
                {
                    "type": "PEER_EXCHANGE",
                    "announcements": [a.to_dict() for a in self.gossip.all_announcements()],
                },
            )
            resp = await asyncio.wait_for(_recv_frame(reader), timeout=5.0)
            if resp.get("type") != "PEER_TABLE":
                raise RuntimeError(f"Unexpected PEER_EXCHANGE response: {resp}")
            incoming = [
                SignedPeerAnnouncement.from_dict(item)
                for item in resp.get("announcements", [])
            ]
            self.gossip.merge(incoming)
        finally:
            writer.close()
            await writer.wait_closed()

        discovered.append(seed_peer)
        for ann in self.gossip.all_announcements():
            if ann.node_id == self.node_id or ann.node_id in self.peers:
                continue
            try:
                peer = await self.connect_peer(ann.host, ann.port)
                discovered.append(peer)
            except Exception:
                pass
        return discovered


def BPS_SPLIT(n_members: int) -> int:
    return 10_000 // max(1, n_members)
