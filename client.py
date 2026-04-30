import os
import socket
import argparse

from protocol import parse_packet, build_nack, get_crc, get_sha256

def main():
    # Define os parametros base, se nao informado usa o default
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5001)
    parser.add_argument("--file", required=True)
    parser.add_argument("--out", default="downloads")
    parser.add_argument("--drop", default="")
    args = parser.parse_args()

    # Cria a pasta de downloads caso nao exista
    os.makedirs(args.out, exist_ok=True)

    # Cria o socket UDP e define um timeout de 5 segundos
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(5)

    # Define o endereco do servidor
    server_addr = (args.server, args.port)

    # Configura a lista de segmentos a serem descartados para simular perda
    drop_list = set()
    if args.drop.strip():
        for s in args.drop.split(","):
            if s.strip().isdigit():
                drop_list.add(int(s.strip()))

    # Set de itens descartados para buscar novamente ao final
    dropped_segment = set()

    # GET: Envia a request de download do arquivo para o servidor
    sock.sendto(f"GET|{args.file}".encode(), server_addr)
    print(f"[CLIENT] GET {args.file}")

    # Dict para armazenar os segmentos rececidos (armazena o numero do segmento e o payload)
    buffer = {}

    # Variaveis para controlar o download e ao final verificar se houve perda de segmentos ou erros
    received = set()
    total_segments = None
    filename = None
    expected_sha256 = None

    # Loop para receber os pacotes do servidor, processar META, DATA, END e ERROR, e enviar NACK se necessario
    while True:
        try:
            data, _ = sock.recvfrom(65535) # Define um buffer grande para receber os pacotes
        except socket.timeout: # Erro de timeout
            print("[CLIENT] Timeout: servidor não respondeu ou transferência foi interrompida.")
            break

        except ConnectionResetError: # Erro de conexão
            print("[CLIENT] Erro: servidor indisponível, porta incorreta ou conexão UDP rejeitada.")
            return

        except OSError as e: # I/O Erros
            print(f"[CLIENT] Erro de I/O: {e}")
            return

        # Processa o pacote recebido, separando o cabeçalho e o payload
        parts, payload = parse_packet(data)
        mtype = parts[0]
        
        # Identifica o tipo do pacote e faz o processamento
        # ERROR: Imprime a mensagem de erro e encerra o cliente
        if mtype == "ERROR":
            print("[CLIENT] Erro:", "|".join(parts[1:]))
            return

        # META: Armazena as informacoes do arquivo, total de segmentos e hash para verificar ao final
        if mtype == "META":
            filename = parts[1]
            size = int(parts[2])
            chunk = int(parts[3])
            total_segments = int(parts[4])
            expected_sha256 = parts[5]

            print(f"[CLIENT] META: {filename} ({size} bytes, {total_segments} segmentos)")
            print(f"[CLIENT] SHA-256 esperado: {expected_sha256}")

            continue
        
        # DATA: Verifica o CRC do payload, simula perdas, e armazena o segmento no buffer
        if mtype == "DATA":
            seq = int(parts[1])
            crc = int(parts[2])

            # Simula a perda de segmentos de acordo com a lista passada
            if seq in drop_list and seq not in dropped_segment:
                dropped_segment.add(seq)
                print(f"[CLIENT] DESCARTADO seq={seq}")
                continue
                
            # Verifica o hash de cada segmento, se nao conferir descarta o segmento
            if get_crc(payload) != crc:
                print(f"[CLIENT] CRC hash inválido seq={seq}")
                continue
            
            # Armazena o segmento no buffer
            if seq not in received:
                buffer[seq] = payload
                received.add(seq)

                if len(received) % 50 == 0:
                    print(f"[CLIENT] Recebidos: {len(received)}/{total_segments}")

            continue
        
        # END: Verifica se todos os segmentos foram recebidos, se nao envia um NACK com os segmentos faltando
        if mtype == "END":
            print("[CLIENT] END recebido")

            missing = [i for i in range(total_segments) if i not in received]

            # Se nao houver segmentos faltando, sai do loop para montar o arquivo
            if not missing:
                print("[CLIENT] Arquivo completo!")
                break

            print(f"[CLIENT] Faltando {len(missing)} segmentos")

            # Envia um NACK com os segmentos faltando, limitando a 512 segmentos por NACK para evitar pacotes muito grandes
            nack = build_nack(args.file, missing[:512])
            sock.sendto(nack, server_addr)

            print("[CLIENT] NACK enviado")

            continue

    # Montagem do arquivo
    if total_segments is None:
        print("[CLIENT] Erro: META não recebido")
        return

    if len(received) < total_segments:
        print(f"[CLIENT] Erro: Arquivo incompleto ({len(received)}/{total_segments} segmentos recebidos)")
        return

    print("[CLIENT] Montando arquivo...")

    # Ordena os segmentos pelo numero do segmento
    ordered = bytearray()
    for i in range(total_segments):
        ordered += buffer[i]

    reconstructed_bytes = bytes(ordered)
    received_sha256 = get_sha256(reconstructed_bytes)

    print(f"[CLIENT] SHA-256 recebido : {received_sha256}")
    print(f"[CLIENT] SHA-256 esperado : {expected_sha256}")

    if received_sha256 != expected_sha256:
        print("[CLIENT] Erro: Verificação de hash SHA256 falhou. Arquivo corrompido.")
        return

    outpath = os.path.join(args.out, filename)

    # Salva o arquivo na pasta informada, mantem o mesmo nome de arquivo
    with open(outpath, "wb") as f:
        f.write(reconstructed_bytes)

    print("[CLIENT] Verificação de hash SHA256 OK")
    print(f"[CLIENT] Arquivo salvo em: {outpath}")

if __name__ == "__main__":
    main()