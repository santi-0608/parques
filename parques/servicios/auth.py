"""Registro e inicio de sesión. Las claves se guardan con hash, nunca en texto plano."""
from __future__ import annotations

from werkzeug.security import check_password_hash, generate_password_hash

from ..protocolo import Codigo, ErrorProtocolo


class AuthService:
    def __init__(self, repositorio):
        self.repo = repositorio

    def registrar(self, nombre: str, clave: str) -> None:
        nombre = nombre.strip()
        if not 3 <= len(nombre) <= 20:
            raise ErrorProtocolo(Codigo.MENSAJE_MALFORMADO, "El nombre debe tener entre 3 y 20 caracteres")
        if len(clave) < 4:
            raise ErrorProtocolo(Codigo.MENSAJE_MALFORMADO, "La clave debe tener al menos 4 caracteres")
        if not self.repo.crear_usuario(nombre, generate_password_hash(clave)):
            raise ErrorProtocolo(Codigo.USUARIO_EXISTE, "Ese nombre ya está registrado")

    def login(self, nombre: str, clave: str) -> None:
        hash_clave = self.repo.obtener_hash(nombre.strip())
        if hash_clave is None or not check_password_hash(hash_clave, clave):
            raise ErrorProtocolo(Codigo.CREDENCIALES_INVALIDAS, "Usuario o clave incorrectos")
