"""
Interface CLI — Système de Vote Électronique Décentralisé
Usage: python cli.py [commande] [options]
"""

import argparse
import json
import os
import sys

# Ajouter le répertoire courant au path
sys.path.insert(0, os.path.dirname(__file__))
from voting_system import VotingSystem


# ──────────────────────────────────────────────────────────
# COULEURS TERMINAL
# ──────────────────────────────────────────────────────────

class C:
    HEADER  = "\033[95m"
    BLUE    = "\033[94m"
    CYAN    = "\033[96m"
    GREEN   = "\033[92m"
    YELLOW  = "\033[93m"
    RED     = "\033[91m"
    BOLD    = "\033[1m"
    RESET   = "\033[0m"

def ok(msg):   print(f"{C.GREEN}✔{C.RESET} {msg}")
def err(msg):  print(f"{C.RED}✖{C.RESET} {msg}")
def info(msg): print(f"{C.CYAN}ℹ{C.RESET} {msg}")
def head(msg): print(f"\n{C.BOLD}{C.HEADER}{'='*55}{C.RESET}\n  {C.BOLD}{msg}{C.RESET}\n{C.BOLD}{C.HEADER}{'='*55}{C.RESET}")


# ──────────────────────────────────────────────────────────
# COMMANDES
# ──────────────────────────────────────────────────────────

def cmd_demo(args):
    """Lance une démonstration complète du système."""
    head("DÉMONSTRATION — Système de Vote Décentralisé")
    vs = VotingSystem()

    # 1. Candidats
    info("Étape 1 : Enregistrement des candidats")
    vs.setup_candidates(["Alice Dupont", "Bob Martin", "Claire Leroy"])

    # 2. Centres et bureaux
    info("Étape 2 : Configuration des centres de vote")
    vs.setup_centre("CENTRE-NORD", {
        "BUREAU-N1": ["electeur001", "electeur002", "electeur003", "electeur004"],
        "BUREAU-N2": ["electeur005", "electeur006", "electeur007"],
    })
    vs.setup_centre("CENTRE-SUD", {
        "BUREAU-S1": ["electeur008", "electeur009", "electeur010"],
        "BUREAU-S2": ["electeur011", "electeur012", "electeur013", "electeur014"],
    })

    # 3. Connexion P2P
    info("Étape 3 : Connexion P2P entre les centres")
    vs.connect_all_nodes()

    # 4. Votes
    info("Étape 4 : Processus de vote")
    votes = [
        ("electeur001", "Alice Dupont"),
        ("electeur002", "Bob Martin"),
        ("electeur003", "Alice Dupont"),
        ("electeur004", "Claire Leroy"),
        ("electeur005", "Alice Dupont"),
        ("electeur006", "Bob Martin"),
        ("electeur007", "Alice Dupont"),
        ("electeur008", "Bob Martin"),
        ("electeur009", "Alice Dupont"),
        ("electeur010", "Bob Martin"),
        ("electeur011", "Claire Leroy"),
        ("electeur012", "Alice Dupont"),
        ("electeur013", "Bob Martin"),
        ("electeur014", "Alice Dupont"),
    ]
    for voter_id, candidate in votes:
        r = vs.cast_vote(voter_id, candidate)
        status = ok if r["success"] else err
        status(f"{voter_id} → {candidate} [{r['message']}]")

    # Test double-vote
    info("Test double-vote (doit échouer):")
    r = vs.cast_vote("electeur001", "Bob Martin")
    err(f"electeur001 (2ème tentative) → {r['message']}")

    # 5. Participation
    info("Étape 5 : Participation par bureau")
    for bureau_id in ["BUREAU-N1", "BUREAU-N2", "BUREAU-S1", "BUREAU-S2"]:
        t = vs.get_participation(bureau_id)
        print(f"  {bureau_id}: {t.get('voted',0)}/{t.get('total',0)} "
              f"({t.get('participation_pct',0)}%)")

    # 6. Dépouillement — Bureau N1
    info("Étape 6 : Dépouillement (double-signature)")
    bureaux_scores = {
        "BUREAU-N1": {"Alice Dupont": 2, "Bob Martin": 1, "Claire Leroy": 1},
        "BUREAU-N2": {"Alice Dupont": 2, "Bob Martin": 1, "Claire Leroy": 0},
        "BUREAU-S1": {"Alice Dupont": 1, "Bob Martin": 2, "Claire Leroy": 0},
        "BUREAU-S2": {"Alice Dupont": 2, "Bob Martin": 1, "Claire Leroy": 1},
    }
    bureau_centres = {
        "BUREAU-N1": "CENTRE-NORD",
        "BUREAU-N2": "CENTRE-NORD",
        "BUREAU-S1": "CENTRE-SUD",
        "BUREAU-S2": "CENTRE-SUD",
    }

    for bureau_id, scores in bureaux_scores.items():
        centre_id = bureau_centres[bureau_id]
        print(f"\n  ► Bureau {bureau_id}")

        r = vs.start_counting(bureau_id, centre_id, scores)
        info(r["message"])

        r = vs.bureau_chief_sign(bureau_id)
        ok(r["message"]) if r["success"] else err(r["message"])

        r = vs.centre_chief_sign(bureau_id, centre_id)
        ok(r["message"]) if r["success"] else err(r["message"])

    # 7. Résultats globaux
    head("RÉSULTATS FINAUX")
    results = vs.get_results()
    for candidat, total in results["global"].items():
        bar = "█" * (total * 2)
        print(f"  {candidat:<20} {bar} {total} voix")

    # 8. Rapport d'intégrité
    head("RAPPORT D'INTÉGRITÉ")
    report = vs.get_integrity_report()
    ok(f"BC-Voters: {report['bc_voters']['blocks']} blocs, "
       f"valide={report['bc_voters']['valid']}")
    ok(f"BC-Results: {report['bc_results']['blocks']} blocs, "
       f"valide={report['bc_results']['valid']}")
    for bureau_id, sigs in report["bc_results"]["signatures_ok"].items():
        sig_ok = all(sigs.values())
        msg = f"Signatures {bureau_id}: bureau={sigs.get('bureau')} centre={sigs.get('centre')}"
        ok(msg) if sig_ok else err(msg)

    # 9. Réseau P2P
    head("ÉTAT DU RÉSEAU P2P")
    for node in report["network"]:
        print(f"  Nœud {node['node_id']}: "
              f"pairs={node['peers']}, "
              f"bc_voters={node['bc_voters_length']} blocs, "
              f"bc_results={node['bc_results_length']} blocs")

    print(f"\n{C.GREEN}{C.BOLD}Démonstration terminée avec succès !{C.RESET}")


