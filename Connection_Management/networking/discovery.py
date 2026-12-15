
# "socket" is a built-in Python library.
# It lets us send and receive data over the network (IP addresses, ports, UDP).
# This is the main networking tool of this file.
import socket

# "json" is a built-in Python library.
# We use it to turn the host's information (name, ip, port) into text
# so it can be sent in a UDP message, and to read it back on the other side.
import json

# "threading" is a built-in Python library.
# The discovery server must keep listening in the background while the
# website server is also running, so we run it in its own thread.
import threading

# "time" is a built-in Python library.
# We use it to know when our waiting time is over.
import time



# The UDP port that DropPoint uses to listen for "who is there?" questions.
DISCOVERY_PORT = 50000

# A secret word. A device sends this word, and the host only answers
# if it sees exactly this word. That way the host ignores random traffic.
SECRET_WORD = b"DROPPOINT_DISCOVER"



# Returns the IP address of this computer on the Wi-Fi, like "192.168.1.5".
def get_local_ip():
    # Make a UDP socket (SOCK_DGRAM means UDP).
    my_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    try:
        # With UDP, connect() does not send anything. It only makes the
        # computer choose which network card it would use to reach that address.
        my_socket.connect(("10.255.255.255", 1))

        # Now we ask the socket which IP address our computer is using.
        ip_address = my_socket.getsockname()[0]
        return ip_address
    except OSError:
        # If something went wrong, use the "this computer only" address.
        return "127.0.0.1"
    finally:
        # Always close the socket when we are done.
        my_socket.close()



# This class is a Thread, so it can run in the background.
class DiscoveryServer(threading.Thread):

    # This runs when we create the server.
    # port=50000 is normal. The tests use port=0, which means "pick any free port".
    def __init__(self, website_port, host_name="DropPoint", port=DISCOVERY_PORT):
        # Set up the Thread part. daemon=True means: stop this thread
        # automatically when the main program stops.
        threading.Thread.__init__(self, daemon=True)

        self.website_port = website_port    # the port of the DropPoint website
        self.host_name = host_name          # the name shown to other devices

        # Make a UDP socket.
        self.udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

        # Allow other programs to use the same port too.
        self.udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        # Allow this socket to send and receive broadcast messages.
        self.udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

        # Start listening on the port. "" means "on every network card".
        self.udp_socket.bind(("", port))

        # Do not wait forever when listening, only half a second each time.
        # This lets the loop check regularly if we were asked to stop.
        self.udp_socket.settimeout(0.5)

        # Remember the real port (important when we asked for port 0).
        self.port = self.udp_socket.getsockname()[1]

        # A switch that we turn on when we want to stop the server.
        self.should_stop = False

    # Builds the answer that we send back to a device that asks "who is there?".
    def make_reply(self):
        ip_address = get_local_ip()

        reply_info = {
            "app": "DropPoint",
            "name": self.host_name,
            "ip": ip_address,
            "port": self.website_port,
            "url": "http://" + ip_address + ":" + str(self.website_port),
        }

        # Convert the dictionary to text, then to bytes (sockets send bytes).
        return json.dumps(reply_info).encode()

    # This runs automatically when the thread starts.
    def run(self):
        while not self.should_stop:
            try:
                # Wait for a message. We get the data and who sent it.
                data, sender_address = self.udp_socket.recvfrom(1024)
            except socket.timeout:
                # Nothing arrived in half a second, so just try again.
                continue
            except OSError:
                # The socket was closed, so leave the loop.
                break

            # Only answer if the message is our secret word.
            if data.strip() == SECRET_WORD:
                self.udp_socket.sendto(self.make_reply(), sender_address)

        # We left the loop, so close the socket.
        self.udp_socket.close()

    # Asks the server to stop.
    def stop(self):
        self.should_stop = True



# Shouts "is anyone running DropPoint?" to the whole network and
# collects all the answers. Returns a list of hosts that replied.
def discover(timeout=2.0, target="255.255.255.255", port=DISCOVERY_PORT):
    # Make a UDP socket that is allowed to broadcast.
    my_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    my_socket.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

    # Wait only 0.3 seconds for each answer.
    my_socket.settimeout(0.3)

    hosts_found = []        # the full information of every host we found
    urls_seen = []          # used so we do not add the same host twice

    try:
        # Send the secret word to everyone on the network.
        my_socket.sendto(SECRET_WORD, (target, port))

        # Keep listening until the total waiting time is over.
        stop_time = time.time() + timeout

        while time.time() < stop_time:
            try:
                data, sender_address = my_socket.recvfrom(2048)
            except socket.timeout:
                continue

            # Turn the reply text back into a dictionary.
            try:
                host_info = json.loads(data)
            except ValueError:
                # The reply was not valid JSON, so ignore it.
                continue

            # Only accept proper DropPoint replies that we have not seen yet.
            if isinstance(host_info, dict) and host_info.get("app") == "DropPoint":
                host_url = host_info.get("url")
                if host_url is not None and host_url not in urls_seen:
                    urls_seen.append(host_url)
                    hosts_found.append(host_info)
    finally:
        my_socket.close()

    return hosts_found


# Command:  python -m networking module.networking.discovery

if __name__ == "__main__":
    print("Looking for DropPoint hosts on the local network...")

    hosts = discover()

    if len(hosts) == 0:
        print("No host found. Check that you are on the same Wi-Fi and the host is running.")

    for host in hosts:
        print("  " + host["name"] + ": open " + host["url"] + " in your browser")



# This file helps devices find the DropPoint host on the same Wi-Fi network.
# The host listens on UDP port 50000. A finder sends a broadcast message,
# and the host replies with its name, IP address and website port.
# The main server starts the discovery listener, and the start script prints
# the address that other devices should open.
