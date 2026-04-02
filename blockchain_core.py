"""
Blockchain Core - Structure de base des blocs et chaînes
Mini-Projet: Système de Vote Électronique Décentralisé
"""

import hashlib
import json
import time
from dataclasses import dataclass, field, asdict
from typing import Any, List, Optional


# ──────────────────────────────────────────────────────────
# UTILITAIRES
# ──────────────────────────────────────────────────────────

def sha256(data: str) -> str:
    return hashlib.sha256(data.encode()).hexdigest()

def hash_voter_id(voter_id: str) -> str:
    """Hache l'identifiant d'un électeur pour la confidentialité."""
    return sha256(f"VOTER:{voter_id}:SALT_2024")


# ──────────────────────────────────────────────────────────
# BLOC DE BASE
# ──────────────────────────────────────────────────────────

@dataclass
class Block:
    index: int
    timestamp: float
    data: dict
    previous_hash: str
    nonce: int = 0
    hash: str = ""

    def compute_hash(self) -> str:
        block_str = json.dumps({
            "index": self.index,
            "timestamp": self.timestamp,
            "data": self.data,
            "previous_hash": self.previous_hash,
            "nonce": self.nonce,
        }, sort_keys=True)
        return sha256(block_str)

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "data": self.data,
            "previous_hash": self.previous_hash,
            "nonce": self.nonce,
            "hash": self.hash,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Block":
        b = cls(
            index=d["index"],
            timestamp=d["timestamp"],
            data=d["data"],
            previous_hash=d["previous_hash"],
            nonce=d["nonce"],
        )
        b.hash = d["hash"]
        return b


# ──────────────────────────────────────────────────────────
# PROOF OF WORK (allégé — difficulté = 2)
# ──────────────────────────────────────────────────────────

DIFFICULTY = 2

def proof_of_work(block: Block) -> Block:
    """Mine le bloc jusqu'à ce que le hash commence par '0' * DIFFICULTY."""
    block.nonce = 0
    computed = block.compute_hash()
    while not computed.startswith("0" * DIFFICULTY):
        block.nonce += 1
        computed = block.compute_hash()
    block.hash = computed
    return block


# ──────────────────────────────────────────────────────────
# CHAÎNE GÉNÉRIQUE
# ──────────────────────────────────────────────────────────

class Blockchain:
    def __init__(self, chain_name: str):
        self.chain_name = chain_name
        self.chain: List[Block] = []
        self._create_genesis()

    def _create_genesis(self):
        genesis = Block(
            index=0,
            timestamp=time.time(),
            data={"message": f"Bloc Genesis — {self.chain_name}"},
            previous_hash="0" * 64,
        )
        genesis = proof_of_work(genesis)
        self.chain.append(genesis)

    @property
    def last_block(self) -> Block:
        return self.chain[-1]

    def add_block(self, data: dict) -> Block:
        new_block = Block(
            index=len(self.chain),
            timestamp=time.time(),
            data=data,
            previous_hash=self.last_block.hash,
        )
        new_block = proof_of_work(new_block)
        self.chain.append(new_block)
        return new_block

    def is_valid(self) -> bool:
        for i in range(1, len(self.chain)):
            curr = self.chain[i]
            prev = self.chain[i - 1]
            if curr.hash != curr.compute_hash():
                return False
            if curr.previous_hash != prev.hash:
                return False
            if not curr.hash.startswith("0" * DIFFICULTY):
                return False
        return True

    def to_dict(self) -> dict:
        return {
            "chain_name": self.chain_name,
            "length": len(self.chain),
            "chain": [b.to_dict() for b in self.chain],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Blockchain":
        bc = cls.__new__(cls)
        bc.chain_name = d["chain_name"]
        bc.chain = [Block.from_dict(b) for b in d["chain"]]
        return bc

    def replace_chain(self, new_chain: List[Block]):
        """Résolution de conflits : accepte la chaîne la plus longue si valide."""
        if len(new_chain) > len(self.chain):
            temp = Blockchain.__new__(Blockchain)
            temp.chain_name = self.chain_name
            temp.chain = new_chain
            if temp.is_valid():
                self.chain = new_chain
                return True
        return False
