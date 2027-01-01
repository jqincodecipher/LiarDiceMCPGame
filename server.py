from flask import (
    Flask,
    Response,
    jsonify,
    request,
    send_from_directory,
    stream_with_context,
)
from ai import generate_ai_response
import threading
import time
import ssl
import os
import random
from LiarDice import Player
from bot import BotThread
import hashlib
import json
from datetime import datetime
import requests

app = Flask(__name__, static_folder='static')
MCP_PROXY_URL = os.environ.get(
    'LIARDICE_MCP_PROXY_URL',
    f"http://127.0.0.1:{os.environ.get('LIARDICE_MCP_PORT', '31527')}/mcp",
)
HOP_BY_HOP_HEADERS = {
    'connection',
    'keep-alive',
    'proxy-authenticate',
    'proxy-authorization',
    'te',
    'trailers',
    'transfer-encoding',
    'upgrade',
}

# use a plain Flask HTTP API and polling from clients (no websockets)


class GameManager:
    def __init__(self):
        self.players = []  # list of Player instances
        self.names = {}    # name -> Player
        self.passwords = {} # name -> password_hash
        self.started = False
        self.current_index = 0
        self.current_bid = None
        self.timer_thread = None
        self.timer_stop_event = None
        self.timer_duration = 300
        self.timer_remaining = 0
        self.messages = []
        self.next_msg_id = 1
        self.lock = threading.Lock()

    def reset_round(self):
        for p in self.players:
            p.roll_dice()
        self.current_bid = None
        # choose a random starting player for the new round
        if self.players:
            self.current_index = random.randrange(len(self.players))
        else:
            self.current_index = 0

    def get_total_dice(self):
        return sum(p.dice_count for p in self.players)

    def get_players_info(self):
        return [{'name': p.name, 'dice_count': p.dice_count} for p in self.players]

    def add_message(self, text, extra=None):
        msg = {'id': self.next_msg_id, 'text': text}
        if extra:
            msg.update(extra)
        self.next_msg_id += 1
        self.messages.append(msg)
        return msg

    def set_password(self, name, password):
        if password is None:
            return
        h = hashlib.sha256(password.encode('utf-8')).hexdigest()
        self.passwords[name] = h

    def check_password(self, name, password):
        if name not in self.passwords:
            return False
        try:
            h = hashlib.sha256(password.encode('utf-8')).hexdigest()
        except Exception:
            return False
        return h == self.passwords.get(name)

    def advance_turn(self):
        if not self.players:
            return
        self.current_index = (self.current_index + 1) % len(self.players)

    def is_valid_bid(self, new_bid):
        if self.current_bid is None:
            return True
        new_q, new_face = new_bid
        cur_q, cur_face = self.current_bid
        if new_q > cur_q:
            return True
        if new_q == cur_q and new_face > cur_face:
            return True
        return False

    def resolve_challenge(self):
        if not self.current_bid:
            return None
        bid_q, bid_face = self.current_bid
        all_dice = [die for p in self.players for die in p.dice]
        actual_count = all_dice.count(bid_face) + all_dice.count(1)

        bidder_index = (self.current_index - 1) % len(self.players)
        bidder = self.players[bidder_index]
        challenger = self.players[self.current_index]

        result = {
            'bid': self.current_bid,
            'actual_count': actual_count,
            'bidder': bidder.name,
            'challenger': challenger.name,
        }

        if actual_count >= bid_q:
            # bid was true -> challenger loses a die
            challenger.lose_die()
            self.current_index = self.players.index(challenger)
            result['loser'] = challenger.name
            result['reason'] = 'bid_true'
        else:
            bidder.lose_die()
            self.current_index = self.players.index(bidder)
            result['loser'] = bidder.name
            result['reason'] = 'bid_lie'

        # remove eliminated players
        self.players = [p for p in self.players if p.dice_count > 0]

        # if game is won (one or zero players remaining), mark game as not started
        if len(self.players) <= 1:
            # normalize current_index
            self.current_index = 0
            self.started = False

        return result


game = GameManager()
# bot management: allow a single bot thread at a time
bot_thread = None
bot_lock = threading.Lock()
CHAT_FILE = 'chat_history.txt'
CHAT_LOCK = threading.Lock()

def _timer_loop():
    game.timer_remaining = game.timer_duration
    try:
        for remaining in range(game.timer_duration, -1, -1):
            if game.timer_stop_event.is_set():
                break
            game.timer_remaining = remaining
            # clients poll /status for timer_remaining
            if remaining == 0:
                _handle_timeout()
                break
            time.sleep(1)
    except Exception:
        print("Warning: failed to run timer loop")


