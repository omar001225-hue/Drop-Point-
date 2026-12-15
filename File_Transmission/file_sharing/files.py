
# "os" is a built-in Python library.
# We use it to clean the file name and to check the size of a saved file.
import os

# "uuid" is a built-in Python library.
# We use it to make random IDs, so two files with the same name
# never overwrite each other.
import uuid

# "request", "jsonify" and "send_file" come from Flask (the web library).
#   request   -> lets us read the data that the browser sent (form + file)
#   jsonify   -> turns a Python dictionary into a JSON answer for the browser
#   send_file -> sends a file from the host's disk to the browser to download
from flask import request, jsonify, send_file



# Biggest file we accept: 200 MB (200 x 1024 x 1024 bytes).
MAX_FILE_BYTES = 200 * 1024 * 1024

# Longest text message we accept: 100,000 letters.
MAX_TEXT_LENGTH = 100000

# The kinds of text that can be sent.
ALLOWED_KINDS = ["text", "link", "code"]



class Transfer:

    def __init__(self, transfer_id, sender_id, receiver_id, sender_name, filename, size, path):
        self.id = transfer_id               # a short random ID for this transfer
        self.sender_id = sender_id          # who sends the file
        self.receiver_id = receiver_id      # who receives the file
        self.sender_name = sender_name      # the sender's display name
        self.filename = filename            # the original file name
        self.size = size                    # the file size in bytes
        self.path = path                    # where the file is saved on the host
        self.status = "pending"             # pending, accepted or rejected



