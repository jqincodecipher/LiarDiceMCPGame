import os
import threading
import time
from unittest import result
from pathlib import Path

from prompt_toolkit import prompt
from LiarDice import Player
from ai import generate_ai_response
import requests


ROOT = Path(__file__).resolve().parent
HTTPS_SETTING = os.environ.get('LIARDICE_USE_HTTPS')
USE_HTTPS = (
    HTTPS_SETTING.lower() in {'1', 'true', 'yes'}
    if HTTPS_SETTING is not None
    else (ROOT / 'cert.pem').exists() and (ROOT / 'key.pem').exists()
)
DEFAULT_SERVER_URL = '{}://127.0.0.1:{}'.format(
    'https' if USE_HTTPS else 'http',
    os.environ.get('PORT', '31524'),
)


def bot_bid(name, quantity, face, server_url=DEFAULT_SERVER_URL):
    """Send a bid for a bot to the game server.

    Args:
        name (str): player name (e.g. 'Bot')
        quantity (int): bid quantity
        face (int): bid face (1-6)
        server_url (str): base URL of the running server

    Returns:
        dict: parsed JSON response from server or error info
    """
    url = f"{server_url.rstrip('/')}/bid"
    payload = {'name': name, 'quantity': int(quantity), 'face': int(face)}
    try:
        resp = requests.post(url, json=payload, timeout=5, verify=False)
    except Exception as e:
        return {'error': f'Failed to contact server: {e}'}
    try:
        return resp.json()
    except Exception:
        return {'error': 'Invalid JSON response', 'status_code': resp.status_code, 'text': resp.text}


def bot_status(name=None, server_url=DEFAULT_SERVER_URL):
    """Query the game server status endpoint.

    Args:
        name (str|None): optional player name to receive `your_dice` in the response
        server_url (str): base URL of the running server

    Returns:
        dict: parsed JSON response or error info
    """
    url = f"{server_url.rstrip('/')}/status"
    print(url)
    params = {}
    if name:
        params['name'] = name
    try:
        resp = requests.get(url, params=params, timeout=5, verify=False)
    except Exception as e:
        return {'error': f'Failed to contact server: {e}'}
    try:
        return resp.json()
    except Exception:
        
        return {'error': 'Invalid JSON response', 'status_code': resp.status_code, 'text': resp.text}


def bot_challenge(name, server_url=DEFAULT_SERVER_URL):
    """Send a challenge action for `name` to the server.

    Args:
        name (str): player name issuing the challenge
        server_url (str): base URL of the running server

    Returns:
        dict: parsed JSON response or error info
    """
    url = f"{server_url.rstrip('/')}/challenge"
    payload = {'name': name}
    try:
        resp = requests.post(url, json=payload, timeout=5, verify=False)
    except Exception as e:
        return {'error': f'Failed to contact server: {e}'}
    try:
        return resp.json()
    except Exception:
        return {'error': 'Invalid JSON response', 'status_code': resp.status_code, 'text': resp.text}


def bot_sendchat(name, text, server_url=DEFAULT_SERVER_URL):
    """Send a chat message to the server's /chat/send endpoint.

    Args:
        name (str): display name for the chat message
        text (str): message text
        server_url (str): base URL of the running server

    Returns:
        dict: parsed JSON response from server or error info
    """
    url = f"{server_url.rstrip('/')}/chat/send"
    payload = {'name': name, 'text': text}
    try:
        resp = requests.post(url, json=payload, timeout=5, verify=False)
    except Exception as e:
        return {'error': f'Failed to contact server: {e}'}
    try:
        return resp.json()
    except Exception:
        return {'error': 'Invalid JSON response', 'status_code': resp.status_code, 'text': resp.text}


def bot_listenchat(server_url=DEFAULT_SERVER_URL):
    """Retrieve all chat messages from the server's /chat/all endpoint.

    Args:
        server_url (str): base URL of the running server

    Returns:
        dict: parsed JSON response from server or error info
    """
    url = f"{server_url.rstrip('/')}/chat/all"
    try:
        resp = requests.get(url, timeout=5, verify=False)
    except Exception as e:
        return {'error': f'Failed to contact server: {e}'}
    try:
        return resp.json()
    except Exception:
        return {'error': 'Invalid JSON response', 'status_code': resp.status_code, 'text': resp.text}

