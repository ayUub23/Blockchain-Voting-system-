

import copy
import json
import os
import time
from typing import Dict, List, Optional

from blockchain_core import Blockchain, Block, hash_voter_id, proof_of_work


# ──────────────────────────────────────────────────────────
# STRUCTURES DE DONNÉES
# ──────────────────────────────────────────────────────────

def make_bureau_data(bureau_id: str, voter_ids: List[str]) -> dict:
    """Crée la structure d'un bureau de vote avec les électeurs hachés."""
    return {
        "bureau_id": bureau_id,
        "voters": {
            hash_voter_id(v): {"hashed_id": hash_voter_id(v), "a_vote": False}
            for v in voter_ids
        }
    }


def make_centre_data(centre_id: str, bureaux: List[dict]) -> dict:
    """Crée la structure d'un Centre de Vote pour le bloc."""
    return {
        "centre_id": centre_id,
        "bureaux": {b["bureau_id"]: b for b in bureaux},
    }


# ──────────────────────────────────────────────────────────
# BLOCKCHAIN BC-VOTERS
# ──────────────────────────────────────────────────────────

class BCVoters(Blockchain):
    """Blockchain dédiée à l'autorisation des électeurs."""

    PERSIST_PATH = "data/bc_voters.json"

    def __init__(self):
        super().__init__("BC-Voters")
        self._index: Dict[str, dict] = {}   # centre_id -> bloc data
        self._hash_to_centre: Dict[str, str] = {}  # hash_electeur -> centre_id

    # ── Enregistrement ─────────────────────────────────────

    def register_centre(self, centre_id: str, bureaux_data: List[dict]) -> Block:
        """Ajoute un bloc Centre de Vote dans la chaîne."""
        data = make_centre_data(centre_id, bureaux_data)
        block = self.add_block(copy.deepcopy(data))  # isoler le bloc de l'index
        # Mise à jour de l'index
        self._index[centre_id] = data
        for bureau in bureaux_data:
            for hv in bureau["voters"]:
                self._hash_to_centre[hv] = centre_id
        return block

    # ── Consultation ───────────────────────────────────────

    def voter_exists(self, voter_id: str) -> bool:
        hv = hash_voter_id(voter_id)
        return hv in self._hash_to_centre

    def has_voted(self, voter_id: str) -> bool:
        hv = hash_voter_id(voter_id)
        centre_id = self._hash_to_centre.get(hv)
        if not centre_id:
            return False
        centre = self._index[centre_id]
        for bureau in centre["bureaux"].values():
            if hv in bureau["voters"]:
                return bureau["voters"][hv]["a_vote"]
        return False

    def get_voter_bureau(self, voter_id: str) -> Optional[str]:
        """Retourne le bureau_id de l'électeur ou None."""
        hv = hash_voter_id(voter_id)
        centre_id = self._hash_to_centre.get(hv)
        if not centre_id:
            return None
        centre = self._index[centre_id]
        for bureau_id, bureau in centre["bureaux"].items():
            if hv in bureau["voters"]:
                return bureau_id
        return None

    # ── Marquage vote ──────────────────────────────────────

    def mark_voted(self, voter_id: str) -> bool:
        """
        Marque l'électeur comme ayant voté via un nouveau bloc de mise à jour.
        Retourne True si succès.
        """
        hv = hash_voter_id(voter_id)
        centre_id = self._hash_to_centre.get(hv)
        if not centre_id or self.has_voted(voter_id):
            return False

        bureau_id = self.get_voter_bureau(voter_id)

        # Mise à jour de l'état en mémoire D'ABORD
        centre = self._index[centre_id]
        for bureau in centre["bureaux"].values():
            if hv in bureau["voters"]:
                bureau["voters"][hv]["a_vote"] = True
                break

        # Enregistre un bloc d'événement de vote (données figées au moment du minage)
        update_data = {
            "type": "VOTE_CAST",
            "hashed_voter_id": hv,
            "centre_id": centre_id,
            "bureau_id": bureau_id,
            "timestamp": time.time(),
        }
        self.add_block(update_data)
        return True

    # ── Statistiques ───────────────────────────────────────

    def get_turnout(self, bureau_id: str) -> dict:
        """Retourne le taux de participation pour un bureau."""
        for centre in self._index.values():
            if bureau_id in centre["bureaux"]:
                bureau = centre["bureaux"][bureau_id]
                total = len(bureau["voters"])
                voted = sum(1 for v in bureau["voters"].values() if v["a_vote"])
                return {
                    "bureau_id": bureau_id,
                    "total": total,
                    "voted": voted,
                    "not_voted": total - voted,
                    "participation_pct": round(voted / total * 100, 1) if total else 0,
                }
        return {}

    def list_centres(self) -> List[str]:
        return list(self._index.keys())

    def list_bureaux(self, centre_id: str) -> List[str]:
        centre = self._index.get(centre_id, {})
        return list(centre.get("bureaux", {}).keys())

    # ── Persistance ────────────────────────────────────────

    def save(self, path: str = PERSIST_PATH):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        payload = self.to_dict()
        payload["_index"] = self._index
        payload["_hash_to_centre"] = self._hash_to_centre
        with open(path, "w") as f:
            json.dump(payload, f, indent=2)

    @classmethod
    def load(cls, path: str = PERSIST_PATH) -> "BCVoters":
        if not os.path.exists(path):
            return cls()
        with open(path) as f:
            payload = json.load(f)
        bc = cls.__new__(cls)
        # reconstruire la chaîne de base
        from blockchain_core import Blockchain, Block
        bc.chain_name = payload["chain_name"]
        bc.chain = [Block.from_dict(b) for b in payload["chain"]]
        bc._index = payload.get("_index", {})
        bc._hash_to_centre = payload.get("_hash_to_centre", {})
        return bc