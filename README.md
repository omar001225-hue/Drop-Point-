# DropPoint - A Computer Networks Project **

DropPoint is a small app/site that lets you send **files, text, links, code and whiteboard drawings**
between phones and laptops that are on the **same Wi-Fi**.

- No internet needed.
- Nothing to install on the other devices. They just open a web page in their browser.

---

## What can it do?

- Join a session with a display name.
- See who else is connected, and pick who should get what you send.
- Send **text, a website link, or a code snippet**.
- Send a **file**. The other person sees the file name, the size and who sent it, and can **accept or reject** it.
- Draw on a **whiteboard** and share the drawing as a PNG picture.
- Find the host laptop automatically with a **UDP broadcast** finder.
- The host can **end the session** for everyone.

---

## What you need

- **Python 3.9 or newer** (get it from python.org. On Windows, tick *"Add Python to PATH"* while installing).
- All devices on the **same Wi-Fi**.

---

## How to run the project

### Step 1: Get the libraries (only once)

Open a terminal in the project folder (the one with `start_droppoint.py`) and type:

```bash
pip install -r requirements.txt
```

> If `pip` is not found, try `pip3` or `python -m pip`.

### Step 2: Start the server on the host laptop

```bash
python start_droppoint.py
```

You will see something like this:

```
  DropPoint is running.
  This laptop : http://localhost:8000
  Other devices (same Wi-Fi): http://192.168.1.5:8000
```

You can also pick your own port and name (port first, then name):

```bash
python start_droppoint.py 9000 "My Laptop"
```

> `start_droppoint.py` is the new name of the old `run.py`.

### Step 3: Open it in the browser

- **On the host laptop:** open `http://localhost:8000`
- **On other phones / laptops:** open the "Other devices" address that was printed (for example `http://192.168.1.5:8000`)

Type a display name, press **Join session**, and you are in. 🎉

### Step 4 (optional): Find the host automatically

If you do not know the host's address, run this on any device that has Python:

```bash
python -m Connection_Management.networking.discovery
```

It shouts to the whole network (UDP broadcast) and prints the address of every DropPoint host it finds.

### Run the tests

```bash
python -m pytest
```

You should see `9 passed`.

### Stop the server

Press `Ctrl + C` in the terminal, or click **End session for everyone** in the page (only the host laptop sees this button).

### Something is not working?

| Problem | What to try |
|---|---|
| Other devices cannot open the page | Make sure they are on the **same Wi-Fi**. Then allow Python through the host's **firewall** (TCP port 8000 and UDP port 50000). |
| "Address already in use" | Another program uses the port. Start with a different one: `python start_droppoint.py 9000` |
| The finder shows "No host found" | The host must be running, and the Wi-Fi must allow broadcast (some school or office Wi-Fi blocks it). Just type the address by hand instead. |
| "That name is already in use" | Pick a different display name. |

---

## Contributors 👥

| Member | Folder | What they did |
|---|---|---|
| **Omar Azhar** | `Connection_Management/networking/` | **`discovery.py`**: UDP broadcast discovery. The host answers "who is there?" questions, and a finder tool collects the answers. Also finds the laptop's IP address. <br> **`connection.py`**: handles every WebSocket connection: connect, join, keep listening, and disconnect. |
| **Muhammad Ahmed Lashari** | `File_Transmission/file_sharing/` | **`files.py`**: file upload and download, the accept / reject request (name, size, sender), and sending text, links and code to other people. |
| **Muhammad Tayyab** | `WhiteBorad_UI/whiteboard/` | **`whiteboard.js` and `whiteboard.css`**: the drawing board with pen, colours, brush size, eraser, clear, and "share as PNG". |
| **Ahmed Ali** | `UI/web_interface/` | **`index.html`, `style.css`, `app.js`**: the web page everyone sees. Works on phones too, and talks to the server. |
| **Abdul Wakeel** | `Session_Managemt_Testing/session_management/` and `Session_Managemt_Testing/testing/` | **`session.py`**: keeps the list of connected people, checks display names, and sends messages to one person or to everyone. <br> **`test_dropoint.py`**: automatic tests for the whole project. |

