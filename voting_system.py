"""
Système de Vote — Orchestrateur Principal
Gère le cycle complet : Inscription → Vote → Dépouillement → Résultats
"""

import os
import json
from typing import Dict, List, Optional

from bc_voters import BCVoters, make_bureau_data
from bc_results import BCResults
from crypto_manager import KeyManager
from p2p_network import Network, P2PNode


# ──────────────────────────────────────────────────────────
# SYSTÈME DE VOTE
# ──────────────────────────────────────────────────────────

class VotingSystem:
    """Façade principale du système de vote décentralisé."""

    def __init__(self, data_dir: str = "data"):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)

        # Blockchains
        self.bc_voters = BCVoters.load(f"{data_dir}/bc_voters.json")
        self.bc_results = BCResults.load(f"{data_dir}/bc_results.json")

        # Clés
        self.key_manager = KeyManager(keys_dir=f"{data_dir}/keys")

        # Réseau P2P
        self.network = Network()
        self.nodes: Dict[str, P2PNode] = {}

        # Candidats enregistrés
        self.candidates: List[str] = []
        self._load_config()

    def _load_config(self):
        path = os.path.join(self.data_dir, "config.json")
        if os.path.exists(path):
            with open(path) as f:
                cfg = json.load(f)
            self.candidates = cfg.get("candidates", [])

    def _save_config(self):
        path = os.path.join(self.data_dir, "config.json")
        with open(path, "w") as f:
            json.dump({"candidates": self.candidates}, f, indent=2)

    # ── Configuration ─────────────────────────────────────

    def setup_candidates(self, candidates: List[str]):
        self.candidates = candidates
        self._save_config()
        print(f"✔ Candidats enregistrés : {', '.join(candidates)}")

    def setup_centre(self, centre_id: str, bureaux: Dict[str, List[str]]) -> bool:
        """
        Enregistre un Centre de Vote.
        bureaux = {bureau_id: [voter_id, ...]}
        """
        # Créer les clés du Chef de Centre et de chaque Chef de Bureau
        self.key_manager.get_or_create(f"chef_centre_{centre_id}")
        for bureau_id in bureaux:
            self.key_manager.get_or_create(f"chef_bureau_{bureau_id}")

        # Créer le nœud P2P pour ce centre
        node = P2PNode(centre_id, self.bc_voters, self.bc_results)
        self.nodes[centre_id] = node
        self.network.add_node(node)

        # Construire les données des bureaux
        bureaux_data = []
        for bureau_id, voter_ids in bureaux.items():
            bd = make_bureau_data(bureau_id, voter_ids)
            bureaux_data.append(bd)

        # Enregistrer dans BC-Voters
        block = self.bc_voters.register_centre(centre_id, bureaux_data)
        print(f"✔ Centre '{centre_id}' enregistré → Bloc #{block.index} (hash: {block.hash[:16]}…)")

        # Diffuser le nouveau bloc
        node.broadcast_block(block, "BC-Voters")
        self.bc_voters.save(f"{self.data_dir}/bc_voters.json")
        return True

    def connect_all_nodes(self):
        self.network.connect_all()
        print(f"✔ {len(self.nodes)} nœud(s) connectés en mesh P2P")

    # ── Processus de Vote ─────────────────────────────────

    def cast_vote(self, voter_id: str, candidate: str) -> dict:
        """
        Processus de vote :
        1. Vérifier que l'électeur existe et n'a pas voté
        2. Vérifier que le candidat est valide
        3. Marquer l'électeur dans BC-Voters
        4. Enregistrer le vote anonyme (pas de lien électeur/candidat stocké ici)
        """
        from blockchain_core import hash_voter_id
        result = {"success": False, "message": ""}

        if not self.bc_voters.voter_exists(voter_id):
            result["message"] = "Électeur non inscrit."
            return result

        if self.bc_voters.has_voted(voter_id):
            result["message"] = "Cet électeur a déjà voté."
            return result

        if candidate not in self.candidates:
            result["message"] = f"Candidat '{candidate}' inconnu."
            return result

        # Marquer le vote dans BC-Voters
        self.bc_voters.mark_voted(voter_id)
        bureau_id = self.bc_voters.get_voter_bureau(voter_id)

        result["success"] = True
        result["message"] = f"Vote enregistré pour bureau '{bureau_id}'."
        result["bureau_id"] = bureau_id
        result["hashed_voter"] = hash_voter_id(voter_id)

        self.bc_voters.save(f"{self.data_dir}/bc_voters.json")
        return result

    # ── Dépouillement ─────────────────────────────────────

    def start_counting(self, bureau_id: str, centre_id: str,
                       scores: Dict[str, int]) -> dict:
        """Le Chef de Bureau initie le dépouillement avec les scores."""
        pr = self.bc_results.create_pending(bureau_id, centre_id, scores)
        return {
            "success": True,
            "message": f"Dépouillement initié pour bureau '{bureau_id}'. En attente de signatures.",
            "core_data": pr.core_data,
        }

    def bureau_chief_sign(self, bureau_id: str) -> dict:
        """Le Chef de Bureau signe les résultats."""
        priv, pub = self.key_manager.get_or_create(f"chef_bureau_{bureau_id}")
        ok = self.bc_results.bureau_sign(bureau_id, priv, pub)
        if ok:
            return {"success": True, "message": f"✔ Chef de Bureau '{bureau_id}' a signé."}
        return {"success": False, "message": "Signature échouée (résultat introuvable ?)."}

    def centre_chief_sign(self, bureau_id: str, centre_id: str) -> dict:
        """Le Chef de Centre co-signe et finalise le bloc de résultats."""
        priv, pub = self.key_manager.get_or_create(f"chef_centre_{centre_id}")
        block = self.bc_results.centre_sign_and_commit(bureau_id, priv, pub)
        if block:
            # Diffuser le nouveau bloc de résultats
            node = self.nodes.get(centre_id)
            if node:
                node.broadcast_block(block, "BC-Results")
            self.bc_results.save(f"{self.data_dir}/bc_results.json")
            return {
                "success": True,
                "message": f"✔ Résultats du bureau '{bureau_id}' validés → Bloc #{block.index}",
                "block_hash": block.hash,
            }
        return {
            "success": False,
            "message": "Validation échouée. Vérifiez la signature du Chef de Bureau.",
        }

    # ── Résultats & Rapports ──────────────────────────────

    def get_results(self) -> dict:
        return {
            "global": self.bc_results.get_global_results(),
            "by_bureau": {
                bid: self.bc_results.get_results(bid)
                for bid in self.bc_results.list_committed_bureaux()
            },
        }

    def get_integrity_report(self) -> dict:
        return {
            "bc_voters": {
                "valid": self.bc_voters.is_valid(),
                "blocks": len(self.bc_voters.chain),
                "centres": self.bc_voters.list_centres(),
            },
            "bc_results": {
                "valid": self.bc_results.is_valid(),
                "blocks": len(self.bc_results.chain),
                "committed_bureaux": self.bc_results.list_committed_bureaux(),
                "signatures_ok": {
                    bid: self.bc_results.verify_block_integrity(bid)
                    for bid in self.bc_results.list_committed_bureaux()
                },
            },
            "network": self.network.network_status(),
        }

    def get_participation(self, bureau_id: str) -> dict:
        return self.bc_voters.get_turnout(bureau_id)
