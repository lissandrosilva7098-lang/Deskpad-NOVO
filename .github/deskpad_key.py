#!/usr/bin/env python3
"""DeskPad: chave de assinatura que sai SEMPRE igual a partir de uma frase secreta (segredo DESKPAD_SIGN_SEED).

Uso: SEED=... python3 deskpad_key.py saida.p12
A chave RSA é derivada da frase (primos procurados com um gerador determinístico) e o certificado usa datas, número de
série e assinatura RSA PKCS#1 v1.5 fixos, então o certificado é idêntico em toda compilação: o Android aceita a versão
nova por cima da antiga. A frase nunca aparece no log.
"""
import datetime, hashlib, os, sys
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

seed = os.environ.get("SEED", "").encode()
if len(seed) < 16:
    sys.exit("frase secreta curta demais (use 16 caracteres ou mais)")

class Drbg:
    def __init__(self, s):
        self.s, self.n = s, 0
    def bytes(self, k):
        out = b""
        while len(out) < k:
            out += hashlib.sha512(b"deskpad-sign-v1|" + self.s + b"|" + self.n.to_bytes(8, "big")).digest()
            self.n += 1
        return out[:k]
    def below(self, n):
        k = (n.bit_length() + 7) // 8 + 8
        return int.from_bytes(self.bytes(k), "big") % n

SMALL = [p for p in range(3, 2000) if all(p % d for d in range(2, int(p ** 0.5) + 1))]

def prime(n, r):
    if any(n % p == 0 for p in SMALL):
        return n in SMALL
    d, s = n - 1, 0
    while d % 2 == 0:
        d, s = d // 2, s + 1
    for _ in range(48):
        a = 2 + r.below(n - 4)
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True

def gen_prime(bits, r, e):
    while True:
        c = int.from_bytes(r.bytes(bits // 8), "big") | (3 << (bits - 2)) | 1
        if (c - 1) % e != 0 and prime(c, r):
            return c

r = Drbg(seed)
e = 65537
p = gen_prime(1536, r, e)
q = gen_prime(1536, r, e)
while q == p:
    q = gen_prime(1536, r, e)
if p < q:
    p, q = q, p
n = p * q
d = pow(e, -1, (p - 1) * (q - 1))
key = rsa.RSAPrivateNumbers(p, q, d, rsa.rsa_crt_dmp1(d, p), rsa.rsa_crt_dmq1(d, q), rsa.rsa_crt_iqmp(p, q),
                            rsa.RSAPublicNumbers(e, n)).private_key()
name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "DeskPad"), x509.NameAttribute(NameOID.ORGANIZATION_NAME, "DeskPad")])
serial = int.from_bytes(hashlib.sha256(b"serial|" + seed).digest()[:8], "big") | 1
cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(serial)
        .not_valid_before(datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc))
        .not_valid_after(datetime.datetime(2076, 1, 1, tzinfo=datetime.timezone.utc))
        .sign(key, hashes.SHA256()))
enc = (serialization.PrivateFormat.PKCS12.encryption_builder().kdf_rounds(50000)
       .key_cert_algorithm(pkcs12.PBES.PBESv1SHA1And3KeyTripleDESCBC).hmac_hash(hashes.SHA1()).build(b"android"))
open(sys.argv[1], "wb").write(pkcs12.serialize_key_and_certificates(b"deskpad", key, cert, None, enc))
print("certificado SHA-256:", cert.fingerprint(hashes.SHA256()).hex())
