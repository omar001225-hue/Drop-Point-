
# "json" is built into Python. Messages are JSON text, so we use it
# to create and read them in our tests.
import json

# "os" is built into Python. We use it to tell the libraries below
# NOT to use a proxy when they talk to our own computer (localhost),
# and to delete the files the tests leave behind.
import os

# "glob" is built into Python. It finds files by a name pattern.
import glob

# "threading" is built into Python. We run the test server in a
# background thread so the tests can run at the same time.
import threading

# "pytest" is the testing library. It finds the functions that start with
# "test_", runs them, and tells us which ones passed or failed.
import pytest

# "requests" is a very easy library for making normal HTTP calls
# (we use it for the upload and download tests).
import requests

# "websocket" comes from the "websocket-client" library.
# It lets our tests act like a browser that opens a WebSocket connection.
import websocket

# "make_server" comes with Flask (werkzeug). It lets us start the web
# server inside the test, on any free port.
from werkzeug.serving import make_server

# Our own project files.
from backend.main import app, session, UPLOAD_FOLDER
from Connection_Management.networking.discovery import DiscoveryServer, discover


# Never use a proxy for localhost, even if the computer has one set up.
os.environ["NO_PROXY"] = "127.0.0.1,localhost"



# This function gives every test a running server.
# "yield" means: set things up, give them to the test, then clean up after.
@pytest.fixture()
def server():
    # Start the real DropPoint app on a free port (port 0 = pick any).
    web_server = make_server("127.0.0.1", 0, app, threaded=True)
    port = web_server.server_port

    server_thread = threading.Thread(target=web_server.serve_forever, daemon=True)
    server_thread.start()

    # Start with an empty guest list.
    session.participants.clear()

    # Everything the tests need is kept in one dictionary.
    info = {
        "http": "http://127.0.0.1:" + str(port),
        "ws": "ws://127.0.0.1:" + str(port) + "/ws",
        "open_sockets": [],     # we close all of these at the end
    }

    # A requests "session" that ignores proxy settings.
    http_session = requests.Session()
    http_session.trust_env = False
    info["web"] = http_session

    yield info

    # Clean up after the test finishes.
    for open_socket in info["open_sockets"]:
        try:
            open_socket.close()
        except Exception:
            pass

    web_server.shutdown()

    # Delete the files that the test uploaded (our files look like "<random>_<name>").
    for leftover_file in glob.glob(os.path.join(UPLOAD_FOLDER, "*_*")):
        os.remove(leftover_file)



# Opens a WebSocket, joins with a name, and returns the socket
# plus the "joined" reply from the server.
def join(server, name):
    ws = websocket.create_connection(server["ws"], timeout=5)
    server["open_sockets"].append(ws)

    ws.send(json.dumps({"type": "join", "name": name}))
    reply = json.loads(ws.recv())
    return ws, reply


# Sends a message (a dictionary) through a WebSocket.
def send(ws, message):
    ws.send(json.dumps(message))


# Reads messages until we find one of the type we want.
# We try at most 10 times, so a broken test can not wait forever.
def read_until(ws, wanted_type):
    for i in range(10):
        message = json.loads(ws.recv())
        if message["type"] == wanted_type:
            return message
    raise AssertionError("never got a message of type " + wanted_type)



# Test 1: two people join and both of them appear in the list.
def test_join_and_roster(server):
    laptop, laptop_reply = join(server, "Laptop A")
    assert laptop_reply["type"] == "joined"
    assert laptop_reply["name"] == "Laptop A"

    phone, phone_reply = join(server, "Phone A")
    roster = read_until(phone, "roster")

    names = []
    for person in roster["participants"]:
        names.append(person["name"])

    assert sorted(names) == ["Laptop A", "Phone A"]


# Test 2: a repeated name and an empty name must be rejected.
def test_duplicate_and_empty_names_rejected(server):
    join(server, "Sam")

    # "sam" is the same name as "Sam" (capital letters do not matter).
    second, second_reply = join(server, "sam")
    assert second_reply["type"] == "error"

    # A name with only spaces is empty.
    third, third_reply = join(server, "   ")
    assert third_reply["type"] == "error"


