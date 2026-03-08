import socket
import threading
import sys

DEFAULT_PORT = 12345

# flag for both threads to stop
running = True

def receive_messages(sock):
    global running
    while running:
        try:
            data = sock.recv(1024)
            if not data:
                print("\n[disconnected] Server closed the connection.")
                running = False
                break

            print(f"\r{data.decode().strip()}")
            print("> ", end="", flush=True)
        except Exception:
            if running:
                print("\n[disconnected] Lost connection to server.")
            running = False
            break

def send_messages(sock):
    global running
    while running:
        try:
            print("> ", end="", flush=True)
            user_input = input()

            if not running:
                break

            if user_input.strip() == "":
                continue

            sock.sendall(user_input.encode())

            # /quit - stop the client after the message is sent
            if user_input.strip() == "/quit":
                running = False
                break

        except Exception:
            if running:
                print("[error] Failed to send message.")
            running = False
            break

def main():
    global running

    server_ip = input("Enter server IP (default 127.0.0.1): ").strip()
    if not server_ip:
        server_ip = "127.0.0.1"

    port_input = input(f"Enter port (default {DEFAULT_PORT}): ").strip()
    port = int(port_input) if port_input.isdigit() else DEFAULT_PORT

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.connect((server_ip, port))
    except ConnectionRefusedError:
        print(f"[error] Could not connect to {server_ip}:{port}. Is the server running?")
        sys.exit(1)

    print(f"Connected to server at {server_ip}:{port}")
    print("Commands:  /nick <name>  /join <channel>  /msg <nick> <text>  /quit")

    nickname = input("Enter your nickname: ").strip()
    while not nickname:
        nickname = input("Nickname cannot be empty. Enter your nickname: ").strip()
    sock.sendall(f"/nick {nickname}".encode())

    # start the two worker threads
    recv_thread = threading.Thread(target=receive_messages, args=(sock,), daemon=True)
    send_thread = threading.Thread(target=send_messages,    args=(sock,), daemon=True)

    recv_thread.start()
    send_thread.start()

    # wait until the session is over
    send_thread.join()
    running = False  

    try:
        sock.close()
    except Exception:
        pass

    print("[info] Disconnected.")

if __name__ == "__main__":
    main()
