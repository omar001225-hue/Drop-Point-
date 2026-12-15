
# "json" is a built-in Python library.
# We use it to turn Python dictionaries into text (JSON) before sending
# them over the WebSocket, because only text can travel over the network.
import json

# "threading" is a built-in Python library.
# We use it for a "Lock". Many users can be connected at the same time
# (each one runs in its own thread), and a Lock makes sure two threads
# do not write to the same connection at the exact same moment.
import threading

# "uuid" is a built-in Python library.
# We use it to make a random, unique ID for every person who joins.
import uuid



class Participant:

    # This runs when we create a new Participant.
    # It just stores the information about the person.
    def __init__(self, user_id, name, websocket, is_host):
        self.id = user_id               # the unique random ID of this person
        self.name = name                # the display name, like "My phone"
        self.websocket = websocket      # the open connection we use to talk to them
        self.is_host = is_host          # True only for the laptop running the server
        self.send_lock = threading.Lock()   # stops two messages mixing together



class Session:

    # A display name can not be longer than this many letters.
    MAX_NAME_LENGTH = 24

    # This runs once when the Session is created.
    def __init__(self):
        # A dictionary (like a phone book).
        # The key is the person's ID, the value is their Participant object.
        self.participants = {}


    # Cleans the name and checks that it is okay to use.
    # If the name is not okay, we raise an error with a friendly message.
    def clean_name(self, name):
        # If the name is missing, use an empty text instead.
        if name is None:
            name = ""

        # Make sure it is text, then remove extra spaces.
        # split() cuts the text at every space, join() puts it back with single spaces.
        name = " ".join(str(name).split())

        if name == "":
            raise ValueError("Enter a display name to join.")

        if len(name) > self.MAX_NAME_LENGTH:
            raise ValueError("Display names can be at most " + str(self.MAX_NAME_LENGTH) + " characters.")

        return name

    # Returns True if someone already uses this name (capital letters do not matter).
    def name_is_taken(self, name):
        for person in self.participants.values():
            if person.name.lower() == name.lower():
                return True
        return False


    # Adds a new person to the session and returns their Participant object.
    def add_participant(self, name, websocket, is_host=False):
        name = self.clean_name(name)

        if self.name_is_taken(name):
            raise ValueError('The name "' + name + '" is already in use. Pick another one.')

        # Make a short random ID (the first 8 letters of a random code).
        new_id = uuid.uuid4().hex[:8]

        person = Participant(new_id, name, websocket, is_host)
        self.participants[new_id] = person
        return person

    # Removes a person from the session (used when they disconnect).
    def remove_participant(self, user_id):
        # pop() removes the item. The None means "do not crash if it is not there".
        return self.participants.pop(user_id, None)

    # Finds one person by their ID. Gives back None if they are not here.
    def get_participant(self, user_id):
        return self.participants.get(user_id)

    # Makes a simple list of everyone (just id, name and is_host).
    # We send this list to the browsers so they can show "People here".
    def get_roster(self):
        roster = []
        for person in self.participants.values():
            roster.append({"id": person.id, "name": person.name, "is_host": person.is_host})
        return roster


    # Sends a message to ONE person. Returns True if it worked, False if not.
    def send_to(self, user_id, message):
        person = self.participants.get(user_id)

        # The person is not in the session any more.
        if person is None:
            return False

        try:
            # Only one thread at a time may send to this person.
            with person.send_lock:
                person.websocket.send(json.dumps(message))
            return True
        except Exception:
            # The connection is probably closed, so we just say it failed.
            return False

    # Sends the same message to EVERYONE in the session.
    def send_to_everyone(self, message):
        # list(...) makes a copy of the IDs, because people can leave while we loop.
        for user_id in list(self.participants):
            self.send_to(user_id, message)

    # Sends the updated "who is here" list to everyone.
    def send_roster_to_everyone(self):
        self.send_to_everyone({"type": "roster", "participants": self.get_roster()})



# This file keeps the list of devices that are connected right now.
# It checks display names, creates a unique ID for each person, and stores
# the WebSocket connection that lets the server talk to that person.
# The connection handler uses these functions when people join or leave.
# The file-sharing code uses send_to() when it needs to deliver a message or file request.