def start_turn_timer():
    # cancel existing timer thread
    if game.timer_thread is not None or game.timer_stop_event is not None:
        try:
            game.timer_stop_event.set()
            game.timer_thread.join()
        except Exception:
            print ("Warning: failed to clean up existing timer thread")

    stop_event = threading.Event()
    t = threading.Thread(target=_timer_loop, daemon=True)
    game.timer_thread = t
    game.timer_stop_event = stop_event
    t.start()


def _handle_timeout():
    # current player loses a die, possibly eliminated
    if not game.players:
        return
    cur_idx = game.current_index % len(game.players)
    current = game.players[cur_idx]
    current.lose_die()
    info = {'player': current.name, 'remaining_dice': current.dice_count}
    game.add_message(f"Timeout: {current.name} lost a die", {'type': 'timeout', 'player': current.name, 'remaining_dice': current.dice_count})

    if current.dice_count <= 0:
        # eliminate player
        game.players = [p for p in game.players if p.dice_count > 0]
        game.add_message(f"Players update", {'type': 'players_update', 'players': game.get_players_info()})
        game.add_message(f"{current.name} has been eliminated due to timeout.")
        if len(game.players) <= 1:
            if game.players:
                game.add_message(f"Game over. Winner: {game.players[0].name}", {'type': 'game_over', 'winner': game.players[0].name})
            else:
                game.add_message("Game over. No winner.", {'type': 'game_over', 'winner': None})
            game.started = False
            return
        # adjust current_index to next player (if current was removed, current_index remains valid)
        game.current_index = game.current_index % len(game.players)
    else:
        # move to next player's turn
        game.current_index = (game.current_index + 1) % len(game.players)

    # start next round (roll dice) and notify
    game.reset_round()
    game.add_message('Round started', {'type': 'round_started', 'players': game.get_players_info(), 'total_dice': game.get_total_dice()})
    cur = game.players[game.current_index]
    game.add_message(f"Turn: {cur.name}", {'type': 'turn', 'current': cur.name})
    # note: clients will poll /status to learn their dice and the current bid
    start_turn_timer()


@app.route('/mcp', methods=['GET', 'POST', 'DELETE', 'OPTIONS'])
def proxy_mcp():
    headers = {
        name: value
        for name, value in request.headers.items()
        if name.lower() not in HOP_BY_HOP_HEADERS
        and name.lower() not in {'host', 'content-length', 'accept-encoding'}
    }
    headers['Accept-Encoding'] = 'identity'

    try:
        upstream = requests.request(
            request.method,
            MCP_PROXY_URL,
            params=request.args.items(multi=True),
            data=request.get_data(),
            headers=headers,
            timeout=(5, None),
            stream=True,
        )
    except requests.RequestException as exc:
        app.logger.exception('Could not forward request to the MCP server')
        return jsonify({'error': 'MCP server unavailable', 'detail': str(exc)}), 502

    response_headers = {
        name: value
        for name, value in upstream.headers.items()
        if name.lower() not in HOP_BY_HOP_HEADERS
        and name.lower() not in {'content-length', 'content-encoding'}
    }

    def generate_response():
        try:
            yield from upstream.iter_content(chunk_size=8192)
        finally:
            upstream.close()

    return Response(
        stream_with_context(generate_response()),
        status=upstream.status_code,
        headers=response_headers,
    )


@app.route('/')
def index():
    return send_from_directory('static', 'index.html')


@app.route('/join', methods=['POST'])
def http_join():
    data = request.get_json(silent=True) or {}
    requested = data.get('name') or f'Player{len(game.players)+1}'
    password = data.get('password')
    with game.lock:
        # joining requires a password
        if not password:
            return jsonify({'error': 'Password required to join.'}), 400

        if requested == "Bot":
            return jsonify({'error': 'Name "Bot" is reserved.'}), 400

        # If game already started, do not allow new players; allow reconnect only
        if game.started:
            # existing player reconnect (takeover) when providing correct password
            if requested in game.passwords:
                if game.check_password(requested, password):
                    p = game.names.get(requested)
                    msgs = list(game.messages)
                    return jsonify({'name': requested, 'players': game.get_players_info(), 'messages': msgs})
                else:
                    return jsonify({'error': 'Name already taken or incorrect password.'}), 403
            # game in progress: allow spectators (view-only) to get current players and message history
            msgs = list(game.messages)
            return jsonify({'viewer': True, 'players': game.get_players_info(), 'messages': msgs})

        # game not started yet: create new player with unique name and store password
        name = requested
        i = 1
        while name in game.names:
            i += 1
            name = f"{requested}{i}"
        p = Player(name)
        game.players.append(p)
        game.names[name] = p
        game.set_password(name, password)
        game.add_message(f"{name} joined", {'type': 'players_update', 'players': game.get_players_info()})
    return jsonify({'name': p.name, 'players': game.get_players_info()})


