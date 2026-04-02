"""
BC-Results — Blockchain du Registre des Résultats
Un bloc par Bureau de Vote, co-signé par Chef de Bureau + Chef de Centre.
"""

import json
import os
import time
from typing import Dict, List, Optional

from blockchain_core import Blockchain, Block, proof_of_work
from crypto_manager import KeyManager, sign_data, verify_signature


# ──────────────────────────────────────────────────────────
# RÉSULTAT EN ATTENTE (avant double-signature)
# ──────────────────────────────────────────────────────────

class PendingResult:
    """
    Résultat d'un bureau en attente de co-signature.
    État : PENDING → SIGNED_BUREAU → SIGNED_BOTH → COMMITTED
    """

    def __init__(self, bureau_id: str, centre_id: str, scores: Dict[str, int]):
        self.bureau_id = bureau_id
        self.centre_id = centre_id
        self.scores = scores
        self.timestamp = time.time()
        self.sig_bureau: Optional[str] = None
        self.pub_bureau: Optional[str] = None
        self.sig_centre: Optional[str] = None
        self.pub_centre: Optional[str] = None

    @property
    def core_data(self) -> dict:
        """Données canoniques qui seront signées."""
        return {
            "bureau_id": self.bureau_id,
            "centre_id": self.centre_id,
            "scores": self.scores,
            "timestamp": self.timestamp,
        }

    def sign_as_bureau(self, private_key_pem: bytes, public_key_pem: bytes):
        self.sig_bureau = sign_data(self.core_data, private_key_pem)
        self.pub_bureau = public_key_pem.decode()

    def sign_as_centre(self, private_key_pem: bytes, public_key_pem: bytes):
        self.sig_centre = sign_data(self.core_data, private_key_pem)
        self.pub_centre = public_key_pem.decode()

    def is_fully_signed(self) -> bool:
        return bool(self.sig_bureau and self.sig_centre)

    def verify_signatures(self) -> dict:
        results = {}
        if self.sig_bureau and self.pub_bureau:
            results["bureau"] = verify_signature(
                self.core_data, self.sig_bureau,
                self.pub_bureau.encode()
            )
        else:
            results["bureau"] = False
        if self.sig_centre and self.pub_centre:
            results["centre"] = verify_signature(
                self.core_data, self.sig_centre,
                self.pub_centre.encode()
            )
        else:
            results["centre"] = False
        return results

    def to_block_data(self) -> dict:
        return {
            **self.core_data,
            "signatures": {
                "bureau": {
                    "signature": self.sig_bureau,
                    "public_key": self.pub_bureau,
                },
                "centre": {
                    "signature": self.sig_centre,
                    "public_key": self.pub_centre,
                },
            },
        }

    def to_dict(self) -> dict:
        return {
            "bureau_id": self.bureau_id,
            "centre_id": self.centre_id,
            "scores": self.scores,
            "timestamp": self.timestamp,
            "sig_bureau": self.sig_bureau,
            "pub_bureau": self.pub_bureau,
            "sig_centre": self.sig_centre,
            "pub_centre": self.pub_centre,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "PendingResult":
        obj = cls(d["bureau_id"], d["centre_id"], d["scores"])
        obj.timestamp = d["timestamp"]
        obj.sig_bureau = d.get("sig_bureau")
        obj.pub_bureau = d.get("pub_bureau")
        obj.sig_centre = d.get("sig_centre")
        obj.pub_centre = d.get("pub_centre")
        return obj


# ──────────────────────────────────────────────────────────
# BLOCKCHAIN BC-RESULTS
# ──────────────────────────────────────────────────────────

class BCResults(Blockchain):
    """Blockchain des résultats de dépouillement."""

    PERSIST_PATH = "data/bc_results.json"

    def __init__(self):
        super().__init__("BC-Results")
        self._pending: Dict[str, PendingResult] = {}   # bureau_id -> PendingResult
        self._committed: Dict[str, dict] = {}           # bureau_id -> bloc data

    # ── Création d'un résultat en attente ──────────────────

    def create_pending(self, bureau_id: str, centre_id: str,
                       scores: Dict[str, int]) -> PendingResult:
        pr = PendingResult(bureau_id, centre_id, scores)
        self._pending[bureau_id] = pr
        return pr

    def get_pending(self, bureau_id: str) -> Optional[PendingResult]:
        return self._pending.get(bureau_id)

    # ── Signature Bureau ───────────────────────────────────

    def bureau_sign(self, bureau_id: str, private_key_pem: bytes,
                    public_key_pem: bytes) -> bool:
        pr = self._pending.get(bureau_id)
        if not pr:
            return False
        pr.sign_as_bureau(private_key_pem, public_key_pem)
        return True

    # ── Signature Centre (valide et commit) ────────────────

    def centre_sign_and_commit(self, bureau_id: str, private_key_pem: bytes,
                                public_key_pem: bytes) -> Optional[Block]:
        """
        Le Chef de Centre signe, vérifie les deux signatures puis
        ajoute le bloc dans la chaîne.
        """
        pr = self._pending.get(bureau_id)
        if not pr or not pr.sig_bureau:
            return None

        pr.sign_as_centre(private_key_pem, public_key_pem)

        # Vérification des deux signatures avant commit
        checks = pr.verify_signatures()
        if not all(checks.values()):
            # Signature invalide → annulation
            pr.sig_centre = None
            pr.pub_centre = None
            return None

        # Commit dans la blockchain
        block_data = pr.to_block_data()
        block = self.add_block(block_data)
        self._committed[bureau_id] = block_data
        del self._pending[bureau_id]
        return block

    # ── Consultation ───────────────────────────────────────

    def get_results(self, bureau_id: str) -> Optional[dict]:
        return self._committed.get(bureau_id)

    def get_global_results(self) -> Dict[str, int]:
        """Agrège les scores de tous les blocs validés."""
        totals: Dict[str, int] = {}
        for bloc_data in self._committed.values():
            for candidat, score in bloc_data["scores"].items():
                totals[candidat] = totals.get(candidat, 0) + score
        return dict(sorted(totals.items(), key=lambda x: -x[1]))

    def list_committed_bureaux(self) -> List[str]:
        return list(self._committed.keys())

    def verify_block_integrity(self, bureau_id: str) -> dict:
        """Revérifie les signatures d'un bloc committé."""
        data = self._committed.get(bureau_id)
        if not data:
            return {"error": "Bureau introuvable"}
        core = {k: v for k, v in data.items() if k != "signatures"}
        sigs = data["signatures"]
        return {
            "bureau": verify_signature(
                core, sigs["bureau"]["signature"],
                sigs["bureau"]["public_key"].encode()
            ),
            "centre": verify_signature(
                core, sigs["centre"]["signature"],
                sigs["centre"]["public_key"].encode()
            ),
        }

    # ── Persistance ────────────────────────────────────────

    def save(self, path: str = PERSIST_PATH):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        payload = self.to_dict()
        payload["_pending"] = {k: v.to_dict() for k, v in self._pending.items()}
        payload["_committed"] = self._committed
        with open(path, "w") as f:
            json.dump(payload, f, indent=2)

    @classmethod
    def load(cls, path: str = PERSIST_PATH) -> "BCResults":
        if not os.path.exists(path):
            return cls()
        with open(path) as f:
            payload = json.load(f)
        bc = cls.__new__(cls)
        from blockchain_core import Block
        bc.chain_name = payload["chain_name"]
        bc.chain = [Block.from_dict(b) for b in payload["chain"]]
        bc._pending = {
            k: PendingResult.from_dict(v)
            for k, v in payload.get("_pending", {}).items()
        }
        bc._committed = payload.get("_committed", {})
        return bc
