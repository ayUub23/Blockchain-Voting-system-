# Système de Vote Électronique Décentralisé par Multi-Blockchain

**Mini-Projet — Master 1 Architectures Distribuées**

---

## Architecture du Projet

```
vote_system/
├── blockchain_core.py   # Structure des blocs, Proof of Work, chaîne générique
├── bc_voters.py         # BC-Voters : registre des électeurs (hachés)
├── bc_results.py        # BC-Results : résultats avec double-signature
├── crypto_manager.py    # Clés RSA, signatures, vérification
├── p2p_network.py       # Simulation réseau P2P, broadcast, résolution conflits
├── voting_system.py     # Orchestrateur principal
├── api.py               # API REST Flask
├── cli.py               # Interface CLI
└── requirements.txt
```

---

## Deux Blockchains Distinctes

### BC-Voters (Registre des Votants)
Chaque bloc représente un **Centre de Vote** contenant :
- `centre_id` — identifiant du centre
- `bureaux` — dictionnaire des bureaux rattachés
- `voters` — électeurs **hachés** (SHA-256 + sel) → confidentialité garantie
- `a_vote` — état booléen de participation

Les blocs de type `VOTE_CAST` tracent anonymement chaque acte de vote.

### BC-Results (Registre des Résultats)
Chaque bloc représente un **Bureau de Vote** avec :
- `bureau_id`, `centre_id`, `timestamp`
- `scores` — résultats détaillés par candidat
- `signatures.bureau` — signature RSA du Chef de Bureau (clé publique incluse)
- `signatures.centre` — signature RSA du Chef de Centre (clé publique incluse)

**Un bloc ne peut être ajouté qu'après co-signature valide des deux chefs.**

---

## Mécanisme de Consensus

**Proof of Work allégé** (difficulté = 2 zéros) :
```python
while not hash.startswith("00"):
    nonce += 1
```

Modifier un bloc invalide son hash → toute la chaîne suivante est corrompue.

---

## Sécurité Cryptographique

| Mécanisme | Détail |
|-----------|--------|
| Hash électeurs | SHA-256 avec sel fixe — irréversible |
| Signatures | RSA 2048 bits, schéma PSS + SHA-256 |
| Intégrité chaîne | Hash de chaque bloc inclut le hash du précédent |
| Double signature | Bureau + Centre requis avant tout ajout dans BC-Results |

---

## Installation

```bash
pip install -r requirements.txt
```

---

## Utilisation CLI

```bash
# Démonstration complète (inscription → vote → validation → résultats)
python cli.py demo

# Afficher l'état des blockchains
python cli.py status

# Afficher les résultats
python cli.py results

# Test de résistance à la falsification
python cli.py tamper
```

---

## Utilisation API REST

```bash
python api.py
```

### Endpoints

| Méthode | URL | Description |
|---------|-----|-------------|
| POST | `/api/candidats` | Enregistrer les candidats |
| GET | `/api/candidats` | Lister les candidats |
| POST | `/api/centre` | Configurer un centre de vote |
| POST | `/api/voter` | Émettre un vote |
| GET | `/api/participation/<bureau_id>` | Taux de participation |
| POST | `/api/depouillement/initier` | Initier le dépouillement |
| POST | `/api/depouillement/signer/bureau` | Signature Chef de Bureau |
| POST | `/api/depouillement/signer/centre` | Signature Chef de Centre |
| GET | `/api/resultats` | Résultats globaux |
| GET | `/api/integrite` | Rapport d'intégrité |
| GET | `/api/chaines/voters` | Blocs de BC-Voters |
| GET | `/api/chaines/resultats` | Blocs de BC-Results |

### Exemple complet via API

```bash
# 1. Candidats
curl -X POST http://localhost:5000/api/candidats \
  -H "Content-Type: application/json" \
  -d '{"candidats": ["Alice", "Bob", "Claire"]}'

# 2. Centre de vote
curl -X POST http://localhost:5000/api/centre \
  -H "Content-Type: application/json" \
  -d '{"centre_id": "CENTRE-A", "bureaux": {"BUREAU-1": ["voter1","voter2","voter3"]}}'

# 3. Voter
curl -X POST http://localhost:5000/api/voter \
  -H "Content-Type: application/json" \
  -d '{"voter_id": "voter1", "candidat": "Alice"}'

# 4. Initier le dépouillement
curl -X POST http://localhost:5000/api/depouillement/initier \
  -H "Content-Type: application/json" \
  -d '{"bureau_id": "BUREAU-1", "centre_id": "CENTRE-A", "scores": {"Alice": 2, "Bob": 1, "Claire": 0}}'

# 5. Signature Chef de Bureau
curl -X POST http://localhost:5000/api/depouillement/signer/bureau \
  -H "Content-Type: application/json" \
  -d '{"bureau_id": "BUREAU-1"}'

# 6. Signature Chef de Centre (valide et publie le bloc)
curl -X POST http://localhost:5000/api/depouillement/signer/centre \
  -H "Content-Type: application/json" \
  -d '{"bureau_id": "BUREAU-1", "centre_id": "CENTRE-A"}'

# 7. Résultats
curl http://localhost:5000/api/resultats
```

---

## Scénario de Vote — Cycle Complet

```
Inscription (BC-Voters)
    │
    ▼
Vérification électeur (existe ? a_vote=False ?)
    │
    ▼
Vote émis → bloc VOTE_CAST dans BC-Voters (horodaté, anonyme)
    │
    ▼
Dépouillement → scores saisis par le Chef de Bureau
    │
    ▼
Signature Chef de Bureau (RSA) ──► PendingResult
    │
    ▼
Signature Chef de Centre (RSA) ──► Vérification des 2 signatures
    │
    ▼
Bloc ajouté à BC-Results + diffusé en P2P ──► Résultat final
```

---

## Réseau P2P

Les nœuds sont simulés en mémoire (topologie mesh complète).

**Résolution de conflits** : règle de la chaîne la plus longue.
Si un nœud reçoit un bloc dont le `previous_hash` ne correspond pas,
il demande la chaîne complète au pair émetteur et remplace la sienne
si elle est plus longue et valide.

---

## Garanties de Sécurité

- **Anti-double-vote** : l'état `a_vote` est vérifié avant tout vote.
- **Confidentialité** : les voter IDs ne sont jamais stockés en clair.
- **Intégrité** : modifier un bloc casse le hash → chaîne invalide.
- **Authenticité** : les résultats ne peuvent pas être publiés sans les 2 signatures RSA valides.
- **Décentralisation** : aucun nœud unique ne peut modifier la chaîne sans que les autres le détectent.