@app.route('/start', methods=['POST'])
def http_start():
    data = request.get_json(silent=True) or {}
    with game.lock:
        # Do not allow starting a game if one is already in progress
        if game.started:
            return jsonify({'error': 'Game already started.'}), 400
        if len(game.players) < 2:
            return jsonify({'error': 'Need at least 2 players to start.'}), 400
        try:
            if 'duration' in data:
                dur = int(data.get('duration', game.timer_duration))
                if dur > 0:
                    game.timer_duration = dur
        except Exception:
            pass
        # clear per-game messages when starting a new game
        game.messages = []
        game.next_msg_id = 1
        game.reset_round()
        game.started = True
        game.add_message('Round started', {'type': 'round_started', 'players': game.get_players_info(), 'total_dice': game.get_total_dice()})
        cur = game.players[game.current_index]
        game.add_message(f"Turn: {cur.name}", {'type': 'turn', 'current': cur.name})
        start_turn_timer()
    return jsonify({'players': game.get_players_info(), 'total_dice': game.get_total_dice(), 'current': game.players[game.current_index].name})


@app.route('/bid', methods=['POST'])
def http_bid():
    data = request.get_json(silent=True) or {}
    name = data.get('name')
    try:
        q = int(data.get('quantity'))
        face = int(data.get('face'))
    except Exception:
        return jsonify({'error': 'Invalid bid parameters'}), 400
    with game.lock:
        player = game.names.get(name)
        if not player or player not in game.players or game.players[game.current_index] is not player:
            return jsonify({'error': 'Not your turn.'}), 400
        new_bid = (q, face)
        if not game.is_valid_bid(new_bid):
            return jsonify({'error': 'Invalid bid. Must be higher than current bid.'}), 400
        game.current_bid = new_bid
        #game.timer_stop_event.set()  # stop current timer        
        game.advance_turn()
        game.add_message(f"Bid made: {q} x {face}", {'type': 'bid_made', 'bid': new_bid})
        cur = game.players[game.current_index]
        game.add_message(f"Turn: {cur.name}", {'type': 'turn', 'current': cur.name})
        
        start_turn_timer()
    return jsonify({'ok': True, 'current': game.players[game.current_index].name})


@app.route('/challenge', methods=['POST'])
def http_challenge():
    data = request.get_json(silent=True) or {}
    name = data.get('name')
    with game.lock:
        player = game.names.get(name)
        if not player or player not in game.players or game.players[game.current_index] is not player:
            return jsonify({'error': 'Not your turn.'}), 400
        result = game.resolve_challenge()
        if result is None:
            return jsonify({'error': 'No bid to challenge.'}), 400
        # include per-player dice counts and a human-readable summary
        players_info = game.get_players_info()
        # find remaining dice for loser (0 if eliminated)
        loser_name = result.get('loser')
        loser_remaining = 0
        for p in players_info:
            if p['name'] == loser_name:
                loser_remaining = p.get('dice_count', 0)
                break
        players_summary = ', '.join(f"{p['name']}:{p['dice_count']}" for p in players_info)
        bid = result.get('bid')
        bid_str = f"{bid[0]} x {bid[1]}" if bid else 'N/A'
        human_text = f"Challenge result: bid {bid_str}, actual {result.get('actual_count')}. Loser: {loser_name} (remaining {loser_remaining}). Players: {players_summary}"
        game.add_message(human_text, {'type': 'challenge_result', **result, 'players': players_info, 'loser_remaining': loser_remaining})
        if len(game.players) > 1:
            #game.timer_stop_event.set()  # stop current timer
            game.reset_round()
            game.add_message('Round started', {'type': 'round_started', 'players': game.get_players_info(), 'total_dice': game.get_total_dice()})
            cur = game.players[game.current_index]
            game.add_message(f"Turn: {cur.name}", {'type': 'turn', 'current': cur.name})
            start_turn_timer()
        else:
            if getattr(game, 'timer_thread', None) is not None and getattr(game, 'timer_stop_event', None) is not None:
                try:
                    game.timer_stop_event.set()
                    game.timer_thread.join(timeout=0.1)
                except Exception:
                    pass
            if game.players:
                game.add_message(f"Game over. Winner: {game.players[0].name}", {'type': 'game_over', 'winner': game.players[0].name})
            else:
                game.add_message('Game over. No winner.', {'type': 'game_over', 'winner': None})
            game.started = False
    return jsonify({'result': result})


@app.route('/status', methods=['GET'])
def http_status():
    name = request.args.get('name')

    with game.lock:
        players = game.get_players_info()
        current = None
        # guard against current_index being out of range when players were removed
        if game.players and 0 <= game.current_index < len(game.players):
            current = game.players[game.current_index].name
        your_dice = None
        if name:
            p = game.names.get(name)
            if p:
                your_dice = p.dice
        # return the full current per-game message list (do not pop)
        messages = list(game.messages)
        payload = {
            'started': game.started,
            'players': players,
            'current_bid': game.current_bid,
            'current': current,
            'timer_remaining': game.timer_remaining,
            'total_dice': game.get_total_dice(),
            'your_dice': your_dice,
            'messages': messages,
        }
    return jsonify(payload)

