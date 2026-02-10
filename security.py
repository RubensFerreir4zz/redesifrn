from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import padding, serialization, hashes
from cryptography.hazmat.primitives.asymmetric import rsa, padding as asymmetric_padding
from cryptography.hazmat.backends import default_backend
import os
import json
import base64

# Token de autenticação para o projeto
AUTH_TOKEN = "PROJETO_REDES_2025"

# --- UTILITÁRIOS RSA ---

def generate_rsa_keys():
    """Gera um par de chaves RSA e retorna como bytes PEM."""
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
        backend=default_backend()
    )
    
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )
    
    public_key = private_key.public_key()
    public_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    )
    
    return private_pem, public_pem

def get_public_pem(private_pem):
    """Extrai a chave pública PEM a partir de uma chave privada PEM."""
    private_key = load_private_key(private_pem)
    public_key = private_key.public_key()
    public_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return public_pem

def load_private_key(pem_data):
    return serialization.load_pem_private_key(pem_data, password=None, backend=default_backend())

def load_public_key(pem_data):
    return serialization.load_pem_public_key(pem_data, backend=default_backend())

# --- CRIPTOGRAFIA HÍBRIDA (MENSAGENS) ---

def encrypt_hybrid(message_bytes: bytes, public_key) -> bytes:
    """
    Implementa criptografia híbrida:
    1 Gera uma chave AES única (256 bits) e um IV.
    2 Cifra a chave AES com a chave pública RSA do servidor.
    3 Cifra os dados com a chave AES.
    4 Retorna um JSON (Base64) contendo a chave AES cifrada e os dados cifrados.
    """
    # 1 Preparar AES
    aes_key = os.urandom(32)
    iv = os.urandom(16)
    
    # Padding dos dados para AES
    padder = padding.PKCS7(128).padder()
    padded_data = padder.update(message_bytes) + padder.finalize()
    
    # Cifrar dados com AES
    cipher = Cipher(algorithms.AES(aes_key), modes.CBC(iv), backend=default_backend())
    encryptor = cipher.encryptor()
    ciphertext = encryptor.update(padded_data) + encryptor.finalize()
    
    # 2 Cifrar chave AES com RSA
    encrypted_aes_key = public_key.encrypt(
        aes_key,
        asymmetric_padding.OAEP(
            mgf=asymmetric_padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None
        )
    )
    
    # 3 Montar pacote final
    package = {
        "ek": base64.b64encode(encrypted_aes_key).decode('utf-8'),
        "iv": base64.b64encode(iv).decode('utf-8'),
        "ct": base64.b64encode(ciphertext).decode('utf-8')
    }
    
    return json.dumps(package).encode('utf-8')

def decrypt_hybrid(package_bytes: bytes, private_key) -> bytes:
    """
    Decifra o pacote híbrido:
    1. Extrai a chave AES cifrada, o IV e o ciphertext.
    2. Decifra a chave AES usando a chave privada RSA.
    3. Decifra os dados usando a chave AES recuperada.
    """
    try:
        if not package_bytes:
            return None
            
        package = json.loads(package_bytes.decode('utf-8'))
        encrypted_aes_key = base64.b64decode(package["ek"])
        iv = base64.b64decode(package["iv"])
        ciphertext = base64.b64decode(package["ct"])
        
        # 1 Decifrar chave AES com RSA
        aes_key = private_key.decrypt(
            encrypted_aes_key,
            asymmetric_padding.OAEP(
                mgf=asymmetric_padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )
        
        # 2 Decifrar dados com AES
        cipher = Cipher(algorithms.AES(aes_key), modes.CBC(iv), backend=default_backend())
        decryptor = cipher.decryptor()
        decrypted_padded = decryptor.update(ciphertext) + decryptor.finalize()
        
        # Remover padding
        unpadder = padding.PKCS7(128).unpadder()
        return unpadder.update(decrypted_padded) + unpadder.finalize()
    except Exception as e:
        # logging.error(f"Erro na decifragem híbrida: {e}") # Poderia usar logging
        return None

def encrypt(msg: bytes, key: bytes = None) -> bytes:
    raise NotImplementedError("Use encrypt_hybrid com uma chave pública RSA.")

def decrypt(msg: bytes, key: bytes = None) -> bytes:
    raise NotImplementedError("Use decrypt_hybrid com uma chave privada RSA.")
