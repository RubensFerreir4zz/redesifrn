import socket
import threading
import time
import json
import csv
import logging
import os
import security
from datetime import datetime

# Configuração de logging e auditoria
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("audit.log", encoding='utf-8')
    ]
)

BROADCAST_PORT = 50000
OFFLINE_TIMEOUT = 30

class ClientInfo:
    def __init__(self, ip, tcp_port, mac, sistemaop="---"):
        self.ip = ip
        self.tcp_port = tcp_port
        self.mac = mac
        self.sistemaop = sistemaop
        self.last_seen = time.time()
        self.metrics = None
        self.is_online = True

    def update_keepalive(self):
        self.last_seen = time.time()
        self.is_online = True

    def check_offline(self):
        if time.time() - self.last_seen > OFFLINE_TIMEOUT:
            if self.is_online:
                logging.info(f"Cliente {self.mac} ({self.ip}) ficou OFFLINE.")
            self.is_online = False
        return not self.is_online

    def __repr__(self):
        status = "ONLINE" if self.is_online else "OFFLINE"
        # Usa o sistemaop do heartbeat como primeira opção
        os_name = self.sistemaop if self.sistemaop != "---" else "Desconhecido"
        # Se houver métricas detalhadas, elas podem sobrescrever
        if self.metrics and "os" in self.metrics:
            os_name = self.metrics["os"]
            
        return f"[{status}] {self.ip}:{self.tcp_port} | MAC: {self.mac} | OS: {os_name}"

