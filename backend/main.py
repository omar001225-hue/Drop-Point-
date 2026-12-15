
# "os" is a built-in Python library.
# We use it for folder paths and to stop the program when the host ends the session.
import os

# "glob" is a built-in Python library.
# We use it to find old uploaded files so we can delete them at start-up.
import glob

# "logging" is a built-in Python library.
# We use it to make Flask's server quiet, so our own messages are easy to read.
import logging

# "threading" is a built-in Python library.
# We use it for a small timer, so the server stops AFTER it sent its last answer.
import threading

# Flask is the web library of this project. It is simple: you write a normal
# Python function and attach it to a web address.
#   Flask               -> creates the web app
#   request             -> details about the browser's request (like its IP)
#   jsonify             -> sends a dictionary back as JSON
#   send_from_directory -> sends one of our website files (html, css, js)
from flask import Flask, request, jsonify, send_from_directory

# "flask_sock" adds WebSocket support to Flask.
# A WebSocket is a connection that stays open, so the server can send
# messages to the browser whenever it wants.
from flask_sock import Sock

# These imports connect the server to the other parts of the project.
from Session_Managemt_Testing.session_management.session import Session
from File_Transmission.file_sharing.files import setup_file_sharing
from Connection_Management.networking.connection import ConnectionManager, LOOPBACK_ADDRESSES
from Connection_Management.networking.discovery import DiscoveryServer, get_local_ip



# The main project folder (one step up from this "backend" folder).
PROJECT_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Where the website files (html, css, js) are.
UI_FOLDER = os.path.join(PROJECT_FOLDER, "UI", "web_interface")

# Where the whiteboard files are.
WHITEBOARD_FOLDER = os.path.join(PROJECT_FOLDER, "WhiteBorad_UI", "whiteboard")

# Where uploaded files are stored while they are being shared.
UPLOAD_FOLDER = os.path.join(PROJECT_FOLDER, "uploads")


# start_droppoint.py can change the port and host name when it starts the server.

settings = {
    "port": 8000,
    "host_name": "DropPoint",
}



# Make the Flask app. static_folder=None because we serve our own files below.
app = Flask(__name__, static_folder=None)

# Send a WebSocket ping regularly. This helps keep the connection open when a
# large file is travelling over the same Wi-Fi network.
app.config["SOCK_SERVER_OPTIONS"] = {"ping_interval": 25}

# Add WebSocket support to the app.
sock = Sock(app)

# The shared list of connected devices.
session = Session()

# The object that manages each browser's WebSocket connection.
connection_manager = ConnectionManager(session)

# Add the routes and message handlers for file and text sharing.
setup_file_sharing(app, session, connection_manager, UPLOAD_FOLDER)



@sock.route("/ws")
def websocket_address(websocket):
    # The connection handler manages this browser until it leaves.
    connection_manager.handle_websocket(websocket)



@app.route("/api/info")
def get_info():
    ip_address = get_local_ip()
    port = settings["port"]

    return jsonify({
        "name": settings["host_name"],
        "url": "http://" + ip_address + ":" + str(port),
        "ip": ip_address,
        "port": port,
        "is_host": request.remote_addr in LOOPBACK_ADDRESSES,
        "participants": len(session.participants),
    })



@app.route("/api/shutdown", methods=["POST"])
def shutdown_server():
    # Only the host laptop is allowed to do this.
    if request.remote_addr not in LOOPBACK_ADDRESSES:
        return jsonify({"ok": False, "error": "Only the host laptop can end the session."})

    # Tell everyone that the session is over.
    session.send_to_everyone({"type": "session_closed", "message": "The host ended the session."})

    # Stop the whole program after half a second (so this answer is sent first).
    threading.Timer(0.5, os._exit, [0]).start()

    return jsonify({"ok": True})



# The main page: http://<host>:<port>/
@app.route("/")
def home_page():
    return send_from_directory(UI_FOLDER, "index.html")


# Files of the web interface (style.css, app.js).
@app.route("/ui/<path:filename>")
def ui_files(filename):
    return send_from_directory(UI_FOLDER, filename)


# Files of the whiteboard (whiteboard.js, whiteboard.css).
@app.route("/whiteboard/<path:filename>")
def whiteboard_files(filename):
    return send_from_directory(WHITEBOARD_FOLDER, filename)



def start_server(port, host_name):
    settings["port"] = port
    settings["host_name"] = host_name

    # Delete files that were left in the uploads folder from the last time.
    # Our files look like "<random>_<name>". The .gitkeep file is not touched.
    for old_file in glob.glob(os.path.join(UPLOAD_FOLDER, "*_*")):
        os.remove(old_file)

    # Start the UDP discovery server in the background.
    discovery_server = None
    try:
        discovery_server = DiscoveryServer(port, host_name)
        discovery_server.start()
    except OSError as error:
        # For example, the port is already used. The website still works without it.
        print("[discovery] turned off: " + str(error))

    # Hide Flask's normal log messages (we print our own in start_droppoint.py).
    logging.getLogger("werkzeug").setLevel(logging.ERROR)

    # Start the web server.
    #   host="0.0.0.0" -> accept connections from other devices, not only this laptop
    #   threaded=True  -> let many people be connected at the same time
    app.run(host="0.0.0.0", port=port, threaded=True, use_reloader=False)

    if discovery_server is not None:
        discovery_server.stop()



# This file creates the Flask app and connects the session list, WebSocket
# connection handler, file-sharing routes and website files.
# start_droppoint.py calls start_server() to start the website and local-network finder.
# The browser uses /api/info to get the host address and /api/shutdown when
# the host chooses to end the session.