# Test 3: text, a link and code can be sent to another person.
def test_text_link_code_sharing(server):
    alice, alice_reply = join(server, "A1")
    bob, bob_reply = join(server, "B1")

    things_to_send = [
        ("text", "hello"),
        ("link", "https://example.com"),
        ("code", "print(1)"),
    ]

    for kind, text in things_to_send:
        send(alice, {"type": "share_text", "to": [bob_reply["id"]], "kind": kind, "text": text})

        received = read_until(bob, "text_received")
        assert received["kind"] == kind
        assert received["text"] == text
        assert received["from_name"] == "A1"

        # The sender gets a confirmation that 1 person received it.
        assert read_until(alice, "share_ack")["count"] == 1


# Test 4: a file is only downloadable after the receiver accepts it.
def test_file_accept_flow(server):
    sender, sender_reply = join(server, "Sender")
    receiver, receiver_reply = join(server, "Receiver")
    file_content = b"abc123" * 100

    # The sender uploads a file.
    answer = server["web"].post(
        server["http"] + "/api/upload",
        data={"sender_id": sender_reply["id"], "to": receiver_reply["id"]},
        files={"file": ("note.mp3", file_content)},
    )
    assert answer.status_code == 200

    # The receiver gets a request with the name, size and sender.
    request_message = read_until(receiver, "file_request")
    assert request_message["filename"] == "note.mp3"
    assert request_message["size"] == 600
    assert request_message["from_name"] == "Sender"

    transfer_id = request_message["transfer_id"]

    # Before accepting, the download must NOT work.
    early = server["web"].get(server["http"] + "/api/download/" + transfer_id + "?pid=" + receiver_reply["id"])
    assert early.status_code == 404

    # The receiver accepts.
    send(receiver, {"type": "file_response", "transfer_id": transfer_id, "accept": True})
    ready = read_until(receiver, "file_ready")

    # Now the download works and the content is the same.
    download = server["web"].get(server["http"] + ready["url"])
    assert download.status_code == 200
    assert download.content == file_content

    # The sender is told that the file was accepted.
    assert read_until(sender, "file_result")["accepted"] is True

    # Somebody else (the sender) must NOT be able to use the receiver's link.
    wrong_person = server["web"].get(server["http"] + "/api/download/" + transfer_id + "?pid=" + sender_reply["id"])
    assert wrong_person.status_code == 404


# Test 5: if the receiver rejects, there is no download.
def test_file_reject_flow(server):
    sender, sender_reply = join(server, "S2")
    receiver, receiver_reply = join(server, "R2")

    server["web"].post(
        server["http"] + "/api/upload",
        data={"sender_id": sender_reply["id"], "to": receiver_reply["id"]},
        files={"file": ("x.pdf", b"pdf")},
    )

    request_message = read_until(receiver, "file_request")
    transfer_id = request_message["transfer_id"]

    send(receiver, {"type": "file_response", "transfer_id": transfer_id, "accept": False})

    assert read_until(sender, "file_result")["accepted"] is False

    download = server["web"].get(server["http"] + "/api/download/" + transfer_id + "?pid=" + receiver_reply["id"])
    assert download.status_code == 404


# Test 6: a whiteboard picture (a PNG file) can be sent to many people.
def test_whiteboard_png_to_multiple_recipients(server):
    artist, artist_reply = join(server, "Artist")
    viewer_b, viewer_b_reply = join(server, "ViewerB")
    viewer_c, viewer_c_reply = join(server, "ViewerC")

    receivers = viewer_b_reply["id"] + "," + viewer_c_reply["id"]

    answer = server["web"].post(
        server["http"] + "/api/upload",
        data={"sender_id": artist_reply["id"], "to": receivers},
        files={"file": ("whiteboard.png", b"\x89PNG fake", "image/png")},
    )
    assert len(answer.json()["transfers"]) == 2

    assert read_until(viewer_b, "file_request")["filename"] == "whiteboard.png"
    assert read_until(viewer_c, "file_request")["filename"] == "whiteboard.png"