class DiscoveryServer:
    def __init__(self):
        self.clients = {}  # chave: mac
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("", BROADCAST_PORT))
        self.running = True
        
        # Gerenciar chaves RSA do servidor
        self.private_key_path = "server_private.pem"
        self.public_key_path = "server_public.pem"
        self._setup_rsa_keys()

    def _setup_rsa_keys(self):
        # 1. Garantir que a chave privada existe
        if not os.path.exists(self.private_key_path):
            print("[Servidor] Gerando novas chaves RSA...")
            priv, pub = security.generate_rsa_keys()
            with open(self.private_key_path, "wb") as f: f.write(priv)
            with open(self.public_key_path, "wb") as f: f.write(pub)
        else:
            # 2. Se a privada existe mas a pública não, regenerar a pública
            if not os.path.exists(self.public_key_path):
                print("[Servidor] Chave pública ausente. Gerando a partir da privada...")
                with open(self.private_key_path, "rb") as f:
                    priv_data = f.read()
                    pub_data = security.get_public_pem(priv_data)
                with open(self.public_key_path, "wb") as f:
                    f.write(pub_data)
        
        with open(self.private_key_path, "rb") as f:
            self.private_key = security.load_private_key(f.read())
        print(f"[Servidor] Chaves RSA carregadas (Privada: {self.private_key_path})")

    def keylogger(self, mac):
        client = self.clients[mac]
        if not client.is_online:
            print("Cliente offline.")
            return
        
        while True:
            print(f"\n--- CONTROLE KEYLOGGER: {client.ip} ---")
            print("1 - Iniciar Captura")
            print("2 - Parar Captura")
            print("3 - Obter Logs Atuais")
            print("4 - Visualizar em Tempo Real (Live Mode)")
            print("Q - Voltar")
            
            op = input("Escolha > ").lower()
            if op == 'q': break
            
            if op == '4':
                print(f"\n[SISTEMA] Ativando Live Mode para {client.ip}...")
                # Garante que o keylogger está iniciado primeiro
                try:
                    start_cmd = {"command": "KEYLOGGER", "action": "start", "token": security.AUTH_TOKEN}
                    s_start = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    s_start.settimeout(2)
                    s_start.connect((client.ip, client.tcp_port))
                    s_start.send(json.dumps(start_cmd).encode())
                    s_start.close()
                    
                    print(f"[LIVE MODE] Monitorando... (Ctrl+C para sair)\n" + "-"*30)
                    while True:
                        cmd = {"command": "KEYLOGGER", "action": "get_log", "token": security.AUTH_TOKEN}
                        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                        sock.settimeout(2)
                        sock.connect((client.ip, client.tcp_port))
                        sock.send(json.dumps(cmd).encode())
                        resp_raw = sock.recv(8192)
                        if resp_raw:
                            try:
                                resp_bytes = security.decrypt_hybrid(resp_raw, self.private_key)
                                if resp_bytes:
                                    print(resp_bytes.decode('utf-8'), end="", flush=True)
                            except:
                                pass
                        sock.close()
                        time.sleep(0.4)
                except KeyboardInterrupt:
                    print("\n" + "-"*30 + "\n[LIVE MODE] Encerrado pelo usuário.")
                except Exception as e:
                    print(f"\n[LIVE MODE] Erro crítico: {e}")
                continue

            action = ""
            if op == '1': action = "start"
            elif op == '2': action = "stop"
            elif op == '3': action = "get_log"
            else:
                print("Opção inválida.")
                continue

            cmd = {"command": "KEYLOGGER", "action": action, "token": security.AUTH_TOKEN}
            
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(3)
                sock.connect((client.ip, client.tcp_port))
                sock.send(json.dumps(cmd).encode()) 
                
                resp_raw = sock.recv(8192)
                if resp_raw:
                    resp_bytes = security.decrypt_hybrid(resp_raw, self.private_key)
                    if resp_bytes:
                        if action == "get_log":
                            print(f"\n[LOGS DO CLIENTE]:\n{resp_bytes.decode()}")
                        else:
                            print(f"Resposta do cliente: {resp_bytes.decode()}")
                    else:
                        print("Erro ao decifrar resposta do cliente.")
                
                sock.close()
            except Exception as e:
                print(f"Erro na comunicação: {e}")

    def remote_control(self, mac):
        client = self.clients[mac]
        if not client.is_online:
            print("Cliente offline.")
            return

        print(f"\n--- MODO CONTROLE REMOTO: {client.ip} ---")
        print("W: Sobe | S: Desce | A: Esquerda | D: Direita")
        print("C: Clique | T: Digitar Texto | Q: Sair")
        
        step = 20 # Pixels por movimento
        
        while True:
            op = input("Comando > ").lower()
            if op == 'q': break
            
            cmd = {"command": "REMOTE_CONTROL", "token": security.AUTH_TOKEN}
            
            if op in ['w', 's', 'a', 'd']:
                move_x, move_y = 0, 0
                if op == 'w': move_y = -step
                elif op == 's': move_y = step
                elif op == 'a': move_x = -step
                elif op == 'd': move_x = step
                cmd.update({"action": "move_mouse_relative", "dx": move_x, "dy": move_y})
            elif op == 'c':
                cmd.update({"action": "click_mouse"})
            elif op == 't':
                text = input("Texto: ")
                cmd.update({"action": "type_text", "text": text})
            else:
                print("Tecla inválida.")
                continue

            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(2)
                sock.connect((client.ip, client.tcp_port))
                # Enviando comando como JSON plano
                sock.send(json.dumps(cmd).encode()) 
                
                # Receber resposta cifrada
                try:
                    resp_raw = sock.recv(4096)
                    if resp_raw:
                        resp_bytes = security.decrypt_hybrid(resp_raw, self.private_key)
                        if resp_bytes:
                            print(f"Resposta do cliente: {resp_bytes.decode()}")
                        else:
                            print("Erro ao decifrar resposta de controle remoto.")
                except:
                    pass
                
                sock.close()
            except Exception as e:
                print(f"Erro: {e}")

    def find_client_by_ip(self, ip):
        for client in self.clients.values():
            if client.ip == ip:
                return client
        return None

    def log_action(self, action, user="Admin"):
        logging.info(f"[AUDITORIA] Responsável: {user} | Ação: {action}")

    # ----------------------------------------------------------------
    # ESCUTA BROADCASTS (HEARTBEATS)
    # ----------------------------------------------------------------
    def listen_heartbeats(self):
        print(f"[Servidor] Ouvindo heartbeats na porta {BROADCAST_PORT}...")
        while self.running:
            try:
                data, addr = self.sock.recvfrom(8192)
                decrypted_bytes = security.decrypt_hybrid(data, self.private_key)
                if decrypted_bytes is None:
                    # Se não conseguiu decifrar, possivelmente o cliente está usando uma chave antiga
                    # ou o pacote está corrompido. Ignoramos silenciosamente.
                    continue
                
                decrypted_msg = decrypted_bytes.decode()
                msg_data = json.loads(decrypted_msg)

                if msg_data.get("type") == "HEARTBEAT" and msg_data.get("token") == security.AUTH_TOKEN:
                    mac = msg_data["mac"]
                    tcp_port = msg_data["port"]
                    ip = addr[0]
                    sistemaop = msg_data.get("os", "Desconhecido")

                    if mac not in self.clients:
                        self.clients[mac] = ClientInfo(ip, tcp_port, mac, sistemaop)
                        logging.info(f"Novo cliente descoberto: {mac} em {ip}:{tcp_port}")
                        threading.Thread(target=self.fetch_client_metrics, args=(mac,), daemon=True).start()
                    else:
                        self.clients[mac].update_keepalive()    
                        self.clients[mac].ip = ip
                        self.clients[mac].tcp_port = tcp_port
                        self.clients[mac].sistemaop = sistemaop
            except Exception as e:
                pass # Ignora pacotes mal formatados ou erros de criptografia

    # ----------------------------------------------------------------
    # COLETA DE DADOS VIA TCP
    # ----------------------------------------------------------------
    def fetch_client_metrics(self, mac):
        client = self.clients.get(mac)
        if not client or not client.is_online:
            return False

        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            sock.connect((client.ip, client.tcp_port))

            cmd = {"command": "GET_INFO", "token": security.AUTH_TOKEN}
            sock.send(json.dumps(cmd).encode()) 

            response_raw = sock.recv(8192)
            if response_raw:
                response_bytes = security.decrypt_hybrid(response_raw, self.private_key)
                if response_bytes is None:
                    print(f"[Erro] Falha ao decifrar métricas de {mac}. Verifique as chaves.")
                    return False
                    
                response_decrypted = response_bytes.decode()
                client.metrics = json.loads(response_decrypted)
                self.log_action(f"Métricas coletadas para {mac}")
                return True
        except Exception as e:
            print(f"Erro ao coletar métricas de {mac}: {e}")
        finally:
            sock.close()
        return False

    # ----------------------------------------------------------------
    # CONSOLIDAÇÃO E RELATÓRIOS
    # ----------------------------------------------------------------
    def get_stats(self):
        online_count = sum(1 for c in self.clients.values() if c.is_online)
        offline_count = len(self.clients) - online_count
        
        # Média simples de memória livre e disco
        valid_metrics = [c.metrics for c in self.clients.values() if c.metrics]
        avg_ram = 0
        avg_disk = 0
        if valid_metrics:
            avg_ram = sum(m["ram_free_gb"] for m in valid_metrics) / len(valid_metrics)
            avg_disk = sum(m["disk_free_gb"] for m in valid_metrics) / len(valid_metrics)

        return {
            "online": online_count,
            "offline": offline_count,
            "avg_ram_free": round(avg_ram, 2),
            "avg_disk_free": round(avg_disk, 2)
        }

    def export_data(self, format="json"):
        data = []
        for mac, c in self.clients.items():
            client_data = {
                "mac": mac,
                "ip": c.ip,
                "status": "online" if c.is_online else "offline",
                "os": c.metrics.get("os") if c.metrics else "N/A",
                "cpu_cores": c.metrics.get("cpu_cores") if c.metrics else "N/A",
                "ram_free_gb": c.metrics.get("ram_free_gb") if c.metrics else "N/A",
                "disk_free_gb": c.metrics.get("disk_free_gb") if c.metrics else "N/A"
            }
            data.append(client_data)

        filename = f"relatorio_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{format}"
        if format == "json":
            with open(filename, 'w') as f:
                json.dump(data, f, indent=4)
        elif format == "csv":
            if not data: return
            keys = data[0].keys()
            with open(filename, 'w', newline='') as f:
                dict_writer = csv.DictWriter(f, fieldnames=keys)
                dict_writer.writeheader()
                dict_writer.writerows(data)
        
        print(f"Relatório exportado: {filename}")
        self.log_action(f"Relatório exportado em {format}")

    # ----------------------------------------------------------------
    # MENU E DASHBOARD
    # ----------------------------------------------------------------
    def dashboard(self):
        while self.running:
            # Check offline clients
            for c in self.clients.values():
                c.check_offline()

            print("\n" + "="*50)
            print("   DASHBOARD DE MONITORAMENTO DE REDE")
            print("="*50)
            stats = self.get_stats()
            print(f"Clientes: {stats['online']} Online | {stats['offline']} Offline")
            for mac, info in self.clients.items():
                print(f' • {info}')
            print(f"Média RAM Livre: {stats['avg_ram_free']} GB | Média Disco Livre: {stats['avg_disk_free']} GB")
            print("-" * 50)
            print("1 - Listar Clientes")
            print("2 - Detalhar/Atualizar Cliente (IP)")
            print("3 - Controle Remoto")
            print("4 - Keylogger")
            print("5 - Atualizar Todos")
            print("6 - Exportar JSON")
            print("7 - Exportar CSV")
            print("0 - Sair")
            
            op = input("> ")
            match op:
                case "1":
                    print("\n--- LISTA DE CLIENTES ---")
                    for mac, info in self.clients.items():
                        print(info)
                case "2":
                    ip = input("Digite o IP do cliente: ")
                    client = self.find_client_by_ip(ip)
                    if client:
                        if self.fetch_client_metrics(client.mac):
                            print(f"\n--- DETALHES DE {ip} ---")
                            print(json.dumps(client.metrics, indent=4))
                        else:
                            print("Não foi possível obter dados (Cliente offline ou erro).")
                    else:
                        print("Cliente não encontrado.")
                case "3":
                    ip = input("Qual o IP do cliente? ")
                    client = self.find_client_by_ip(ip)
                    if client:
                        self.remote_control(client.mac)
                    else:
                        print("Cliente não encontrado.")
                case "4":
                    ip = input("Qual o IP do cliente? ")
                    client = self.find_client_by_ip(ip)
                    if client:
                        self.keylogger(client.mac)
                    else:
                        print("Cliente não encontrado.")
                case "5":
                    print("Atualizando todos os clientes online...")
                    for ip, c in self.clients.items():
                        if c.is_online:
                            self.fetch_client_metrics(c.mac)
                case "6":
                    self.export_data("json")
                case "7":
                    self.export_data("csv")
                case "0":
                    self.running = False
                case _:
                    print("Opção inválida.")

    def start(self):
        self.log_action("Servidor Iniciado")
        threading.Thread(target=self.listen_heartbeats, daemon=True).start()
        self.dashboard()

if __name__ == "__main__":
    DiscoveryServer().start()
