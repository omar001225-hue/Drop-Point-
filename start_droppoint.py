
# "sys" is a built-in Python library.
# We use it to read what the person typed after the file name
# (the optional port number and host name).
import sys

# These are our own files (not outside libraries).
from backend.main import start_server           # turns the web server on
from Connection_Management.networking.discovery import get_local_ip    # finds our Wi-Fi address



# This line means: only run the code below if this file was started directly.
if __name__ == "__main__":

    # Default settings.
    port = 8000
    host_name = "DropPoint"

    # sys.argv is a list of what was typed.
    # sys.argv[0] is the file name, sys.argv[1] is the first extra word, and so on.
    if len(sys.argv) > 1:
        port = int(sys.argv[1])

    if len(sys.argv) > 2:
        host_name = sys.argv[2]

    # Find the address that other devices should open.
    ip_address = get_local_ip()

    # Show the addresses to the host.
    print("")
    print("  DropPoint is running.")
    print("  This laptop : http://localhost:" + str(port))
    print("  Other devices (same Wi-Fi): http://" + ip_address + ":" + str(port))
    print("  Finder for other devices: python -m Connection_Management.networking.discovery")
    print("  (Press Ctrl + C to stop)")
    print("")

    # Start everything. This line keeps running until the server stops.
    start_server(port, host_name)



# Run this file to start the DropPoint server on the host laptop.
# It reads an optional port and host name, prints the addresses to open,
# and then starts the web server and the Wi-Fi discovery service.
