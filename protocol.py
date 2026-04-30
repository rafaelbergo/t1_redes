import zlib
import hashlib

# Separador usado para separar o cabeçalho e o payload no pacote
SEPARATOR = b"||"

# Metodo para construir o cabeçalho, fazendo um merge das partes com um separador e transformando em bytes
def build_header(*parts: str) -> bytes:
    return "|".join(parts).encode()

# Metodo para construir o pacote, fazendo um merge do cabeçalho e do payload usando || como separador
def build_packet(header_parts, payload: bytes = b"") -> bytes:
    header = build_header(*header_parts)
    if payload:
        return header + SEPARATOR + payload
    return header

# Metodo para fazer o parse do pacote, separando o cabeçalho e o payload usando o separador e decodificando o cabeçalho para obter as partes
def parse_packet(data: bytes):
    if SEPARATOR in data:
        head, payload = data.split(SEPARATOR, 1)
    else:
        head, payload = data, b""

    parts = head.decode().split("|")
    return parts, payload

# Metodo para calcular o checksum do payload usando CRC32
def get_crc(payload: bytes) -> int:
    return zlib.crc32(payload)

# Metodo para calcular o hash do arquivo usando SHA256
def get_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

## Metodos para construir os pacotes de META, DATA, END, ERROR e NACK
# META: nome do arquivo, tamanho, tamanho do chunk, total de segmentos e hash SHA256
def build_meta(name, size, chunk_size, total, sha256_hash):
    return build_packet(["META", name, str(size), str(chunk_size), str(total), sha256_hash])

# DATA: numero do segmento, CRC do payload e o payload em si
def build_data(seq, payload):
    crc = get_crc(payload)
    return build_packet(["DATA", str(seq), str(crc)], payload)

# END: nome do arquivo e total de segmentos
def build_end(name, total):
    return build_packet(["END", name, str(total)])

# ERROR: mensagens de erros
def build_error(msg):
    return build_packet(["ERROR", msg])

# NACK: nome do arquivo e lista de segmentos faltando
def build_nack(name, missing_list):
    seqs = ",".join(str(x) for x in missing_list)
    return build_packet(["NACK", name, seqs])