# Test 7: sending to a person who does not exist must fail.
def test_upload_requires_valid_recipient(server):
    lonely, lonely_reply = join(server, "Lonely")

    answer = server["web"].post(
        server["http"] + "/api/upload",
        data={"sender_id": lonely_reply["id"], "to": "nobody"},
        files={"file": ("a.txt", b"x")},
    )
    assert answer.status_code == 400


# Test 8: when someone leaves, everybody gets a shorter list.
def test_leaving_updates_roster(server):
    stayer, stayer_reply = join(server, "Stay")

    # The stayer sees a list with only 1 person (themselves).
    assert len(read_until(stayer, "roster")["participants"]) == 1

    leaver, leaver_reply = join(server, "Go")

    # Now the list has 2 people.
    assert len(read_until(stayer, "roster")["participants"]) == 2

    # "Go" closes the connection and leaves.
    leaver.close()

    # The list goes back to 1 person.
    assert len(read_until(stayer, "roster")["participants"]) == 1


# Test 9: the UDP discovery server answers a broadcast-style question.

def test_audio_file_upload_keeps_websocket_connections_open(server):
    sender, sender_reply = join(server, "AudioSender")
    receiver, receiver_reply = join(server, "AudioReceiver")
    audio_content = b"ID3" + (b"\x00" * (1024 * 1024))

    answer = server["web"].post(
        server["http"] + "/api/upload",
        data={"sender_id": sender_reply["id"], "to": receiver_reply["id"]},
        files={"file": ("voice-note.mp3", audio_content, "audio/mpeg")},
    )

    assert answer.status_code == 200
    request_message = read_until(receiver, "file_request")
    assert request_message["filename"] == "voice-note.mp3"
    assert request_message["size"] == len(audio_content)

    # Both devices should still be able to exchange WebSocket messages after the upload.
    send(sender, {"type": "ping"})
    send(receiver, {"type": "ping"})
    assert read_until(sender, "pong")["type"] == "pong"
    assert read_until(receiver, "pong")["type"] == "pong"

    send(receiver, {
        "type": "file_response",
        "transfer_id": request_message["transfer_id"],
        "accept": True,
    })
    ready = read_until(receiver, "file_ready")
    download = server["web"].get(server["http"] + ready["url"])

    assert download.status_code == 200
    assert download.content == audio_content
    assert read_until(sender, "file_result")["accepted"] is True


def test_upload_handles_recipient_leaving_during_upload(server, monkeypatch):
    sender, sender_reply = join(server, "StillConnected")
    receiver, receiver_reply = join(server, "LeavingDevice")

    original_get_participant = session.get_participant
    receiver_lookups = 0

    def pretend_receiver_left(user_id):
        nonlocal receiver_lookups

        if user_id == receiver_reply["id"]:
            receiver_lookups += 1
            if receiver_lookups >= 2:
                return None

        return original_get_participant(user_id)

    monkeypatch.setattr(session, "get_participant", pretend_receiver_left)

    answer = server["web"].post(
        server["http"] + "/api/upload",
        data={"sender_id": sender_reply["id"], "to": receiver_reply["id"]},
        files={"file": ("voice-note.m4a", b"audio-data", "audio/mp4")},
    )

    assert answer.status_code == 409
    assert "disconnected" in answer.json()["detail"].lower()

    # The sender's live connection should still work after the failed transfer.
    send(sender, {"type": "ping"})
    assert read_until(sender, "pong")["type"] == "pong"

def test_udp_discovery_roundtrip():
    # port=0 means: choose any free port, so the test never clashes with a real host.
    discovery_server = DiscoveryServer(8000, "TestHost", port=0)
    discovery_server.start()

    try:
        # We send to 127.0.0.1 here (instead of the whole network) to keep the test safe.
        hosts = discover(timeout=1.0, target="127.0.0.1", port=discovery_server.port)

        assert len(hosts) > 0
        assert hosts[0]["name"] == "TestHost"
        assert hosts[0]["port"] == 8000
    finally:
        discovery_server.stop()



# This file checks that the main parts of DropPoint work together.
# It starts a test server and pretends to be different browsers.
# The tests join sessions, send messages, upload files, accept or reject files,
# check audio uploads, and make sure the device list changes when someone leaves.
# Run the tests with: python -m pytest
