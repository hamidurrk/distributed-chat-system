import socket
import threading

HOST = "0.0.0.0"
PORT = 12345

clients      = {}   # socket: nickname
channels     = {}   # channel_name: [client_sockets]
nick_to_client = {} # nickname: socket

# lock to protect shared state from concurrent thread access
lock = threading.Lock()

def broadcast_channel(channel, message, exclude=None):
    """Send message to every member of channel except exclude."""
    with lock:
        members = list(channels.get(channel, []))
    for sock in members:
        if sock is not exclude:
            try:
                sock.sendall((message + "\n").encode())
            except Exception:
                pass

def send_private_message(sender_nick, target_nick, message):
    """Forward a private message from *sender_nick* to *target_nick*."""
    with lock:
        target_sock = nick_to_client.get(target_nick)

    if target_sock is None:
        # notify sender that target doesn't exist
        with lock:
            sender_sock = nick_to_client.get(sender_nick)
        if sender_sock:
            try:
                sender_sock.sendall(
                    f"[server] User '{target_nick}' not found.\n".encode()
                )
            except Exception:
                pass
        return

    try:
        target_sock.sendall(
            f"[private] {sender_nick}: {message}\n".encode()
        )
    except Exception:
        pass

def get_channel_for(client_socket):
    """Return the channel the client is currently in, or None."""
    with lock:
        for ch, members in channels.items():
            if client_socket in members:
                return ch
    return None

def remove_client(client_socket):
    """Clean up after a client disconnects."""
    with lock:
        nickname = clients.pop(client_socket, None)
        if nickname:
            nick_to_client.pop(nickname, None)
        # remove from every channel
        for ch in list(channels.keys()):
            if client_socket in channels[ch]:
                channels[ch].remove(client_socket)
                # drop empty channels
                if not channels[ch]:
                    del channels[ch]

    if nickname:
        print(f"{nickname} disconnected")
        # notify other users in the same channel
        channel = get_channel_for(client_socket)
        if channel:
            broadcast_channel(
                channel,
                f"[server] {nickname} has left the channel.",
                exclude=client_socket,
            )
    try:
        client_socket.close()
    except Exception:
        pass

def handle_client(client_socket, address):
    """Receive and process messages from a single client."""
    print(f"Client connected: {address}")

    # sending a welcome msg
    try:
        client_socket.sendall(
            b"[server] Welcome! Set your nickname with: /nick <nickname>\n"
        )
    except Exception:
        remove_client(client_socket)
        return

    while True:
        try:
            data = client_socket.recv(1024)
            if not data:
                # connection closed
                break

            message = data.decode().strip()
            if not message:
                continue

            # -------------------------------------- Command: /nick <nickname> --------------------------------------
            if message.startswith("/nick "):
                new_nick = message[6:].strip()
                if not new_nick:
                    client_socket.sendall(b"[server] Usage: /nick <nickname>\n")
                    continue

                with lock:
                    if new_nick in nick_to_client:
                        client_socket.sendall(
                            f"[server] Nickname '{new_nick}' is already taken.\n"
                                .encode()
                        )
                        continue
                    # remove old nickname mapping if any
                    old_nick = clients.get(client_socket)
                    if old_nick:
                        nick_to_client.pop(old_nick, None)
                    clients[client_socket] = new_nick
                    nick_to_client[new_nick] = client_socket

                print(f"Nickname set: {new_nick}")
                client_socket.sendall(
                    f"[server] Nickname set to '{new_nick}'.\n".encode()
                )

            # -------------------------------------- Command: /join <channel> --------------------------------------
            elif message.startswith("/join "):
                channel = message[6:].strip()
                if not channel:
                    client_socket.sendall(b"[server] Usage: /join <channel>\n")
                    continue

                nickname = clients.get(client_socket)
                if not nickname:
                    client_socket.sendall(
                        b"[server] Set a nickname first with /nick <nickname>\n"
                    )
                    continue

                with lock:
                    # leave any previous channel
                    for ch in list(channels.keys()):
                        if client_socket in channels[ch]:
                            channels[ch].remove(client_socket)
                            if not channels[ch]:
                                del channels[ch]
                            break
                    # join new channel
                    if channel not in channels:
                        channels[channel] = []
                    channels[channel].append(client_socket)

                print(f"{nickname} joined channel {channel}")
                client_socket.sendall(
                    f"[server] Joined channel: {channel}\n".encode()
                )
                broadcast_channel(
                    channel,
                    f"[server] {nickname} has joined the channel.",
                    exclude=client_socket,
                )

            # -------------------------------------- Command: /msg <nickname> <message> --------------------------------------
            elif message.startswith("/msg "):
                parts = message[5:].split(" ", 1)
                if len(parts) < 2:
                    client_socket.sendall(
                        b"[server] Usage: /msg <nickname> <message>\n"
                    )
                    continue

                target_nick, private_msg = parts
                sender_nick = clients.get(client_socket)
                if not sender_nick:
                    client_socket.sendall(
                        b"[server] Set a nickname first with /nick <nickname>\n"
                    )
                    continue

                print(
                    f"Private message from {sender_nick} to {target_nick}"
                )
                send_private_message(sender_nick, target_nick, private_msg)

            # -------------------------------------- Command: /quit --------------------------------------
            elif message == "/quit":
                client_socket.sendall(b"[server] Goodbye!\n")
                break

            # ----------------------- Regular chat message -> broadcast to current channel ---------------
            else:
                nickname = clients.get(client_socket)
                if not nickname:
                    client_socket.sendall(
                        b"[server] Set a nickname first with /nick <nickname>\n"
                    )
                    continue

                channel = get_channel_for(client_socket)
                if not channel:
                    client_socket.sendall(
                        b"[server] Join a channel first with /join <channel>\n"
                    )
                    continue

                formatted = f"[{channel}] {nickname}: {message}"
                print(f"Message sent from {nickname} to channel {channel}")
                broadcast_channel(channel, formatted, exclude=client_socket)

        except Exception as e:
            print(f"Error handling client {address}: {e}")
            break

    remove_client(client_socket)

def start_server():
    """Create the listening socket and spawn a thread for each client."""
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((HOST, PORT))
    server_socket.listen()

    print(f"Server listening on {HOST}:{PORT}")

    try:
        while True:
            client_socket, address = server_socket.accept()

            with lock:
                clients[client_socket] = None

            thread = threading.Thread(
                target=handle_client,
                args=(client_socket, address),
                daemon=True,
            )
            thread.start()
    except KeyboardInterrupt:
        print("\nServer shutting down.")
    finally:
        server_socket.close()

if __name__ == "__main__":
    start_server()
