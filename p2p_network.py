"""
Réseau P2P — Simulation de nœuds distribués
Broadcast des blocs, résolution de conflits (chaîne la plus longue).
"""

import json
import threading
import time
from typing import List, Dict, Optional, Callable

from blockchain_core import Block, Blockchain


# ──────────────────────────────────────────────────────────
# MESSAGE P2P
# ──────────────────────────────────────────────────────────

class P2PMessage:
    NEW_BLOCK = "NEW_BLOCK"
    REQUEST_CHAIN = "REQUEST_CHAIN"
    SEND_CHAIN = "SEND_CHAIN"
    PING = "PING"

    def __init__(self, msg_type: str, payload: dict, sender_id: str):
        self.msg_type = msg_type
        self.payload = payload
        self.sender_id = sender_id
        self.timestamp = time.time()

    def to_dict(self) -> dict:
        return {
            "msg_type": self.msg_type,
            "payload": self.payload,
            "sender_id": self.sender_id,
            "timestamp": self.timestamp,
        }


# ──────────────────────────────────────────────────────────
# NŒUD P2P
# ──────────────────────────────────────────────────────────

class P2PNode:
    """
    Simule un nœud du réseau P2P (un Centre de Vote).
    Les nœuds sont connectés en mémoire (pas de socket réseau).
    """

    def __init__(self, node_id: str, bc_voters, bc_results):
        self.node_id = node_id
        self.bc_voters = bc_voters
        self.bc_results = bc_results
        self.peers: List["P2PNode"] = []
        self.message_log: List[dict] = []
        self._lock = threading.Lock()

    def connect_peer(self, peer: "P2PNode"):
        if peer not in self.peers and peer is not self:
            self.peers.append(peer)
            # Connexion bidirectionnelle
            if self not in peer.peers:
                peer.peers.append(self)

    # ── Broadcast ─────────────────────────────────────────

    def broadcast_block(self, block: Block, chain_name: str):
        """Diffuse un nouveau bloc à tous les pairs."""
        msg = P2PMessage(
            P2PMessage.NEW_BLOCK,
            {"block": block.to_dict(), "chain_name": chain_name},
            self.node_id
        )
        self._log(msg)
        for peer in self.peers:
            peer.receive_block(msg)

    def receive_block(self, msg: P2PMessage):
        """Traite la réception d'un nouveau bloc."""
        with self._lock:
            self._log(msg)
            chain_name = msg.payload["chain_name"]
            block = Block.from_dict(msg.payload["block"])
            chain = self._get_chain(chain_name)
            if chain is None:
                return

            # Vérification : le bloc s'enchaîne correctement ?
            if block.previous_hash == chain.last_block.hash:
                if block.hash == block.compute_hash():
                    chain.chain.append(block)
                    print(f"  [Nœud {self.node_id}] ✔ Bloc #{block.index} reçu pour {chain_name}")
            else:
                # Conflit → demande la chaîne complète
                print(f"  [Nœud {self.node_id}] ⚠ Conflit détecté — demande de synchronisation")
                self._request_sync(chain_name, msg.sender_id)

    # ── Synchronisation ───────────────────────────────────

    def _request_sync(self, chain_name: str, peer_id: str):
        peer = next((p for p in self.peers if p.node_id == peer_id), None)
        if not peer:
            return
        remote_chain = peer._get_chain(chain_name)
        if remote_chain:
            local_chain = self._get_chain(chain_name)
            replaced = local_chain.replace_chain(remote_chain.chain)
            if replaced:
                print(f"  [Nœud {self.node_id}] ✔ Chaîne {chain_name} synchronisée (longueur={len(local_chain.chain)})")
            else:
                print(f"  [Nœud {self.node_id}] → Chaîne locale conservée")

    def request_full_sync(self):
        """Synchronise toutes les chaînes avec le pair le plus avancé."""
        for chain_name in ["BC-Voters", "BC-Results"]:
            best_peer = None
            best_len = len(self._get_chain(chain_name).chain)
            for peer in self.peers:
                peer_chain = peer._get_chain(chain_name)
                if len(peer_chain.chain) > best_len:
                    best_len = len(peer_chain.chain)
                    best_peer = peer
            if best_peer:
                local = self._get_chain(chain_name)
                remote = best_peer._get_chain(chain_name)
                replaced = local.replace_chain(remote.chain)
                if replaced:
                    print(f"  [Nœud {self.node_id}] ✔ Synchro {chain_name} depuis {best_peer.node_id}")

    # ── Utilitaires ───────────────────────────────────────

    def _get_chain(self, chain_name: str) -> Optional[Blockchain]:
        if chain_name == "BC-Voters":
            return self.bc_voters
        elif chain_name == "BC-Results":
            return self.bc_results
        return None

    def _log(self, msg: P2PMessage):
        self.message_log.append(msg.to_dict())

    def status(self) -> dict:
        return {
            "node_id": self.node_id,
            "peers": [p.node_id for p in self.peers],
            "bc_voters_length": len(self.bc_voters.chain),
            "bc_results_length": len(self.bc_results.chain),
            "bc_voters_valid": self.bc_voters.is_valid(),
            "bc_results_valid": self.bc_results.is_valid(),
            "messages_received": len(self.message_log),
        }


# ──────────────────────────────────────────────────────────
# GESTIONNAIRE DE RÉSEAU
# ──────────────────────────────────────────────────────────

class Network:
    """Gère l'ensemble des nœuds du réseau simulé."""

    def __init__(self):
        self.nodes: Dict[str, P2PNode] = {}

    def add_node(self, node: P2PNode):
        self.nodes[node.node_id] = node

    def connect_all(self):
        """Connecte tous les nœuds entre eux (topologie mesh)."""
        node_list = list(self.nodes.values())
        for i, n in enumerate(node_list):
            for j in range(i + 1, len(node_list)):
                n.connect_peer(node_list[j])

    def broadcast_to_all(self, block: Block, chain_name: str, except_node_id: str = None):
        for nid, node in self.nodes.items():
            if nid != except_node_id:
                node.receive_block(P2PMessage(
                    P2PMessage.NEW_BLOCK,
                    {"block": block.to_dict(), "chain_name": chain_name},
                    "NETWORK"
                ))

    def network_status(self) -> List[dict]:
        return [node.status() for node in self.nodes.values()]