**Shared by the team:** `backend/main.py` (joins everyone's parts into one server) and `start_droppoint.py` (the start button).

---

## Computer Networks topics and who implemented them 🌐

| CN topic | Where in the project | Team member |
|---|---|---|
| **Socket programming** (UDP sockets) | `discovery.py` creates, binds, sends and receives with the `socket` library | Omar Azhar |
| **UDP and broadcast** (device discovery) | `discovery.py`: the host listens on UDP port 50000 and answers a broadcast to `255.255.255.255` | Omar Azhar |
| **IP addressing** | `get_local_ip()` finds the laptop's Wi-Fi IP, and the start-up message shows it | Omar Azhar |
| **Ports** (TCP 8000 for the website, UDP 50000 for discovery) | `discovery.py`, `start_droppoint.py` | Omar Azhar |
| **Loopback address** (`127.0.0.1`, to know who the host is) | `connection.py` and `backend/main.py` | Omar Azhar |
| **TCP and long-lasting connections** (WebSocket) | `connection.py` keeps one open TCP connection per person | Omar Azhar |
| **Client / server architecture** | The host laptop is the server (`backend/main.py`), every browser is a client (`app.js`) | Ahmed Ali (client) and the whole team (server) |
| **Application layer protocol** (our own JSON messages like `join`, `roster`, `file_request`) | `connection.py` (join / ping), `files.py` (text and file messages), `app.js` (the browser's side) | Omar Azhar, Muhammad Ahmed Lashari, Ahmed Ali |
| **HTTP** (requests, responses, status codes like 200, 400, 404, 413) | `files.py`: `/api/upload` and `/api/download` | Muhammad Ahmed Lashari |
| **Reliable file transfer** (TCP makes sure nothing is lost) | `files.py` receives the file, stores it, and releases it only after the receiver accepts | Muhammad Ahmed Lashari |
| **Access control** (receiver must accept, only the right person can download) | `files.py`: accept / reject and the download check | Muhammad Ahmed Lashari |
| **Session and user management** (who is connected, unique names, sending to selected people) | `session.py` | Abdul Wakeel |
| **Testing network programs** (UDP, WebSocket and HTTP tests) | `test_dropoint.py` | Abdul Wakeel |
| **Sending media over a network** (drawing → PNG → upload) | `whiteboard.js` turns the canvas into a PNG that goes through the file upload | Muhammad Tayyab |
| **Browser as a network client** (WebSocket, fetch, FormData) | `app.js` and `index.html` | Ahmed Ali |
| **LAN only, no internet needed** | The whole project works only on the local Wi-Fi | Whole team |

**TCP/IP layers in this project:**

| Layer | What we use |
|---|---|
| Application | HTTP, WebSocket and our JSON messages |
| Transport | TCP (website, files, WebSocket) and UDP (discovery) |
| Internet | IP addresses (for example `192.168.1.5`) |
| Link | The Wi-Fi network |

---

## How the pieces talk to each other

```
 Phone / Laptop browser                      Host laptop (python start_droppoint.py)
 ----------------------                      ---------------------------------------
 index.html + app.js  --- WebSocket (/ws) -->  connection.py  --> session.py
 whiteboard.js        --- HTTP upload ------>  files.py
                      <-- download link -----  files.py

 Finder tool (discovery.py) --- UDP broadcast --> DiscoveryServer (discovery.py)
```

### Messages (WebSocket `/ws`, sent as JSON)

| Direction | `type` | Extra information |
|---|---|---|
| browser → host | `join` | `name` |
| browser → host | `share_text` | `to` (list of IDs), `kind` (text, link or code), `text` |
| browser → host | `file_response` | `transfer_id`, `accept` (true or false) |
| browser → host | `ping` | (keeps the connection alive) |
| host → browser | `joined`, `roster`, `error`, `share_ack`, `pong` | |
| host → browser | `text_received` | `from_name`, `kind`, `text` |
| host → browser | `file_request` | `transfer_id`, `from_name`, `filename`, `size` |
| host → browser | `file_ready` | `url` to download from |
| host → browser | `file_result` | `accepted` (true or false) |
| host → browser | `session_closed` | the host ended the session |

### Web addresses (HTTP)

| Address | What it does |
|---|---|
| `POST /api/upload` | A person uploads a file for others |
| `GET /api/download/<id>` | The receiver downloads an accepted file |
| `GET /api/info` | The host's address and name |
| `POST /api/shutdown` | The host ends the session (host laptop only) |

---

## Libraries we use (and why)

| Library | Why we use it |
|---|---|
| **Flask** | Easy web server. You write a normal Python function and attach it to a web address. |
| **flask-sock** | Adds WebSocket support to Flask with very little code. |
| **socket** (built into Python) | UDP broadcast discovery and finding the IP address. |
| **threading, json, os, uuid, time, sys, glob, logging** (built into Python) | Small everyday jobs: background threads, JSON text, file paths, random IDs, timing, reading what the user typed, cleaning old files, and quieter logs. |
| **pytest** | Runs our automatic tests. |
| **requests** | Easy HTTP calls inside the tests. |
| **websocket-client** | Lets the tests act like a browser connected by WebSocket. |

The web page uses **no outside libraries**, only what browsers already have (WebSocket, fetch, Canvas).

---

## Folder map

```
DropPoint/
├── start_droppoint.py            <- start the project here (was run.py)
├── requirements.txt              <- libraries to install
├── pytest.ini                    <- tells pytest where the tests are
├── backend/
│   └── main.py                   <- joins everyone's parts into one server
├── Connection_Management/networking/
│   ├── discovery.py              <- UDP broadcast discovery
│   └── connection.py             <- WebSocket connections
├── File_Transmission/file_sharing/
│   └── files.py                  <- files, text, links and code
├── WhiteBorad_UI/whiteboard/
│   ├── whiteboard.js             <- drawing board
│   └── whiteboard.css
├── UI/web_interface/
│   ├── index.html                <- the page
│   ├── style.css                 <- the look
│   └── app.js                    <- the page's brain
├── Session_Managemt_Testing/
│   ├── session_management/session.py   <- who is connected
│   └── testing/test_dropoint.py        <- automatic tests
└── uploads/                      <- files wait here while being shared (cleaned at start-up)
```

---
![DropPoint Screenshot](https://raw.githubusercontent.com/omar001225-hue/Drop-Point-/main/Screenshot/IMG-20261215-WA0010.jpg.jpeg)
---
![DropPoint Screenshot](https://raw.githubusercontent.com/omar001225-hue/Drop-Point-/main/Screenshot/IMG-20261215-WA0012.jpg.jpeg)
---
![DropPoint Screenshot](https://raw.githubusercontent.com/omar001225-hue/Drop-Point-/main/Screenshot/IMG-20261215-WA0013.jpg.jpeg)
---
![DropPoint Screenshot](https://raw.githubusercontent.com/omar001225-hue/Drop-Point-/main/Screenshot/IMG-20261215-WA0011.jpg.jpeg)
---

## Good to know

- Files are stored temporarily in the `uploads/` folder on the host laptop. Old files are deleted every time the server starts.
- The biggest file is **200 MB**. The longest text message is **100,000 characters**.
- The whiteboard is **not live**. People see your drawing only after you press **Share drawing**.
