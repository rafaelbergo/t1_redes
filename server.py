import socket
import os
import argparse

from protocol import parse_packet, build_meta, build_data, build_end, build_error, get_sha256

# Tamanho de cada segmento para dividir o arquivo (1KB cada)
CHUNK_SIZE = 1024

# Metodo para separar os dados em chunks de tamanho especificado
def split_chunks(data: bytes, size: int):
    return [data[i:i + size] for i in range(0, len(data), size)]

# Metodo para ler o arquivo, separar em pedaços e retornar os dados originais, a lista de pedaços e o numero total de pedaços
def prepare_file(filepath: str):
    with open(filepath, "rb") as f:
        data = f.read()

    chunks = split_chunks(data, CHUNK_SIZE)
    total = len(chunks)
    sha256_hash = get_sha256(data)

    return data, chunks, total, sha256_hash

def main():
    # Define os parametros base, se nao informado usa o default
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=5001)
    parser.add_argument("--folder", default="server_files")
    args = parser.parse_args()

    # Cria a pasta de arquivos do servidor caso nao exista
    os.makedirs(args.folder, exist_ok=True)

    # Cria o socket UDP
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((args.host, args.port))

    # Armazena as sessões ativas para o case de reenviar segmentos (NACK)
    sessions = {}
    sock.settimeout(1) # Define o timeout para permitir fechar o servidor com Ctrl+C

    print(f"[SERVER] Rodando em {args.host}:{args.port}")

    # Loop para receber os pacotes do cliente, processar GET e NACK, e enviar META, DATA, END ou ERROR
    try:
        while True:
            try:
                data, addr = sock.recvfrom(65535) # Define um buffer grande para armazenar os pacotes
            
            except socket.timeout:
                continue

            parts, payload = parse_packet(data)

            # GET: Processa o request de download do arquivo, verifica se o arquivo existe, prepara os dados e envia META, DATA e END
            if parts[0] == "GET":
                filename = parts[1]
                filepath = os.path.join(args.folder, filename)

                # Verifica se o arquivo existe, se nao existir envia um pacote de erro
                if not os.path.isfile(filepath):
                    sock.sendto(build_error(f"Arquivo {filename} nao encontrado"), addr)
                    continue

                print(f"[SERVER] GET {filename} de {addr}")
                
                # Prepara os dados do arquivo, separa em chunks e calcula o hash SHA256
                file_bytes, chunks, total, sha256_hash = prepare_file(filepath)

                # Armazena a sessão ativa para o cliente e arquivo, para o caso de reenviar segmentos (NACK)
                sessions[(addr[0], addr[1], filename)] = {
                    "chunks": chunks,
                    "total": total,
                    "sha256_hash": sha256_hash
                }

                sock.sendto(build_meta(filename, len(file_bytes), CHUNK_SIZE, total, sha256_hash), addr)

                # Para cada pedaço do arquivo, envia um pacote de DATA
                for seq, chunk in enumerate(chunks):
                    sock.sendto(build_data(seq, chunk), addr)

                sock.sendto(build_end(filename, total), addr)

                print(f"[SERVER] Enviado {total} segmentos")
                print(f"[SERVER] SHA256 original: {sha256_hash}")

            # NACK: Processa o request de reenvio de segmentos
            elif parts[0] == "NACK":
                filename = parts[1]
                seqs = parts[2]

                key = (addr[0], addr[1], filename)

                if key not in sessions:
                    continue

                session = sessions[key]
                chunks = session["chunks"]

                if seqs:
                    missing = [int(x) for x in seqs.split(",") if x.strip().isdigit()]

                    for seq in missing:
                        if 0 <= seq < len(chunks):
                            sock.sendto(build_data(seq, chunks[seq]), addr)

                    print(f"[SERVER] NACK: reenviando {len(missing)} segmentos")
                    
                    sock.sendto(build_end(filename, session["total"]), addr)

    except KeyboardInterrupt:
        print("\n[SERVER] Encerrando servidor")

    finally:
        sock.close()

if __name__ == "__main__":
    main()