'''
Not exposing the AI endpoint for now,
since it is not needed for the MCP game.
And it cannot access the local Ollama model anyways.

@app.route('/ai/intro', methods=['GET'])
def http_ai_intro():
    data = {"prompt": "Hi, I am a bot for playing Liar's dice. Here is the rule of Liar's dice: " + "Game Rules (brief)" +
        "Each player rolls five dice (face 1–6). Players take turns making a bid of the form quantity x face estimating how many dice of that face (1s are wild) exist among all players' dice." +
        "Each subsequent bid must increase quantity or, if same quantity, increase face value. Instead of bidding, a player may challenge the previous bid." +
        "On a challenge the actual count is revealed. If the bid was true, the challenger loses one die; otherwise the bidder loses one die." +
        "Players are eliminated when they have no dice left. Last remaining player wins." + " Here is the current game state: " + 
        "The game just started and you are going to help me make decision." + " Are you ready to play with me?"}
    prompt = data.get('prompt')
    if not prompt:
        return jsonify({'error': 'prompt is required'}), 400

    # call the Ollama model running at 192.168.0.217:12000
    result = generate_ai_response(prompt)
    
    print("ai result:", result);

    if isinstance(result, dict) and result.get('error'):
        return jsonify({'error': result.get('error'), 'body': result.get('body')}), 500
    # result is expected to be {'response': '...'} on success
    if isinstance(result, dict) and 'response' in result:
        return jsonify({'response': result['response']})
    return jsonify({'response': str(result)})


@app.route('/spawn_bot', methods=['POST'])
def http_spawn_bot():
    global bot_thread
    with bot_lock:
        # if a bot thread exists and is alive, do not spawn another
        if bot_thread is not None and getattr(bot_thread, 'is_alive', lambda: False) and bot_thread.is_alive():
            return jsonify({'error': 'Bot already running.'}), 400

        # only allow spawning when game not started
        with game.lock:
            if game.started:
                return jsonify({'error': 'Cannot spawn bot while game is started.'}), 400

        # create and start the bot thread
        bot_thread = BotThread(game)
        bot_thread.start()
    return jsonify({'ok': True, 'message': 'Bot spawned.'})
'''

@app.route('/chat/send', methods=['POST'])
def http_chat_send():
    data = request.get_json(silent=True) or {}
    name = data.get('name')
    text = data.get('text')
    if not text:
        return jsonify({'error': 'text is required'}), 400
    entry = {'timestamp': datetime.now().isoformat() + 'Z', 'name': name, 'text': text}
    # append JSON-lines to chat file
    with CHAT_LOCK:
        try:
            with open(CHAT_FILE, 'a', encoding='utf-8') as f:
                f.write(json.dumps(entry, ensure_ascii=False) + '\n')
        except Exception as e:
            return jsonify({'error': 'failed to write chat', 'detail': str(e)}), 500
    return jsonify({'ok': True, 'entry': entry})


@app.route('/chat/all', methods=['GET'])
def http_chat_all():
    chats = []
    with CHAT_LOCK:
        if not os.path.exists(CHAT_FILE):
            return jsonify({'chats': []})
        try:
            with open(CHAT_FILE, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        chats.append(json.loads(line))
                    except Exception:
                        # ignore malformed lines
                        continue
        except Exception as e:
            return jsonify({'error': 'failed to read chat', 'detail': str(e)}), 500
    return jsonify({'chats': chats})


@app.route('/chat/clear', methods=['POST'])
def http_chat_clear():
    with CHAT_LOCK:
        try:
            # truncate the file
            open(CHAT_FILE, 'w', encoding='utf-8').close()
        except Exception as e:
            return jsonify({'error': 'failed to clear chat', 'detail': str(e)}), 500
    return jsonify({'ok': True})


if __name__ == '__main__':
    cert_file = 'cert.pem'
    key_file = 'key.pem'
    https_setting = os.environ.get('LIARDICE_USE_HTTPS')
    if https_setting is None:
        use_https = os.path.exists(cert_file) and os.path.exists(key_file)
    else:
        use_https = https_setting.lower() in {'1', 'true', 'yes'}

    ssl_context = None
    if use_https:
        if not os.path.exists(cert_file) or not os.path.exists(key_file):
            raise FileNotFoundError('HTTPS is enabled, but cert.pem or key.pem is missing.')
        ssl_context = (cert_file, key_file)

    app.run(
        host=os.environ.get('HOST', '0.0.0.0'),
        port=int(os.environ.get('PORT', '31524')),
        ssl_context=ssl_context,
        threaded=True,
    )
