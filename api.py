"""
API REST — Système de Vote Électronique Décentralisé
Endpoints pour la gestion complète du cycle de vote.
"""

import os
import sys
sys.path.insert(0, os.path.dirname(__file__))

from flask import Flask, jsonify, request
from voting_system import VotingSystem

app = Flask(__name__)
vs = VotingSystem()


# ──────────────────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────────────────

def resp(data: dict, status: int = 200):
    return jsonify(data), status

def err(msg: str, status: int = 400):
    return jsonify({"success": False, "error": msg}), status


# ──────────────────────────────────────────────────────────
# CONFIGURATION
# ──────────────────────────────────────────────────────────

@app.route("/api/candidats", methods=["POST"])
def setup_candidates():
    """POST /api/candidats — Enregistre les candidats."""
    data = request.json or {}
    candidates = data.get("candidats", [])
    if not candidates:
        return err("Champ 'candidats' requis (liste de noms).")
    vs.setup_candidates(candidates)
    return resp({"success": True, "candidats": candidates})

@app.route("/api/candidats", methods=["GET"])
def get_candidates():
    return resp({"candidats": vs.candidates})


@app.route("/api/centre", methods=["POST"])
def setup_centre():
    """
    POST /api/centre
    Body: { "centre_id": "...", "bureaux": { "BUREAU-1": ["id1","id2"], ... } }
    """
    data = request.json or {}
    centre_id = data.get("centre_id")
    bureaux = data.get("bureaux", {})
    if not centre_id or not bureaux:
        return err("Champs 'centre_id' et 'bureaux' requis.")
    ok = vs.setup_centre(centre_id, bureaux)
    vs.connect_all_nodes()
    return resp({"success": ok, "centre_id": centre_id,
                 "bureaux": list(bureaux.keys())})


# ──────────────────────────────────────────────────────────
# VOTE
# ──────────────────────────────────────────────────────────

@app.route("/api/voter", methods=["POST"])
def cast_vote():
    """
    POST /api/voter
    Body: { "voter_id": "...", "candidat": "..." }
    """
    data = request.json or {}
    voter_id = data.get("voter_id")
    candidat = data.get("candidat")
    if not voter_id or not candidat:
        return err("Champs 'voter_id' et 'candidat' requis.")
    result = vs.cast_vote(voter_id, candidat)
    status = 200 if result["success"] else 400
    return resp(result, status)


@app.route("/api/participation/<bureau_id>", methods=["GET"])
def participation(bureau_id):
    """GET /api/participation/<bureau_id> — Taux de participation."""
    t = vs.get_participation(bureau_id)
    if not t:
        return err(f"Bureau '{bureau_id}' introuvable.", 404)
    return resp(t)


# ──────────────────────────────────────────────────────────
# DÉPOUILLEMENT (Chefs de Bureau / Centre)
# ──────────────────────────────────────────────────────────

@app.route("/api/depouillement/initier", methods=["POST"])
def start_counting():
    """
    POST /api/depouillement/initier
    Body: { "bureau_id": "...", "centre_id": "...", "scores": {"Alice": 5, ...} }
    """
    data = request.json or {}
    bureau_id = data.get("bureau_id")
    centre_id = data.get("centre_id")
    scores = data.get("scores", {})
    if not bureau_id or not centre_id or not scores:
        return err("Champs 'bureau_id', 'centre_id' et 'scores' requis.")
    result = vs.start_counting(bureau_id, centre_id, scores)
    return resp(result)


@app.route("/api/depouillement/signer/bureau", methods=["POST"])
def sign_bureau():
    """
    POST /api/depouillement/signer/bureau
    Body: { "bureau_id": "..." }
    """
    data = request.json or {}
    bureau_id = data.get("bureau_id")
    if not bureau_id:
        return err("Champ 'bureau_id' requis.")
    result = vs.bureau_chief_sign(bureau_id)
    return resp(result, 200 if result["success"] else 400)


@app.route("/api/depouillement/signer/centre", methods=["POST"])
def sign_centre():
    """
    POST /api/depouillement/signer/centre
    Body: { "bureau_id": "...", "centre_id": "..." }
    """
    data = request.json or {}
    bureau_id = data.get("bureau_id")
    centre_id = data.get("centre_id")
    if not bureau_id or not centre_id:
        return err("Champs 'bureau_id' et 'centre_id' requis.")
    result = vs.centre_chief_sign(bureau_id, centre_id)
    return resp(result, 200 if result["success"] else 400)


# ──────────────────────────────────────────────────────────
# RÉSULTATS & INTÉGRITÉ
# ──────────────────────────────────────────────────────────

@app.route("/api/resultats", methods=["GET"])
def get_results():
    """GET /api/resultats — Résultats globaux et par bureau."""
    return resp(vs.get_results())


@app.route("/api/integrite", methods=["GET"])
def get_integrity():
    """GET /api/integrite — Rapport d'intégrité complet."""
    return resp(vs.get_integrity_report())


@app.route("/api/chaines/voters", methods=["GET"])
def get_chain_voters():
    """GET /api/chaines/voters — Blocs de BC-Voters."""
    return resp(vs.bc_voters.to_dict())


@app.route("/api/chaines/resultats", methods=["GET"])
def get_chain_results():
    """GET /api/chaines/resultats — Blocs de BC-Results."""
    return resp(vs.bc_results.to_dict())


# ──────────────────────────────────────────────────────────
# MAIN
# ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("API Vote démarrée sur http://localhost:5000")
    app.run(debug=True, port=5000)
