"""
Cryptographie — Gestion des clés RSA et signatures numériques
Mini-Projet: Système de Vote Électronique Décentralisé
"""

import base64
import json
import os
from typing import Tuple, Optional

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.backends import default_backend
from cryptography.exceptions import InvalidSignature


# ──────────────────────────────────────────────────────────
# GÉNÉRATION DE CLÉS
# ──────────────────────────────────────────────────────────

def generate_key_pair() -> Tuple[bytes, bytes]:
    """Génère une paire de clés RSA 2048 bits.
    Retourne (clé_privée_PEM, clé_publique_PEM).
    """
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
        backend=default_backend()
    )
    priv_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption()
    )
    pub_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return priv_pem, pub_pem


# ──────────────────────────────────────────────────────────
# SIGNATURE
# ──────────────────────────────────────────────────────────

def sign_data(data: dict, private_key_pem: bytes) -> str:
    """Signe un dictionnaire JSON et retourne la signature en base64."""
    message = json.dumps(data, sort_keys=True).encode()
    private_key = serialization.load_pem_private_key(
        private_key_pem, password=None, backend=default_backend()
    )
    signature = private_key.sign(
        message,
        padding.PSS(
            mgf=padding.MGF1(hashes.SHA256()),
            salt_length=padding.PSS.MAX_LENGTH
        ),
        hashes.SHA256()
    )
    return base64.b64encode(signature).decode()


def verify_signature(data: dict, signature_b64: str, public_key_pem: bytes) -> bool:
    """Vérifie la signature d'un dictionnaire. Retourne True si valide."""
    try:
        message = json.dumps(data, sort_keys=True).encode()
        signature = base64.b64decode(signature_b64)
        public_key = serialization.load_pem_public_key(
            public_key_pem, backend=default_backend()
        )
        public_key.verify(
            signature,
            message,
            padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()),
                salt_length=padding.PSS.MAX_LENGTH
            ),
            hashes.SHA256()
        )
        return True
    except (InvalidSignature, Exception):
        return False


# ──────────────────────────────────────────────────────────
# GESTIONNAIRE DE CLÉS (persistance fichiers)
# ──────────────────────────────────────────────────────────

class KeyManager:
    """Stocke et charge les clés RSA sur disque."""

    def __init__(self, keys_dir: str = "data/keys"):
        self.keys_dir = keys_dir
        os.makedirs(keys_dir, exist_ok=True)

    def _priv_path(self, name: str) -> str:
        return os.path.join(self.keys_dir, f"{name}.priv.pem")

    def _pub_path(self, name: str) -> str:
        return os.path.join(self.keys_dir, f"{name}.pub.pem")

    def create_keypair(self, name: str) -> bytes:
        """Crée une paire de clés et la sauvegarde. Retourne la clé publique PEM."""
        priv, pub = generate_key_pair()
        with open(self._priv_path(name), "wb") as f:
            f.write(priv)
        with open(self._pub_path(name), "wb") as f:
            f.write(pub)
        return pub

    def load_private_key(self, name: str) -> Optional[bytes]:
        path = self._priv_path(name)
        if not os.path.exists(path):
            return None
        with open(path, "rb") as f:
            return f.read()

    def load_public_key(self, name: str) -> Optional[bytes]:
        path = self._pub_path(name)
        if not os.path.exists(path):
            return None
        with open(path, "rb") as f:
            return f.read()

    def exists(self, name: str) -> bool:
        return os.path.exists(self._priv_path(name))

    def get_or_create(self, name: str) -> Tuple[bytes, bytes]:
        """Retourne (privé, public), crée si absent."""
        if not self.exists(name):
            self.create_keypair(name)
        return self.load_private_key(name), self.load_public_key(name)
