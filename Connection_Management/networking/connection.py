
# "json" is a built-in Python library.
# Messages travel as JSON text, so we use it to read the incoming text
# into a dictionary and to build the messages we send back.
import json

# "request" comes from Flask (the web library of this project).
# It tells us details about the connection, like the IP address of the
# person. We use the IP address to find out if the person is the host laptop.
from flask import request



# These addresses mean "this same computer".
# If a person connects from one of these, they are the host.
LOOPBACK_ADDRESSES = ["127.0.0.1", "::1", "localhost"]



class ConnectionManager:

    # This runs once when the manager is created.
    def __init__(self, session):
        self.session = session      # the shared list of connected devices

        # A dictionary that links a message type to the function that handles it.
        # Example: {"share_text": handle_share_text}
        self.handlers = {}

    # Other files use this to say: "when you get a message of this type,
    # please call my function".
    def register(self, message_type, handler_function):
        self.handlers[message_type] = handler_function

    # Sends an error message to the browser.
    def send_error(self, websocket, text):
        websocket.send(json.dumps({"type": "error", "message": text}))

    # Turns incoming text into a dictionary.
    # If the text is not valid JSON, it gives back an empty dictionary.
    def read_message(self, text):
        try:
            message = json.loads(text)
        except ValueError:
            return {}

        # We only accept dictionaries, so anything else becomes empty.
        if not isinstance(message, dict):
            return {}

        return message

    # This function runs once for EVERY browser that connects to /ws.
    # It stays alive as long as the person is connected.
    def handle_websocket(self, websocket):
        person = None   # we do not know who this is until they join

        try:
            # Step 1: wait for the browser to send its join message.
            first_message = self.read_message(websocket.receive())

            if first_message.get("type") != "join":
                self.send_error(websocket, "Send a join message with your display name first.")
                return

            # Check if this person is connecting from the host laptop itself.
            is_host = request.remote_addr in LOOPBACK_ADDRESSES

            # Step 2: add this person to the session.
            try:
                person = self.session.add_participant(first_message.get("name"), websocket, is_host)
            except ValueError as error:
                # The name was empty, too long or already used.
                self.send_error(websocket, str(error))
                return

            # Tell this person that they joined, and give them their ID.
            self.session.send_to(person.id, {
                "type": "joined",
                "id": person.id,
                "name": person.name,
                "is_host": person.is_host,
            })

            # Tell everyone that there is a new person in the list.
            self.session.send_roster_to_everyone()

            # Step 3: keep listening for messages from this browser.
            while True:
                data = self.read_message(websocket.receive())
                message_type = data.get("type")

                if message_type is None:
                    self.send_error(websocket, "Messages must be valid JSON with a type.")

                elif message_type == "ping":
                    # The browser sends "ping" now and then to keep the connection alive.
                    self.session.send_to(person.id, {"type": "pong"})

                elif message_type in self.handlers:
                    # Find the function that was registered for this type and call it.
                    handler_function = self.handlers[message_type]
                    try:
                        handler_function(person, data)
                    except Exception as error:
                        # A bad message should not kill the connection.
                        self.send_error(websocket, "Could not handle '" + message_type + "': " + str(error))

                else:
                    self.send_error(websocket, "Unknown message type: " + str(message_type))

        except Exception:
            # This happens when the person closes the page or loses Wi-Fi.
            # It is normal, so we do nothing here.
            pass

        finally:
            # Step 4: remove this person when the connection closes.
            if person is not None:
                self.session.remove_participant(person.id)
                self.session.send_roster_to_everyone()



# Every browser opens a WebSocket connection to the host.
# The browser first sends its display name, then the server adds it to the session.
# The server keeps listening for messages and sends each message to the correct handler.
# When the connection closes, the person is removed and everyone gets an updated list.