def setup_file_sharing(app, session, connection_manager, upload_folder):

    # Make sure the upload folder exists (do nothing if it already does).
    os.makedirs(upload_folder, exist_ok=True)

    # Tell Flask to refuse requests bigger than our limit.
    app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_BYTES + 1024 * 1024

    # A dictionary of all transfers. The key is the transfer ID.
    all_transfers = {}

    # Helper: delete a file from the disk if nobody needs it anymore
    def delete_file_if_not_needed(path):
        # One uploaded file can be sent to many people.
        # We must keep it if someone still has a pending or accepted transfer.
        for transfer in all_transfers.values():
            if transfer.path == path and transfer.status != "rejected":
                return

        if os.path.exists(path):
            os.remove(path)

    # Message for files that are too big
    @app.errorhandler(413)
    def file_too_big(error):
        return jsonify({"detail": "File is larger than the 200 MB limit."}), 413

    @app.route("/api/upload", methods=["POST"])
    def upload_file():
        # Read the information the browser sent with the file.
        sender_id = request.form.get("sender_id", "")
        receivers_text = request.form.get("to", "")
        uploaded_file = request.files.get("file")

        # Check that the sender is really in the session.
        sender = session.get_participant(sender_id)
        if sender is None:
            return jsonify({"detail": "You are not part of this session. Rejoin and try again."}), 404

        if uploaded_file is None:
            return jsonify({"detail": "Choose a file first."}), 400

        # The "to" field looks like "id1,id2,id3". Split it into a list.
        # Keep only people who are connected, are not the sender, and are not repeated.
        receiver_ids = []
        for receiver_id in receivers_text.split(","):
            if receiver_id == "" or receiver_id == sender_id:
                continue
            if session.get_participant(receiver_id) is None:
                continue
            if receiver_id not in receiver_ids:
                receiver_ids.append(receiver_id)

        if len(receiver_ids) == 0:
            return jsonify({"detail": "Choose at least one connected participant to send to."}), 400

        # Clean the file name so nobody can use a trick like "../../secret.txt".
        filename = os.path.basename(uploaded_file.filename or "")
        if filename == "":
            filename = "file"

        # Save the file with a random code in front, so names never clash.
        save_path = os.path.join(upload_folder, uuid.uuid4().hex + "_" + filename)
        uploaded_file.save(save_path)
        file_size = os.path.getsize(save_path)

        # A large upload can take time. Check that the sender is still in the session
        # before creating transfers with an old session ID.
        if session.get_participant(sender_id) is None:
            os.remove(save_path)
            return jsonify({
                "detail": "Your connection was interrupted during the upload. Rejoin and try again.",
                "retry_after_reconnect": True,
            }), 409

        # Make one Transfer for each receiver who is still connected.
        created_transfers = []
        for receiver_id in receiver_ids:
            receiver = session.get_participant(receiver_id)

            # A receiver may leave while the sender is uploading a large file.
            # Skip that device instead of trying to read the name of someone who left.
            if receiver is None:
                continue

            transfer_id = uuid.uuid4().hex[:10]
            transfer = Transfer(transfer_id, sender_id, receiver_id, sender.name,
                                filename, file_size, save_path)
            all_transfers[transfer_id] = transfer

            # The receiver gets a request. They can accept or reject it.
            message_sent = session.send_to(receiver_id, {
                "type": "file_request",
                "transfer_id": transfer_id,
                "from_name": sender.name,
                "filename": filename,
                "size": file_size,
            })

            # If the message could not be delivered, do not keep a transfer that nobody can accept.
            if not message_sent:
                all_transfers.pop(transfer_id, None)
                continue

            created_transfers.append({"transfer_id": transfer_id, "to": receiver.name})

        if not created_transfers:
            os.remove(save_path)
            return jsonify({
                "detail": "All selected devices disconnected before the upload finished. Choose an available device and try again."
            }), 409

        return jsonify({"filename": filename, "size": file_size, "transfers": created_transfers})

    @app.route("/api/download/<transfer_id>")
    def download_file(transfer_id):
        person_id = request.args.get("pid", "")
        transfer = all_transfers.get(transfer_id)

        # Say "not available" if: the transfer does not exist, this is the
        # wrong person, it was not accepted yet, or the file is gone.
        if transfer is None:
            return jsonify({"detail": "This file is not available for download."}), 404
        if transfer.receiver_id != person_id:
            return jsonify({"detail": "This file is not available for download."}), 404
        if transfer.status != "accepted":
            return jsonify({"detail": "This file is not available for download."}), 404
        if not os.path.exists(transfer.path):
            return jsonify({"detail": "This file is not available for download."}), 404

        return send_file(transfer.path, as_attachment=True, download_name=transfer.filename)

    def handle_file_response(person, data):
        transfer = all_transfers.get(data.get("transfer_id", ""))

        # The request must exist, belong to this person and still be waiting.
        if transfer is None or transfer.receiver_id != person.id or transfer.status != "pending":
            raise ValueError("Request not found or already answered.")

        if data.get("accept"):
            transfer.status = "accepted"

            # Give the receiver the download link.
            session.send_to(person.id, {
                "type": "file_ready",
                "transfer_id": transfer.id,
                "from_name": transfer.sender_name,
                "filename": transfer.filename,
                "size": transfer.size,
                "url": "/api/download/" + transfer.id + "?pid=" + person.id,
            })
        else:
            transfer.status = "rejected"
            delete_file_if_not_needed(transfer.path)

        # Tell the sender what the receiver decided.
        session.send_to(transfer.sender_id, {
            "type": "file_result",
            "accepted": transfer.status == "accepted",
            "to_name": person.name,
            "filename": transfer.filename,
        })

    def handle_share_text(person, data):
        kind = data.get("kind", "text")
        text = str(data.get("text", "")).strip()

        if kind not in ALLOWED_KINDS:
            raise ValueError("kind must be text, link or code")

        if text == "" or len(text) > MAX_TEXT_LENGTH:
            raise ValueError("Write something (up to 100,000 characters) to send.")

        # "to" should be a list of IDs, but we also accept a single ID.
        receivers = data.get("to") or []
        if isinstance(receivers, str):
            receivers = [receivers]

        # Keep only people who are connected and are not the sender.
        receiver_ids = []
        for receiver_id in receivers:
            if receiver_id != person.id and session.get_participant(receiver_id) is not None:
                receiver_ids.append(receiver_id)

        if len(receiver_ids) == 0:
            raise ValueError("Choose at least one connected participant.")

        # Send the text to each receiver.
        for receiver_id in receiver_ids:
            session.send_to(receiver_id, {
                "type": "text_received",
                "kind": kind,
                "from_name": person.name,
                "text": text,
            })

        # Tell the sender that the message was delivered.
        session.send_to(person.id, {"type": "share_ack", "count": len(receiver_ids), "kind": kind})

    # Plug our two functions into the connection manager.
    # Now it knows who to call for these two message types.
    connection_manager.register("file_response", handle_file_response)
    connection_manager.register("share_text", handle_share_text)



# This file handles file, text, link and code sharing.
# A file is uploaded to the host first. The receiver then gets a request and
# can accept or reject it. The download link is only sent after acceptance.
# Small text messages and links travel directly through the WebSocket.
# The browser calls these routes, and the whiteboard uses the same upload route
# when it sends a drawing as a PNG image.