def cmd_status(args):
    """Affiche l'état actuel du système."""
    head("ÉTAT DU SYSTÈME")
    vs = VotingSystem()
    report = vs.get_integrity_report()
    print(json.dumps(report, indent=2, ensure_ascii=False))


def cmd_results(args):
    """Affiche les résultats actuels."""
    head("RÉSULTATS ACTUELS")
    vs = VotingSystem()
    results = vs.get_results()
    if not results["global"]:
        info("Aucun résultat validé pour l'instant.")
    else:
        for candidat, total in results["global"].items():
            bar = "█" * (total * 2)
            print(f"  {candidat:<20} {bar} {total} voix")


def cmd_tamper_test(args):
    """Test de résistance à la falsification d'un bloc."""
    head("TEST DE FALSIFICATION")
    vs = VotingSystem()
    bc = vs.bc_voters
    if len(bc.chain) < 2:
        err("Pas assez de blocs pour tester. Lancez 'd'abord la démo.")
        return

    # Falsification
    info("Tentative de modification d'un bloc (fraude)...")
    target = bc.chain[1]
    original_data = target.data.copy()
    target.data["FALSIFIE"] = True

    valid = bc.is_valid()
    if not valid:
        ok("Falsification DÉTECTÉE — la chaîne est invalide comme prévu.")
    else:
        err("Falsification non détectée (inattendu).")

    # Restauration
    target.data = original_data
    valid_after = bc.is_valid()
    ok(f"Restauration effectuée — chaîne valide à nouveau : {valid_after}")


# ──────────────────────────────────────────────────────────
# MAIN
# ──────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Système de Vote Électronique Décentralisé"
    )
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("demo",    help="Lance une démonstration complète")
    subparsers.add_parser("status",  help="Affiche l'état du système")
    subparsers.add_parser("results", help="Affiche les résultats")
    subparsers.add_parser("tamper",  help="Test de résistance à la falsification")

    args = parser.parse_args()

    commands = {
        "demo":    cmd_demo,
        "status":  cmd_status,
        "results": cmd_results,
        "tamper":  cmd_tamper_test,
    }

    if args.command in commands:
        commands[args.command](args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