class BotThread(threading.Thread):
    """Simple bot thread that can interact with GameManager.

    It will join the game as a player named 'Bot' if not present and will
    periodically post heartbeat messages. The thread can be stopped via
    `stop()`.
    """
    def __init__(self, game, name='BotThread'):
        super().__init__(daemon=True, name=name)
        self.game = game
        self._stop_event = threading.Event()
        self.bot_name = 'Bot'

    def stop(self):
        self._stop_event.set()

    def stopped(self):
        return self._stop_event.is_set()

    def run(self):
        while not self.stopped():
            
            with self.game.lock:
                # join as Bot if not already present and game not started
                if self.bot_name not in self.game.names and not self.game.started:
                    try:
                        p = Player(self.bot_name)
                        self.game.players.append(p)
                        self.game.names[self.bot_name] = p
                        # do not set a password for bot
                        self.game.add_message(f"{self.bot_name} joined (bot)", {'type': 'players_update', 'players': self.game.get_players_info()})
                    except Exception:
                        pass

                     # post a heartbeat so clients can see bot activity
                    prompt = "Hi, I am a bot for playing Liar's dice. Here is the rule of Liar's dice: " + "Game Rules (brief)" + \
                    "Each player rolls five dice (face 1–6). Players take turns making a bid of the form quantity x face estimating how many dice of that face (1s are wild) exist among all players' dice." + \
                    "Each subsequent bid must increase quantity or, if same quantity, increase face value. Instead of bidding, a player may challenge the previous bid." + \
                    "On a challenge the actual count is revealed. If the bid was true, the challenger loses one die; otherwise the bidder loses one die." + \
                    "Players are eliminated when they have no dice left. Last remaining player wins." + " Here is the current game state: " + \
                    "The game just started and you are going to help me make decision." + " Are you ready to play with me?"
                
                    # call the Ollama model running at 192.168.0.217:12000
    
                    result = generate_ai_response(prompt)
                
                    print("ai result:", result)
                
                if self.bot_name not in self.game.names.keys():
                    # if bot was removed from game, stop thread
                    print("Bot was removed from game, stopping thread.")
                    self._stop_event.set()
                    break
            
            chats = ""

            try:
                bot_listenchat_resp = bot_listenchat()
                if not bot_listenchat_resp.get('error'):
                    for m in bot_listenchat_resp.get('chats', []):
                            chats = chats + m["text"] + "\n"

                prompt = "I can forward what you want to say to other players into the chat. Here is what chat contains, what you said is under the player named Bot." + \
                    chats + ", would you like to say something in the chat? I'll forward anything you said if the game has not started and it is below 200 characters."
                
                result = generate_ai_response(prompt)

                print("ai result for chat:", result)
                
                if not self.game.started:
                    if len(result["response"].strip()) < 200:
                        bot_sendchat(self.bot_name, result["response"])
            except Exception as e:
                print(f"Error occurred while processing chat: {e}")




        # sleep outside the lock to avoid blocking other operations
            if not self.game.started:
                print ("Waiting for game to start...")
                if self.stopped():
                    break
                time.sleep(1)
                continue
        
        
            
        # After the game has started, fetch server-side status for this bot
            status_players = None
            status_current = None
            status_your_dice = None
            status_messages = None
            status_message = "" 
            status_timer_remaining = None
            status_started = None
            status_obtained = False

            if self.game.started:
                try:
                    print("Fetching bot status...")
                    status_resp = bot_status(self.bot_name)
                except Exception as e:
                    print(f"Error fetching bot status: {e}")

                if not status_resp.get('error'):
                    print("Bot status obtained successfully.")
                # Parse response JSON into local variables for use in this method
                    status_players = status_resp.get('players')
                    status_current = status_resp.get('current')
                    status_your_dice = status_resp.get('your_dice')
                    status_messages = status_resp.get('messages')
                    try:
                        for m in status_messages:
                            status_message = status_message + " " + m["text"]
                    except Exception as e:
                        print(status_messages)
                        print(f"Error parsing status messages: {e}")
                    status_timer_remaining = status_resp.get('timer_remaining')
                    status_started = status_resp.get('started')
                    status_obtained = True
                else:
                    print(f"Error in status response: {status_resp['error']}")
                   
        
            if not status_obtained:
                time.sleep(1)
                continue

            if status_current == self.bot_name:
                prompt = "Hi, I am a bot for playing Liar's dice. I need help with my decision. Here is the rule of Liar's dice: " + "Game Rules (brief)" + \
                    "Each player rolls five dice (face 1–6). Players take turns making a bid of the form quantity x face estimating how many dice of that face (1s are wild) exist among all players' dice." + \
                    "Each subsequent bid must increase quantity or, if same quantity, increase face value. Instead of bidding, a player may challenge the previous bid." + \
                    "On a challenge the actual count is revealed. If the bid was true, the challenger loses one die; otherwise the bidder loses one die." + \
                    "Players are eliminated when they have no dice left. Last remaining player wins." + " Currently there the following thing has happened: " + status_message + \
                    " My dices rolled are: " + str(status_your_dice) + " " + \
                    " Do you think I should bid or challenge? If bid, please suggest in a phase of 'bid number x number ' where the first number is quantity and second number is face for bid. If challenge, just say challenge."
                
                print("ai prompt:", prompt)
                
                result = generate_ai_response(prompt)

                print("ai result:", result)

                if result["response"].strip().lower().startswith('challenge'):
                    challenge_resp = bot_challenge(self.bot_name)
                    if challenge_resp.get('error'):
                        print(f"Challenge action failed: {challenge_resp['error']}")
                    else:
                        time.sleep(1)
                        continue
                
                bid_try = False

                if result["response"].strip().lower().startswith('bid'):
                    bid_try = True
                    try:
                        bid_str, quantity_str, x_str ,face_str = result["response"].strip(":").strip('"').strip(".").split(" ", 4)
                        quantity = int(quantity_str.strip())
                        if quantity < 1:
                            raise ValueError("Quantity must be at least 1")
                        face = int(face_str.strip())
                        if face < 1 or face > 6:
                            raise ValueError("Face value must be between 1 and 6")  
                        bid_resp = bot_bid(self.bot_name, quantity, face)
                        if bid_resp.get('error'):
                            bid_try = False
                            print(f"Bid action failed: {bid_resp['error']}")
                    except Exception as e:
                        bid_try = False
                        print(f"Failed to parse AI response for bid: {e}")
                
                bid_try_counter = 0

                bid_error = 0
                bid_error_prompt = ""

                while bid_try == False:
                    if bid_try_counter >= 5:
                        print("Failed to get a valid bid from AI after 5 attempts.")
                        break
                    else:
                        bid_try_counter += 1
                    time.sleep(1)
                    prompt = "Sorry, I failed to understand the your suggestion for my action. Here is your original suggestion: " + result["response"] + \
                    " Please say in shorter form on whether I should bid or challenge. If I should bid, please just say 'bid number x number', include the space, where the first number is quantity and second number is face for bid. If I should challenge, just say challenge."
                    if len(result["response"]) > 200:
                        prompt = "Sorry, I failed to understand the your suggestion for my action, probably due to too long response. Here is your original suggestion: " + result["response"] + \
                            " Please shorten your response to 5 words."
                        bid_try_counter = 2                   
                    if bid_error > 0:
                        prompt = bid_error_prompt
                        bid_error = 0
                    print("ai prompt for retry:", prompt)
                    result = generate_ai_response(prompt)
                    print("ai result for retry:", result)
                    if result["response"].strip().strip(".").strip('"').lower().endswith('challenge') or \
                       result["response"].strip().strip(".").strip('"').lower().startswith('challenge') or \
                       result["response"].strip().strip(".").strip('"').lower().startswith('challenge'):
                        challenge_resp = bot_challenge(self.bot_name)
                        if challenge_resp.get('error'):
                            print(f"Challenge action failed: {challenge_resp['error']}")
                            bid_error = 1
                            bid_error_prompt = "Challenge action failed, probably due to no bid. You have to bid. Here is the situation again: " + \
                                               " Currently there the following thing has happened: " + status_message + \
                                               " My dices rolled are: " + str(status_your_dice) + " " + \
                                               " Please just say 'bid number x number', include the space, where the first number is quantity and second number is face for bid."
                                                                                   
                        else:
                            bid_try = True
                            time.sleep(1)
                            continue
                    else:
                        try:
                            stuffs = result["response"].lower().strip(":").strip('"').strip(".").split("bid")
                            quantity_str, face_str = stuffs[-1].split("x", 2)
                            face_str = face_str.split("\n")[0].strip()                      
                            quantity = int(quantity_str.strip())
                            if quantity < 1:
                                raise ValueError("Quantity must be at least 1")
                            face = int(face_str.strip())
                            if face < 1 or face > 6:
                                raise ValueError("Face value must be between 1 and 6")  
                            bid_resp = bot_bid(self.bot_name, quantity, face)
                            bid_try = True  
                            if bid_resp.get('error'):
                                bid_try = False
                                print(f"Bid action failed: {bid_resp['error']}")
                        except Exception as e:
                            print(f"Failed to parse AI response for bid retry: {e}")
                            bid_error = 2
                            bid_error_prompt = "Failed to parse your suggestion for bid, probably due to format issue. Here is your original suggestion: " + result["response"] + \
                                               " Please just say 'bid number x number', include the space, where the first number is quantity and second number is face for bid. For example, 'bid 3 x 5' means you suggest to bid quantity 3 and face 5."
                    
                    time.sleep(1)
                if bid_try == True:
                    bot_listenchat_resp = bot_listenchat()
                    if not bot_listenchat_resp.get('error'):
                        for m in bot_listenchat_resp.get('chats', []):
                            chats = chats + m["text"] + "\n"

                    prompt = "Good job making helping me making a decision. Here is what chats contains, what you said is under the player named Bot." + \
                        chats + ", would you like to say something in the chat? I'll forward anything you said if the game has not started. Keep it below 200 characters."
                
                    result = generate_ai_response(prompt)

                    print("ai result for chat:", result)
                
                    if len(result["response"].strip()) < 200:
                        bot_sendchat(self.bot_name, result["response"])
            time.sleep(1)  
            
            